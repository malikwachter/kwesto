"""Tests for accounts (settings: test_prefs.py; upgrading old databases: test_db.py). Run with:  python3 -m unittest discover tests"""
import sys
import tempfile
import time
import unittest
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import accounts  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402
import sessions  # noqa: E402


class TestAccounts(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")
        accounts.FAILED_PASSWORDS.clear()   # in memory: every test starts without wrong passwords

    def tearDown(self):
        self.db.close()

    def test_asking_the_password_again_locks_after_too_many_wrong_ones(self):
        """Like the login: with a stolen cookie the password can't be guessed as fast as scrypt runs."""
        uid = accounts.create(self.db, "Anna", "secret123")
        for _ in range(accounts.MAX_FAILS):
            self.assertEqual(self.error(accounts.require_password, uid, "wrong", 1000), "error.wrong_old_password")
        # Locked: the right password doesn't help either, otherwise guessing would just go on.
        self.assertEqual(self.error(accounts.require_password, uid, "secret123", 1000), "error.too_many_logins")
        later = 1000 + accounts.LOCK_SECONDS + 1
        self.assertEqual(accounts.require_password(self.db, uid, "secret123", later)["id"], uid)
        self.assertNotIn(uid, accounts.FAILED_PASSWORDS)   # the right one wipes the count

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

    def error(self, function, *args):
        """Runs the function, expects a GameError and returns its key."""
        with self.assertRaises(game.GameError) as e:
            function(self.db, *args)
        return e.exception.key

    def test_password_change_needs_old_password_and_logs_out_the_others(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        phone, _ = sessions.create(self.db, uid, "")
        desktop, _ = sessions.create(self.db, uid, "")
        here = sessions.find(self.db, uid, desktop)["id"]
        self.assertEqual(self.error(accounts.change_own_password, uid, "wrong", "newsecret1"), "error.wrong_old_password")
        self.assertEqual(self.error(accounts.change_own_password, uid, "secret123", "short"),
                         "error.password_too_short")
        self.assertIsNotNone(sessions.find(self.db, uid, phone))   # a refused change logs nobody out
        accounts.change_own_password(self.db, uid, "secret123", "newsecret1", this_session=here)
        self.assertEqual(accounts.log_in(self.db, "Anna", "newsecret1"), uid)
        self.assertIsNone(accounts.log_in(self.db, "Anna", "secret123"))
        self.assertIsNone(sessions.find(self.db, uid, phone))        # the other device's cookie is dead
        self.assertIsNotNone(sessions.find(self.db, uid, desktop))   # this one stays logged in

    def test_admin_reset_logs_out_everywhere(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        key, _ = sessions.create(self.db, uid, "")
        accounts.set_password(self.db, uid, "fresh-start")
        self.assertIsNone(sessions.find(self.db, uid, key))

    def test_device_names(self):
        agents = {
            "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0": "Firefox · Linux",
            "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile "
            "Safari/537.36": "Chrome · Android",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 "
            "Safari/537.36 Edg/131.0.0.0": "Edge · Windows",
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1": "Safari · iOS",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Safari/605.1.15": "Safari · macOS",
            "Mozilla/5.0 (Linux; Android 16; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/140.0.0.0 "
            "Mobile Safari/537.36 KwestoAndroid/0.1.0": "Kwesto App · Android",
            "Mozilla/5.0 (Linux; Android 16; wv) Chrome/140.0.0.0 KwestoAndroid/0.3.0 (Pixel 8)": "Kwesto App · Pixel 8",
            "Mozilla/5.0 (Linux; Android 16; wv) Chrome/140.0.0.0 KwestoAndroid/0.3.0 (<b>x</b>)": "Kwesto App · Android",
            "Mozilla/5.0 (Linux; Android 16; wv) Chrome/140.0.0.0 KwestoAndroid/0.3.0 ( )": "Kwesto App · Android",
            "Chrome/140.0.0.0 KwestoAndroid/0.7.0-debug (SM-S911B)": "Kwesto App · SM-S911B",
            "KwestoAndroid/" + "1" * 41 + " (Pixel 8)": "Kwesto App · Android",   # no version is that long
            "curl/8.0": "", "": "", None: "",
        }
        for agent, name in agents.items():
            self.assertEqual(sessions.device_name(agent), name, agent)

    def test_sessions_list_rename_and_end(self):
        anna = accounts.create(self.db, "Anna", "secret123")
        bert = accounts.create(self.db, "Bert", "secret123")
        key, _ = sessions.create(self.db, anna, "Firefox/133.0 (X11; Linux)")
        other, _ = sessions.create(self.db, anna, "")
        here, there = sessions.find(self.db, anna, key)["id"], sessions.find(self.db, anna, other)["id"]
        bert_key, _ = sessions.create(self.db, bert, "")
        bert_session = sessions.find(self.db, bert, bert_key)["id"]
        rows = sessions.overview(self.db, anna, here, "")
        self.assertEqual([r["id"] for r in rows], [here, there])   # this device first
        self.assertEqual((rows[0]["device"], rows[0]["current"], rows[1]["current"]), ("Firefox · Linux", True, False))
        self.assertNotIn("key_hash", rows[0])   # the browser never sees anything that opens a login

        sessions.rename(self.db, anna, here, "  Laptop\n  ")
        self.assertEqual(sessions.overview(self.db, anna, here, "")[0]["name"], "Laptop")
        sessions.rename(self.db, anna, here, "Firefox · Linux")   # the guessed name again = no own name
        self.assertIsNone(sessions.overview(self.db, anna, here, "")[0]["name"])
        sessions.rename(self.db, anna, here, "Laptop")
        sessions.rename(self.db, anna, here, "")   # empty too
        self.assertIsNone(sessions.overview(self.db, anna, here, "")[0]["name"])
        self.assertEqual(self.error(sessions.rename, anna, here, "x" * 41), "error.text_too_long")

        # Someone else's login can't be renamed or ended: it looks like one that doesn't exist.
        self.assertEqual(self.error(sessions.rename, anna, bert_session, "mine"), "error.session_missing")
        self.assertEqual(self.error(sessions.end, anna, bert_session), "error.session_missing")
        sessions.end(self.db, anna, there)
        self.assertIsNone(sessions.find(self.db, anna, other))
        self.assertIsNotNone(sessions.find(self.db, bert, bert_key))

    def test_log_out_others_needs_the_password(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        keys = [sessions.create(self.db, uid, "")[0] for _ in range(3)]
        here = sessions.find(self.db, uid, keys[0])["id"]
        self.assertEqual(self.error(accounts.log_out_others, uid, "wrong", here), "error.wrong_old_password")
        self.assertEqual(accounts.log_out_others(self.db, uid, "secret123", here), 2)
        self.assertEqual([bool(sessions.find(self.db, uid, k)) for k in keys], [True, False, False])

    def test_sessions_run_out_and_stay_few(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        start = time.time()
        with mock.patch("sessions.time.time", return_value=start):
            old, _ = sessions.create(self.db, uid, "")
        later = start + sessions.lifetime() + 1
        with mock.patch("sessions.time.time", return_value=later):
            self.assertIsNone(sessions.find(self.db, uid, old))   # ran out
            sessions.create(self.db, uid, "")                     # a login clears away what ran out
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 1)
        for _ in range(sessions.PER_ACCOUNT_MAX + 5):
            sessions.create(self.db, uid, "")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], sessions.PER_ACCOUNT_MAX)

    def test_last_seen_is_written_seldom(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        start = time.time()
        with mock.patch("sessions.time.time", return_value=start):
            key, _ = sessions.create(self.db, uid, "")
        seen = lambda: self.db.execute("SELECT last_seen FROM sessions").fetchone()[0]   # noqa: E731
        with mock.patch("sessions.time.time", return_value=start + 60):
            sessions.find(self.db, uid, key)
        self.assertEqual(seen(), int(start))   # a minute later: not written again
        with mock.patch("sessions.time.time", return_value=start + sessions.SEEN_MINUTES * 60 + 1):
            sessions.find(self.db, uid, key)
        self.assertEqual(seen(), int(start + sessions.SEEN_MINUTES * 60 + 1))
        self.assertEqual(accounts.get(self.db, uid)["last_active"], seen())   # the account learns it too

    def test_last_active_stays_after_logging_out(self):
        """The admin's list: a session ends with logging out, "last active" on the account stays."""
        uid = accounts.create(self.db, "Anna", "secret123")
        self.assertIsNone(accounts.overview(self.db)[0]["last_active"])   # never logged in
        with mock.patch("sessions.time.time", return_value=datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc).timestamp()):
            key, _ = sessions.create(self.db, uid, "")
            sessions.end(self.db, uid, sessions.find(self.db, uid, key)["id"])
        self.assertEqual(accounts.overview(self.db, "Europe/Berlin")[0]["last_active"], "2026-12-11T13:00")   # admin's zone
        self.assertNotIn("password", accounts.overview(self.db)[0])

    def test_last_active_filled_from_sessions_on_update(self):
        """A database from before the column: "last active" comes from the newest session there is."""
        path = Path(tempfile.mkdtemp()) / "before-last-active.db"
        db = database.connect(path)
        uid = accounts.create(db, "Anna", "secret123")
        db.execute("INSERT INTO sessions (user_id, key_hash, created, last_seen, expires) VALUES (?, 'a', 1, 500, 9e9), (?, 'b', 1, 700, 9e9)",
                   (uid, uid))
        db.execute("ALTER TABLE accounts DROP COLUMN last_active")
        db.commit()
        db.close()
        db = database.connect(path)
        self.assertEqual(accounts.get(db, uid)["last_active"], 700)
        db.close()

    def test_deleting_an_account_ends_its_sessions(self):
        accounts.ensure_first_admin(self.db, "test")
        uid = accounts.create(self.db, "Anna", "secret123")
        sessions.create(self.db, uid, "")
        accounts.delete(self.db, uid)
        self.assertIsNone(self.db.execute("SELECT 1 FROM sessions WHERE user_id = ?", (uid,)).fetchone())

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

    def test_ha_token_used_in_the_accounts_time_zone(self):
        """Not the server's clock (often UTC in a container): the player reads it on their own clock."""
        uid = accounts.create(self.db, "Anna", "secret123")
        self.db.execute("UPDATE accounts SET timezone = 'Pacific/Kiritimati' WHERE id = ?", (uid,))   # UTC+14
        token = accounts.new_ha_token(self.db, uid, "secret123")
        before = accounts.clock("Pacific/Kiritimati").strftime("%Y-%m-%d %H:%M")
        accounts.find_by_ha_token(self.db, token)
        after = accounts.clock("Pacific/Kiritimati").strftime("%Y-%m-%d %H:%M")
        self.assertIn(accounts.get(self.db, uid)["ha_token_used"], (before, after))

    def test_new_password_deletes_ha_token_and_calendar_link(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        token = accounts.new_ha_token(self.db, uid, "secret123")
        key = accounts.new_key(self.db, uid, accounts.CALENDAR, "secret123")
        self.assertIsNone(accounts.find_by_ha_token(self.db, key))   # each key only opens its own door
        self.assertIsNone(accounts.find_by_key(self.db, accounts.CALENDAR, token))
        self.assertEqual(accounts.find_by_key(self.db, accounts.CALENDAR, key)["id"], uid)
        accounts.set_password(self.db, uid, "fresh-start")   # also the own change goes through here
        self.assertIsNone(accounts.find_by_ha_token(self.db, token))
        self.assertIsNone(accounts.find_by_key(self.db, accounts.CALENDAR, key))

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


class TestHashCost(unittest.TestCase):
    """The password hash stores its cost, so it can be raised later without breaking stored hashes."""

    def test_new_hash_carries_todays_cost(self):
        with mock.patch.object(accounts, "SCRYPT", fast_hash.REAL_SCRYPT):   # the real one, not the tests' cheap one
            stored = accounts.hash_password("secret123")
            self.assertTrue(stored.startswith("scrypt$16$8$1$"), stored)
            self.assertTrue(accounts.password_ok("secret123", stored))
            self.assertFalse(accounts.password_ok("secret124", stored))
            self.assertFalse(accounts.needs_rehash(stored))

    def test_old_hash_still_works_and_asks_for_renewal(self):
        salt = b"0123456789abcdef"
        old = f"{salt.hex()}${accounts.scrypt('secret123', salt, **accounts.OLD_SCRYPT).hex()}"
        self.assertTrue(accounts.password_ok("secret123", old))
        self.assertFalse(accounts.password_ok("wrong", old))
        self.assertTrue(accounts.needs_rehash(old))
