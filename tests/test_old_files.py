"""Old databases and old backup files keep loading. Run with:  python3 -m unittest discover tests

The files in tests/fixtures/ were written by the released versions themselves (tools/old_files.py
played three weeks on each tag's own code), so they hold what those versions really stored, not
today's export with fields taken out. Each test brings one of them up to today and plays on.
A new FORMAT or a new release with a schema change gets its own file there (see tools/old_files.py).
"""
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import accounts  # noqa: E402
import backup  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
KEY = b"this server's secret"   # not the key that signed the files: they come from another server
TITLES = {"Brush teeth", "Workout", "Water the plants", "Tax return"}   # in every fixture


def old_databases():
    return sorted(FIXTURES.glob("db-v*.sql"))


def old_exports():
    return sorted(FIXTURES.glob("export-format*.json")) + sorted(FIXTURES.glob("kwesto-*-auto.json"))


def shape(db):
    """Every table with its columns, as sets: an upgraded database must have what a new one has."""
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {t: set(database.columns(db, t)) for t in tables if not t.startswith("sqlite_")}


def look_at_statistics(test, db, uid, now):
    """The statistics read everything ever stored, so every old game has to open there: it was played for three weeks."""
    page = game.stats(db, uid, now)
    test.assertGreater(sum(page["activity"]["stars"]), 0)
    test.assertGreater(page["battles"]["dealt"], 0)
    test.assertGreater(page["battles"]["best_hit"], 0)
    test.assertEqual(len(page["activity"]["cuts"]), int(now.year) - int(page["activity"]["first"][:4]) + 1)
    test.assertTrue(any(r is not None for r in page["journey"]["rates"]))
    test.assertIsNotNone(page["records"]["day"])
    for q in page["quests"]["dailies"] + page["quests"]["habits"]["good"]:
        test.assertEqual(game.quest_history(db, uid, now, q["id"])["title"], q["title"])
    test.assertTrue(any(q["rate"] is not None for q in page["quests"]["dailies"]))


def look_at_the_fence(test, db, uid):
    """The series of the v0.15.0 files: its links point at each other by id, and an import gives new ids."""
    def one(sql, *values):
        return db.execute(sql, values).fetchone()
    fence = one("SELECT * FROM quests WHERE user_id = ? AND title = 'Fence' AND kind = 'project'", uid)
    second = one("SELECT * FROM quests WHERE user_id = ? AND title = 'Fence 2' AND kind = 'project'", uid)
    test.assertEqual((second["follows_id"], fence["went_well"], fence["next_time"]), (fence["id"], "Dry weather", "Buy more paint"))
    works = [one("SELECT * FROM quests WHERE kind = 'daily' AND project_id = ?", q["id"]) for q in (fence, second)]
    test.assertEqual(works[1]["streak_from"], works[0]["id"])
    task = one("SELECT s.name, s.project_id FROM quests q JOIN sections s ON s.id = q.section_id WHERE q.project_id = ?", fence["id"])
    test.assertEqual(tuple(task), ("Front", fence["id"]))
    test.assertEqual(one("SELECT project_id FROM ideas WHERE user_id = ? AND title = 'A gate'", uid)[0], second["id"])
    test.assertEqual(one("SELECT i.title FROM quests q JOIN ideas i ON i.id = q.idea_id WHERE q.user_id = ? AND q.title = 'Fix the lamp'", uid)[0], "Fix the lamp")
    test.assertTrue(one("SELECT working FROM quests WHERE user_id = ? AND title = 'Sow herbs'", uid)[0])


def look_at_the_outage_days(test, db, uid):
    """The outage days of the v0.16.0 files: the 18th the server was off (1), the 21st the admin marked (2). The 14th is
    the player's own pause. And a project that was deleted after its day was closed, which costs in the next battle."""
    days = {r["day"]: r["outage"] for r in db.execute("SELECT day, outage FROM pauses WHERE user_id = ?", (uid,))}
    test.assertEqual(days, {"2026-03-14": 0, "2026-03-18": 1, "2026-03-21": 2})
    test.assertEqual([game.is_outage(db, uid, day) for day in sorted(days)], [False, True, True])
    shed = db.execute("SELECT gone_late, deleted_from FROM quests WHERE user_id = ? AND title = 'Shed'", (uid,)).fetchone()
    test.assertEqual(tuple(shed), (1, "2026-03-16"))


