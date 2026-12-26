"""Tests for the game rules: The statistics page.
Run with:  python3 -m unittest discover tests
"""
import json
from datetime import datetime, timedelta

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
        stars = 3 + 1 + 2 * game.HABIT_REWARDED_TAPS
        self.assertEqual(s["activity"], {"first": self.today(), "stars": [stars], "cuts": {"2026": [stars] * 3},
                                         "pauses": [], "outages": []})
        self.assertEqual(s["totals"], {"created": 4, "done": 1 + 1 + 5, "dailies": 1, "todos": 1, "habit_taps": 5,
                                       "projects": 0})

    def test_habit_plan_counts_once(self):
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        plan = game.add_quest(self.db, UID, self.now, "Read", "daily", 2, habit_id=habit)
        game.check_quest(self.db, UID, self.now, plan)
        self.assertEqual(game.stats(self.db, UID, self.now)["activity"]["stars"], [2])

    def test_shades_follow_your_own_days(self):
        cuts = game.heat_cuts([0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(cuts, [2, 4, 6])   # so 1-2, 3-4, 5-6 and 7-8 get one shade each
        self.assertEqual(game.heat_cuts([5]), [5, 5, 5])   # one active day: the first shade
        self.assertEqual(game.heat_cuts([0, 0]), [])

    def test_activity_goes_back_to_the_first_day_with_shades_per_year(self):
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        game.check_quest(self.db, UID, self.now, daily)
        self.db.execute("INSERT INTO pauses (user_id, day) VALUES (?, '2026-12-24')", (UID,))
        self.later(days=28)   # 4 January
        todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 1)
        game.check_quest(self.db, UID, self.now, todo)
        a = game.stats(self.db, UID, self.now)["activity"]
        self.assertEqual((a["first"], len(a["stars"]), a["stars"][0], a["stars"][-1]), ("2026-12-07", 29, 3, 1))
        self.assertEqual(a["cuts"], {"2026": [3] * 3, "2027": [1] * 3})
        self.assertEqual(a["pauses"], ["2026-12-24"])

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

    def test_quests_are_split_by_kind(self):
        for title, kind, bad in [("Run", "daily", False), ("Water", "habit", False), ("Snack", "habit", True)]:
            q = game.add_quest(self.db, UID, self.now, title, kind, 1, bad=bad)
            self.db.execute("UPDATE quests SET streak = 2, best_streak = 4 WHERE id = ?", (q,))
        quests = game.stats(self.db, UID, self.now)["quests"]
        self.assertEqual([[(q["title"], q["best_streak"]) for q in rows] for rows in (quests["dailies"], quests["habits"]["good"], quests["habits"]["bad"])],
                         [[("Run", 4)], [("Water", 4)], [("Snack", 4)]])
        self.assertNotIn("last", quests["habits"]["bad"][0])   # when a bad habit was tapped is not shown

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
        self.assertEqual((week["now"]["rate"], week["before"]["rate"]), (100, 50))
        self.assertEqual(week["now"]["stars"], 0)   # today is not part of it yet
        reviews = game.stats(self.db, UID, self.now)["reviews"]
        self.assertIsNone(reviews["month"]["before"])   # days before the first game day are no "bad month"
        self.assertEqual((reviews["all"]["now"]["rate"], reviews["all"]["before"]), (75, None))
        self.assertEqual(reviews["all"]["first"], (game.game_day(self.now) - timedelta(days=14)).isoformat())
        self.now += timedelta(days=1)   # one day later (without settling: stats only reads)
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["stars"], week["now"]["active_days"]), (3, 1))

    def boss(self, start, end, status="defeated", medal=None, won=None, key="dust_dragon"):
        """A boss from the past; won = the day the chronicle says it was beaten."""
        self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status, medal)"
                        " VALUES (?, ?, 1, 9, 0, ?, ?, ?, ?)", (UID, key, start, end, status, medal))
        if won:
            game.event(self.db, UID, datetime.fromisoformat(won + "T12:00"), "event.boss_defeated", boss=key)

    def test_a_boss_counts_on_the_day_it_was_beaten(self):
        """Its row only knows the last day it would have stayed. The chronicle knows when it fell."""
        self.fill_days(14, lambda day: 1)
        self.boss("2026-11-22", "2026-11-28", medal="gold", won="2026-11-26")
        self.boss("2026-11-27", "2026-12-03", "fled")
        self.boss("2026-12-04", "2026-12-10", won="2026-12-05")   # from before there were medals
        s = game.stats(self.db, UID, self.now)
        self.assertEqual(s["battles"]["ends"], [["2026-11-26", "gold"], ["2026-12-03", None], ["2026-12-05", "bronze"]])
        self.assertEqual((s["reviews"]["week"]["now"]["bosses"], s["reviews"]["week"]["before"]["bosses"]), (1, 1))
        self.assertEqual((s["bosses"]["defeated"], s["bosses"]["fled"]), (2, 1))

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
        nemesis = game.stats(self.db, UID, self.now)["battles"]["nemesis"]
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


