"""Tests for check-offs the Android app queued offline (game.check_late): they count for their own day.
Run with:  python3 -m unittest discover tests
"""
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
