"""Tests for the web server: static files, headers, compression, the log and held-up requests.
Run with:  python3 -m unittest discover tests
"""
import gzip
import http.client
import json
import os
import socket
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from server_base import ServerCase, courses, limits, server  # sets the path to app/ and the test data folder first


class TestServerStatic(ServerCase):
    """Static files, headers, compression, the log, and requests that try to hold the server up."""
    def test_1_security_headers_everywhere(self):
        for path in ("/", "/app.js", "/api/state"):   # page, file and API error alike
            headers = self.request(path)[2]
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertEqual(headers["X-Frame-Options"], "DENY")

    def test_1_every_answer_says_it_is_kwestos(self):
        """The page, its service worker and the app tell by X-Kwesto an answer from a proxy's error page."""
        for path in ("/", "/app.js", "/api/state", "/api/nothing", "/nothing", "/health"):
            self.assertEqual(self.request(path)[2]["X-Kwesto"], "1", path)
        connection = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1])
        self.addCleanup(connection.close)
        connection.request("DELETE", "/")   # refused by http.server itself, before our code
        answer = connection.getresponse()
        self.assertEqual((answer.status, answer.getheader("X-Kwesto")), (501, "1"))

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

    def test_5_no_way_out_of_static(self):
        """The address is sent as it is (urllib might tidy it up first), in every spelling of "one folder up"."""
        for path in ("/../server.py", "/icons/../../server.py", "/%2e%2e/server.py", "/..%2fserver.py",
                     "/..\\server.py", "//etc/passwd", "/" + str(server.STATIC / "app.js"), "/icons", "/icons/",
                     "/app.js%00", "/" + "a" * 5000):
            connection = http.client.HTTPConnection(*self.httpd.server_address)
            try:
                connection.request("GET", path)
                answer = connection.getresponse()
                self.assertEqual((answer.status, answer.read()), (404, b"Not found"), path)
            finally:
                connection.close()

    def test_5_links_out_of_static_are_not_listed(self):
        with tempfile.TemporaryDirectory() as folder:
            outside, static = Path(folder).resolve() / "secret.txt", Path(folder).resolve() / "static"
            outside.write_text("secret")
            (static / "icons").mkdir(parents=True)
            (static / "icons" / "a.png").write_bytes(b"x")
            (static / "out.txt").symlink_to(outside)
            with mock.patch.object(server, "STATIC", static):
                self.assertEqual(server.static_files(), {"/icons/a.png": static / "icons" / "a.png"})

    def test_5_file_deleted_while_running(self):
        with mock.patch.dict(server.STATIC_FILES, {"/gone.js": server.STATIC / "gone.js"}):
            self.assertEqual(self.request("/gone.js")[0], 404)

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

    def test_9_broken_request_line_gets_an_answer(self):
        """Scanners send such lines all day. There is no address yet then: one short line in the log, no traceback."""
        for line in (b"GET / x HTTP/1.1 y\r\n\r\n", b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n"):
            bad = socket.create_connection(self.httpd.server_address, timeout=3)
            try:
                with self.assertLogs("kwesto", "INFO") as logs:
                    bad.sendall(line)
                    self.assertRegex(bad.recv(200), rb"^HTTP/1\.\d 4\d\d ")
                self.assertEqual(len(logs.output), 1)
                self.assertIn("bad request from", logs.output[0])
            finally:
                bad.close()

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

    def test_6_json_only(self):
        req = urllib.request.Request(self.url + "/api/login", data=b"password=test")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 415)
        e.exception.close()


if __name__ == "__main__":
    unittest.main()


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