class TestHistory(Basics):
    """What the topics tell about the whole game (game/history.py)."""
    def day(self, back):
        return (game.game_day(self.now) - timedelta(days=back)).isoformat()

    def stats(self):
        return game.stats(self.db, UID, self.now)

    def battle(self, back, missed=(), **state):
        plan = {"turns": 1, "budget": 1, "attacks": [{"title": "?", "weight": 1, "share": 1, "quest_id": q} for q in missed]}
        self.db.execute("INSERT OR REPLACE INTO battles (user_id, day, status, deadline, plan, state) VALUES (?, ?, 'done', '', ?, ?)",
                        (UID, self.day(back), json.dumps(plan), json.dumps(state)))

    def played(self, title, marks, kind="daily", **more):
        """A quest with its last dates, the newest (yesterday) at the end: "1" done, "0" missed, "." no date."""
        q = game.add_quest(self.db, UID, self.now, title, kind, 1, **more)
        for back, mark in enumerate(reversed(marks), start=1):
            if mark == "1":
                self.db.execute("INSERT INTO completions (quest_id, day) VALUES (?, ?)", (q, self.day(back)))
            if mark == "0":
                self.missed.setdefault(back, []).append(q)
        return q

    def setUp(self):
        super().setUp()
        self.missed = {}

    def fight(self):
        for back, quests in self.missed.items():
            self.battle(back, quests)

    def test_how_a_daily_goes(self):
        self.played("Often", "1101")
        self.played("Rarely", "0100100010")
        self.played("New", "")
        self.fight()
        quests = self.stats()["quests"]
        self.assertEqual([(q["title"], q["rate"], q["last"]) for q in quests["dailies"]],
                         [("Often", 75, [1, 1, 0, 1]), ("Rarely", 30, [0, 1, 0, 0, 1, 0, 0, 0, 1, 0]), ("New", None, [])])
        self.assertEqual(quests["rare"], quests["dailies"][1]["id"])

    def test_today_counts_only_when_done(self):
        q = self.played("Run", "11")
        self.missed[0] = [q]   # closed today with the quest open: its battle waits already
        self.fight()
        self.assertEqual([(d["rate"], d["last"]) for d in self.stats()["quests"]["dailies"]], [(100, [1, 1])])
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual([(d["rate"], d["last"]) for d in self.stats()["quests"]["dailies"]], [(100, [1, 1, 1])])

    def test_rarely_fits_asks_only_after_enough_dates(self):
        self.played("Run", "000000000")   # 9 dates
        self.fight()
        self.assertIsNone(self.stats()["quests"]["rare"])

    def test_one_quest(self):
        q = self.played("Run", "0110111")   # Monday to Sunday
        self.fight()
        one = game.quest_history(self.db, UID, self.now, q)
        self.assertEqual((one["times"], one["rate"], one["since"]), (5, 71, self.day(7)))
        self.assertEqual(one["marks"][-8:], "0110111.")   # today is still open
        self.assertEqual(len(one["marks"]), (game.QUEST_CALENDAR_WEEKS - 1) * 7 + 1)   # the test starts on a Monday
        self.assertEqual(one["weekdays"], [None] * 7)   # one date each is too few
        with self.assertRaises(game.GameError):
            game.quest_history(self.db, UID + 1, self.now, q)

    def test_one_habit_counts_its_taps(self):
        q = game.add_quest(self.db, UID, self.now, "Water", "habit", 1)
        for _ in range(3):
            game.tap_habit(self.db, UID, self.now, q)
        one = game.quest_history(self.db, UID, self.now, q)
        self.assertEqual((one["times"], one["rate"], one["weekdays"], one["marks"][-1]), (3, None, [1, 0, 0, 0, 0, 0, 0], "1"))
        self.assertEqual(self.stats()["quests"]["habits"]["good"][0]["last"], [1])   # no empty days from before it existed
        for wrong in (game.add_quest(self.db, UID, self.now, "Snack", "habit", 1, bad=True), game.add_quest(self.db, UID, self.now, "Tax", "todo", 1)):
            with self.assertRaises(game.GameError):
                game.quest_history(self.db, UID, self.now, wrong)

    def test_stars_by_label(self):
        self.assertIsNone(self.stats()["quests"]["labels"])   # no labels, no card
        home, health = (game.add_label(self.db, UID, name, 1) for name in ("Home", "Health"))
        project = game.add_quest(self.db, UID, self.now, "Move", "project", 1)
        game.set_quest_labels(self.db, UID, project, [home])
        for title, weight, labels, parent in [("Both", 3, [home, health], None), ("Task", 2, [], project), ("Plain", 1, [], None)]:
            q = game.add_quest(self.db, UID, self.now, title, "todo", weight, project_id=parent)
            game.set_quest_labels(self.db, UID, q, labels)
            game.check_quest(self.db, UID, self.now, q)
        self.assertEqual([(r["name"], r["stars"]) for r in self.stats()["quests"]["labels"]],
                         [("Home", 3 + 2), ("Health", 3), (None, 1)])   # a task belongs to its project's label

    def test_journey(self):
        """The rate of the last 7 days, like the pet's care: a pause and a day without quests change nothing."""
        self.db.execute("DELETE FROM days")
        for back, planned, done, pause in [(5, 0, 0, 0), (4, 4, 4, 0), (3, 4, 0, 0), (2, 4, 0, 1), (1, 0, 0, 0)]:
            self.db.execute("INSERT INTO days (user_id, day, planned, done, pause) VALUES (?, ?, ?, ?, ?)", (UID, self.day(back), planned, done, pause))
        game.event(self.db, UID, self.now - timedelta(days=4), "event.level_up", level=2)
        game.event(self.db, UID, self.now - timedelta(days=3), "event.level_up", level=3)
        game.event(self.db, UID, self.now - timedelta(days=2), "event.died")
        self.assertEqual(self.stats()["journey"], {"first": self.day(5), "rates": [None, 100, 50, 50, 50],
                                                   "levels": [[self.day(4), 2, 0], [self.day(3), 3, 0], [self.day(2), 2, 1]]})
        # The same day: first a death, then a new level. It ends with that level
        game.event(self.db, UID, self.now - timedelta(days=1, minutes=2), "event.died")
        game.event(self.db, UID, self.now - timedelta(days=1, minutes=1), "event.level_up", level=2)
        self.assertEqual(self.stats()["journey"]["levels"][-2:], [[self.day(1), 1, 1], [self.day(1), 2, 0]])
        self.db.execute("DELETE FROM days")
        self.assertIsNone(self.stats()["journey"])

    def test_battles_keep_their_sums(self):
        """The log keeps only a battle's last lines, so the sums are counted along."""
        game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", 3)
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, 'turtle', 5)", (UID,))   # a guardian
        self.later(days=1)
        game.check_quest(self.db, UID, self.now, q)
        self.later(days=1)
        while game.open_battle(self.db, UID):
            self.click_through_battle()
        for b in self.db.execute("SELECT state FROM battles WHERE status = 'done'"):
            st = json.loads(b["state"])
            log = {k: v for k, v in st.items() if k == "log"}
            self.assertEqual(game.fight_numbers(st), game.fight_numbers(log))   # short battles: the log knows them all
        page = self.stats()
        self.assertGreater(page["battles"]["best_hit"], 0)
        self.assertGreater(page["pet"]["bitten"], 0)
        self.assertEqual(page["pet"]["you"] + page["pet"]["bitten"], page["battles"]["dealt"])

    def test_strange_battles_from_a_backup_file(self):
        self.battle(1, dealt="much", log=[{"key": "battle.you_hit", "params": {"damage": None}}, {}])
        game.event(self.db, UID, self.now, "event.reward_bought", title="Tea", price="cheap")
        game.event(self.db, UID, self.now, "event.level_up", level="high")
        page = self.stats()
        self.assertEqual((page["battles"]["dealt"], page["gold"]["spent"]), (0, 0))

    def test_records_wait_a_week(self):
        self.assertIsNone(self.stats()["records"])
        self.later(days=7)
        self.assertEqual(set(self.stats()["records"]), {"day", "week", "hit", "boss"})

    def test_records(self):
        self.db.execute("DELETE FROM days")
        game.event(self.db, UID, self.now - timedelta(days=30), "event.welcome")   # the start of the game
        for back in range(1, 22):   # three full weeks, the test starts on a Monday; the one in the middle was the best
            self.db.execute("INSERT INTO days (user_id, day, planned, done) VALUES (?, ?, 4, ?)", (UID, self.day(back), 4 if 8 <= back <= 14 else 2))
        self.battle(20, best_hit=50, dealt=50)
        self.battle(3, best_hit=70, dealt=70)
        self.battle(2, best_hit=70, dealt=70)
        todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 3)
        self.db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (self.day(12), todo))
        self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status) VALUES (?, 'dust_dragon', 1, 9, 0, ?, ?, 'defeated')",
                        (UID, self.day(16), self.day(13)))
        r = self.stats()["records"]
        self.assertEqual(r["day"], {"value": 3, "day": self.day(12), "fresh": False})
        self.assertEqual(r["week"], {"value": 100, "day": self.day(14), "fresh": False})
        self.assertEqual(r["hit"], {"value": 70, "day": self.day(3), "fresh": True})   # the first day that reached it
        self.assertEqual(r["boss"], {"value": 3, "day": self.day(13), "boss": "dust_dragon", "fresh": False})

    def test_a_week_with_few_days_is_no_record(self):
        self.db.execute("DELETE FROM days")
        game.event(self.db, UID, self.now - timedelta(days=30), "event.welcome")
        for back in range(1, game.RECORD_WEEK_MIN_DAYS):
            self.db.execute("INSERT INTO days (user_id, day, planned, done) VALUES (?, ?, 2, 2)", (UID, self.day(back)))
        self.assertIsNone(self.stats()["records"]["week"])

    def test_gold_and_rewards(self):
        self.db.execute("DELETE FROM days")
        for back, gold in [(3, None), (2, 40), (1, 25)]:   # None: from before v0.10
            self.db.execute("INSERT INTO days (user_id, day, planned, done, gold) VALUES (?, ?, 1, 1, ?)", (UID, self.day(back), gold))
        for title, price in [("Tea", 5), ("Movie", 20), ("Tea", 6)]:
            game.event(self.db, UID, self.now, "event.reward_bought", title=title, price=price)
        gold = self.stats()["gold"]
        self.assertEqual((gold["first"], gold["days"], gold["spent"], gold["rewards"], gold["favorite"]),
                         (self.day(2), [40, 25], 31, 3, {"title": "Tea", "n": 2}))
        # Days that were never settled keep the gold of the day before: a picture of one year counts on every day
        self.db.execute("INSERT INTO days (user_id, day, planned, done, gold) VALUES (?, ?, 1, 1, 10)", (UID, self.day(5)))
        gold = self.stats()["gold"]
        self.assertEqual((gold["first"], gold["days"]), (self.day(5), [10, 10, 10, 40, 25]))

    def test_the_pet_tells_facts_once_there_is_enough(self):
        self.played("Run", "1" * game.FACT_MIN["quest"])
        self.assertEqual(self.stats()["facts"], [])   # no pet, nobody to tell them
        self.assertIsNone(self.stats()["pet"])
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (?, 'bat')", (UID,))
        told = {f["key"]: f["params"] for f in self.stats()["facts"]}
        self.assertEqual(told["fact.quest"], {"n": game.FACT_MIN["quest"], "title": "Run"})
        self.assertNotIn("fact.bosses", told)
        self.db.execute("DELETE FROM completions WHERE day = ?", (self.day(1),))
        self.assertNotIn("fact.quest", {f["key"] for f in self.stats()["facts"]})
        self.db.execute("UPDATE pet SET met = 0")   # still in its egg
        self.assertIsNone(self.stats()["pet"])
