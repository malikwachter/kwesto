"""Tests for the reward calculator (savings rate, wait per reward) and the goal reward.
Run with:  python3 -m unittest discover tests
"""
import tempfile
from pathlib import Path

from game_base import UID, Basics  # sets the path to app/ first
import db as database  # noqa: E402
import game  # noqa: E402

TODAY = "2026-12-07"


class TestRewards(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("DELETE FROM days WHERE user_id = ?", (UID,))   # each test writes its own history

    def day(self, back, gold):
        """A settled day `back` days before today with this much gold."""
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, 0, 0, 0, ?)",
                        (UID, game.day_plus(TODAY, -back), gold))

    def test_settled_day_keeps_the_gold(self):
        """prepare_day writes the gold of the day it settles, pause days too."""
        game.set_player(self.db, UID, gold=77)
        game.set_pause(self.db, UID, self.now, "2026-12-08")
        self.later(days=2)
        rows = dict(self.db.execute("SELECT day, gold FROM days WHERE user_id = ?", (UID,)).fetchall())
        self.assertEqual((rows["2026-12-07"], rows["2026-12-08"]), (77, 77))

    def test_rate_from_the_oldest_day_of_three_weeks(self):
        self.day(30, 0)     # too old: not looked at
        self.day(21, 100)
        self.day(10, 900)   # in between: only the first and now count
        game.set_player(self.db, UID, gold=310)
        self.assertEqual(game.savings_rate(self.db, UID, TODAY), (10, 21))
        game.add_reward(self.db, UID, "Game", 400)
        game.add_reward(self.db, UID, "Cake", 300)
        rewards, savings = game.rewards_view(self.db, UID, TODAY)
        self.assertEqual([(r["title"], r["wait"]) for r in rewards],
                         [("Cake", {"days": 0, "rough": False, "never": False}),
                          ("Game", {"days": 9, "rough": False, "never": False})])   # 90 gold at 10 a day
        self.assertEqual(savings, {"rate": 10, "rough": False})

    def test_few_days_are_rough_or_nothing(self):
        """Fewer than 14 days known: rough. Fewer than 3: no estimate. Days before v0.10 (no gold) don't count."""
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause) VALUES (?, ?, 0, 0, 0)",
                        (UID, game.day_plus(TODAY, -20)))
        self.day(2, 0)
        game.set_player(self.db, UID, gold=20)
        self.assertEqual(game.savings_rate(self.db, UID, TODAY), (None, 2))
        self.assertEqual(game.estimate(100, 20, None, 2), {"days": None, "rough": False, "never": False})
        self.day(5, 0)
        rate, days = game.savings_rate(self.db, UID, TODAY)
        self.assertEqual(game.estimate(100, 20, rate, days), {"days": 20, "rough": True, "never": False})

    def test_shrinking_gold_names_no_wait(self):
        self.day(21, 500)
        game.set_player(self.db, UID, gold=200)
        rate, days = game.savings_rate(self.db, UID, TODAY)
        self.assertEqual(game.estimate(1000, 200, rate, days), {"days": None, "rough": False, "never": True})

    def test_goal_is_one_reward_and_tapping_again_clears_it(self):
        game.add_reward(self.db, UID, "Cake", 50)
        game.add_reward(self.db, UID, "Game", 1500)
        game.set_goal(self.db, UID, 1)
        game.set_goal(self.db, UID, 2)
        self.assertEqual([r["goal"] for r in self.db.execute("SELECT goal FROM rewards ORDER BY id")], [0, 1])
        game.set_goal(self.db, UID, 2)
        self.assertEqual(self.db.execute("SELECT sum(goal) FROM rewards").fetchone()[0], 0)
        with self.assertRaises(game.GameError):
            game.set_goal(self.db, UID + 1, 1)   # another account's reward

    def test_goal_in_the_widget(self):
        self.assertIsNone(game.reminders(self.db, UID, self.now, {})["goal"])
        self.day(21, 100)
        game.set_player(self.db, UID, gold=310)
        game.add_reward(self.db, UID, "Game", 1500)
        game.set_goal(self.db, UID, 1)
        on = {"remind_goal": True}
        self.assertEqual(game.reminders(self.db, UID, self.now, on)["goal"],
                         {"id": 1, "title": "Game", "cost": 1500, "gold": 310, "days_estimate": 119,
                          "rough": False, "never": False})
        self.assertIsNone(game.reminders(self.db, UID, self.now, {})["goal"])   # its notification switched off
        game.delete_reward(self.db, UID, 1)
        self.assertIsNone(game.reminders(self.db, UID, self.now, on)["goal"])

    def test_changing_a_reward(self):
        game.add_reward(self.db, UID, "Cake", 50)
        game.set_goal(self.db, UID, 1)
        game.edit_reward(self.db, UID, 1, " Pizza ", "80", "With olives\n\n\n\nhttps://example.org  ")
        reward = game.rewards_view(self.db, UID, TODAY)[0][0]
        self.assertEqual((reward["title"], reward["price"], reward["goal"]), ("Pizza", 80, 1))   # still the goal
        self.assertEqual(reward["note"], "With olives\n\nhttps://example.org")   # cleaned like a quest's note
        game.edit_reward(self.db, UID, 1, "Pizza", 80, "")
        self.assertIsNone(self.db.execute("SELECT note FROM rewards").fetchone()["note"])

    def test_a_refused_change_leaves_the_reward_alone(self):
        game.add_reward(self.db, UID, "Cake", 50)
        for uid, title, price, note in ((UID, "", 5, None), (UID, "Pizza", 0, None), (UID, "Pizza", 5, "x" * (game.NOTE_MAX + 1)),
                                        (UID, "Pizza", 5, ["x"]), (UID + 1, "Pizza", 5, None)):   # the last: another account's
            with self.assertRaises(game.GameError):
                game.edit_reward(self.db, uid, 1, title, price, note)
        self.assertEqual(tuple(self.db.execute("SELECT title, price, note FROM rewards").fetchone()), ("Cake", 50, None))

    def test_old_database_gets_the_columns(self):
        """A database from before v0.10: days without gold (NULL = unknown), rewards without goal (0) and note (v0.17)."""
        path = Path(tempfile.mkdtemp()) / "before-goal.db"
        db = database.connect(path)
        db.execute("ALTER TABLE days DROP COLUMN gold")
        db.execute("ALTER TABLE rewards DROP COLUMN goal")
        db.execute("ALTER TABLE rewards DROP COLUMN note")
        db.execute("INSERT INTO rewards (user_id, title, price) VALUES (1, 'Cake', 5)")
        db.commit()
        db.close()
        db = database.connect(path)
        self.assertEqual(tuple(db.execute("SELECT goal, note FROM rewards").fetchone()), (0, None))
        self.assertIn("gold", database.columns(db, "days"))
        db.close()
