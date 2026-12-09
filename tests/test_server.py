"""Tests for the web server: starts it in the background and talks to it like a browser.
Run with:  python3 -m unittest discover tests
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

FOLDER = tempfile.mkdtemp()
os.environ.update(KW_DATA=FOLDER, KW_PASSWORD="test", KW_HA_TOKEN="haTest", KW_COOKIE_SECURE="0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import server  # noqa: E402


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

    def log_in(self):
        status, _, headers = self.request("/api/login", {"password": "test"})
        self.assertEqual(status, 200)
        type(self).cookie = headers["Set-Cookie"].split(";")[0]

    def test_1_locked_without_login(self):
        status, body, _ = self.request("/api/state")
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"], "error.login_required")

    def test_2_flow(self):
        self.log_in()
        status, body, _ = self.request("/api/quests", {"title": "Brush teeth", "kind": "daily", "weight": 2})
        self.assertEqual(status, 200, body)
        qid = json.loads(body)["id"]
        self.assertEqual(self.request(f"/api/quests/{qid}/check", {})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual(state["player"]["xp"], 20)
        self.assertEqual(self.request("/api/close-day", {})[0], 200)
        battle = json.loads(self.request("/api/battle")[1])["battle"]
        self.assertEqual(battle["turns_left"], 1)
        status, body, _ = self.request("/api/battle/turn", {"action": "attack", "quality": 1})
        self.assertTrue(json.loads(body)["over"], body)

    def test_3_errors_are_keys(self):
        self.log_in()
        status, body, _ = self.request("/api/quests", {"title": "", "kind": "todo"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "error.title_missing")
        body = json.loads(self.request("/api/rhythm", {"expression": "* *"})[1])
        self.assertEqual((body["valid"], body["error"]), (False, "rhythm.three_fields"))

    def test_4_home_assistant(self):
        ha = {"Authorization": "Bearer haTest"}
        self.assertEqual(self.request("/api/ha/status", headers={"Authorization": "Bearer wrong"})[0], 401)
        status, body, _ = self.request("/api/ha/quest", {"title": "Hang up laundry", "kind": "todo"}, ha)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.request("/api/ha/complete", {"title": "hang up LAUNDRY"}, ha)[0], 200)
        status, body, _ = self.request("/api/ha/status", headers=ha)
        self.assertIn("streak", json.loads(body))

    def test_5_files(self):
        for path, content_type in [("/", "text/html"), ("/app.js", "javascript"), ("/i18n.js", "javascript"),
                                   ("/manifest.webmanifest", "manifest"), ("/icons/icon-192.png", "image/png"),
                                   ("/health", "text/plain")]:
            status, _, headers = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertIn(content_type, headers["Content-Type"], path)
        _, body, _ = self.request("/../server.py")
        self.assertNotIn(b"import", body)   # no access outside of static/

    def test_6_json_only(self):
        req = urllib.request.Request(self.url + "/api/login", data=b"password=test")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 415)
        e.exception.close()


if __name__ == "__main__":
    unittest.main()
