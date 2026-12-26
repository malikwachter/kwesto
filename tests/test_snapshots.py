"""Tests for the copies of the database file (snapshots.py). Run with:  python3 -m unittest discover tests"""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import db as database  # noqa: E402
import snapshots  # noqa: E402


class SnapshotBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "kwesto.db"

    def tearDown(self):
        self.tmp.cleanup()

    def make_db(self, version=None):
        """A database as the server leaves it; `version` = which version opened it last (None = before v0.11)."""
        db = database.connect(self.path)
        db.execute("INSERT INTO site (key, value) VALUES ('imprint', 'hello')")
        db.commit()
        if version:
            snapshots.remember_version(db, version)
        db.close()

    def last_version(self):
        db = sqlite3.connect(self.path)
        row = db.execute("SELECT value FROM counters WHERE name = ?", (snapshots.VERSION_COUNTER,)).fetchone()
        db.close()
        return row and row[0]


class BeforeUpgradeTest(SnapshotBase):
    def test_version_value_orders_like_versions(self):
        self.assertLess(snapshots.version_value("0.9.3"), snapshots.version_value("0.10.0"))
        self.assertEqual(snapshots.version_value("0.11.0"), 11_000)
        self.assertIsNone(snapshots.version_value("dev"))

    def test_new_database_gets_no_copy(self):
        self.assertIsNone(snapshots.before_upgrade(self.path, "0.11.0"))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_database_from_before_the_counter_is_copied(self):
        self.make_db()
        copy = snapshots.before_upgrade(self.path, "0.11.0")
        self.assertEqual(copy.name, "pre-upgrade-v0.11.0.db")
        db = sqlite3.connect(copy)
        self.assertEqual(db.execute("SELECT value FROM site").fetchone()[0], "hello")   # a complete copy
        db.close()
        self.assertFalse(copy.with_name(copy.name + ".tmp").exists())

    def test_same_or_older_version_makes_no_copy(self):
        self.make_db("0.11.0")
        self.assertIsNone(snapshots.before_upgrade(self.path, "0.11.0"))
        with self.assertLogs("kwesto", "WARNING"):
            self.assertIsNone(snapshots.before_upgrade(self.path, "0.10.2"))
        self.assertEqual(list(self.folder.glob("pre-upgrade-*")), [])

    def test_newer_version_copies_once(self):
        self.make_db("0.10.0")
        self.assertIsNotNone(snapshots.before_upgrade(self.path, "0.11.0"))
        db = database.connect(self.path)
        snapshots.remember_version(db, "0.11.0")
        db.close()
        self.assertEqual(self.last_version(), 11_000)
        self.assertIsNone(snapshots.before_upgrade(self.path, "0.11.0"))   # the next start: nothing

    def test_dev_writes_nothing(self):
        self.make_db("0.10.0")
        self.assertIsNone(snapshots.before_upgrade(self.path, "dev"))
        db = database.connect(self.path)
        snapshots.remember_version(db, "dev")
        db.close()
        self.assertEqual(self.last_version(), 10_000)   # a later real version still makes its copy

    def test_only_the_newest_three_stay(self):
        self.make_db()
        for version in ["0.9.0", "0.10.0", "0.11.1", "0.12.0"]:
            snapshots.before_upgrade(self.path, version)
            db = database.connect(self.path)
            snapshots.remember_version(db, version)
            db.close()
        names = sorted(f.name for f in self.folder.glob("pre-upgrade-*"))
        self.assertEqual(names, ["pre-upgrade-v0.10.0.db", "pre-upgrade-v0.11.1.db", "pre-upgrade-v0.12.0.db"])   # 0.9 is the oldest, not 0.10


class NightlyTest(SnapshotBase):
    def test_copy_once_a_day_from_three(self):
        self.make_db()
        self.assertIsNone(snapshots.nightly(self.path, datetime(2026, 12, 21, 2, 59)))
        copy = snapshots.nightly(self.path, datetime(2026, 12, 21, 3, 0))
        self.assertEqual(copy, self.folder / "backups" / "kwesto-2026-12-21.db")
        self.assertIsNone(snapshots.nightly(self.path, datetime(2026, 12, 21, 23, 0)))   # already there
        self.assertEqual(copy.stat().st_mode & 0o777, 0o600)
        self.assertEqual(copy.parent.stat().st_mode & 0o777, 0o700)

    def test_copy_sees_changes_still_in_the_wal(self):
        db = database.connect(self.path)   # stays open, like the server's connection: changes sit in kwesto.db-wal
        db.execute("INSERT INTO site (key, value) VALUES ('privacy', 'fresh')")
        db.commit()
        copy = snapshots.nightly(self.path, datetime(2026, 12, 21, 4, 0))
        db.close()
        check = sqlite3.connect(copy)
        self.assertEqual(check.execute("SELECT value FROM site WHERE key = 'privacy'").fetchone()[0], "fresh")
        check.close()

    def test_only_the_newest_seven_stay(self):
        self.make_db()
        for day in range(1, 10):
            snapshots.nightly(self.path, datetime(2026, 12, day, 3, 0))
        names = sorted(f.name for f in (self.folder / "backups").iterdir())
        self.assertEqual(names, [f"kwesto-2026-12-{day:02d}.db" for day in range(3, 10)])

    def test_a_copy_from_a_clock_that_ran_ahead_takes_no_place(self):
        """It said it was the newest one for weeks, and a real copy had to go for it."""
        self.make_db()
        snapshots.nightly(self.path, datetime(2027, 1, 20, 3, 0))
        for day in range(1, 10):
            snapshots.nightly(self.path, datetime(2026, 12, day, 3, 0))
        names = sorted(f.name for f in (self.folder / "backups").iterdir())
        self.assertEqual(names, [f"kwesto-2026-12-{day:02d}.db" for day in range(3, 10)] + ["kwesto-2027-01-20.db"])

    def test_a_cut_off_copy_goes_with_the_next_prune(self):
        """A .tmp file of a copy that was cut off has another date than the next copy: it stayed for good."""
        self.make_db()
        (self.folder / "backups").mkdir()
        left = self.folder / "backups" / "kwesto-2026-12-01.db.tmp"
        left.write_text("half")
        snapshots.nightly(self.path, datetime(2026, 12, 2, 3, 0))
        self.assertFalse(left.exists())


class FailedCopyTest(SnapshotBase):
    def test_no_copy_no_start_with_one_clear_line(self):
        """Before an upgrade a copy that can't be written (full disk, read-only folder) stops the start
        on purpose, but with a message that says why and what to do, not a bare traceback."""
        self.make_db()
        with mock.patch.object(snapshots, "copy_into", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(SystemExit) as e:
                snapshots.before_upgrade(self.path, "0.11.0")
        self.assertIn("No space left on device", str(e.exception.code))
        self.assertIn("pre-upgrade-v0.11.0.db", str(e.exception.code))

if __name__ == "__main__":
    unittest.main()
