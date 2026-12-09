"""Tests for accounts and for upgrading old databases. Run with:  python3 -m unittest discover tests"""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import accounts  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402


class TestAccounts(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")

    def tearDown(self):
        self.db.close()

    def test_first_admin_only_once(self):
        self.assertEqual(accounts.ensure_first_admin(self.db, "test"), 1)   # id 1 gets the old game
        self.assertIsNone(accounts.ensure_first_admin(self.db, "other"))
        self.assertEqual(accounts.get(self.db, 1)["role"], "admin")

    def test_no_admin_without_password(self):
        self.assertIsNone(accounts.ensure_first_admin(self.db, ""))

    def test_log_in(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        self.assertEqual(accounts.log_in(self.db, "anna", "secret123"), uid)   # name ignores case
        self.assertIsNone(accounts.log_in(self.db, "Anna", "wrong"))
        self.assertIsNone(accounts.log_in(self.db, "nobody", "secret123"))

    def test_password_is_not_stored(self):
        accounts.create(self.db, "Anna", "secret123")
        self.assertNotIn("secret123", accounts.find(self.db, "Anna")["password"])

    def test_bad_input(self):
        for name, password, role, error in [
            ("", "secret123", "user", "error.bad_account_name"),
            ("with space", "secret123", "user", "error.bad_account_name"),
            ("Anna", "short", "user", "error.password_too_short"),
            ("Anna", "secret123", "king", "error.bad_role"),
        ]:
            with self.assertRaises(game.GameError) as e:
                accounts.create(self.db, name, password, role)
            self.assertEqual(e.exception.key, error)
        accounts.create(self.db, "Anna", "secret123")
        with self.assertRaises(game.GameError) as e:
            accounts.create(self.db, "ANNA", "secret123")
        self.assertEqual(e.exception.key, "error.account_exists")

    def test_roles(self):
        tester = {"role": "tester"}
        self.assertTrue(accounts.may(tester, "user"))
        self.assertTrue(accounts.may(tester, "tester"))
        self.assertFalse(accounts.may(tester, "admin"))

    def test_language(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        accounts.set_language(self.db, uid, "de")
        self.assertEqual(accounts.view(accounts.get(self.db, uid))["language"], "de")
        with self.assertRaises(game.GameError):
            accounts.set_language(self.db, uid, "xx")


class TestUpgrade(unittest.TestCase):
    """A database from the time before accounts: one player, keys without user_id."""

    def test_old_game_becomes_account_1(self):
        path = Path(tempfile.mkdtemp()) / "old.db"
        old = sqlite3.connect(path)
        old.executescript("""
            CREATE TABLE player (id INTEGER PRIMARY KEY CHECK (id = 1), level INTEGER NOT NULL DEFAULT 1,
                xp INTEGER NOT NULL DEFAULT 0, gold INTEGER NOT NULL DEFAULT 0, hp INTEGER NOT NULL DEFAULT 100,
                streak INTEGER NOT NULL DEFAULT 0, best_streak INTEGER NOT NULL DEFAULT 0,
                best_level INTEGER NOT NULL DEFAULT 1, settled_until TEXT NOT NULL, died_on TEXT);
            INSERT INTO player (id, level, gold, settled_until) VALUES (1, 5, 77, '2026-12-08');
            CREATE TABLE days (day TEXT PRIMARY KEY, planned REAL NOT NULL, done REAL NOT NULL,
                pause INTEGER NOT NULL DEFAULT 0);
            INSERT INTO days VALUES ('2026-12-08', 4, 3, 0);
            CREATE TABLE rewards (id INTEGER PRIMARY KEY, title TEXT NOT NULL, price INTEGER NOT NULL);
            INSERT INTO rewards (title, price) VALUES ('Pizza', 50);
        """)
        old.close()

        db = database.connect(path)
        self.assertEqual(dict(game.player(db, 1))["level"], 5)
        self.assertEqual(db.execute("SELECT user_id FROM days").fetchone()["user_id"], 1)
        self.assertEqual(db.execute("SELECT user_id FROM rewards").fetchone()["user_id"], 1)
        self.assertNotIn("old_player", [r[0] for r in db.execute("SELECT name FROM sqlite_master")])
        db.close()
        database.connect(path).close()   # a second start changes nothing and does not fail


if __name__ == "__main__":
    unittest.main()
