"""Tests for the database file: upgrading an old one, and who may read it. Run with:  python3 -m unittest discover tests"""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import accounts  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402
import sessions  # noqa: E402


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

    def test_old_session_keys_become_sessions(self):
        """Before the session list every account had one key, carried by all its cookies. The update
        turns it into a session once, so those cookies keep working and nobody is logged out."""
        path = Path(tempfile.mkdtemp()) / "before-sessions.db"
        old = sqlite3.connect(path)
        old.executescript("""
            CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user', language TEXT,
                session_key TEXT NOT NULL DEFAULT '');
            INSERT INTO accounts (name, password, role, session_key) VALUES ('admin', 'x$y', 'admin', '0123456789abcdef');
            INSERT INTO accounts (name, password, role) VALUES ('fresh', 'x$y', 'user');
        """)
        old.close()
        db = database.connect(path)
        session = sessions.find(db, 1, "0123456789abcdef", "Firefox/133.0 (X11; Linux)")
        self.assertIsNotNone(session)
        self.assertEqual(accounts.get(db, 1)["session_key"], "")   # the old key is gone from the account
        self.assertEqual(db.execute("SELECT device FROM sessions").fetchone()[0], "Firefox · Linux")   # learned on first use
        self.assertNotIn("0123456789abcdef", str([tuple(r) for r in db.execute("SELECT * FROM sessions")]))
        db.close()
        db = database.connect(path)   # a second start takes nothing over twice
        self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 1)
        db.close()

    def test_quests_table_learns_habits_and_keeps_its_rows(self):
        """Before habits the CHECK allowed only daily/todo. The table is rebuilt, nothing gets lost."""
        path = Path(tempfile.mkdtemp()) / "before-habits.db"
        old = sqlite3.connect(path)
        old.executescript(database.SCHEMA.replace("'todo', 'habit', 'project'", "'todo'").replace(
            "pending      TEXT,", "pending      TEXT").replace(
            "    bad          INTEGER NOT NULL DEFAULT 0          -- habits only: 1 = a bad habit (tapping it costs), 0 = a good one\n", ""))
        old.execute("INSERT INTO quests (id, title, kind, created_day, streak) VALUES (7, 'Read', 'daily', '2026-12-01', 4)")
        old.execute("INSERT INTO completions (quest_id, day) VALUES (7, '2026-12-01')")
        old.commit()
        old.close()

        db = database.connect(path)
        q = db.execute("SELECT * FROM quests WHERE id = 7").fetchone()
        self.assertEqual((q["title"], q["streak"], q["bad"]), ("Read", 4, 0))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM completions WHERE quest_id = 7").fetchone()[0], 1)
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        db.execute("INSERT INTO quests (title, kind, created_day) VALUES ('Water', 'habit', '2026-12-09')")
        db.execute("INSERT INTO quests (title, kind, created_day) VALUES ('Move', 'project', '2026-12-11')")
        db.close()
        database.connect(path).close()   # a second start changes nothing and does not fail


if __name__ == "__main__":
    unittest.main()


class TestFileRights(unittest.TestCase):
    def test_database_is_for_the_owner_only(self):
        """It holds password hashes and two-factor secrets. A file made before v0.12 gets fixed too."""
        folder = tempfile.mkdtemp()
        path = Path(folder) / "kwesto.db"
        copies = [Path(folder) / "pre-upgrade-v0.11.0.db", Path(folder) / "backups" / "kwesto-2026-12-01.db"]
        copies[1].parent.mkdir()
        for file in (path, *copies):   # copies from before v0.12 hold the same secrets
            file.touch()
            file.chmod(0o644)
        db = database.connect(path)
        try:
            for name in (path, Path(f"{path}-wal"), *copies):
                self.assertEqual(name.stat().st_mode & 0o777, 0o600, name)
        finally:
            db.close()

    def test_a_copy_that_cannot_be_fixed_does_not_stop_the_start(self):
        """A snapshot that belongs to someone else: chmod fails, the server still starts and says so."""
        import contextlib, io, os
        from unittest import mock
        folder = tempfile.mkdtemp()
        path = Path(folder) / "kwesto.db"
        foreign = Path(folder) / "pre-upgrade-v0.11.0.db"
        foreign.touch()
        real = os.chmod

        def chmod(name, mode):
            if Path(name) == foreign:
                raise PermissionError(1, "Operation not permitted")
            real(name, mode)
        said = io.StringIO()
        with mock.patch("os.chmod", chmod), contextlib.redirect_stderr(said):
            db = database.connect(path)
        db.close()
        self.assertIn(foreign.name, said.getvalue())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
