"""Tests for check-offs the Android app queued offline (game.check_late): they count for their own day.
Run with:  python3 -m unittest discover tests
"""
import itertools
import json

from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402

MONDAY, TUESDAY = "2026-12-07", "2026-12-08"


class TestLateCheck(Basics):
    def setUp(self):
        super().setUp()
        self.a = game.add_quest(self.db, UID, self.now, "A", "daily", 2)
        self.b = game.add_quest(self.db, UID, self.now, "B", "daily", 1)
        game.check_quest(self.db, UID, self.now, self.b)

    def plan(self, day=MONDAY):
        row = self.db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return json.loads(row["plan"]) if row else None

    def streak(self, qid):
        return self.db.execute("SELECT streak FROM quests WHERE id = ?", (qid,)).fetchone()["streak"]

    def days_row(self, day):
        return dict(self.db.execute("SELECT planned, done FROM days WHERE user_id = ? AND day = ?", (UID, day)).fetchone())

    def test_untouched_battle_loses_the_attack_and_the_streak_comes_back(self):
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.a,))
        self.later(days=1)                                         # Tuesday 8:00, Monday's battle is open
        self.assertEqual([a["title"] for a in self.plan()["attacks"]], ["A"])
        self.assertEqual(self.streak(self.a), 0)
        gold = self.p()["gold"]
        messages = game.check_late(self.db, UID, self.now, self.a, MONDAY)
        self.assertEqual(messages[0]["key"], "msg.late_spared")
        plan = self.plan()
        self.assertEqual((plan["attacks"], plan["budget"], plan["turns"], sorted(plan["done"])), ([], 3, 1, ["A", "B"]))
        self.assertEqual(self.streak(self.a), 6)                   # 5 before + Monday
        self.assertEqual(self.days_row(MONDAY), {"planned": 3, "done": 3})
        self.assertGreater(self.p()["gold"], gold)
        self.assertEqual(game.check_late(self.db, UID, self.now, self.a, MONDAY), [])   # the app retries: no double pay

    def test_the_streak_only_comes_back_without_a_miss_since(self):
        """Monday and Tuesday missed, Wednesday done, Monday ticked late on Thursday: Tuesday's miss broke
        the streak anyway, so it stays at Wednesday's 1. Adding up gave 7 (and a best of 7)."""
        self.db.execute("UPDATE quests SET streak = 5, best_streak = 5 WHERE id = ?", (self.a,))
        self.later(days=1)                                         # Tuesday: Monday missed
        self.later(days=1)                                         # Wednesday: Tuesday missed too
        game.check_quest(self.db, UID, self.now, self.a)
        self.later(days=1)                                         # Thursday
        game.check_late(self.db, UID, self.now, self.a, MONDAY)
        row = self.db.execute("SELECT streak, best_streak FROM quests WHERE id = ?", (self.a,)).fetchone()
        self.assertEqual((row["streak"], row["best_streak"]), (1, 6))   # Monday still made the old run 6 long

    def test_several_days_offline_keep_the_streak_in_any_order(self):
        """The app sends the oldest tick first. Then the next day is still missed for a moment, and the streak
        was lost: 20 became 1."""
        days = ("2026-12-08", "2026-12-09", "2026-12-10")
        for order in itertools.permutations(days):
            with self.subTest(order=order):
                self.setUp()
                self.db.execute("UPDATE quests SET streak = 20, best_streak = 20 WHERE id = ?", (self.a,))
                game.check_quest(self.db, UID, self.now, self.a)       # Monday, still online
                self.later(days=4)                                    # Friday: three days waited in the app
                self.assertEqual(self.streak(self.a), 0)
                for day in order:
                    game.check_late(self.db, UID, self.now, self.a, day)
                row = self.db.execute("SELECT streak, best_streak FROM quests WHERE id = ?", (self.a,)).fetchone()
                self.assertEqual((row["streak"], row["best_streak"]), (24, 24))

    def test_the_next_days_miss_still_attacks(self):
        """Only Monday was ticked offline: Tuesday's attack of the same daily left the battle too."""
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.a,))
        self.later(days=2)                                         # Wednesday 8:00, Tuesday's battle is open
        messages = game.check_late(self.db, UID, self.now, self.a, MONDAY)
        self.assertEqual(messages[0]["key"], "msg.late_counted")   # Monday was fought already
        self.assertEqual({a["title"]: a["streak"] for a in self.plan(TUESDAY)["attacks"]}, {"A": 6, "B": 1})   # what the jester would give back
        self.assertEqual(self.days_row(TUESDAY), {"planned": 3, "done": 0})
        self.assertEqual(self.streak(self.a), 0)

    def test_fought_battle_stays_but_the_tick_still_pays(self):
        self.later(days=1)
        self.click_through_battle()
        hp, gold = self.p()["hp"], self.p()["gold"]
        messages = game.check_late(self.db, UID, self.now, self.a, MONDAY)
        self.assertEqual(messages[0]["key"], "msg.late_counted")
        self.assertEqual(self.p()["hp"], hp)                       # the hit stays
        self.assertGreater(self.p()["gold"], gold)
        self.assertEqual(self.streak(self.a), 1)
        self.assertEqual(self.days_row(MONDAY), {"planned": 3, "done": 3})

    def test_a_battle_with_nothing_left_is_gone(self):
        game.check_quest(self.db, UID, self.now, self.b)           # take B back: Monday has only misses
        self.later(days=1)
        game.check_late(self.db, UID, self.now, self.b, MONDAY)
        self.assertEqual(len(self.plan()["attacks"]), 1)            # A still attacks, B is the budget now
        game.check_late(self.db, UID, self.now, self.a, MONDAY)
        self.assertEqual(self.plan()["attacks"], [])

    def test_overdue_todo_spares_the_later_days_too(self):
        t = game.add_quest(self.db, UID, self.now, "T", "todo", 2, due=MONDAY)
        self.later(days=2)                                          # Wednesday: Monday and Tuesday settled
        self.assertTrue(any(a["quest_id"] == t for a in self.plan(TUESDAY)["attacks"]))
        before = self.days_row(TUESDAY)["planned"]
        game.check_late(self.db, UID, self.now, t, MONDAY)
        self.assertFalse(any(a["quest_id"] == t for a in self.plan(TUESDAY)["attacks"]))
        self.assertEqual(self.days_row(TUESDAY)["planned"], before - 2)
        self.assertEqual(self.days_row(MONDAY)["done"], 3)         # B + T; Monday's battle was auto-fought already

    def test_limits(self):
        self.later(days=4)                                          # Friday
        with self.assertRaises(game.GameError) as e:
            game.check_late(self.db, UID, self.now, self.a, MONDAY)
        self.assertEqual(e.exception.key, "error.late_too_old")
        weekly = game.add_quest(self.db, UID, self.now, "W", "daily", 1, "* * 1")   # Mondays only, created Friday
        with self.assertRaises(game.GameError) as e:
            game.check_late(self.db, UID, self.now, weekly, "2026-12-10")
        self.assertEqual(e.exception.key, "error.late_not_due")
        habit = game.add_quest(self.db, UID, self.now, "H", "habit", 1)
        with self.assertRaises(game.GameError) as e:
            game.check_late(self.db, UID, self.now, habit, "2026-12-10")
        self.assertEqual(e.exception.key, "error.late_kind")
        with self.assertRaises(game.GameError) as e:
            game.check_late(self.db, UID, self.now, self.a, "2026-12-12")   # tomorrow
        self.assertEqual(e.exception.key, "error.day_over")
        game.check_late(self.db, UID, self.now, self.a, "2026-12-11")      # today: the normal way
        self.assertTrue(game.is_done(self.db, game.own_quest(self.db, UID, self.a), "2026-12-11"))

    def test_paused_day_is_refused(self):
        game.set_pause(self.db, UID, self.now, TUESDAY)
        self.later(days=2)
        with self.assertRaises(game.GameError) as e:
            game.check_late(self.db, UID, self.now, self.a, TUESDAY)
        self.assertEqual(e.exception.key, "error.day_paused")


