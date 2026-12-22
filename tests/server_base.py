"""What the server tests share: the server module with a data folder of its own, a small HTTP client,
and the start/stop of the server in the background. Not a test file itself (the name doesn't start
with test_), the test_server*.py files import it. Like game_base.py for the game tests.

The three files share one server module and so one database: each class logs in for itself, and
unittest runs a class's tests by name (test_1_… before test_2_…), which the tests rely on.
"""
import atexit
import json
import logging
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
os.environ.update(KW_DATA=FOLDER, KW_PASSWORD="test", KW_HA_TOKEN="haTest-0123456789-abcdefghijklmnop", KW_COOKIE_SECURE="0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import server  # noqa: E402
import limits  # noqa: E402,F401  (for the test files)
import config  # noqa: E402,F401
import courses  # noqa: E402,F401

server.log.setLevel(logging.CRITICAL)   # quiet test output; assertLogs switches it on where needed
server.LOGIN_DELAY_SECONDS = 0           # no wait after a wrong password: keeps the tests fast
ADMIN = {"admin_password": "test"}       # an admin's changes to accounts ask for the admin's password
atexit.register(server.DB.close)         # the server's one connection lives as long as the test run


class QuietServer(ThreadingHTTPServer):
    """Some tests hang up in the middle of a request on purpose. The server's answer then finds nobody,
    which the standard library prints as a traceback: not an error here, so it stays quiet."""
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = QuietServer(("127.0.0.1", 0), server.Handler)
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