class TestOldDatabases(unittest.TestCase):
    """A database of an old version, opened by today's server (connect runs upgrade)."""

    def setUp(self):
        game.rng.seed(1)
        self.folder = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.folder.cleanup()

    def restore(self, dump):
        path = Path(self.folder.name) / f"{dump.stem}.db"
        old = sqlite3.connect(path)
        old.executescript(dump.read_text())
        old.close()
        return path

    def test_there_are_old_databases(self):
        self.assertGreaterEqual(len(old_databases()), 5)

    def test_every_old_database_gets_todays_tables_and_columns(self):
        fresh = database.connect(":memory:")
        expected = shape(fresh)
        fresh.close()
        for dump in old_databases():
            with self.subTest(dump.name):
                db = database.connect(self.restore(dump))
                got = shape(db)
                for table, cols in expected.items():
                    self.assertIn(table, got)
                    self.assertEqual(cols - got[table], set(), f"{table} lacks columns")
                # projects need the rebuilt CHECK of the quests table
                sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'quests'").fetchone()["sql"]
                self.assertIn("'project'", sql)
                db.close()

    def test_old_rows_stay_and_the_game_goes_on(self):
        for dump in old_databases():
            with self.subTest(dump.name):
                path = self.restore(dump)
                raw = sqlite3.connect(path)
                done = raw.execute("SELECT count(*) FROM completions").fetchone()[0]
                last = raw.execute("SELECT max(day) FROM days").fetchone()[0]
                raw.close()
                db = database.connect(path)
                if not db.execute("SELECT 1 FROM accounts").fetchone():
                    # v0.1.0 had one player and no accounts: the first account made gets that game
                    self.assertEqual(accounts.create(db, "admin", "secret123", "admin"), 1)
                titles = {r["title"] for r in db.execute("SELECT title FROM quests WHERE user_id = 1")}
                self.assertLessEqual(TITLES, titles)
                self.assertEqual(db.execute("SELECT count(*) FROM completions").fetchone()[0], done)
                # three days later: catch up, show the page, add and tick a quest
                now = datetime.combine(date.fromisoformat(last), datetime.min.time()) + timedelta(days=3, hours=9)
                game.settle(db, 1, now)
                view = game.state(db, 1, now)
                self.assertTrue(view["quests"])
                look_at_statistics(self, db, 1, now)
                new = game.add_quest(db, 1, now, "Read a chapter", "todo")
                game.check_quest(db, 1, now, new)
                project = game.add_quest(db, 1, now, "Move house", "project")
                game.add_quest(db, 1, now, "Pack boxes", "todo", project_id=project)
                game.settle(db, 1, now + timedelta(days=1))
                db.close()

    def test_a_series_with_section_and_ideas_stays(self):
        db = database.connect(self.restore(FIXTURES / "db-v0.15.0.sql"))
        look_at_the_fence(self, db, 1)
        db.close()

    def test_outage_days_and_a_late_delete_stay(self):
        db = database.connect(self.restore(FIXTURES / "db-v0.16.0.sql"))
        look_at_the_outage_days(self, db, 1)
        self.assertEqual(db.execute("SELECT count(*) FROM outages").fetchone()[0], 1)   # the server's own gap
        # Nobody had seen the window that tells the outage days yet: the page still gets it.
        now = datetime(2026, 3, 22, 11)
        game.settle(db, 1, now)
        news = game.state(db, 1, now)["outage_news"]
        self.assertEqual((news["days"], news["marked"]), (["2026-03-18", "2026-03-21"], True))
        db.close()

    def test_what_was_deleted_before_the_trash_bin(self):
        path = self.restore(FIXTURES / "db-v0.14.0.sql")
        raw = sqlite3.connect(path)
        for title, kind, done in (("Old todo", "todo", None), ("Old daily", "daily", None),
                                  ("Open project", "project", None), ("Done project", "project", "2025-01-02")):
            raw.execute("INSERT INTO quests (title, kind, done_day, created_day, deleted_from) VALUES (?, ?, ?, '2025-01-01', '2025-01-03')",
                        (title, kind, done))
        raw.commit()
        raw.close()
        db = database.connect(path)
        now = datetime.now()
        days = {r["title"]: r["trashed"] for r in db.execute("SELECT title, trashed FROM quests WHERE created_day = '2025-01-01'")}
        # The archive showed the daily and the finished project, so they stay there. The others get their days from now on.
        self.assertEqual((days["Old daily"], days["Done project"]), (None, None))
        for title in ("Old todo", "Open project"):
            self.assertLessEqual(abs((date.fromisoformat(days[title]) - now.date()).days), 1)
        db.close()

    def test_what_was_deleted_long_before_the_trash_bin(self):
        """Up to v0.2 the quests' table is built anew on the way, with every newer column at once."""
        for name in ("db-v0.1.0.sql", "db-v0.2.0.sql"):
            with self.subTest(name):
                path = self.restore(FIXTURES / name)
                raw = sqlite3.connect(path)
                raw.execute("INSERT INTO quests (title, kind, created_day, deleted_from) VALUES ('Old todo', 'todo', '2025-01-01', '2025-01-03')")
                raw.commit()
                raw.close()
                for _ in range(2):   # the second start changes nothing
                    db = database.connect(path)
                    day = db.execute("SELECT trashed FROM quests WHERE title = 'Old todo'").fetchone()[0]
                    self.assertLessEqual(abs((date.fromisoformat(day) - datetime.now().date()).days), 1)
                    db.execute("UPDATE quests SET trashed = date('now') WHERE title = 'Old todo'")
                    db.commit()
                    db.close()

    def test_which_tasks_went_along_with_a_project_deleted_earlier(self):
        path = self.restore(FIXTURES / "db-v0.14.0.sql")
        raw = sqlite3.connect(path)
        project = raw.execute("INSERT INTO quests (title, kind, created_day, deleted_from) VALUES ('Old project', 'project', '2025-01-01', '2025-01-03')").lastrowid
        for title, day in (("With it", "2025-01-03"), ("Before", "2025-01-02")):
            raw.execute("INSERT INTO quests (title, kind, project_id, created_day, deleted_from) VALUES (?, 'todo', ?, '2025-01-01', ?)", (title, project, day))
        raw.commit()
        raw.close()
        db = database.connect(path)
        along = {r["title"]: r["along"] for r in db.execute("SELECT title, along FROM quests WHERE project_id = ?", (project,))}
        self.assertEqual(along, {"With it": 1, "Before": 0})
        db.close()

    def test_the_trash_days_of_a_game_that_travelled_ahead(self):
        path = self.restore(FIXTURES / "db-v0.14.0.sql")
        raw = sqlite3.connect(path)
        raw.execute("INSERT INTO quests (title, kind, created_day, deleted_from) VALUES ('Old todo', 'todo', '2025-01-01', '2025-01-03')")
        raw.execute("UPDATE player SET settled_until = '2099-05-04'")
        raw.commit()
        raw.close()
        db = database.connect(path)
        self.assertEqual(db.execute("SELECT trashed FROM quests WHERE title = 'Old todo'").fetchone()[0], "2099-05-05")
        db.close()

    def test_the_trash_days_of_a_game_that_is_behind_its_own_clock(self):
        path = self.restore(FIXTURES / "db-v0.14.0.sql")
        raw = sqlite3.connect(path)
        raw.execute("INSERT INTO quests (title, kind, created_day, deleted_from) VALUES ('Old todo', 'todo', '2025-01-01', '2025-01-03')")
        raw.execute("UPDATE accounts SET time_offset = 60 * 24 * 60")
        raw.commit()
        raw.close()
        db = database.connect(path)
        self.assertEqual(*db.execute("SELECT trashed, date('now', '60 days') FROM quests WHERE title = 'Old todo'").fetchone())
        db.close()

    def test_a_ghost_that_still_stands_becomes_another_boss(self):
        path = Path(self.folder.name) / "ghost.db"
        db = database.connect(path)
        accounts.create(db, "admin", "secret123", "admin")
        for status, start in (("defeated", "2026-12-01"), ("active", "2026-12-08")):
            db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                       " VALUES (1, 'grumble_ghost', 1.15, 90, 40, ?, '2026-12-14', ?)", (start, status))
        db.commit()
        db.close()
        db = database.connect(path)   # the update
        beaten, active = db.execute("SELECT * FROM bosses ORDER BY id").fetchall()
        self.assertEqual((beaten["key"], beaten["status"]), ("grumble_ghost", "defeated"))   # still counts as a win
        self.assertEqual((active["key"], active["hp"], active["end_day"]), ("doomscroll_eye", 40, "2026-12-14"))
        now = datetime(2026, 12, 9, 9)
        game.settle(db, 1, now)
        self.assertEqual(game.state(db, 1, now)["boss"]["image"], "doomscroll_eye")
        stats = game.stats(db, 1, now)["bosses"]
        self.assertEqual(stats["defeated"], 1)
        self.assertEqual([b["key"] for b in stats["logbook"] if b["found"]], ["doomscroll_eye"])
        db.close()

    def test_opening_twice_changes_nothing_more(self):
        for dump in old_databases():
            with self.subTest(dump.name):
                path = self.restore(dump)
                database.connect(path).close()
                db = database.connect(path)
                before = shape(db)
                db.close()
                db = database.connect(path)
                self.assertEqual(shape(db), before)
                db.close()


