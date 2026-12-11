"""Tests for accounts and for upgrading old databases. Run with:  python3 -m unittest discover tests"""
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest import mock
from datetime import datetime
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

    def test_time_zone(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        for zone in ("Mars/Base", 42):
            with self.assertRaises(game.GameError):
                accounts.set_clock(self.db, uid, zone=zone)
        accounts.clock("Pacific/Auckland")   # the real clock works with a real zone
        # A fixed fake clock: the server says 2:00, the zone says 5:00. The game day would jump
        # from Monday (before 4:00) to Tuesday, so the change waits for the next game day.
        night = {"": datetime(2026, 12, 8, 2, 0), "Asia/Tokyo": datetime(2026, 12, 8, 5, 0)}
        with mock.patch.object(accounts, "clock", night.get):
            self.assertTrue(accounts.set_clock(self.db, uid, zone="Asia/Tokyo"))
            self.assertEqual(accounts.get(self.db, uid)["timezone"], "")
        day = {"": datetime(2026, 12, 8, 10, 0), "Asia/Tokyo": datetime(2026, 12, 8, 13, 0)}
        with mock.patch.object(accounts, "clock", day.get):
            account = accounts.apply_clock(self.db, accounts.get(self.db, uid))   # the next request takes it
            self.assertEqual(account["timezone"], "Asia/Tokyo")
            self.assertEqual(accounts.now(account), day["Asia/Tokyo"])
            self.assertFalse(accounts.set_clock(self.db, uid, zone=""))   # empty = back to the server's clock

    def test_log_in(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        self.assertEqual(accounts.log_in(self.db, "anna", "secret123"), uid)   # name ignores case
        self.assertIsNone(accounts.log_in(self.db, "Anna", "wrong"))
        self.assertIsNone(accounts.log_in(self.db, "nobody", "secret123"))

    def test_log_in_odd_input_and_timing(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        for name, password in [(42, "secret123"), ("Anna", None), ("Anna", "secret123" + "x" * 300),
                               ("Anna", "\ud800")]:   # \ud800: a broken Unicode character
            self.assertIsNone(accounts.log_in(self.db, name, password))
        self.assertEqual(accounts.log_in(self.db, "Anna", "secret123"), uid)
        # An unknown name must take about as long as a wrong password, or the time gives it away.
        def duration(name):
            start = time.perf_counter()
            accounts.log_in(self.db, name, "wrong")
            return time.perf_counter() - start
        self.assertGreater(duration("nobody"), duration("Anna") / 3)

    def test_password_is_not_stored(self):
        accounts.create(self.db, "Anna", "secret123")
        self.assertNotIn("secret123", accounts.find(self.db, "Anna")["password"])

    def test_bad_input(self):
        for name, password, role, error in [
            ("", "secret123", "user", "error.bad_account_name"),
            ("with space", "secret123", "user", "error.bad_account_name"),
            ("Anna", "short", "user", "error.password_too_short"),
            ("Anna", "secret123", "king", "error.bad_role"),
            ("\u0430dmin", "secret123", "user", "error.bad_account_name"),   # Cyrillic а: looks like admin
            (42, "secret123", "user", "error.bad_account_name"),
            ("Anna", ["secret123"], "user", "error.password_too_short"),
            ("Anna", "p" * (accounts.PASSWORD_MAX + 1), "user", "error.password_too_long"),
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

    def test_display_prefs_live_in_the_account(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        prefs = lambda: accounts.view(accounts.get(self.db, uid))["prefs"]
        self.assertIsNone(prefs())   # never saved: the browser may hand over its old ones
        accounts.set_prefs(self.db, uid, {"font": "large", "done": "fold"})
        accounts.set_prefs(self.db, uid, {"confirm_delete": False})   # a second change keeps the first
        self.assertEqual(prefs(), {"start": "quests", "font": "large", "calm": False, "rail": False,
                                   "done": "fold", "confirm_delete": False, "weight": 2, "milestones": 1,
                                   "sort": "weight", "theme": "dark", "css": True, "date": "auto", "clock": "24"})
        # dark, auto and 24 are the defaults: older accounts keep their look
        accounts.set_prefs(self.db, uid, {"weight": 3, "sort": "title", "theme": "contrast"})
        self.assertEqual((prefs()["weight"], prefs()["sort"], prefs()["theme"]), (3, "title", "contrast"))
        accounts.set_prefs(self.db, uid, {"date": "iso", "clock": "12"})
        self.assertEqual((prefs()["date"], prefs()["clock"]), ("iso", "12"))
        for theme in ("forest", "lava", "ocean"):   # the extra schemes are accepted like the first four
            accounts.set_prefs(self.db, uid, {"theme": theme})
            self.assertEqual(prefs()["theme"], theme)
        # Unknown names, wrong values and wrong types (1 instead of true) are refused, and then nothing is saved.
        for bad in ({"colour": "red"}, {"font": "huge"}, {"calm": 1}, {"weight": 4}, {"weight": "3"}, {"weight": True},
                    {"sort": "random"}, {"theme": "pink"}, {"font": "small", "start": "x"}, ["font"],
                    {"date": "ymd"}, {"clock": 12}, {"milestones": 13}, {"milestones": "4"}):
            self.assertEqual(self.error(accounts.set_prefs, uid, bad), "error.invalid_input")
        self.assertEqual(prefs()["font"], "large")

    def test_custom_css(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        css = lambda: accounts.view(accounts.get(self.db, uid))["custom_css"]
        self.assertEqual(css(), "")   # none yet
        accounts.set_custom_css(self.db, uid, "  .card { border-radius: 0 }\n")
        self.assertEqual(css(), ".card { border-radius: 0 }")   # spaces around are trimmed
        accounts.set_prefs(self.db, uid, {"css": False})   # switched off: the text stays
        self.assertEqual(css(), ".card { border-radius: 0 }")
        # Too long or not text is refused, and the old CSS stays.
        for bad in ("x" * (accounts.CUSTOM_CSS_MAX + 1), None, 5, ["a"]):
            self.assertEqual(self.error(accounts.set_custom_css, uid, bad), "error.invalid_input")
        self.assertEqual(css(), ".card { border-radius: 0 }")
        accounts.set_custom_css(self.db, uid, "x" * accounts.CUSTOM_CSS_MAX)   # exactly the limit is fine
        accounts.set_custom_css(self.db, uid, "   ")   # empty = none
        self.assertEqual(css(), "")
        self.assertIsNone(accounts.get(self.db, uid)["custom_css"])

    def error(self, function, *args):
        """Runs the function, expects a GameError and returns its key."""
        with self.assertRaises(game.GameError) as e:
            function(self.db, *args)
        return e.exception.key

    def test_password_change_needs_old_password_and_logs_out(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        key = accounts.get(self.db, uid)["session_key"]
        self.assertEqual(self.error(accounts.change_own_password, uid, "wrong", "newsecret1"), "error.wrong_old_password")
        self.assertEqual(self.error(accounts.change_own_password, uid, "secret123", "short"),
                         "error.password_too_short")
        accounts.change_own_password(self.db, uid, "secret123", "newsecret1")
        self.assertEqual(accounts.log_in(self.db, "Anna", "newsecret1"), uid)
        self.assertIsNone(accounts.log_in(self.db, "Anna", "secret123"))
        self.assertFalse(accounts.session_ok(accounts.get(self.db, uid), key))   # old cookies are dead

    def test_admin_reset_also_logs_out(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        key = accounts.get(self.db, uid)["session_key"]
        self.assertTrue(accounts.session_ok(accounts.get(self.db, uid), key))
        accounts.set_password(self.db, uid, "fresh-start")
        self.assertFalse(accounts.session_ok(accounts.get(self.db, uid), key))

    def test_ha_token(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        self.assertEqual(self.error(accounts.new_ha_token, uid, "wrong"), "error.wrong_old_password")
        token = accounts.new_ha_token(self.db, uid, "secret123")
        self.assertTrue(token.startswith("kw_") and len(token) > 40)
        self.assertNotIn(token, accounts.get(self.db, uid)["ha_token"])   # only the hash is stored
        self.assertIsNone(accounts.get(self.db, uid)["ha_token_used"])
        found = accounts.find_by_ha_token(self.db, token, datetime(2026, 12, 10, 20, 0))
        self.assertEqual(found["id"], uid)
        self.assertEqual(accounts.view(accounts.get(self.db, uid))["ha_token_used"], "2026-12-10 20:00")
        for wrong in ("kw_wrong", token + "x", None, 42, ""):
            self.assertIsNone(accounts.find_by_ha_token(self.db, wrong))
        second = accounts.new_ha_token(self.db, uid, "secret123")   # a new one: the old one stops working
        self.assertIsNone(accounts.find_by_ha_token(self.db, token))
        accounts.delete_ha_token(self.db, uid)
        self.assertIsNone(accounts.find_by_ha_token(self.db, second))
        self.assertFalse(accounts.view(accounts.get(self.db, uid))["ha_token"])

    def test_new_password_deletes_ha_token(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        token = accounts.new_ha_token(self.db, uid, "secret123")
        accounts.set_password(self.db, uid, "fresh-start")   # also the own change goes through here
        self.assertIsNone(accounts.find_by_ha_token(self.db, token))

    def test_last_admin_stays(self):
        admin = accounts.ensure_first_admin(self.db, "test")
        self.assertEqual(self.error(accounts.set_role, admin, "user"), "error.last_admin")
        self.assertEqual(self.error(accounts.delete, admin), "error.last_admin")
        self.assertEqual(self.error(accounts.set_role, admin, "king"), "error.bad_role")
        second = accounts.create(self.db, "Boss", "secret123", "admin")
        accounts.set_role(self.db, admin, "user")              # allowed: another admin is left
        self.assertEqual(self.error(accounts.delete, second), "error.last_admin")

    def test_delete_removes_the_game(self):
        accounts.ensure_first_admin(self.db, "test")
        uid = accounts.create(self.db, "Anna", "secret123")
        now = game.datetime(2026, 12, 9, 12)
        game.settle(self.db, uid, now)
        self.assertIsNotNone(self.db.execute("SELECT 1 FROM player WHERE user_id = ?", (uid,)).fetchone())
        accounts.delete(self.db, uid)
        self.assertIsNone(accounts.get(self.db, uid))
        self.assertIsNone(self.db.execute("SELECT 1 FROM player WHERE user_id = ?", (uid,)).fetchone())
        self.assertEqual(self.error(accounts.delete, uid), "error.account_missing")

    def test_deleted_id_is_never_given_again(self):
        accounts.ensure_first_admin(self.db, "test")
        uid = accounts.create(self.db, "Anna", "secret123")
        accounts.delete(self.db, uid)
        again = accounts.create(self.db, "Bert", "secret123")
        self.assertGreater(again, uid)   # plain SQLite would give Bert Anna's id (and her backups' signature)

    def test_delete_own_needs_the_password(self):
        admin = accounts.ensure_first_admin(self.db, "test")
        uid = accounts.create(self.db, "Anna", "secret123")
        self.assertEqual(self.error(accounts.delete_own, uid, "wrong"), "error.wrong_old_password")
        self.assertEqual(self.error(accounts.delete_own, uid, None), "error.wrong_old_password")
        self.assertIsNotNone(accounts.get(self.db, uid))
        self.assertEqual(self.error(accounts.delete_own, admin, "test"), "error.last_admin")
        accounts.delete_own(self.db, uid, "secret123")
        self.assertIsNone(accounts.get(self.db, uid))

    def test_delete_leaves_no_row_in_any_table(self):
        """Looks at every table the database has, so a table added later can't be forgotten."""
        accounts.ensure_first_admin(self.db, "test")
        uid = accounts.create(self.db, "Anna", "secret123")
        now = game.datetime(2026, 12, 9, 12)
        game.settle(self.db, uid, now)
        quest = game.add_quest(self.db, uid, now, "Read", "daily", 2)
        game.set_checklist(self.db, quest, [{"text": "Chapter 1"}])
        game.check_quest(self.db, uid, now, quest)
        habit = game.add_quest(self.db, uid, now, "Walk", "habit", 2)
        game.tap_habit(self.db, uid, now, habit)
        accounts.delete_own(self.db, uid, "secret123")
        tables = [r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        for table in tables:
            cols = database.columns(self.db, table)
            if "user_id" in cols:
                left = self.db.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (uid,)).fetchone()[0]
            elif "quest_id" in cols:   # rows of a quest: none may point at a quest that is gone
                left = self.db.execute(f"SELECT COUNT(*) FROM {table} WHERE quest_id NOT IN "
                                       "(SELECT id FROM quests)").fetchone()[0]
            else:
                continue
            self.assertEqual(left, 0, table)

    def test_deleted_account_is_gone_from_the_file(self):
        """Not just hidden: the bytes are no longer in the database file or its WAL."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "kwesto.db"
            db = database.connect(str(path))
            try:
                accounts.ensure_first_admin(db, "test")
                uid = accounts.create(db, "Zorbalina", "secret123")
                now = game.datetime(2026, 12, 9, 12)
                game.settle(db, uid, now)
                game.add_quest(db, uid, now, "Feed the secret dragon", "todo")
                accounts.delete_own(db, uid, "secret123")
                for file in Path(folder).iterdir():
                    content = file.read_bytes()
                    self.assertNotIn(b"Zorbalina", content, file.name)
                    self.assertNotIn(b"secret dragon", content, file.name)
            finally:
                db.close()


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

    def test_accounts_get_a_session_key(self):
        path = Path(tempfile.mkdtemp()) / "before-keys.db"
        old = sqlite3.connect(path)
        old.executescript("""
            CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user', language TEXT);
            INSERT INTO accounts (name, password, role) VALUES ('admin', 'x$y', 'admin');
        """)
        old.close()
        db = database.connect(path)
        self.assertEqual(len(accounts.get(db, 1)["session_key"]), 16)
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
