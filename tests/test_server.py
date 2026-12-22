"""Tests for the web server: starts it in the background and talks to it like a browser.
Run with:  python3 -m unittest discover tests
"""
import gzip
import json
import logging
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

FOLDER = tempfile.mkdtemp()
os.environ.update(KW_DATA=FOLDER, KW_PASSWORD="test", KW_HA_TOKEN="haTest-0123456789-abcdefghijklmnop", KW_COOKIE_SECURE="0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import server  # noqa: E402
import limits  # noqa: E402
import config  # noqa: E402
import courses  # noqa: E402

server.log.setLevel(logging.CRITICAL)   # quiet test output; assertLogs switches it on where needed
server.LOGIN_DELAY_SECONDS = 0           # no wait after a wrong password: keeps the tests fast
ADMIN = {"admin_password": "test"}       # an admin's changes to accounts ask for the admin's password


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


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.url = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.cookie = None

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, path, data=None, headers=None):
        headers = dict(headers or {})
        if self.cookie:
            headers["Cookie"] = self.cookie
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def log_in(self, name="admin", password="test"):   # "admin"/"test": the first account from KW_PASSWORD
        type(self).cookie = None
        status, _, headers = self.request("/api/login", {"name": name, "password": password})
        self.assertEqual(status, 200)
        type(self).cookie = headers["Set-Cookie"].split(";")[0]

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
            path = pattern.replace(r"(\d{1,18})", "1").replace(r"(\w+)", "potion").replace("\\", "")
            status = self.request(path, {} if method == "POST" else None)[0]
            if who == "public":
                self.assertEqual((method, status), ("GET", 200), path)
            else:
                self.assertEqual(status, 401, f"{method} {path}")

    def test_2_imprint_and_privacy(self):
        self.log_in()
        status, body, _ = self.request("/api/legal", {"imprint": "Jane Doe", "privacy": ""})
        self.assertEqual(status, 200, body)
        type(self).cookie = None   # a visitor without login reads it, and sees the link
        self.assertEqual(json.loads(self.request("/api/legal")[1])["texts"], {"imprint": "Jane Doe"})
        self.assertEqual(json.loads(self.request("/api/logged-in")[1])["legal"], ["imprint"])
        self.assertEqual(self.request("/api/legal", {"imprint": "Hacked"})[0], 401)   # but cannot change it
        self.log_in()
        self.assertEqual(self.request("/api/legal", {})[0], 200)   # all empty: switched off again
        self.assertEqual(json.loads(self.request("/api/logged-in")[1])["legal"], [])

    def test_1_security_headers_everywhere(self):
        for path in ("/", "/app.js", "/api/state"):   # page, file and API error alike
            headers = self.request(path)[2]
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertEqual(headers["X-Frame-Options"], "DENY")

    def test_2_gzip_only_when_asked_and_worth_it(self):
        self.log_in()
        plain = self.request("/api/state")
        self.assertNotIn("Content-Encoding", plain[2])   # urllib asks for none: sent as it is
        packed = self.request("/api/state", headers={"Accept-Encoding": "gzip, deflate"})
        self.assertEqual(packed[2]["Content-Encoding"], "gzip")
        self.assertEqual(packed[2]["Vary"], "Accept-Encoding")
        self.assertEqual(int(packed[2]["Content-Length"]), len(packed[1]))
        self.assertEqual(json.loads(gzip.decompress(packed[1]))["player"], json.loads(plain[1])["player"])
        self.assertEqual(plain[2]["Vary"], "Accept-Encoding")   # also unpacked: a cache must not hand it to all
        script = self.request("/app.js", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(script[2]["Content-Encoding"], "gzip")
        source = (server.STATIC / "app.js").read_bytes()
        self.assertEqual(gzip.decompress(script[1]), source)
        again = self.request("/app.js", headers={"Accept-Encoding": "gzip"})   # from memory, packed once
        self.assertEqual(again[1], script[1])
        self.assertEqual(self.request("/app.js")[1], source)
        small = self.request("/api/legal", headers={"Accept-Encoding": "gzip"})   # under 1 KB: not worth it
        self.assertLess(len(small[1]), 1024)
        self.assertNotIn("Content-Encoding", small[2])

    def test_2_flow(self):
        self.log_in()
        status, body, _ = self.request("/api/quests", {"title": "Brush teeth", "kind": "daily", "weight": 2})
        self.assertEqual(status, 200, body)
        qid = json.loads(body)["id"]
        self.assertEqual(self.request(f"/api/quests/{qid}/check", {})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual(state["player"]["xp"], 20)
        hid = json.loads(self.request("/api/quests", {"title": "Walk", "kind": "habit", "weight": 1})[1])["id"]
        answer = json.loads(self.request(f"/api/quests/{hid}/tap", {})[1])   # the habit widget redraws from it
        self.assertEqual((answer["habit"]["taps"], answer["habit"]["week"]), (1, 1))
        self.assertEqual(answer["messages"][0]["key"], "msg.quest_done")
        self.assertEqual(self.request(f"/api/quests/{hid}/tap", {"undo": True})[0], 200)
        queued = {"queued": True, "day": state["today"], "tap": "a1"}   # tapped offline, sent twice
        self.assertEqual(json.loads(self.request(f"/api/quests/{hid}/tap", queued)[1])["habit"]["taps"], 1)
        answer = json.loads(self.request(f"/api/quests/{hid}/tap", queued)[1])
        self.assertEqual((answer["messages"], answer["habit"]["taps"]), ([], 1))
        self.assertTrue(state["trial_today"])   # a new game's first day: no battle tonight …
        server.DB.execute("UPDATE player SET trial_day = NULL")   # … but this test wants one
        server.DB.commit()
        self.assertEqual(self.request("/api/close-day", {})[0], 200)
        battle = json.loads(self.request("/api/battle")[1])["battle"]
        self.assertEqual(battle["turns_left"], 1)
        status, body, _ = self.request("/api/battle/turn", {"action": "attack", "quality": 1})
        self.assertTrue(json.loads(body)["over"], body)

    def test_2_version_and_news(self):
        self.log_in()
        answer = json.loads(self.request("/api/changes")[1])
        self.assertEqual(answer["version"], server.changes.CURRENT)
        self.assertIsInstance(answer["changes"], list)
        self.assertEqual(self.request("/api/news/seen", {})[0], 200)
        self.assertEqual(json.loads(self.request("/api/state")[1])["account"]["news"], [])

    def test_2_course_becomes_a_project(self):
        self.log_in()
        lessons = [{"title": "Soil basics", "url": "https://learn.example.org/c/soil", "weight": 1},
                   {"title": "Sowing seeds", "url": "javascript:alert(1)", "weight": 2}]
        status, body, _ = self.request("/api/course/create", {"title": "Gardening", "url": "https://learn.example.org/c",
                                                             "lessons": lessons})
        self.assertEqual(status, 200, body)
        pid = json.loads(body)["id"]
        state = json.loads(self.request("/api/state")[1])
        tasks = sorted((q for q in state["quests"] if q.get("project_id") == pid), key=lambda q: q["id"])
        self.assertEqual([(q["title"], q["note"]) for q in tasks],
                         [("Soil basics", "https://learn.example.org/c/soil"), ("Sowing seeds", None)])
        # A bad lesson stops it before anything is created
        bad = self.request("/api/course/create", {"title": "Gardening 2", "lessons": [{"title": ""}]})
        self.assertEqual(bad[0], 400)
        state = json.loads(self.request("/api/state")[1])
        self.assertNotIn("Gardening 2", [q["title"] for q in state["quests"]])

    def test_2_edit_moves_a_todo_into_a_project(self):
        self.log_in()
        new = lambda data: json.loads(self.request("/api/quests", data)[1])["id"]
        pid = new({"title": "Garden", "kind": "project"})
        todo = new({"title": "Buy seeds", "kind": "todo"})
        status, body, _ = self.request(f"/api/quests/{todo}/edit", {"title": "Buy seeds", "weight": 2, "project_id": pid})
        self.assertEqual(status, 200, body)
        moved = json.loads(body)["id"]
        quests = {q["id"]: q for q in json.loads(self.request("/api/state")[1])["quests"]}
        self.assertEqual(quests[moved]["project_id"], pid)
        self.assertNotIn(todo, quests)
        # A move that fails leaves the edit undone too (all or nothing)
        status, body, _ = self.request(f"/api/quests/{moved}/edit", {"title": "Renamed", "weight": 2, "project_id": 999999})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.project_not_found"))
        quests = {q["id"]: q for q in json.loads(self.request("/api/state")[1])["quests"]}
        self.assertEqual(quests[moved]["title"], "Buy seeds")

    def test_2_reminders_of_a_quest(self):
        """Reminder settings go in with a new quest, change with an edit (left out = kept) and come back
        in the state, where the app's form reads them."""
        self.log_in()
        status, body, _ = self.request("/api/quests", {"title": "Pills", "kind": "daily",
                                                       "remind_time": "08:15", "remind_on": True})
        self.assertEqual(status, 200, body)
        qid = json.loads(body)["id"]
        self.request(f"/api/quests/{qid}/edit", {"title": "Pills", "weight": 2, "rhythm": "* * *"})
        quest = next(q for q in json.loads(self.request("/api/state")[1])["quests"] if q["id"] == qid)
        self.assertEqual((quest["remind_time"], quest["remind_on"], quest["remind_before"]), ("08:15", 1, None))
        status, body, _ = self.request(f"/api/quests/{qid}/edit", {"title": "Pills", "weight": 2, "rhythm": "* * *",
                                                                   "remind_time": "08:20"})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.bad_remind_time"))
        status, body, _ = self.request("/api/quests", {"title": "Taxes", "kind": "todo", "remind_before": 5})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.bad_remind_before"))

    def test_2_several_quests_at_once(self):
        self.log_in()
        status, body, _ = self.request("/api/quests/many", {"kind": "todo", "due": "2099-01-01",
                                                            "lines": [{"title": "Boxes"}, {"title": "Keys", "weight": 3}]})
        self.assertEqual((status, len(json.loads(body)["ids"])), (200, 2))
        status, body, _ = self.request("/api/quests/many", {"kind": "todo", "lines": [{"title": "Fine"}, {"title": ""}]})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.title_missing"))

    def test_2_labels(self):
        """Labels are made, put on quests (new, several at once, edit with a move) and come back in the state."""
        self.log_in()
        call = lambda path, data: (lambda r: (r[0], json.loads(r[1] or "null")))(self.request(path, data))
        status, body = call("/api/labels", {"name": "Bug", "color": 3})
        self.assertEqual(status, 200, body)
        bug = body["id"]
        self.assertEqual(call("/api/labels", {"name": "bug", "color": 1}), (400, {"error": "error.label_exists",
                                                                               "params": {"name": "bug"}}))
        status, body = call("/api/quests", {"title": "Crash", "kind": "todo", "labels": [bug]})
        todo = body["id"]
        status, body = call("/api/quests", {"title": "Nope", "kind": "todo", "labels": [999999]})
        self.assertEqual((status, body["error"]), (400, "error.label_not_found"))
        status, body = call("/api/quests/many", {"kind": "daily", "labels": [bug], "lines": [{"title": "A"}, {"title": "B"}]})
        self.assertEqual(status, 200, body)
        pid = call("/api/quests", {"title": "App", "kind": "project"})[1]["id"]
        moved = call(f"/api/quests/{todo}/edit", {"title": "Crash", "weight": 2, "labels": [bug], "project_id": pid})[1]["id"]
        self.assertEqual(call(f"/api/labels/{bug}", {"name": "Bugs", "color": 4})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertIn({"id": bug, "name": "Bugs", "color": 4}, state["labels"])
        tagged = sorted(q["title"] for q in state["quests"] if bug in q["labels"])
        self.assertEqual(tagged, ["A", "B", "Crash"])
        self.assertNotIn("Nope", [q["title"] for q in state["quests"]])   # a wrong label makes no quest
        self.assertEqual(next(q for q in state["quests"] if q["id"] == moved)["labels"], [bug])
        self.assertEqual(call(f"/api/labels/{bug}/delete", {})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertFalse([q for q in state["quests"] if q["labels"]])

    def test_2_sell_items(self):
        """Spare pieces are sold by item key: one, or all but one with "all": true (only a real true)."""
        self.log_in()
        call = lambda path, data: (lambda r: (r[0], json.loads(r[1] or "null")))(self.request(path, data))
        db = server.DB   # the server's own connection: no item route adds pieces
        uid = db.execute("SELECT id FROM accounts WHERE name = 'admin'").fetchone()["id"]
        db.executemany("INSERT INTO inventory (user_id, item) VALUES (?, 'rubber_duck')", [(uid,)] * 4)
        db.commit()
        ducks = lambda: db.execute("SELECT COUNT(*) FROM inventory WHERE user_id = ? AND item = 'rubber_duck'", (uid,)).fetchone()[0]
        status, body = call("/api/items/rubber_duck/sell", {"all": "yes"})
        self.assertEqual((status, body["messages"][0]["params"]), (200, {"item": "rubber_duck", "n": 1, "gold": 10}))
        self.assertEqual(call("/api/items/rubber_duck/sell", {"all": True})[0], 200)
        self.assertEqual(ducks(), 1)
        self.assertEqual(call("/api/items/nothing/sell", {}), (400, {"error": "error.item_not_found", "params": {}}))
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual(state["items"]["rubber_duck"]["sell"], 10)

    def test_2_help_numbers(self):
        self.log_in()
        status, body, _ = self.request("/api/help")
        self.assertEqual((status, json.loads(body)["streak_share"]), (200, 35))

    def test_3_errors_are_keys(self):
        self.log_in()
        status, body, _ = self.request("/api/quests", {"title": "", "kind": "todo"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "error.title_missing")
        body = json.loads(self.request("/api/rhythm", {"expression": "* *"})[1])
        self.assertEqual((body["valid"], body["error"]), (False, "rhythm.three_fields"))
        # Values of the wrong type are invalid input, not an internal error with a traceback in the log
        for path, data in (("/api/rhythm", {"expression": 5}), ("/api/rhythm", {"expression": "* * *", "start": 5}),
                           ("/api/rhythm", {"expression": "* * *", "start": "soon"}),
                           ("/api/settings", {"suggest": ["rest"]}), ("/api/settings", {"suggest": "rest"})):
            status, body, _ = self.request(path, data)
            self.assertEqual((status, json.loads(body)["error"]), (400, "error.invalid_input"), (path, data))
        # GET values after "?" reach the game: a page of the archive, a wrong filter, too many values
        status, body, _ = self.request("/api/archive?show=todo&q=%C3%84pfel")
        self.assertEqual((status, json.loads(body)["entries"]), (200, []))
        self.assertEqual(json.loads(self.request("/api/archive?show=nope")[1])["error"], "error.invalid_input")
        self.assertEqual(self.request("/api/archive?" + "&".join(f"a{i}=1" for i in range(11)))[0], 400)

    def test_4_widget_reminders(self):
        """The Android app's reminders: switched on and off at the account, like every display setting."""
        self.log_in()
        self.request("/api/quests", {"title": "Water plants", "kind": "todo", "due": "2099-01-01"})
        status, body, _ = self.request("/api/widget")
        self.assertEqual(status, 200, body)
        answer = json.loads(body)
        self.assertLessEqual({"reminders", "last_auto_battle", "sticky"}, set(answer))
        self.assertIsNone(answer["sticky"])   # off at first, like the morning overview and the week review
        for entry in answer["reminders"]:
            self.assertEqual(set(entry), {"kind", "day", "at", "in", "until", "count", "titles", "ids", "check", "info"})
            self.assertGreater(entry["in"], 0)
        # The notification's "done" button: only a bool and a day string get through
        quest = self.request("/api/quests", {"title": "Wash up", "kind": "todo"})
        qid = json.loads(quest[1])["id"]
        self.assertEqual(self.request(f"/api/quests/{qid}/check", {"done": "yes"})[0], 400)
        self.assertEqual(self.request(f"/api/quests/{qid}/check", {"done": True, "day": "2000-01-01"})[0], 400)
        self.assertEqual(self.request(f"/api/quests/{qid}/check", {"done": True})[0], 200)
        self.assertEqual(self.request("/api/settings", {"prefs": {"remind_hour": 3}})[0], 400)   # not an evening hour
        self.assertEqual(self.request("/api/settings", {"prefs": {"remind_morning_hour": 5}})[0], 400)   # too early
        kinds = ("battle", "result", "evening", "daily", "due", "week_goal", "hp", "overdue")
        off = {f"remind_{k}": False for k in kinds}
        self.assertEqual(self.request("/api/settings", {"prefs": off | {"remind_sticky": True}})[0], 200)
        answer = json.loads(self.request("/api/widget")[1])
        self.assertEqual((answer["reminders"], answer["last_auto_battle"]), ([], None))
        self.assertIsInstance(answer["sticky"]["count"], int)
        self.assertIsNone(answer["home"])
        # The home screen widget asks with ?home=1: its list comes even with the notification off
        self.request("/api/settings", {"prefs": {"remind_sticky": False}})
        self.assertIsInstance(json.loads(self.request("/api/widget?home=1")[1])["home"]["count"], int)
        self.assertIsInstance(json.loads(self.request("/api/widget?habits=1")[1])["habits"]["items"], list)
        # The game's id comes with every answer, the same one as long as the game is not replaced
        self.assertRegex(answer["game"], "^[0-9a-f]{16}$")
        self.assertEqual(json.loads(self.request("/api/widget?habits=1")[1])["game"], answer["game"])
        self.request("/api/settings", {"prefs": {k: True for k in off} | {"remind_sticky": False}})

    def test_4_home_assistant(self):
        ha = {"Authorization": "Bearer haTest-0123456789-abcdefghijklmnop"}
        self.assertEqual(self.request("/api/ha/status", headers={"Authorization": "Bearer wrong"})[0], 401)
        status, body, _ = self.request("/api/ha/quest", {"title": "Hang up laundry", "kind": "todo"}, ha)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.request("/api/ha/complete", {"title": "hang up LAUNDRY"}, ha)[0], 200)
        # A task into a project, found by its title (HA knows no ids)
        self.assertEqual(self.request("/api/ha/quest", {"title": "Garden", "kind": "project"}, ha)[0], 200)
        status, body, _ = self.request("/api/ha/quest", {"title": "Cut hedge", "project": "garden"}, ha)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.request("/api/ha/quest", {"title": "X", "project": "Nope"}, ha)[0], 400)
        status, body, _ = self.request("/api/ha/status", headers=ha)
        self.assertIn("streak", json.loads(body))

    def test_4_home_assistant_own_token(self):
        self.log_in()
        self.assertEqual(self.request("/api/ha-token", {"password": "wrong"})[0], 400)
        token = json.loads(self.request("/api/ha-token", {"password": "test"})[1])["token"]
        type(self).cookie = None   # HA has no cookie, only the token
        self.assertEqual(self.request("/api/ha/status", headers={"Authorization": f"Bearer {token}"})[0], 200)
        self.log_in()
        self.assertTrue(json.loads(self.request("/api/state")[1])["account"]["ha_token_used"])
        self.assertEqual(self.request("/api/ha-token/delete", {})[0], 200)
        type(self).cookie = None
        self.assertEqual(self.request("/api/ha/status", headers={"Authorization": f"Bearer {token}"})[0], 401)

    def test_5_files(self):
        for path, content_type in [("/", "text/html"), ("/app.js", "javascript"), ("/i18n.js", "javascript"),
                                   ("/manifest.webmanifest", "manifest"), ("/icons/icon-192.png", "image/png"),
                                   ("/health", "text/plain"), ("/custom-css.md", "text/markdown"),
                                   ("/custom-css.html", "text/html"), ("/custom-css.de.html", "text/html")]:
            status, _, headers = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertIn(content_type, headers["Content-Type"], path)
        status, body, _ = self.request("/../server.py")
        self.assertNotIn(b"import", body)   # no access outside of static/
        # Unknown paths are "not found", not the page: a scanner learns nothing, a missing file is no HTML
        for path in ("/../server.py", "/x.js", "/.env", "/icons/nothing.png", "/quests"):
            self.assertEqual(self.request(path)[0], 404, path)

    def test_7_accounts_and_roles(self):
        self.log_in()
        new = {"name": "anna", "password": "secret123", "role": "user"}
        for wrong in ({}, {"admin_password": "wrong"}):   # a stolen admin cookie alone makes no accounts
            status, body, _ = self.request("/api/accounts", new | wrong)
            self.assertEqual((status, json.loads(body)["error"]), (400, "error.wrong_old_password"))
        status, body, _ = self.request("/api/accounts", new | ADMIN)
        self.assertEqual(status, 200, body)
        listed = {a["name"]: a for a in json.loads(self.request("/api/accounts")[1])["accounts"]}
        self.assertEqual(sorted(listed), ["admin", "anna"])
        self.assertTrue(listed["admin"]["last_active"])   # logged in: active
        self.assertIsNone(listed["anna"]["last_active"])  # never logged in
        # admin is KW_HA_USER of the shared token: Home Assistant can play, so the app shows quest ids
        self.assertTrue(json.loads(self.request("/api/state")[1])["account"]["ha_linked"])

        self.log_in("anna", "secret123")
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual(state["account"], {"name": "anna", "role": "user", "language": None, "test_account": False,
                                            "ha_token": False, "ha_token_used": None,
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

    def test_9_dev_mode(self):
        self.log_in()
        self.request("/api/accounts", {"name": "tina", "password": "secret123", "role": "tester"} | ADMIN)
        self.log_in("tina", "secret123")
        self.assertEqual(json.loads(self.request("/api/dev/gold", {})[1])["error"], "error.dev_off")
        self.assertEqual(self.request("/api/dev/enable", {})[0], 200)
        self.assertEqual(self.request("/api/dev/time", {"step": "day"})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertTrue(state["account"]["test_account"])
        self.assertEqual(state["dev"]["time_offset"], 24 * 60)

    def test_9_export_import(self):
        self.log_in()
        self.request("/api/accounts", {"name": "cleo", "password": "secret123", "role": "user"} | ADMIN)
        self.log_in("cleo", "secret123")
        file = json.loads(self.request("/api/export", {"settings": True})[1])
        self.assertTrue(file["name"].endswith("-all.json"))
        self.assertRegex(file["game"], r"^[0-9a-f]{16}$")   # the app keeps backups of an earlier game apart
        facts = json.loads(self.request("/api/import/check", {"text": file["text"]})[1])
        self.assertTrue(facts["trusted"] and facts["settings"])
        self.assertEqual(self.request("/api/import", {"text": file["text"], "password": "wrong"})[0], 400)
        answer = json.loads(self.request("/api/import", {"text": file["text"], "password": "secret123"})[1])
        self.assertEqual(answer["messages"][0]["key"], "msg.imported")
        # Bigger than a normal request (100 KB), but allowed for an import: the file itself is refused.
        big = json.loads(self.request("/api/import/check", {"text": " " * 200_000})[1])
        self.assertEqual(big["error"], "error.import_bad_file")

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

    def test_9_log_shows_shortened_addresses(self):
        self.assertEqual(limits.log_ip("203.0.113.7"), "203.0.113.0/24")
        self.assertEqual(limits.log_ip("2001:db8:1:2:aaaa::1"), "2001:db8:1:2::/64")
        self.assertEqual(limits.log_ip("::ffff:203.0.113.7"), "203.0.113.0/24")
        self.assertEqual(limits.log_ip("not an address"), "?")
        # A failed login: the line has the short address, the lock still counts the full one (in memory).
        with self.assertLogs("kwesto", "INFO") as logs:
            self.request("/api/login", {"name": "admin", "password": "wrong"})
        self.assertTrue(any("ip=127.0.0.0/24" in line for line in logs.output))
        self.assertFalse(any("127.0.0.1" in line for line in logs.output))
        self.assertIn(("admin", "127.0.0.1"), limits.FAILED_LOGINS)
        limits.FAILED_LOGINS.clear()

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
        server.accounts.FAILED_CODES.clear()

        # Logged in: new recovery codes, a Home Assistant token, then off: each with the password AND
        # a code (a stolen cookie plus the password must not make a lasting way in).
        status, _, headers = login(code=codes[1])
        type(self).cookie = headers["Set-Cookie"].split(";")[0]
        self.assertEqual(json.loads(self.request("/api/totp/setup", {"password": "secret123"})[1])["error"],
                         "error.totp_on_already")
        error = lambda path, data: json.loads(self.request(path, data)[1]).get("error")
        for path in ("/api/totp/recovery", "/api/ha-token", "/api/totp/delete"):
            self.assertEqual(error(path, {"password": "secret123"}), "error.code_required", path)
            self.assertEqual(error(path, {"password": "secret123", "code": "999999"}), "error.wrong_code", path)
        server.accounts.FAILED_CODES.clear()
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

    def test_9_failed_action_leaves_nothing_behind(self):
        # The quest row is written before the checklist is checked. Without the rollback the
        # next request's commit would save a quest the player was told was not created.
        self.log_in()
        too_long = ["x"] * (server.game.CHECKLIST_MAX_ITEMS + 1)
        status, body, _ = self.request("/api/quests", {"title": "Half saved", "kind": "todo", "checklist": too_long})
        self.assertEqual((status, json.loads(body)["error"]), (400, "error.checklist_too_long"))
        self.request("/api/quests", {"title": "Next action", "kind": "todo"})   # commits
        titles = [q["title"] for q in json.loads(self.request("/api/state")[1])["quests"]]
        self.assertIn("Next action", titles)
        self.assertNotIn("Half saved", titles)

    def test_9_slow_body_blocks_nobody(self):
        # A phone with a weak signal: headers sent, body still missing. Other requests must go on.
        self.log_in()
        slow = socket.create_connection(self.httpd.server_address)
        slow.sendall(("POST /api/quests HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                      f"Cookie: {self.cookie}\r\nContent-Length: 100\r\n\r\n").encode())
        try:
            req = urllib.request.Request(self.url + "/api/state", headers={"Cookie": self.cookie})
            with urllib.request.urlopen(req, timeout=3) as r:
                self.assertEqual(r.status, 200)
        finally:
            slow.close()

    def test_9_reads_are_not_logged(self):
        """The app reads /api/widget and the page /api/state very often: only changes and errors get a line."""
        self.log_in()
        with self.assertLogs("kwesto", "INFO") as logs:
            self.assertEqual(self.request("/api/state")[0], 200)
            self.assertEqual(self.request("/api/widget")[0], 200)
            self.request("/api/news/seen", {})
        self.assertEqual(len(logs.output), 1)
        self.assertIn("POST '/api/news/seen'", logs.output[0])

    def test_9_course_preview_is_limited(self):
        """Each preview makes the server fetch a page elsewhere: a few per account, only on web ports."""
        self.log_in()
        courses.RECENT_PREVIEWS.clear()
        original = courses.fetch
        courses.fetch = lambda url: ('<html><a href="/c/1">One</a><a href="/c/2">Two</a></html>', url)
        try:
            for _ in range(courses.PREVIEW_LIMIT):
                self.assertEqual(self.request("/api/course/preview", {"url": "https://learn.example.org/c"})[0], 200)
            status, body, _ = self.request("/api/course/preview", {"url": "https://learn.example.org/c"})
        finally:
            courses.fetch = original
            courses.RECENT_PREVIEWS.clear()
        self.assertEqual(json.loads(body), {"error": "error.course_too_many", "params": {"minutes": 10}})
        self.assertEqual(status, 400)
        for url in ("http://learn.example.org:22/c", "https://learn.example.org:8443/c", "http://learn.example.org:abc/"):
            with self.assertRaises(server.game.GameError, msg=url) as e:
                courses.fetch(url)   # refused before any network
            self.assertEqual(e.exception.key, "error.course_bad_url")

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

    def test_9_slow_course_page_blocks_nobody(self):
        """The course preview fetches someone else's page, which may take seconds: never inside the
        database lock (network faked; the fake looks whether the lock is free meanwhile)."""
        self.log_in()
        seen = {}

        def fake_fetch(url):
            seen["lock_free"] = server.LOCK.acquire(blocking=False)
            if seen["lock_free"]:
                server.LOCK.release()
            return '<html><a href="/c/1">One</a><a href="/c/2">Two</a></html>', url
        original = courses.fetch
        courses.fetch = fake_fetch
        try:
            status, body, _ = self.request("/api/course/preview", {"url": "https://learn.example.org/c"})
        finally:
            courses.fetch = original
        self.assertEqual((status, len(json.loads(body)["lessons"])), (200, 2))
        self.assertTrue(seen["lock_free"])

    def test_9_big_import_needs_a_signed_cookie_first(self):
        """5 MB announced, nothing sent, a made-up cookie: refused at once, without waiting for the body.
        Otherwise a visitor without login could make the server hold many big requests."""
        bad = socket.create_connection(self.httpd.server_address, timeout=3)
        bad.sendall(("POST /api/import HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                     "Cookie: kw_session=1.key.9999999999.forged\r\nContent-Length: 5000000\r\n\r\n").encode())
        try:
            self.assertIn(b" 401 ", bad.recv(200))   # a timeout here would mean: the server waits for the body
        finally:
            bad.close()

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

    def test_9_communication_guards(self):
        self.log_in()
        # A foreign page may not send requests with the user's cookie (CSRF) ...
        status, body, _ = self.request("/api/quests", {"title": "x", "kind": "todo"},
                                       {"Origin": "https://evil.example"})
        self.assertEqual((status, json.loads(body)["error"]), (403, "error.foreign_origin"))
        # ... the app's own page may.
        self.assertEqual(self.request("/api/quests", {"title": "Own", "kind": "todo"},
                                      {"Origin": self.url})[0], 200)
        # Game data is never cached, NaN/Infinity and endless ids are refused.
        self.assertEqual(self.request("/api/state")[2]["Cache-Control"], "no-store")
        req = urllib.request.Request(self.url + "/api/rewards", data=b'{"title": "a", "price": Infinity}',
                                     headers={"Content-Type": "application/json", "Cookie": self.cookie})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 400)
        e.exception.close()
        self.assertEqual(self.request("/api/quests/" + "9" * 30 + "/check", {})[0], 404)
        # Only JSON itself, not a type that merely mentions it; a charset is fine.
        for kind, status in (("text/plain; application/json", 415), ("Application/JSON; charset=utf-8", 200)):
            req = urllib.request.Request(self.url + "/api/news/seen", data=b"{}",
                                         headers={"Content-Type": kind, "Cookie": self.cookie})
            try:
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, status, kind)
            except urllib.error.HTTPError as e:
                with e:
                    self.assertEqual(e.code, status, kind)

    def test_session_key_is_private(self):
        self.assertEqual((Path(FOLDER) / "session_key").stat().st_mode & 0o777, 0o600)

    def test_9_logging(self):
        type(self).cookie = None
        old_delay, server.LOGIN_DELAY_SECONDS = server.LOGIN_DELAY_SECONDS, 0
        try:
            with self.assertLogs("kwesto", "INFO") as logs:
                # A name with a line break must not create a second, made-up log line.
                self.request("/api/login", {"name": "eve\n2026-01-01 INFO login: 'admin'", "password": "x"},
                             {"X-Forwarded-For": "203.0.113.9"})
                self.log_in()
        finally:
            server.LOGIN_DELAY_SECONDS = old_delay
            limits.FAILED_LOGINS.clear()
        text = "\n".join(logs.output)
        self.assertIn("login failed: \"eve\\n2026", text)   # the line break is shown as \n ...
        self.assertTrue(all("\n" not in line for line in logs.output))   # ... and never really done
        self.assertIn("login: 'admin'", text)
        self.assertNotIn("203.0.113.9", text)   # X-Forwarded-For only counts with KW_TRUST_PROXY=1
        self.assertNotIn("test", text.replace("test_", ""))   # never the password

    def test_9_logging_behind_proxy(self):
        server.TRUST_PROXY = True
        type(self).cookie = None   # a refused read is logged (a successful one is not)
        try:
            with self.assertLogs("kwesto", "INFO") as logs:   # "1.2.3.4" made up by the client, the last one by our proxy
                self.request("/api/state", headers={"X-Forwarded-For": "1.2.3.4, 198.51.100.7"})
        finally:
            server.TRUST_PROXY = False
        self.assertIn("ip=198.51.100.0/24", logs.output[-1])

    def test_9_stats_hold_no_other_players(self):
        # The leaderboard is gone (v0.12): the statistics are the player's own numbers only.
        self.log_in()
        status, body, _ = self.request("/api/stats")
        self.assertEqual(status, 200)
        self.assertNotIn("leaderboard", json.loads(body))

    def test_6_json_only(self):
        req = urllib.request.Request(self.url + "/api/login", data=b"password=test")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 415)
        e.exception.close()


if __name__ == "__main__":
    unittest.main()
