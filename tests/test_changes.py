"""Tests for the version and the news after an update (app/changes.py).
Run with:  python3 -m unittest discover tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import accounts  # noqa: E402
import changes  # noqa: E402
import db as database  # noqa: E402
import prefs  # noqa: E402

VERSIONS = [{"version": v, "date": "2026-12-01", "text": "New\n\n- " + v} for v in ("0.10.0", "0.9.1", "0.9.0")]


class TestChanges(unittest.TestCase):
    def test_versions_compare_as_numbers(self):
        self.assertGreater(changes.number("0.10.0"), changes.number("0.9.1"))   # as text "0.10" < "0.9"
        for broken in ("dev", "", None, "v0.3.0", "1.2", 3):
            self.assertIsNone(changes.number(broken), broken)

    def test_load_sorts_and_survives_a_bad_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "changes.json"
            self.assertEqual(changes.load(path), [])   # no file = "dev", no error
            path.write_text(json.dumps([VERSIONS[2], {"version": "dev", "text": ""}, VERSIONS[0], VERSIONS[1]]))
            self.assertEqual([e["version"] for e in changes.load(path)], ["0.10.0", "0.9.1", "0.9.0"])
            # a broken or missing date keeps the version, only without a date (the app would fail on it)
            path.write_text(json.dumps([{"version": "1.0.0", "date": "<b>x</b>", "text": ""}, {"version": "0.9.0", "text": ""}]))
            self.assertEqual([e["date"] for e in changes.load(path)], ["", ""])
            path.write_text("{not json")
            with self.assertLogs("kwesto", "WARNING"):
                self.assertEqual(changes.load(path), [])

    def test_unseen_shows_every_missed_version(self):
        self.assertEqual([e["version"] for e in changes.unseen("0.9.0", VERSIONS)], ["0.10.0", "0.9.1"])
        self.assertEqual(changes.unseen("0.10.0", VERSIONS), [])

    def test_never_seen_shows_only_the_newest(self):
        for seen in (None, "dev", "garbage"):
            self.assertEqual([e["version"] for e in changes.unseen(seen, VERSIONS)], ["0.10.0"], seen)

    def test_after_going_back_nothing_is_new(self):
        self.assertEqual(changes.unseen("0.11.0", VERSIONS), [])

    def test_without_the_file_there_is_no_news(self):
        self.assertEqual(changes.unseen(None, []), [])


class TestNewsInTheAccount(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")
        self.addCleanup(self.db.close)

    def news(self, uid):
        return [e["version"] for e in accounts.view(accounts.get(self.db, uid))["news"]]

    def test_new_account_starts_on_the_running_version(self):
        with mock.patch.object(changes, "VERSIONS", VERSIONS), mock.patch.object(changes, "CURRENT", "0.10.0"):
            uid = accounts.create(self.db, "neo", "long enough")
            self.assertEqual(self.news(uid), [])
            self.assertEqual(accounts.view(accounts.get(self.db, uid))["version"], "0.10.0")

    def test_closing_the_news_stores_the_running_version(self):
        uid = accounts.create(self.db, "old", "long enough")   # created while on "dev": nothing seen
        with mock.patch.object(changes, "VERSIONS", VERSIONS), mock.patch.object(changes, "CURRENT", "0.10.0"):
            self.assertEqual(self.news(uid), ["0.10.0"])
            prefs.news_seen(self.db, uid)
            self.assertEqual(self.news(uid), [])
        self.assertEqual(accounts.get(self.db, uid)["news_seen"], "0.10.0")

    def test_dev_stores_nothing(self):
        uid = accounts.create(self.db, "dev", "long enough")
        with mock.patch.object(changes, "VERSIONS", []), mock.patch.object(changes, "CURRENT", changes.DEV):
            prefs.news_seen(self.db, uid)
            self.assertEqual(self.news(uid), [])
        self.assertIsNone(accounts.get(self.db, uid)["news_seen"])


if __name__ == "__main__":
    unittest.main()
