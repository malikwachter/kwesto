"""Tests for what happens when something fails around the game: a full disk, a server that dies or is stopped, a
connection that breaks. Run with:  python3 -m unittest discover tests
"""
import json
import os
import signal
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from server_base import ADMIN, ServerCase, server  # sets the path to app/ and the test data folder first

import once
import snapshots

APP = Path(server.__file__).parent
STATIC = APP / "static"


def full_disk():
    error = sqlite3.OperationalError("database or disk is full")
    error.sqlite_errorcode = sqlite3.SQLITE_FULL
    return error


class TroubleTest(ServerCase):
    @classmethod
    def setUpClass(cls):
        """A player of its own: the other server tests share the admin's game and move its clock."""
        super().setUpClass()
        case = cls()
        case.log_in()
        status, body, _ = case.request("/api/accounts", {"name": "trouble", "password": "secret123", "role": "user"} | ADMIN)
        case.assertEqual(status, 200, body)

    def setUp(self):
        self.log_in("trouble", "secret123")
        self.addCleanup(snapshots.TROUBLE.update, save=None)

    def send(self, path, data=None, sent=None):
        status, body, _ = self.request(path, data, {once.HEADER: sent} if sent else None)
        return status, json.loads(body)

    def habit(self):
        return self.send("/api/quests", {"title": "Drink water", "kind": "habit", "weight": 1})[1]["id"]

    def taps(self, habit):
        return next(q["taps"] for q in self.send("/api/state")[1]["quests"] if q["id"] == habit)

    def test_a_full_disk(self):
        """Nothing can be saved, and the player is told so, but the page can still be read. /health says it, too."""
        habit = self.habit()
        with mock.patch.object(server.outages, "beat", side_effect=lambda *a, **k: (_ for _ in ()).throw(full_disk())):
            for path in ("/api/state", "/api/stats", "/api/week", "/api/widget", "/api/battle"):
                self.assertEqual(self.request(path)[0], 200, path)
            status, answer = self.send(f"/api/quests/{habit}/tap", {})
            self.assertEqual((status, answer["error"]), (500, "error.disk_full"))
            self.assertEqual(self.request("/health")[0], 503)
        self.assertEqual(self.request("/health")[0], 200)   # there is room again: at once, not at the next heartbeat
        self.assertIsNone(snapshots.TROUBLE["save"])
        self.assertEqual(self.taps(habit), 0)

    def test_other_errors_are_no_full_disk(self):
        self.assertIsNone(snapshots.cant_save(sqlite3.OperationalError("no such table: quest")))
        self.assertIsNone(snapshots.cant_save(ValueError()))
        with mock.patch.object(server.outages, "beat", side_effect=sqlite3.OperationalError("no such table")):
            self.assertEqual(self.send("/api/state")[1]["error"], "error.internal")

    def test_the_server_dies_before_the_answer_is_noted(self):
        """The tap is saved, its answer isn't: sent again it must not count twice."""
        habit = self.habit()
        with mock.patch.object(once, "json", mock.Mock(dumps=mock.Mock(side_effect=RuntimeError("killed")))):
            self.request(f"/api/quests/{habit}/tap", {}, {once.HEADER: "k" * 32})
        self.assertEqual(self.taps(habit), 1)
        status, answer = self.send(f"/api/quests/{habit}/tap", {}, "k" * 32)
        self.assertEqual((status, answer["error"]), (400, "error.counted_already"))
        self.assertEqual(self.taps(habit), 1)

    def test_the_answer_cant_be_noted(self):
        """The disk is full right after the action was saved: it counted, so it is answered like always."""
        habit = self.habit()
        server.DB.execute("CREATE TEMP TRIGGER full BEFORE UPDATE ON answers BEGIN SELECT RAISE(ABORT, 'disk is full'); END")
        self.addCleanup(server.DB.execute, "DROP TRIGGER IF EXISTS full")
        self.assertEqual(self.send(f"/api/quests/{habit}/tap", {}, "m" * 32)[0], 200)
        self.assertEqual(self.taps(habit), 1)

    def test_a_broken_connection_is_no_error(self):
        """The player's phone loses its network: one line in the log, no traceback."""
        with self.assertLogs("kwesto", "INFO") as logged:
            for _ in range(3):   # whether the answer still finds someone is a matter of luck
                c = socket.create_connection(self.httpd.server_address)
                c.sendall(f"GET /api/state HTTP/1.1\r\nHost: x\r\nCookie: {self.cookie}\r\n\r\n".encode())
                c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))   # close() cuts it off at once
                c.close()
            for _ in range(50):
                if any("the connection broke" in line for line in logged.output):
                    break
                time.sleep(.05)
        self.assertIn("the connection broke on GET", "\n".join(logged.output))
        self.assertNotIn("internal error", "\n".join(logged.output))


class StopTest(unittest.TestCase):
    def test_stopping_the_server(self):
        """podman stop sends SIGTERM: it ends at once and in order. The start with an empty folder says so: with players
        it means that their data isn't there."""
        with tempfile.TemporaryDirectory() as folder:
            env = os.environ | {"KW_DATA": folder, "KW_PASSWORD": "test", "KW_PORT": "0", "PYTHONUNBUFFERED": "1"}
            process = subprocess.Popen([sys.executable, str(APP / "server.py")], env=env, text=True,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.addCleanup(process.kill)
            lines = []
            for line in process.stdout:
                lines.append(line)
                if "is running" in line:
                    break
            process.send_signal(signal.SIGTERM)
            rest = process.communicate(timeout=10)[0]
            self.assertEqual(process.returncode, 0, rest)
            self.assertIn("made a new and empty one", "".join(lines))
            self.assertIn("Kwesto stopped", rest)


class PageTest(unittest.TestCase):
    def test_page_and_service_worker_use_the_same_words(self):
        core, sw = ((STATIC / name).read_text(encoding="utf-8") for name in ("core.js", "sw.js"))
        for word in ("X-Kwesto-Wait", "X-Kwesto-Stored"):
            self.assertIn(f'"{word}"', core)
            self.assertIn(f'"{word}"', sw)
        for name in ("const fromKwesto", "const noServer"):
            rule = core[core.index(name):core.index(";\n", core.index(name))]
            self.assertIn(rule, sw)


if __name__ == "__main__":
    unittest.main()
