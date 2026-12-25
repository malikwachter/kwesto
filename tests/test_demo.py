"""tools/demo.py: a demo account that played for a while, through the game's own functions."""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)
sys.path.append(str(ROOT / "tools"))   # last: tools/changes.py must not hide app/changes.py

import accounts  # noqa: E402
import db as database  # noqa: E402
import demo  # noqa: E402
import game  # noqa: E402


class DemoTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.env = mock.patch.dict(os.environ, {"KW_PASSWORD": "demo-test"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_demo(self, *args):
        with mock.patch("builtins.print"):
            demo.main(["--data", self.folder.name, "--days", "21", *args])
        db = database.connect(Path(self.folder.name) / "kwesto.db")
        self.addCleanup(db.close)
        return db

    def count(self, db, sql, *params):
        return db.execute(sql, params).fetchone()[0]

    def test_a_lived_in_game(self):
        db = self.run_demo("--lang", "de")
        account = accounts.find(db, "demo")
        uid = account["id"]
        self.assertEqual(account["language"], "de")
        self.assertIsNotNone(accounts.log_in(db, "demo", "demo-test"))
        kinds = dict(db.execute("SELECT kind, count(*) FROM quests WHERE user_id = ? GROUP BY kind", (uid,)).fetchall())
        self.assertEqual(set(kinds), {"daily", "todo", "habit", "project"})   # every kind of quest
        self.assertGreater(self.count(db, "SELECT count(*) FROM completions"), 50)
        self.assertGreater(self.count(db, "SELECT count(*) FROM habit_taps"), 10)
        self.assertGreaterEqual(self.count(db, "SELECT count(*) FROM battles WHERE user_id = ?", uid), 18)
        self.assertGreater(game.player(db, uid)["level"], 1)
        # The history begins in the past, and the page can show the game today.
        self.assertLess(self.count(db, "SELECT min(created_day) FROM quests WHERE user_id = ?", uid),
                        datetime.now().date().isoformat())
        game.state(db, uid, datetime.now())

    def test_the_same_seed_plays_the_same_game(self):
        first = self.run_demo()
        second = self.run_demo("--name", "demo2")
        a, b = (accounts.find(db, name)["id"] for db, name in ((first, "demo"), (second, "demo2")))
        self.assertEqual(game.player(first, a)["xp"], game.player(second, b)["xp"])

    def test_the_player_opens_the_egg_and_lets_the_pet_grow(self):
        with mock.patch.object(demo.Player, "look_after_pet", autospec=True) as morning:
            db = self.run_demo()
        self.assertGreater(morning.call_count, 15)   # every morning except on holiday
        uid = accounts.find(db, "demo")["id"]
        db.execute("DELETE FROM pet")   # whether a boss fell in these three weeks is up to the dice
        db.execute("INSERT INTO pet (user_id, species, met, age, level) VALUES (?, 'axolotl', 0, 'baby', ?)",
                   (uid, game.PET_AGES["grown"]))
        db.commit()
        now = datetime.now()
        demo.Player(db, uid, "en", 7, now.date()).look_after_pet(now)
        pet = game.any_pet(db, uid)
        self.assertEqual((pet["met"], pet["age"]), (1, "grown"))

    def test_an_existing_account_is_never_touched(self):
        db = self.run_demo()
        before = self.count(db, "SELECT count(*) FROM quests")
        with self.assertRaises(SystemExit):
            self.run_demo()
        self.assertEqual(self.count(db, "SELECT count(*) FROM quests"), before)


if __name__ == "__main__":
    unittest.main()