class TestLateTap(Basics):
    """Habit taps the app queued offline (game.tap_late): they count for their own day, once per tap id.
    A missed daily makes Monday's battle, so a late bad tap has a battle to go into."""
    def setUp(self):
        super().setUp()
        game.add_quest(self.db, UID, self.now, "A", "daily", 2)
        self.walk = game.add_quest(self.db, UID, self.now, "Walk", "habit", 2)
        self.smoke = game.add_quest(self.db, UID, self.now, "Smoke", "habit", 1, bad=True)

    def tap(self, qid, tap, day=MONDAY):
        return [m["key"] for m in game.tap_late(self.db, UID, self.now, qid, day, tap)]

    def taps(self, qid, day=MONDAY):
        return game.habit_taps(self.db, qid, day)

    def attacks(self, day=MONDAY):
        row = self.db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return [a["title"] for a in json.loads(row["plan"])["attacks"]]

    def test_good_tap_pays_for_its_day_once_per_id(self):
        self.later(days=1)                                        # Tuesday
        gold = self.p()["gold"]
        self.assertEqual(self.tap(self.walk, "t1"), ["msg.late_tapped", "msg.quest_done"])
        self.assertGreater(self.p()["gold"], gold)
        self.assertEqual(self.tap(self.walk, "t1"), [])            # the app retries: counted once
        self.assertEqual(self.taps(self.walk), 1)
        self.tap(self.walk, "t2")
        self.tap(self.walk, "t3")
        self.assertEqual(self.tap(self.walk, "t4"), ["msg.late_tapped", "msg.habit_no_reward"])
        self.assertEqual(self.taps(self.walk), 4)
        self.assertEqual(self.attacks(), ["A"])                    # a good tap adds no attack and takes none away

    def plan(self, day=MONDAY):
        return json.loads(self.db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()["plan"])

    def streaks(self, qid):
        return tuple(self.db.execute("SELECT streak, best_streak FROM quests WHERE id = ?", (qid,)).fetchone())

    def days_row(self, day=MONDAY):
        return tuple(self.db.execute("SELECT planned, done FROM days WHERE user_id = ? AND day = ?", (UID, day)).fetchone())

    def test_good_tap_fills_the_untouched_battles_budget(self):
        self.later(days=1)
        self.assertEqual(self.plan()["budget"], 0)
        self.tap(self.walk, "t1")
        plan = self.plan()
        self.assertEqual((plan["budget"], plan["done"]), (2, ["Walk"]))   # like tapped on time
        self.tap(self.walk, "t2")
        self.assertEqual(self.plan()["budget"], 2)                 # once a day, however often tapped
        self.click_through_battle()
        self.later(days=1)                                         # Wednesday: Tuesday's battle is open
        self.click_through_battle()
        self.tap(self.walk, "t3", TUESDAY)
        self.assertEqual(self.plan(TUESDAY)["budget"], 0)          # a fought battle stays as it was

    def test_good_tap_takes_the_plans_attack_out(self):
        """A habit's plan counts as done once the habit was tapped that day: tapped late, its attack
        leaves the untouched battle and the day's statistics follow, like a late tick on a daily."""
        game.add_quest(self.db, UID, self.now, "Walk", "daily", 2, habit_id=self.walk)
        self.later(days=1)
        self.assertEqual(sorted(self.attacks()), ["A", "Walk"])
        self.assertEqual(self.days_row(), (4, 0))
        self.tap(self.walk, "t1")
        self.assertEqual(self.attacks(), ["A"])
        self.assertEqual(self.days_row(), (4, 2))
        self.assertEqual(self.plan()["budget"], 2)
        self.tap(self.walk, "t2")                                  # a second tap changes nothing more
        self.assertEqual((self.attacks(), self.days_row()), (["A"], (4, 2)))

    def test_good_taps_streak_comes_back(self):
        for _ in range(3):                                         # Monday to Wednesday tapped
            game.tap_habit(self.db, UID, self.now, self.walk)
            self.later(days=1)
        self.later(days=1)                                         # Friday: Thursday was not tapped
        self.assertEqual(self.streaks(self.walk), (0, 3))
        self.tap(self.walk, "t1", "2026-12-10")
        self.assertEqual(self.streaks(self.walk), (4, 4))          # 3 before + Thursday
        self.tap(self.walk, "t2", "2026-12-10")
        self.assertEqual(self.streaks(self.walk), (4, 4))          # only the day's first tap

    def test_good_taps_streak_stays_broken_after_a_later_miss(self):
        game.tap_habit(self.db, UID, self.now, self.walk)          # Monday
        self.later(days=3)                                         # Thursday: Tuesday and Wednesday missed
        self.tap(self.walk, "t1", TUESDAY)
        self.assertEqual(self.streaks(self.walk), (0, 2))          # Wednesday's miss broke it; the old run was 2 long
        game.tap_habit(self.db, UID, self.now, self.walk)
        self.later(days=1)                                         # Friday: streak 1 from Thursday
        self.tap(self.walk, "t2", "2026-12-09")
        self.assertEqual(self.streaks(self.walk), (4, 4))          # Monday to Thursday without a gap now

    def test_the_jesters_streak_is_not_given_twice(self):
        self.later(days=1)                                         # Tuesday: Monday not tapped, streak 0
        self.db.execute("UPDATE quests SET streak = 7, best_streak = 7 WHERE id = ?", (self.walk,))   # given back in battle
        self.tap(self.walk, "t1")
        self.assertEqual(self.streaks(self.walk), (7, 7))

    def test_bad_tap_ends_the_clean_streak(self):
        self.db.execute("UPDATE quests SET streak = 5, best_streak = 5 WHERE id = ?", (self.smoke,))
        self.later(days=3)                                         # Thursday: 8 clean days
        self.assertEqual(self.streaks(self.smoke), (8, 8))
        self.tap(self.smoke, "t1", TUESDAY)
        self.assertEqual(self.streaks(self.smoke)[0], 1)           # only Wednesday was clean after it
        self.tap(self.smoke, "t2", "2026-12-09")
        self.assertEqual(self.streaks(self.smoke)[0], 0)

    def test_week_goal_only_while_that_week_is_open(self):
        self.db.execute("UPDATE quests SET week_goal = 1 WHERE id = ?", (self.walk,))
        self.later(days=1)
        self.assertIn("msg.week_goal_reached", self.tap(self.walk, "t1"))
        self.assertEqual(self.db.execute("SELECT streak FROM quests WHERE id = ?", (self.walk,)).fetchone()[0], 1)
        self.later(days=6)                                         # next Monday: last week is settled
        self.db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (self.walk,))
        self.assertNotIn("msg.week_goal_reached", self.tap(self.walk, "t2", "2026-12-12"))   # Saturday of a settled week
        self.assertEqual(self.db.execute("SELECT streak FROM quests WHERE id = ?", (self.walk,)).fetchone()[0], 0)

    def test_bad_tap_attacks_only_in_an_untouched_battle(self):
        self.later(days=1)                                         # Tuesday, Monday's battle is open
        self.assertEqual(self.tap(self.smoke, "t1"), ["msg.late_tapped", "msg.late_attacks"])
        self.assertEqual(sorted(self.attacks()), ["A", "Smoke"])
        self.later(days=1)                                         # Wednesday: Monday's fought itself, Tuesday's by hand
        self.click_through_battle()
        self.assertEqual(self.tap(self.smoke, "t2", TUESDAY), ["msg.late_tapped"])
        self.assertEqual(self.taps(self.smoke, TUESDAY), 1)        # counted for the weekly limit anyway
        self.assertEqual(self.attacks(TUESDAY), ["A"])

    def test_limits(self):
        self.later(days=4)                                         # Friday
        for qid, day, tap, key in [(self.walk, MONDAY, "t1", "error.late_too_old"),
                                   (self.walk, "2026-12-12", "t1", "error.invalid_input"),   # tomorrow
                                   (self.walk, "2026-12-10", None, "error.invalid_input"),   # no id
                                   (self.walk, "2026-12-10", "x" * 65, "error.invalid_input")]:
            with self.assertRaises(game.GameError) as e:
                game.tap_late(self.db, UID, self.now, qid, day, tap)
            self.assertEqual(e.exception.key, key)
        late = game.add_quest(self.db, UID, self.now, "New", "habit", 1)   # created Friday
        with self.assertRaises(game.GameError) as e:
            game.tap_late(self.db, UID, self.now, late, "2026-12-10", "t1")
        self.assertEqual(e.exception.key, "error.late_not_due")
        self.tap(self.walk, "t1", "2026-12-11")                     # today: the normal way
        self.assertEqual(self.taps(self.walk, "2026-12-11"), 1)
        self.tap(self.walk, "t1", "2026-12-11")
        self.assertEqual(self.taps(self.walk, "2026-12-11"), 1)     # also once per id

    def test_a_tap_that_counted_is_never_too_late(self):
        """The answer got lost, the app sends it again after days without a network: it did count, so no error."""
        self.assertEqual(self.tap(self.walk, "t1"), ["msg.quest_done"])
        self.later(days=9)
        self.assertEqual(self.tap(self.walk, "t1"), [])
        self.assertEqual(self.taps(self.walk), 1)
        with self.assertRaises(game.GameError):
            self.tap(self.walk, "t2")   # another one from that day is too late, as before

    def test_paused_day_is_refused(self):
        game.set_pause(self.db, UID, self.now, TUESDAY)
        self.later(days=2)
        with self.assertRaises(game.GameError) as e:
            game.tap_late(self.db, UID, self.now, self.walk, TUESDAY, "t1")
        self.assertEqual(e.exception.key, "error.day_paused")