class TestUpgradeSteps(unittest.TestCase):
    def test_steps_run_in_the_order_of_the_versions(self):
        versions = [tuple(int(n) for n in step.__name__.removeprefix("to_v").split("_")) for step in database.UPGRADES]
        self.assertEqual(versions, sorted(set(versions)))

    def test_every_step_does_nothing_on_a_new_database(self):
        db = database.connect(":memory:")
        before = list(db.iterdump())
        for step in database.UPGRADES:
            with self.subTest(step.__name__):
                step(db)
                self.assertEqual(list(db.iterdump()), before)
        db.close()


class TestOldBackupFiles(unittest.TestCase):
    """A backup file of an old version, imported into a new account on today's server.
    They were signed by another server, so they are taken over as a move (not trusted)."""

    def setUp(self):
        self.fresh()

    def fresh(self):
        game.rng.seed(1)
        accounts.FAILED_PASSWORDS.clear()
        self.db = database.connect(":memory:")
        self.uid = accounts.create(self.db, "Anna", "secret123")

    def tearDown(self):
        self.db.close()

    def test_there_is_a_file_for_every_format(self):
        formats = {json.loads(f.read_text())["kwesto"] for f in old_exports()}
        self.assertEqual(formats, set(range(backup.OLDEST_FORMAT, backup.FORMAT + 1)))

    def test_every_old_file_imports_and_the_game_goes_on(self):
        for file in old_exports():
            with self.subTest(file.name):
                self.tearDown()
                self.fresh()   # a new server for every file
                text = file.read_text()
                content = json.loads(text)
                now = datetime.combine(date.fromisoformat(content["day"]), datetime.min.time()) + timedelta(days=1, hours=9)
                facts = backup.read(self.db, self.uid, now, KEY, text)[1]
                self.assertEqual(facts["unknown"], [])
                self.assertFalse(facts["newer"])
                self.assertTrue(facts["settings"])
                messages = backup.import_file(self.db, self.uid, now, KEY, text, "secret123")
                self.assertIn("msg.imported", [m["key"] for m in messages])
                titles = {r["title"] for r in self.db.execute("SELECT title FROM quests WHERE user_id = ?", (self.uid,))}
                self.assertLessEqual(TITLES, titles)
                level = content["tables"]["player"][0]["level"]
                self.assertEqual(game.player(self.db, self.uid)["level"], level)
                self.assertTrue(game.state(self.db, self.uid, now)["quests"])
                look_at_statistics(self, self.db, self.uid, now)
                game.settle(self.db, self.uid, now + timedelta(days=2))

    def test_a_series_with_section_and_ideas_keeps_its_links(self):
        other = accounts.create(self.db, "Ben", "secret123")   # takes the first ids, so the file's own can't fit by chance
        game.create_if_new(self.db, other, datetime(2026, 3, 1, 9))
        for k in range(3):
            game.add_quest(self.db, other, datetime(2026, 3, 1, 9), f"Task {k}", "todo")
        text = (FIXTURES / "export-format4-v0.15.0.json").read_text()
        backup.import_file(self.db, self.uid, datetime(2026, 3, 23, 9), KEY, text, "secret123")
        look_at_the_fence(self, self.db, self.uid)

    def test_outage_days_and_a_late_delete_come_along(self):
        text = (FIXTURES / "export-format4-v0.16.0.json").read_text()
        backup.import_file(self.db, self.uid, datetime(2026, 3, 23, 9), KEY, text, "secret123")
        look_at_the_outage_days(self, self.db, self.uid)
        # The window's news stays with the server that had the outage: a file never brings it along.
        self.assertIsNone(game.state(self.db, self.uid, datetime(2026, 3, 23, 9))["outage_news"])

    def test_the_apps_folder_backup_restores_with_its_settings(self):
        """The file the Android app writes into its folder every day (kind "all"): what a player
        restores from after losing the server."""
        file = next(FIXTURES.glob("kwesto-*-auto.json"))
        content = json.loads(file.read_text())
        self.assertEqual(content["kind"], "all")
        now = datetime(2026, 3, 23, 9, 0)
        backup.import_file(self.db, self.uid, now, KEY, file.read_text(), "secret123")
        self.assertEqual(accounts.get(self.db, self.uid)["language"], content["settings"]["language"])


if __name__ == "__main__":
    unittest.main()
