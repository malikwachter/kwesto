"""Tests for the web server: login, sign-up, accounts, sessions and two-factor login over HTTP.
Run with:  python3 -m unittest discover tests
"""
import json
import unittest
from datetime import datetime
from pathlib import Path

from server_base import ADMIN, FOLDER, ServerCase, config, limits, server  # sets the path to app/ and the test data folder first


class TestSessionKey(unittest.TestCase):
    def test_an_empty_key_file_stops_the_start(self):
        """A start cut off right after creating the file (or a full disk) leaves it empty: cookies and
        backup signatures would then be signed with an empty key."""
        path = Path(FOLDER) / "key-test"
        for short in ("", "  \n", "a" * (config.KEY_MIN - 1)):
            path.write_text(short)
            with self.assertRaises(SystemExit):
                config.read_key(path)
        path.write_text("a" * 64 + "\n")
        self.assertEqual(config.read_key(path), b"a" * 64)

class TestServerLogin(ServerCase):
    """Login, sign-up, accounts and roles, sessions, two-factor login: over HTTP, like a browser."""
    def test_1_locked_without_login(self):
        for path in ("/api/state", "/api/archive", "/api/archive/1", "/api/changes"):
            status, body, _ = self.request(path)
            self.assertEqual(status, 401, path)
            self.assertEqual(json.loads(body)["error"], "error.login_required")
        self.assertEqual(self.request("/api/news/seen", {})[0], 401)

    def test_1_login_page_gets_only_the_version(self):
        answer = json.loads(self.request("/api/logged-in")[1])
        self.assertEqual(answer, {"logged_in": False, "version": server.changes.CURRENT, "legal": [], "signup": False,
                                  "source": config.SOURCE_URL_DEFAULT})

    def test_1_only_public_routes_without_login(self):
        """Every address except the "public" ones must refuse a visitor without a cookie."""
        for method, pattern, _, who in server.ROUTES:
            path = pattern.replace(r"(\d{1,18})", "1").replace(r"(i?\d{1,18})", "i1").replace(r"(\w+)", "potion")
            path = path.replace("(kc_[A-Za-z0-9_-]{20,100})", "kc_" + "x" * 43).replace("\\", "")
            status = self.request(path, {} if method == "POST" else None)[0]
            if who == "public":
                self.assertEqual((method, status), ("GET", 200), path)
            elif who == "calendar":   # a wrong key looks like an address that doesn't exist
                self.assertEqual((method, status), ("GET", 404), path)
            else:
                self.assertEqual(status, 401, f"{method} {path}")

    def test_7_accounts_and_roles(self):
        self.log_in()
        # The other server test files share this database and may have made accounts of their own
        before = [a["name"] for a in json.loads(self.request("/api/accounts")[1])["accounts"]]
        new = {"name": "anna", "password": "secret123", "role": "user"}
        for wrong in ({}, {"admin_password": "wrong"}):   # a stolen admin cookie alone makes no accounts
            status, body, _ = self.request("/api/accounts", new | wrong)
            self.assertEqual((status, json.loads(body)["error"]), (400, "error.wrong_old_password"))
        status, body, _ = self.request("/api/accounts", new | ADMIN)
        self.assertEqual(status, 200, body)
        listed = {a["name"]: a for a in json.loads(self.request("/api/accounts")[1])["accounts"]}
        self.assertIn("admin", before)
        self.assertEqual(sorted(listed), sorted(before + ["anna"]))
        self.assertTrue(listed["admin"]["last_active"])   # logged in: active
        self.assertIsNone(listed["anna"]["last_active"])  # never logged in
        # admin is KW_HA_USER of the shared token: Home Assistant can play, so the app shows quest ids
        self.assertTrue(json.loads(self.request("/api/state")[1])["account"]["ha_linked"])

        self.log_in("anna", "secret123")
        state = json.loads(self.request("/api/state")[1])
        self.assertNotIn("server", state)   # how the server is only concerns the admin
        self.assertEqual(state["account"], {"name": "anna", "role": "user", "language": None, "test_account": False,
                                            "ha_token": False, "ha_token_used": None,
                                            "calendar_link": False, "calendar_used": None,
                                            "day_change_hour": 4, "timezone": "", "battle_deadline_hour": 12,
                                            "prefs": None, "custom_css": "", "clock_next": None, "totp": False, "totp_recovery_left": 0,
                                        "version": server.changes.CURRENT, "news": [], "ha_linked": False})
        self.assertIsNone(state["dev"])
        status, body, _ = self.request("/api/dev/enable", {})
        self.assertEqual((status, json.loads(body)["error"]), (403, "error.tester_only"))
        self.assertEqual(state["quests"], [])          # anna does not see the admin's quests
        status, body, _ = self.request("/api/accounts")
        self.assertEqual((status, json.loads(body)["error"]), (403, "error.admin_only"))

        self.assertEqual(self.request("/api/settings", {"language": "de"})[0], 200)
        self.assertEqual(json.loads(self.request("/api/state")[1])["account"]["language"], "de")
        self.assertEqual(self.request("/api/settings", {"custom_css": "body { margin: 0; }"})[0], 200)   # + "stylish" badge

    def test_9_a_new_account_starts_on_its_own_clock(self):
        # The admin's clock runs a month ahead (dev mode's time travel). The account they create must
        # still start today on its own clock: first day = trial day, without a boss.
        self.log_in()
        server.DB.execute("UPDATE accounts SET time_offset = ? WHERE name = 'admin'", (31 * 24 * 60,))
        server.DB.commit()
        try:
            self.request("/api/accounts", {"name": "nele", "password": "secret123", "role": "user"} | ADMIN)
        finally:
            server.DB.execute("UPDATE accounts SET time_offset = 0 WHERE name = 'admin'")
            server.DB.commit()
        self.log_in("nele", "secret123")
        state = json.loads(self.request("/api/state")[1])
        self.assertTrue(state["trial_today"])
        self.assertIsNone(state["boss"])

    def test_9_user_management(self):
        def as_cookie(cookie, path, data=None):   # one request with a given cookie, returns the status
            type(self).cookie = cookie
            return self.request(path, data)[0]

        self.log_in()
        admin = self.cookie
        self.request("/api/accounts", {"name": "bert", "password": "secret123", "role": "user"} | ADMIN)
        bert_id = next(a["id"] for a in json.loads(self.request("/api/accounts")[1])["accounts"] if a["name"] == "bert")
        self.log_in("bert", "secret123")
        bert = self.cookie

        # Admin resets the password: bert's old cookie stops working.
        self.assertEqual(as_cookie(admin, f"/api/accounts/{bert_id}/password", {"password": "reset-1234"} | ADMIN), 200)
        self.assertEqual(as_cookie(bert, "/api/state"), 401)

        # bert changes it himself: wrong old password fails, the right one logs out his other devices only.
        self.log_in("bert", "reset-1234")
        phone = self.cookie
        self.log_in("bert", "reset-1234")
        new_cookie = self.cookie
        status, body, _ = self.request("/api/password", {"old": "wrong", "new": "mine-1234"})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.wrong_old_password"))
        status, _, _ = self.request("/api/password", {"old": "reset-1234", "new": "mine-1234"})
        self.assertEqual(status, 200)
        self.assertEqual(as_cookie(new_cookie, "/api/state"), 200)
        self.assertEqual(as_cookie(phone, "/api/state"), 401)
        self.assertEqual(as_cookie(new_cookie, f"/api/accounts/{bert_id}/delete", {}), 403)   # not an admin

        # Role, last admin, delete.
        self.assertEqual(as_cookie(admin, f"/api/accounts/{bert_id}/role", {"role": "tester"} | ADMIN), 200)
        status, body, _ = self.request("/api/accounts/1/role", {"role": "user"} | ADMIN)
        self.assertEqual(json.loads(body)["error"], "error.last_admin")
        self.assertEqual(self.request(f"/api/accounts/{bert_id}/delete", {})[0], 400)   # without the admin's password
        self.assertEqual(self.request(f"/api/accounts/{bert_id}/delete", ADMIN)[0], 200)
        self.assertEqual(as_cookie(new_cookie, "/api/state"), 401)

        # Deleting your own account: password needed, then this device's cookie is cleared.
        type(self).cookie = admin
        self.request("/api/accounts", {"name": "cleo", "password": "secret123", "role": "user"} | ADMIN)
        self.log_in("cleo", "secret123")
        cleo = self.cookie
        status, body, _ = self.request("/api/account/delete", {"password": "wrong"})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.wrong_old_password"))
        status, _, headers = self.request("/api/account/delete", {"password": "secret123"})
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(as_cookie(cleo, "/api/state"), 401)
        status, _, _ = self.request("/api/login", {"name": "cleo", "password": "secret123"})
        self.assertEqual(status, 401)
        type(self).cookie = admin

    def test_9_open_signup(self):
        def signup(name, password="secret123", headers=None):
            type(self).cookie = None
            status, body, answer_headers = self.request("/api/signup", {"name": name, "password": password}, headers)
            return status, json.loads(body), answer_headers

        limits.SIGNUPS.clear()
        # Off by default: nobody can create an account, and the login page offers none.
        self.assertEqual(signup("newbie")[:2], (403, {"error": "error.signup_closed", "params": {}}))
        self.assertFalse(json.loads(self.request("/api/logged-in")[1])["signup"])

        # Only an admin switches it on, and only with the own password.
        self.log_in()
        self.assertEqual(self.request("/api/accounts/signup", {"open": True})[0], 400)   # no password
        self.assertEqual(self.request("/api/accounts/signup", {"open": True, "admin_password": "wrong"})[0], 400)
        self.assertEqual(self.request("/api/accounts/signup", {"open": True, **ADMIN})[0], 200)
        self.assertTrue(json.loads(self.request("/api/accounts")[1])["signup"])
        type(self).cookie = None
        self.assertTrue(json.loads(self.request("/api/logged-in")[1])["signup"])

        # A new account, logged in right away, with role "user" and a hero.
        with self.assertLogs("kwesto", "INFO") as logs:
            status, body, headers = signup("Newbie")
        self.assertEqual((status, body), (200, {"ok": True}))
        self.assertTrue(any("sign-up: 'Newbie' ip=127.0.0.0/24" in line for line in logs.output))
        self.assertFalse(any("127.0.0.1" in line for line in logs.output))   # never the full address
        type(self).cookie = headers["Set-Cookie"].split(";")[0]
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual((state["account"]["name"], state["account"]["role"]), ("Newbie", "user"))
        self.assertEqual(state["player"]["level"], 1)
        self.assertEqual(self.request("/api/accounts")[0], 403)   # a user, not an admin

        # The same rules as for an admin's new account.
        self.assertEqual(signup("Newbie")[1]["error"], "error.account_exists")
        self.assertEqual(signup("two words")[1]["error"], "error.bad_account_name")
        self.assertEqual(signup("shorty", "1234567")[1], {"error": "error.password_too_short", "params": {"min": 8}})
        # From a foreign page: refused like every other POST.
        self.assertEqual(signup("evil", headers={"Origin": "https://evil.example"})[1]["error"], "error.foreign_origin")

        # Every try counts: SIGNUP_MAX an hour per address, then it waits.
        for i in range(limits.SIGNUP_MAX - len(limits.SIGNUPS["127.0.0.1"])):
            self.assertEqual(signup(f"bot{i}")[0], 200)
        status, body, _ = signup("onemore")
        self.assertEqual(status, 429)
        self.assertEqual(body["error"], "error.too_many_signups")
        self.assertGreaterEqual(body["params"]["minutes"], 59)
        limits.SIGNUPS.clear()

        # Switched off again: closed, the accounts stay.
        self.log_in()
        self.assertEqual(self.request("/api/accounts/signup", {"open": False, **ADMIN})[0], 200)
        self.assertEqual(signup("latecomer")[0], 403)
        self.log_in()
        names = [a["name"] for a in json.loads(self.request("/api/accounts")[1])["accounts"]]
        self.assertIn("Newbie", names)
        for name in ["Newbie"] + [f"bot{i}" for i in range(limits.SIGNUP_MAX)]:   # leave no accounts for later tests
            account = server.accounts.find(server.DB, name)
            if account:
                self.request(f"/api/accounts/{account['id']}/delete", ADMIN)

    def test_9_client_group_and_signup_window(self):
        self.assertEqual(limits.client_group("203.0.113.7"), "203.0.113.7")
        self.assertEqual(limits.client_group("2001:db8:1:2:aaaa::1"), "2001:db8:1:2::/64")
        self.assertEqual(limits.client_group("2001:db8:1:2:bbbb::9"), "2001:db8:1:2::/64")   # same /64, same client
        self.assertEqual(limits.client_group("::ffff:203.0.113.7"), "203.0.113.7")
        limits.SIGNUPS.clear()
        start = 1_000_000
        for i in range(limits.SIGNUP_MAX):
            self.assertEqual(limits.signup_wait("a", start + i), 0)
        self.assertAlmostEqual(limits.signup_wait("a", start + 60), limits.SIGNUP_WINDOW_SECONDS - 60)
        # An hour after the first try one try is free again (not only after the last one).
        self.assertEqual(limits.signup_wait("a", start + limits.SIGNUP_WINDOW_SECONDS + 0.5), 0)
        # All clients together: SIGNUP_MAX_ALL.
        limits.SIGNUPS.clear()
        for i in range(limits.SIGNUP_MAX_ALL):
            self.assertEqual(limits.signup_wait(f"client{i}", start), 0)
        self.assertGreater(limits.signup_wait("newcomer", start), 0)
        limits.SIGNUPS.clear()

    def test_9_two_factor_login(self):
        import totp   # after the path is set (top of this file)
        limits.FAILED_LOGINS.clear()
        self.log_in()
        self.request("/api/accounts", {"name": "twofa", "password": "secret123", "role": "user", **ADMIN})
        self.log_in("twofa", "secret123")
        # Setup: password, then the secret (text, link, QR rows), then the first code switches it on.
        self.assertEqual(self.request("/api/totp/setup", {"password": "wrong"})[0], 400)
        status, body, _ = self.request("/api/totp/setup", {"password": "secret123"})
        setup = json.loads(body)
        self.assertEqual(status, 200)
        self.assertTrue(setup["uri"].startswith("otpauth://totp/Kwesto%3Atwofa%40127.0.0.1?secret=" + setup["secret"]))
        self.assertEqual(len(setup["qr"]), len(setup["qr"][0]))   # square
        self.assertFalse(json.loads(self.request("/api/state")[1])["account"]["totp"])   # not yet on
        self.assertEqual(json.loads(self.request("/api/totp/enable", {"code": "000000x"})[1])["error"], "error.wrong_code")
        now = server.time.time()
        status, body, _ = self.request("/api/totp/enable", {"code": totp.code_at(setup["secret"], int(now // 30))})
        codes = json.loads(body)["recovery"]
        self.assertEqual(len(codes), totp.RECOVERY_COUNT)
        account = json.loads(self.request("/api/state")[1])["account"]
        self.assertEqual((account["totp"], account["totp_recovery_left"]), (True, 10))

        def login(**extra):
            type(self).cookie = None
            status, body, headers = self.request("/api/login", {"name": "twofa", "password": "secret123", **extra})
            return status, json.loads(body), headers

        # The password alone: no cookie, the page asks for the code.
        status, body, headers = login()
        self.assertEqual((status, body["error"]), (401, "error.code_required"))
        self.assertIsNone(headers["Set-Cookie"])
        self.assertEqual(login(password="wrong")[1]["error"], "error.wrong_password")   # the code doesn't help guessing
        self.assertEqual(login(code="123")[1]["error"], "error.wrong_code")
        # The next step's code works once; the same code a second time does not.
        next_code = totp.code_at(setup["secret"], int(server.time.time() // 30) + 1)
        status, body, headers = login(code=next_code[:3] + " " + next_code[3:])
        self.assertEqual(status, 200)
        self.assertIn("kw_session=", headers["Set-Cookie"])
        self.assertEqual(login(code=next_code)[1]["error"], "error.wrong_code")
        # A recovery code works once too, and says how many are left.
        limits.FAILED_LOGINS.clear()
        status, body, _ = login(code=codes[0].upper())
        self.assertEqual((status, body["recovery_left"]), (200, 9))
        self.assertEqual(login(code=codes[0])[1]["error"], "error.wrong_code")
        # Wrong codes count like wrong passwords: the name locks.
        for _ in range(limits.LOGIN_MAX_FAILS):
            login(code="999999")
        self.assertEqual(login(code=codes[1])[0], 429)
        limits.FAILED_LOGINS.clear()

        # Per account, too: a guesser with many addresses (a new count per address) still gets only
        # MAX_FAILS wrong codes, then even the right one waits.
        for _ in range(server.accounts.MAX_FAILS):
            limits.FAILED_LOGINS.clear()
            login(code="999999")
        limits.FAILED_LOGINS.clear()
        self.assertEqual(login(code=codes[1])[0], 429)
        server.second_factor.FAILED_CODES.clear()

        # Logged in: new recovery codes, a Home Assistant token, then off: each with the password AND
        # a code (a stolen cookie plus the password must not make a lasting way in).
        status, _, headers = login(code=codes[1])
        type(self).cookie = headers["Set-Cookie"].split(";")[0]
        self.assertEqual(json.loads(self.request("/api/totp/setup", {"password": "secret123"})[1])["error"],
                         "error.totp_on_already")
        error = lambda path, data: json.loads(self.request(path, data)[1]).get("error")
        for path in ("/api/totp/recovery", "/api/ha-token", "/api/calendar-link", "/api/totp/delete"):
            self.assertEqual(error(path, {"password": "secret123"}), "error.code_required", path)
            self.assertEqual(error(path, {"password": "secret123", "code": "999999"}), "error.wrong_code", path)
        server.second_factor.FAILED_CODES.clear()
        new_codes = json.loads(self.request("/api/totp/recovery", {"password": "secret123", "code": codes[2]})[1])["recovery"]
        self.assertEqual(len(set(new_codes) & set(codes)), 0)
        self.assertIn("token", json.loads(self.request("/api/ha-token", {"password": "secret123", "code": new_codes[0]})[1]))
        self.assertEqual(self.request("/api/totp/delete", {"password": "wrong", "code": new_codes[1]})[0], 400)
        self.assertEqual(self.request("/api/totp/delete", {"password": "secret123", "code": new_codes[1]})[0], 200)
        self.assertEqual(login()[0], 200)   # the password alone again

        # An admin can switch it off for someone who lost phone and codes.
        type(self).cookie = login()[2]["Set-Cookie"].split(";")[0]
        secret = json.loads(self.request("/api/totp/setup", {"password": "secret123"})[1])["secret"]
        self.request("/api/totp/enable", {"code": totp.code_at(secret, int(server.time.time() // 30))})
        self.log_in()
        uid = server.accounts.find(server.DB, "twofa")["id"]
        listed = {a["name"]: a for a in json.loads(self.request("/api/accounts")[1])["accounts"]}
        self.assertEqual(listed["twofa"]["totp"], 1)
        self.assertEqual(self.request(f"/api/accounts/{uid}/totp/delete", {})[0], 400)   # needs the admin's password
        self.assertEqual(self.request(f"/api/accounts/{uid}/totp/delete", ADMIN)[0], 200)
        # The player finds a note in their chronicle, naming the admin.
        note = server.DB.execute("SELECT params FROM events WHERE user_id = ? AND key = 'event.totp_off_by_admin'",
                                 (uid,)).fetchone()
        self.assertEqual(json.loads(note[0]), {"admin": "admin"})
        self.assertEqual(login()[0], 200)
        self.log_in()
        self.request(f"/api/accounts/{uid}/delete", ADMIN)

    def test_8_wrong_login_and_forged_cookie(self):
        type(self).cookie = None
        status, body, _ = self.request("/api/login", {"name": "admin", "password": "wrong"})
        self.assertEqual((status, json.loads(body)["error"]), (401, "error.wrong_password"))
        type(self).cookie = "kw_session=1.9999999999.forged"
        self.assertEqual(self.request("/api/state")[0], 401)
        # A cookie with "ä" is simply not a login (compare_digest refuses such strings with a TypeError)
        self.assertIsNone(server.cookie_session(server.DB, "1.ä.9999999999.ä"))

    def test_9_sessions(self):
        def as_cookie(cookie, path, data=None):
            type(self).cookie = cookie
            return self.request(path, data)

        self.log_in()
        admin = self.cookie
        self.request("/api/accounts", {"name": "dora", "password": "secret123", "role": "user"} | ADMIN)
        firefox = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"}
        type(self).cookie = None
        _, _, headers = self.request("/api/login", {"name": "dora", "password": "secret123"}, firefox)
        laptop = headers["Set-Cookie"].split(";")[0]
        self.log_in("dora", "secret123")
        phone = self.cookie

        # The list: this device first and marked, the other with its guessed name.
        listed = json.loads(as_cookie(phone, "/api/sessions")[1])["sessions"]
        self.assertEqual([(s["current"], s["device"]) for s in listed], [(True, ""), (False, "Firefox · Linux")])
        self.assertTrue(listed[0]["last_seen"].startswith(str(datetime.now().year)))
        laptop_id = listed[1]["id"]
        self.assertEqual(self.request(f"/api/sessions/{laptop_id}/name", {"name": "Laptop"})[0], 200)
        self.assertEqual(json.loads(self.request("/api/sessions")[1])["sessions"][1]["name"], "Laptop")

        # Someone else's session can't be reached: the admin's ids are unknown to dora and the other way round.
        admin_id = json.loads(as_cookie(admin, "/api/sessions")[1])["sessions"][0]["id"]
        status, body, _ = as_cookie(phone, f"/api/sessions/{admin_id}/delete", {})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.session_missing"))
        self.assertEqual(as_cookie(admin, f"/api/sessions/{laptop_id}/delete", {})[0], 400)
        self.assertEqual(as_cookie(admin, "/api/state")[0], 200)

        # Log out one device: no password needed, its cookie stops working.
        self.assertEqual(as_cookie(phone, f"/api/sessions/{laptop_id}/delete", {})[0], 200)
        self.assertEqual(as_cookie(laptop, "/api/state")[0], 401)

        # All others: only with the password; this device stays.
        type(self).cookie = None
        _, _, headers = self.request("/api/login", {"name": "dora", "password": "secret123"}, firefox)
        laptop = headers["Set-Cookie"].split(";")[0]
        status, body, _ = as_cookie(phone, "/api/sessions/others/delete", {"password": "wrong"})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.wrong_old_password"))
        status, body, _ = self.request("/api/sessions/others/delete", {"password": "secret123"})
        self.assertEqual((status, json.loads(body)["count"]), (200, 1))
        self.assertEqual(as_cookie(laptop, "/api/state")[0], 401)
        self.assertEqual(as_cookie(phone, "/api/state")[0], 200)

        # This device from the list: its cookie is cleared, like a logout.
        own = json.loads(self.request("/api/sessions")[1])["sessions"][0]["id"]
        _, _, headers = self.request(f"/api/sessions/{own}/delete", {})
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(as_cookie(phone, "/api/state")[0], 401)

        # The normal logout ends the session on the server too: a copy of the cookie is worthless.
        self.log_in("dora", "secret123")
        copy = self.cookie
        self.request("/api/logout", {})
        self.assertEqual(as_cookie(copy, "/api/state")[0], 401)
        type(self).cookie = admin

    def test_9_old_password_hash_is_renewed_at_login(self):
        """Hashes from before v0.12 ("salt$hash", cost 2**14) still work and get today's cost at the login."""
        accounts = server.accounts
        uid = accounts.create(server.DB, "oldhash", "secret123")
        salt = b"0123456789abcdef"
        old = f"{salt.hex()}${accounts.scrypt('secret123', salt, **accounts.OLD_SCRYPT).hex()}"
        server.DB.execute("UPDATE accounts SET password = ? WHERE id = ?", (old, uid))
        server.DB.commit()
        self.log_in("oldhash", "secret123")
        stored = accounts.get(server.DB, uid)["password"]
        self.assertTrue(stored.startswith("scrypt$") and not accounts.needs_rehash(stored), stored)
        self.assertEqual(self.request("/api/state")[0], 200)   # the login itself stays valid
        self.log_in("oldhash", "secret123")                    # and the new hash works

    def test_8_login_lock(self):
        type(self).cookie = None
        old_delay, server.LOGIN_DELAY_SECONDS = server.LOGIN_DELAY_SECONDS, 0   # keep the test fast
        try:
            for _ in range(limits.LOGIN_MAX_FAILS):
                self.assertEqual(self.request("/api/login", {"name": "guessme", "password": "no"})[0], 401)
            status, body, _ = self.request("/api/login", {"name": "GuessMe", "password": "no"})   # any spelling
            self.assertEqual((status, json.loads(body)["error"]), (429, "error.too_many_logins"))
            # While locked, the right password is refused too, so guessing cannot go on.
            here, elsewhere = ("admin", "127.0.0.1"), ("admin", "203.0.113.9")
            limits.FAILED_LOGINS[here] = (limits.LOGIN_MAX_FAILS, server.time.time() + 60, server.time.time())
            self.assertEqual(self.request("/api/login", {"name": "admin", "password": "test"})[0], 429)
            # A stranger's guesses from another address don't lock you out of your own name.
            limits.FAILED_LOGINS[here] = (2, 0, server.time.time())
            limits.FAILED_LOGINS[elsewhere] = (limits.LOGIN_MAX_FAILS, server.time.time() + 60, server.time.time())
            self.log_in()
            self.assertNotIn(here, limits.FAILED_LOGINS)   # a right password clears the count
            self.assertIn(elsewhere, limits.FAILED_LOGINS)
            # Cleaning up after a flood of made-up names forgets only old counts, never a running one.
            limits.FAILED_LOGINS.clear()
            old = server.time.time() - limits.LOGIN_FORGET_SECONDS - 1
            limits.FAILED_LOGINS.update({(f"made-up{i}", "x"): (1, 0, old) for i in range(1001)})
            limits.FAILED_LOGINS[here] = (3, 0, server.time.time())
            limits.forget_old_fails(server.time.time())
            self.assertEqual(list(limits.FAILED_LOGINS), [here])
        finally:
            server.LOGIN_DELAY_SECONDS = old_delay
            limits.FAILED_LOGINS.clear()

    def test_session_key_is_private(self):
        self.assertEqual((Path(FOLDER) / "session_key").stat().st_mode & 0o777, 0o600)
