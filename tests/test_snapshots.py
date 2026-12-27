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
import outages  # noqa: E402
import snapshots  # noqa: E402


class SnapshotBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.path = self.folder / "kwesto.db"

        snapshots.TROUBLE.update(damaged=None, copy=None)

    def tearDown(self):
        self.tmp.cleanup()
        snapshots.TROUBLE.update(damaged=None, copy=None)

    def break_db(self):
        """Overwrites a piece in the middle of the file, like a dying disk. The first page (the list of tables) stays."""
        db = sqlite3.connect(self.path)
        db.executemany("INSERT INTO site (key, value) VALUES (?, ?)", [(f"text {n}", "x" * 500) for n in range(200)])
        db.commit()
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        page = db.execute("SELECT rootpage FROM sqlite_master WHERE name = 'site'").fetchone()[0]
        size = db.execute("PRAGMA page_size").fetchone()[0]
        db.close()
        with open(self.path, "r+b") as f:
            f.seek((page - 1) * size)
            f.write(b"\xff" * size)

    def copies(self):
        return sorted(f.name for f in (self.folder / "backups").iterdir())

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

    def test_a_copy_from_a_jump_does_not_stand_in_for_its_day(self):
        self.make_db()
        snapshots.nightly(self.path, datetime(2026, 12, 8, 3, 0))
        snapshots.nightly(self.path, datetime(2026, 12, 13, 3, 0))   # the clock is five days ahead …
        snapshots.set_aside(self.path, datetime(2026, 12, 8, 9, 0))   # … and right again
        names = lambda: sorted(f.name for f in (self.folder / "backups").iterdir())
        aside = "kwesto-2026-12-13.db" + snapshots.AHEAD
        self.assertEqual(names(), ["kwesto-2026-12-08.db", aside])
        self.assertIsNotNone(snapshots.nightly(self.path, datetime(2026, 12, 13, 3, 0)))   # the real 13th gets its own
        self.assertIn(aside, names())   # nothing is lost at once: perhaps the clock is wrong now
        snapshots.nightly(self.path, datetime(2026, 12, 20, 3, 0))
        self.assertIn(aside, names())
        snapshots.nightly(self.path, datetime(2026, 12, 21, 3, 0))
        self.assertNotIn(aside, names())

    def test_the_heartbeat_sets_it_aside(self):
        self.make_db()
        db, now = database.connect(self.path), int(datetime(2026, 12, 8, 3, 30).timestamp())
        outages.beat(db, now)
        outages.beat(db, now + 5 * 86400)
        snapshots.nightly(self.path, datetime(2026, 12, 13, 3, 30))
        outages.beat(db, now + 600)
        db.close()
        self.assertIsNone(snapshots.last_copy(self.path, datetime(2026, 12, 20)))

    def test_a_cut_off_copy_goes_with_the_next_prune(self):
        """A .tmp file of a copy that was cut off has another date than the next copy: it stayed for good."""
        self.make_db()
        (self.folder / "backups").mkdir()
        left = self.folder / "backups" / "kwesto-2026-12-01.db.tmp"
        left.write_text("half")
        snapshots.nightly(self.path, datetime(2026, 12, 2, 3, 0))
        self.assertFalse(left.exists())


class DamageTest(SnapshotBase):
    def test_a_sound_database_is_sound(self):
        self.make_db()
        self.assertIsNone(snapshots.damage(self.path))
        self.assertTrue(snapshots.readable(self.path))
        db = sqlite3.connect(self.path)   # an older row that doesn't keep a rule is no damage
        db.execute("CREATE TABLE old (a INTEGER)")
        db.execute("INSERT INTO old VALUES (NULL)")
        db.execute("PRAGMA writable_schema = ON")
        db.execute("UPDATE sqlite_master SET sql = 'CREATE TABLE old (a INTEGER NOT NULL)' WHERE name = 'old'")
        db.commit()
        db.close()
        db = sqlite3.connect(self.path)
        self.assertIn("NULL value in", db.execute("PRAGMA integrity_check").fetchone()[0])
        db.close()
        self.assertIsNone(snapshots.damage(self.path))

    def test_a_damaged_database_keeps_its_good_copies(self):
        """The nightly copies went on, and after a week no good one was left."""
        self.make_db()
        for day in range(1, 8):
            snapshots.nightly(self.path, datetime(2026, 12, day, 3, 0))
        good = self.copies()
        self.break_db()
        with self.assertLogs("kwesto", "ERROR") as log:
            for day in range(8, 20):
                self.assertIsNone(snapshots.nightly(self.path, datetime(2026, 12, day, 3, 0)))
        self.assertEqual(self.copies(), good)
        self.assertEqual(len(log.output), 1)   # said once, not every hour
        self.assertEqual(snapshots.report(self.path), {"copy": "2026-12-07", "failed": None, "damaged": True})

    def test_no_upgrade_of_a_damaged_database(self):
        self.make_db("0.10.0")
        snapshots.nightly(self.path, datetime(2026, 12, 7, 3, 0))
        self.break_db()
        with self.assertRaises(SystemExit) as e:
            snapshots.before_upgrade(self.path, "0.11.0")
        self.assertIn("backups/kwesto-2026-12-07.db", str(e.exception.code))   # says which copy to take
        self.assertFalse((self.folder / "pre-upgrade-v0.11.0.db").exists())

    def test_a_file_that_is_no_database(self):
        self.path.write_bytes(b"hello " * 2000)
        with self.assertRaises(sqlite3.DatabaseError) as e:
            database.connect(self.path)
        self.assertTrue(snapshots.corrupt(e.exception))   # server.py ends with one message then
        self.assertIsNotNone(snapshots.damage(self.path))
        self.assertIn("no nightly copy", snapshots.damaged_text(self.path, e.exception))

    def test_a_database_that_is_gone_is_not_readable(self):
        with self.assertLogs("kwesto", "ERROR"):
            self.assertFalse(snapshots.readable(self.path))
        self.assertFalse(self.path.exists())   # looking doesn't make an empty one
        self.assertIsNone(snapshots.TROUBLE["damaged"])


class FailedCopyTest(SnapshotBase):
    def test_the_admin_sees_a_failed_copy_until_one_succeeds(self):
        self.make_db()
        snapshots.nightly(self.path, datetime(2026, 12, 1, 3, 0))
        left = self.folder / "backups" / "kwesto-2026-12-01.db.tmp"
        left.write_text("half")
        with mock.patch.object(snapshots.os, "replace", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(OSError):
                snapshots.nightly(self.path, datetime(2026, 12, 2, 3, 0))
        self.assertEqual(self.copies(), ["kwesto-2026-12-01.db"])   # no halves left on a full disk
        self.assertEqual(snapshots.report(self.path), {"copy": "2026-12-01", "failed": "full", "damaged": False})
        snapshots.nightly(self.path, datetime(2026, 12, 2, 4, 0))
        self.assertEqual(snapshots.report(self.path), {"copy": "2026-12-02", "failed": None, "damaged": False})

    def test_why_a_copy_failed(self):
        for error, key in ((OSError(28, "full"), "full"), (PermissionError(13, "no"), "rights"), (OSError(30, "read-only"), "rights"),
                           (OSError(5, "I/O"), "other"), (sqlite3.OperationalError("?"), "other")):
            self.assertEqual(snapshots.reason(error), key)
        full = sqlite3.OperationalError("database or disk is full")
        full.sqlite_errorcode = sqlite3.SQLITE_FULL
        self.assertEqual((snapshots.reason(full), snapshots.corrupt(full)), ("full", False))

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
