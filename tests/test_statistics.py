"""Tests for the game rules: The statistics page.
Run with:  python3 -m unittest discover tests
"""
import json
from datetime import timedelta

from game_base import UID, Basics  # sets the path to app/ first
import db as database  # noqa: E402
import game  # noqa: E402


class TestStats(Basics):
    def today(self):
        return game.game_day(self.now).isoformat()

    def test_activity_counts_stars_and_only_good_habits(self):
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 1)
        good = game.add_quest(self.db, UID, self.now, "Water", "habit", 2)
        bad = game.add_quest(self.db, UID, self.now, "Snack", "habit", 3, bad=True)
        game.check_quest(self.db, UID, self.now, daily)
        game.check_quest(self.db, UID, self.now, todo)
        for _ in range(5):   # only the first HABIT_REWARDED_TAPS taps count, like their reward
            game.tap_habit(self.db, UID, self.now, good)
        game.tap_habit(self.db, UID, self.now, bad)   # a bad habit never makes the map greener
        s = game.stats(self.db, UID, self.now)
        today = s["heatmap"]["days"][-1]
        self.assertEqual(today["day"], self.today())
        self.assertEqual(today["stars"], 3 + 1 + 2 * game.HABIT_REWARDED_TAPS)
        self.assertEqual(today["level"], 1)   # the only active day
        self.assertEqual(s["heatmap"]["first"], (game.game_day(self.now) - timedelta(
            days=game.game_day(self.now).weekday(), weeks=game.HEATMAP_WEEKS - 1)).isoformat())
        self.assertEqual(s["totals"], {"created": 4, "done": 1 + 1 + 5, "dailies": 1, "todos": 1, "habit_taps": 5,
                                       "projects": 0})

    def test_habit_plan_counts_once(self):
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        plan = game.add_quest(self.db, UID, self.now, "Read", "daily", 2, habit_id=habit)
        game.check_quest(self.db, UID, self.now, plan)
        self.assertEqual(game.stats(self.db, UID, self.now)["heatmap"]["days"][-1]["stars"], 2)

    def test_shades_follow_your_own_days(self):
        cuts = game.heat_cuts([0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual([game.heat_level(v, cuts) for v in (0, 1, 2, 3, 4, 5, 6, 7, 8)], [0, 1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual(game.heat_level(5, game.heat_cuts([5])), 1)   # one active day: the first shade
        self.assertEqual(game.heat_cuts([0, 0]), [])

    def test_lives_from_the_chronicle(self):
        self.later(days=10)
        game.event(self.db, UID, self.now, "event.died")
        self.later(days=3)
        life = game.stats(self.db, UID, self.now)["life"]
        self.assertEqual((life["deaths"], life["alive_days"], life["longest_alive_days"]), (1, 3, 10))

    def test_logbooks(self):
        game.state(self.db, UID, self.now)   # the boss turns up when the app is opened
        s = game.stats(self.db, UID, self.now)
        found = {e["key"] for e in s["items"]["logbook"] if e["found"]}
        self.assertEqual(found, {item for item, _ in game.START_ITEMS})
        self.assertEqual(len(s["items"]["logbook"]), len(game.ITEMS))   # undiscovered ones are listed too
        self.assertEqual(sum(1 for e in s["bosses"]["logbook"] if e["found"]), 1)   # the first boss is met
        # A potion used up stays in the logbook.
        potion = self.db.execute("SELECT id FROM inventory WHERE item = 'healing_potion'").fetchone()[0]
        game.use_item(self.db, UID, self.now, potion)
        entry = next(e for e in game.stats(self.db, UID, self.now)["items"]["logbook"] if e["key"] == "healing_potion")
        self.assertEqual((entry["found"], entry["owned"]), (self.today(), 0))

    def test_medals_of_beaten_bosses(self):
        """A win from before there were medals counts as bronze, and so does a medal somebody made up."""
        for medal, status in (("gold", "defeated"), ("gold", "defeated"), (None, "defeated"), ("tin", "defeated"), (None, "fled")):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status, medal)"
                            " VALUES (?, 'dust_dragon', 1, 9, 0, '2026-12-01', '2026-12-02', ?, ?)", (UID, status, medal))
        bosses = game.stats(self.db, UID, self.now)["bosses"]
        dragon = next(e for e in bosses["logbook"] if e["key"] == "dust_dragon")
        self.assertEqual((dragon["medals"], dragon["defeated"], bosses["defeated"]), ({"gold": 2, "silver": 0, "bronze": 2}, 4, 4))
        self.assertEqual(sum(sum(e["medals"].values()) for e in bosses["logbook"]), 4)

    def test_old_games_get_their_logbook(self):
        game.state(self.db, UID, self.now)
        self.db.execute("DELETE FROM discoveries")
        database.backfill_discoveries(self.db)
        kinds = [r[0] for r in self.db.execute("SELECT kind FROM discoveries")]
        self.assertEqual((kinds.count("item"), kinds.count("boss")), (len(game.START_ITEMS), 1))

    def test_streak_lists_are_split_by_kind(self):
        for title, kind, bad in [("Run", "daily", False), ("Water", "habit", False), ("Snack", "habit", True)]:
            q = game.add_quest(self.db, UID, self.now, title, kind, 1, bad=bad)
            self.db.execute("UPDATE quests SET streak = 2, best_streak = 4 WHERE id = ?", (q,))
        st = game.stats(self.db, UID, self.now)["streak"]
        self.assertEqual([[q["title"] for q in st[k]] for k in ("dailies", "good_habits", "bad_habits")],
                         [["Run"], ["Water"], ["Snack"]])

    def fill_days(self, count, rate_of):
        """Settled days 1 to `count` days back; rate_of(day) gives the share done
        (planned is always 2), None leaves the day out."""
        self.db.execute("DELETE FROM days")
        for back in range(1, count + 1):
            day = game.game_day(self.now) - timedelta(days=back)
            if rate_of(day) is None:   # no settled day here
                continue
            self.db.execute("INSERT INTO days (user_id, day, planned, done) VALUES (?, ?, 2, ?)",
                            (UID, day.isoformat(), 2 * rate_of(day)))

    def test_review_ends_yesterday_and_compares_only_full_periods(self):
        self.fill_days(14, lambda day: 1 if (game.game_day(self.now) - day).days <= 7 else 0.5)
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        game.check_quest(self.db, UID, self.now, daily)
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["rate"], week["before"]["rate"], week["partial"]), (100, 50, False))
        self.assertEqual(week["now"]["stars"], 0)   # today is not part of it yet
        month = game.stats(self.db, UID, self.now)["reviews"]["month"]
        self.assertTrue(month["partial"])
        self.assertIsNone(month["before"])   # days before the first game day are no "bad month"
        self.now += timedelta(days=1)   # one day later (without settling: stats only reads)
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["stars"], week["now"]["best_day"]["stars"]), (3, 3))

    def test_review_counts_bosses_and_deaths_of_the_period(self):
        self.fill_days(14, lambda day: 1)
        game.event(self.db, UID, self.now - timedelta(days=2), "event.boss_defeated", boss="x")
        game.event(self.db, UID, self.now - timedelta(days=10), "event.died")
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["bosses"], week["now"]["deaths"]), (1, 0))
        self.assertEqual((week["before"]["bosses"], week["before"]["deaths"]), (0, 1))

    def test_nemesis_counts_by_quest_and_shows_todays_title(self):
        run = game.add_quest(self.db, UID, self.now, "Run", "daily", 1)
        tax = game.add_quest(self.db, UID, self.now, "Tax", "daily", 1)
        plans = [[run, tax], [run], [None]]   # None: an old battle from before quest_id was stored
        for back, attackers in enumerate(plans, start=1):
            day = (game.game_day(self.now) - timedelta(days=back)).isoformat()
            attacks = [{"title": "Old", "weight": 1, "share": 1} if q is None else
                       {"title": "Run" if q == run else "Tax", "weight": 1, "share": 1, "quest_id": q}
                       for q in attackers]
            self.db.execute("INSERT OR REPLACE INTO battles (user_id, day, deadline, plan, state) VALUES (?, ?, '', ?, '{}')",
                            (UID, day, json.dumps({"turns": 1, "budget": 0, "attacks": attacks})))
        self.db.execute("UPDATE quests SET title = 'Jog' WHERE id = ?", (run,))   # renamed later
        nemesis = game.stats(self.db, UID, self.now)["reviews"]["week"]["now"]["nemesis"]
        self.assertEqual(nemesis, {"title": "Jog", "attacks": 2})

    def test_best_weekday_needs_enough_days(self):
        def rate_of(day):
            if day.weekday() == 1:   # Tuesday: one perfect day only, that is not enough to be the best
                return 1 if (game.game_day(self.now) - day).days <= 7 else None
            return 1 if day.weekday() == 0 else 0.5
        self.fill_days(28, rate_of)
        days = game.stats(self.db, UID, self.now)["weekdays"]
        self.assertEqual(days["best"], 0)   # Monday, 4 perfect days
        self.assertEqual([days["days"][i]["rate"] for i in (0, 1, 2)], [100, 100, 50])

    def test_week_bars_leave_weeks_before_the_start_empty(self):
        self.fill_days(7, lambda day: 0.5)
        weeks = game.stats(self.db, UID, self.now)["weeks"]
        self.assertEqual(len(weeks), game.STATS_WEEKS)
        self.assertEqual(weeks[-1]["week"], game.game_day(self.now).isoformat())   # the test starts on a Monday
        self.assertEqual([w["rate"] for w in weeks[-3:]], [None, 50, None])
