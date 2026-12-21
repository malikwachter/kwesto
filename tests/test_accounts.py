"""Tests for accounts and for upgrading old databases. Run with:  python3 -m unittest discover tests"""
import os
import sqlite3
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
            self.assertTrue(accounts.set_clock(self.db, uid, zone=""))   # empty = back to the server's clock, from tomorrow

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
        self.assertEqual(prefs() | {"lists": None}, {"lists": None, "start": "quests", "bag": "all", "font": "large", "calm": False, "vibrate": True, "sound": False, "rail": False,
                                   "done": "fold", "confirm_delete": False, "weight": 2, "milestones": 1,
                                   "sort": "weight", "theme": "glut", "bars": "standard", "css": True, "date": "auto", "clock": "24",
                               "remind_battle": True, "remind_result": True, "remind_badge": True, "remind_evening": True, "remind_hour": 21,
                               "remind_daily": True, "remind_due": True, "remind_week_goal": True, "remind_hp": True,
                               "remind_overdue": True, "remind_encounter": True, "remind_goal": True, "remind_morning": False, "remind_morning_hour": 8,
                               "remind_review": False, "remind_sticky": False, "remind_promote": False, "tour": []})
        # glut, auto and 24 are the defaults: a color scheme nobody chose yet shows Glut (the new standard)
        accounts.set_prefs(self.db, uid, {"weight": 3, "sort": "title", "theme": "contrast"})
        self.assertEqual((prefs()["weight"], prefs()["sort"], prefs()["theme"]), (3, "title", "contrast"))
        accounts.set_prefs(self.db, uid, {"date": "iso", "clock": "12"})
        self.assertEqual((prefs()["date"], prefs()["clock"]), ("iso", "12"))
        accounts.set_prefs(self.db, uid, {"vibrate": False})   # on by default, the player can switch it off
        self.assertIs(prefs()["vibrate"], False)
        for theme in ("forest", "glut", "ocean", "rubin", "verlies", "arcade", "handheld", "siegel", "kohle"):   # the extra schemes are accepted like the first four
            accounts.set_prefs(self.db, uid, {"theme": theme})
            self.assertEqual(prefs()["theme"], theme)
        accounts.set_prefs(self.db, uid, {"bars": "icons"})
        self.assertEqual(prefs()["bars"], "icons")
        self.assertEqual(self.error(accounts.set_prefs, uid, {"bars": "dots"}), "error.invalid_input")
        # Old "lava" (from a backup or an old browser) is saved as Glut, and the default is Glut too.
        accounts.set_prefs(self.db, uid, {"theme": "lava"})
        self.assertEqual(prefs()["theme"], "glut")
        self.assertEqual(accounts.PREFS["theme"][0], "glut")
        # Unknown names, wrong values and wrong types (1 instead of true) are refused, and then nothing is saved.
        for bad in ({"colour": "red"}, {"font": "huge"}, {"calm": 1}, {"weight": 4}, {"weight": "3"}, {"weight": True},
                    {"sort": "random"}, {"theme": "pink"}, {"font": "small", "start": "x"}, ["font"],
                    {"date": "ymd"}, {"clock": 12}, {"vibrate": 0}, {"milestones": 13}, {"milestones": "4"}):
            self.assertEqual(self.error(accounts.set_prefs, uid, bad), "error.invalid_input")
        self.assertEqual(prefs()["font"], "large")

    def test_list_views(self):
        """⇅ and ⏷ above each quest list: saved per list, the others stay; checked like every pref."""
        uid = accounts.create(self.db, "Anna", "secret123")
        lists = lambda: accounts.view(accounts.get(self.db, uid))["prefs"]["lists"]
        accounts.set_prefs(self.db, uid, {"sort": "created"})   # saved before lists existed
        self.assertEqual(lists()["todo"], {"sort": "created", "rev": False, "stars": [1, 2, 3], "today": False, "only": [],
                                           "labels": [], "compact": False})
        daily = {"sort": "streak", "rev": True, "stars": [3], "today": True, "only": ["checklist"]}   # a page before v0.12
        accounts.set_prefs(self.db, uid, {"lists": {"daily": daily}})
        self.assertEqual(lists()["daily"], daily | {"labels": [], "compact": False})
        daily = daily | {"labels": [0, 7], "compact": True}   # 0 = without a label
        accounts.set_prefs(self.db, uid, {"lists": {"daily": daily}})
        self.assertEqual(lists()["daily"], daily)
        self.assertEqual(lists()["habit"]["sort"], "created")   # the others keep the old order
        accounts.set_prefs(self.db, uid, {"sort": "title"})       # the old setting no longer moves them
        self.assertEqual(lists()["daily"]["sort"], "streak")
        good = {"sort": "weight", "rev": False, "stars": [1, 2, 3], "today": False, "only": []}
        for bad in ({"moon": good}, {"daily": good | {"sort": "random"}}, {"habit": good | {"sort": "urgency"}},
                    {"habit": good | {"only": ["checklist"]}}, {"todo": good | {"stars": [4]}},
                    {"todo": good | {"stars": [1, 1]}}, {"todo": good | {"stars": [True]}}, {"todo": good | {"rev": 1}},
                    {"todo": {"sort": "weight"}}, {"todo": good | {"extra": 1}}, ["daily"],
                    {"todo": good | {"compact": 1}}, {"todo": good | {"labels": [1, 1]}},
                    {"todo": good | {"labels": [-1]}}, {"todo": good | {"labels": ["Bug"]}}, {"todo": good | {"labels": [True]}}):
            self.assertEqual(self.error(accounts.set_prefs, uid, {"lists": bad}), "error.invalid_input", bad)
        self.assertEqual(lists()["daily"], daily)
        # Sort by a daily's own time: only dailies have one.
        accounts.set_prefs(self.db, uid, {"lists": {"daily": good | {"sort": "time"}}})
        self.assertEqual(lists()["daily"]["sort"], "time")
        self.assertEqual(self.error(accounts.set_prefs, uid, {"lists": {"todo": good | {"sort": "time"}}}), "error.invalid_input")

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


class TestFileRights(unittest.TestCase):
    def test_database_is_for_the_owner_only(self):
        """It holds password hashes and two-factor secrets. A file made before v0.12 gets fixed too."""
        folder = tempfile.mkdtemp()
        path = Path(folder) / "kwesto.db"
        path.touch()
        path.chmod(0o644)
        db = database.connect(path)
        try:
            for name in (path, Path(f"{path}-wal")):
                self.assertEqual(name.stat().st_mode & 0o777, 0o600, name)
        finally:
            db.close()


class TestHaTokenMinimum(unittest.TestCase):
    def test_short_shared_token_is_not_used(self):
        """config.py is read again with another environment. Every read gets its own empty folder:
        never the real data/ (config makes the folder and its key when it is read)."""
        import importlib

        def read_config(token):
            with mock.patch.dict("os.environ", {"KW_HA_TOKEN": token, "KW_DATA": tempfile.mkdtemp()}):
                import config
                return importlib.reload(config)
        config = read_config("short")
        self.assertEqual((config.HA_TOKEN, config.HA_TOKEN_SHORT), ("", True))
        long = "x" * config.HA_TOKEN_MIN
        config = read_config(long)
        self.assertEqual((config.HA_TOKEN, config.HA_TOKEN_SHORT), (long, False))
        read_config(os.environ.get("KW_HA_TOKEN", ""))   # as before for the other tests (server.py has its own copies)
