"""Tests for export and import (backup.py). Run with:  python3 -m unittest discover tests"""
import json
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import accounts  # noqa: E402
import backup  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402
import prefs  # noqa: E402
from items import BOSSES, ITEMS  # noqa: E402

KEY = b"this server's secret"
MONDAY = datetime(2026, 12, 7, 8, 0)


class TestBackup(unittest.TestCase):
    def setUp(self):
        game.rng.seed(1)
        accounts.FAILED_PASSWORDS.clear()   # wrong passwords of earlier tests must not lock this one
        self.db = database.connect(":memory:")
        self.anna = accounts.create(self.db, "Anna", "secret123")
        self.ben = accounts.create(self.db, "Ben", "secret456")
        self.now = MONDAY
        game.settle(self.db, self.anna, self.now)
        self.db.execute("UPDATE player SET trial_day = NULL")   # Monday must have its battle (no trial day)
        # A little game: a good habit with its firm plan, a to-do with a checklist, one day settled.
        self.habit = game.add_quest(self.db, self.anna, self.now, "Read", "habit")
        game.add_quest(self.db, self.anna, self.now, "Read", "daily", habit_id=self.habit)
        todo = game.add_quest(self.db, self.anna, self.now, "Tax", "todo", checklist=[{"text": "forms"}])
        game.add_quest(self.db, self.anna, self.now, "Walk", "daily", start="2026-12-07")   # missed: the boss attacks with it
        project = game.add_quest(self.db, self.anna, self.now, "Move", "project")   # a project without deadline …
        game.add_quest(self.db, self.anna, self.now, "Boxes", "todo", project_id=project)   # … and its task
        game.tap_habit(self.db, self.anna, self.now, self.habit)
        game.check_quest(self.db, self.anna, self.now, todo)
        self.now += timedelta(days=1)
        game.settle(self.db, self.anna, self.now)

    def tearDown(self):
        self.db.close()

    def export(self, uid=None, settings=False, key=KEY):
        return backup.export(self.db, uid or self.anna, self.now, key, settings)

    def import_(self, text, uid=None, password="secret123"):
        return backup.import_file(self.db, uid or self.anna, self.now, KEY, text, password)

    def quests(self, uid):
        """By kind and title: a habit's firm plan has the habit's title."""
        return {(q["kind"], q["title"]): q for q in self.db.execute("SELECT * FROM quests WHERE user_id = ?", (uid,))}

    def test_every_game_table_is_exported(self):
        """A new table in db.py must go into backup.py too, otherwise a backup silently misses it."""
        tables = {r["name"] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        # accounts, counters, site (imprint/privacy), outages (when the server was off) and sessions (logins) belong to the server, not to one player's game.
        # queued_taps only stops an offline tap from counting twice: an imported game has none waiting. answers (once.py) are kept for a day only.
        self.assertEqual(tables - {"accounts", "counters", "site", "outages", "sessions", "queued_taps", "answers"},
                         set(backup.OWN_TABLES + backup.QUEST_TABLES + backup.IDEA_TABLES))

    def test_ideas_come_along_with_everything_they_point_at(self):
        """Labels, the project, the to-do an idea once was: all under their new ids, also in another account."""
        label = game.add_label(self.db, self.anna, "Bug", 1)
        project = self.quests(self.anna)["project", "Move"]["id"]
        game.add_ideas(self.db, self.anna, self.now, [{"title": "Lamp"}], project_id=project, labels=[label])
        todo = game.add_quest(self.db, self.anna, self.now, "Paint", "todo", due="2026-12-07", checklist=[{"text": "brush"}])
        idea, _ = game.to_idea(self.db, self.anna, self.now, todo)
        game.remove_idea(self.db, self.anna, self.now, idea)
        content = json.loads(self.export())
        lamp = next(i for i in content["tables"]["ideas"] if i["title"] == "Lamp")
        lamp |= {"note": "n" * 9000, "checklist": "broken", "along": 1}   # along without having gone: edited by hand
        self.import_(json.dumps(content), uid=self.ben, password="secret456")
        shown = game.state(self.db, self.ben, self.now)["ideas"][0]
        self.assertEqual((shown["title"], shown["project_id"], len(shown["labels"])), ("Lamp", self.quests(self.ben)["project", "Move"]["id"], 1))
        self.assertNotEqual(shown["project_id"], project)
        self.assertEqual(len(game.long_notes(self.db, self.ben)["ideas"][shown["id"]]["note"]), game.NOTE_MAX)
        entry = next(e for e in game.trash(self.db, self.ben, self.now)["entries"] if e["title"] == "Paint")
        self.assertEqual((entry["kind"], entry["counts"]), ("idea", True))   # still tied to its to-do
        row = self.db.execute("SELECT * FROM ideas WHERE id = ?", (int(entry["id"][1:]),)).fetchone()
        self.assertEqual(game.idea_items(row["checklist"]), [{"text": "brush", "done_day": None}])

    def test_open_catch_up_quest_comes_along(self):
        """A missed daily that came back is still open in the imported game, under the quest's new id."""
        qid = game.add_quest(self.db, self.anna, self.now, "Laundry", "daily", rhythm_expr="* * 2", catch_up=True)
        self.now += timedelta(days=1)
        game.settle(self.db, self.anna, self.now)
        text = self.export()
        self.import_(text, self.ben, "secret456")
        laundry = next(q for q in game.visible_quests(self.db, self.ben, "2026-12-09") if q["title"] == "Laundry")
        self.assertNotEqual(laundry["id"], qid)
        self.assertEqual((laundry["catch_up"], laundry["catch_up_open"]["since"]), (1, "2026-12-08"))
        odd = json.loads(text)   # a made-up number is moved to "on", so the option works as the form shows it
        next(q for q in odd["tables"]["quests"] if q["title"] == "Laundry")["catch_up"] = 7
        self.import_(json.dumps(odd), self.ben, "secret456")
        self.assertEqual([q["catch_up"] for q in game.visible_quests(self.db, self.ben, "2026-12-09") if q["title"] == "Laundry"], [1])
        broken = json.loads(text)
        broken["tables"]["catch_ups"][0]["day"] = "soon"
        with self.assertRaises(game.GameError):
            self.import_(json.dumps(broken), self.ben, "secret456")

    def test_wishes_and_their_hearts_come_along(self):
        """The hearts are worked out from wishes and done quests, so both must point at the same quests again."""
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (?, 'fox')", (self.anna,))
        walk = self.quests(self.anna)["daily", "Walk"]["id"]
        self.db.execute("INSERT INTO wishes (quest_id, day) VALUES (?, '2026-12-08')", (walk,))
        game.check_quest(self.db, self.anna, self.now, walk)
        self.import_(self.export(), self.ben, "secret456")
        pet = game.state(self.db, self.ben, self.now)["pet"]
        self.assertEqual((pet["friendship"]["hearts"], pet["wish"]["title"], pet["wish"]["done"]), (1, "Walk", True))
        self.assertNotEqual(pet["wish"]["id"], walk)
        odd = json.loads(self.export())   # made-up wishes for the days to come: a heart for every quest
        odd["tables"]["wishes"] += [{"quest_id": walk, "day": day} for day in ("2026-12-09", "2026-12-10", "2027-01-01")]
        self.import_(json.dumps(odd), self.ben, "secret456")
        days = [r["day"] for r in self.db.execute("SELECT w.day FROM wishes w JOIN quests q ON q.id = w.quest_id WHERE user_id = ?"
                                                  " ORDER BY w.day", (self.ben,))]
        self.assertEqual(days, ["2026-12-08", "2026-12-09"])   # tomorrow's is real once the day is closed
        odd["tables"]["wishes"][0]["day"] = "soon"
        with self.assertRaises(game.GameError):
            self.import_(json.dumps(odd), self.ben, "secret456")

    def test_no_secrets_in_the_file(self):
        accounts.new_ha_token(self.db, self.anna, "secret123")
        accounts.new_key(self.db, self.anna, accounts.CALENDAR, "secret123")
        text = self.export(settings=True)
        account = accounts.get(self.db, self.anna)
        for secret in (account["password"], account["ha_token"], account["calendar_key"], "Anna"):
            self.assertNotIn(secret, text)

    def test_game_id_stays_for_a_game_and_changes_with_a_new_one(self):
        """The Android app keeps its folder backups of an earlier game apart by this id."""
        first = game.game_id(self.db, self.anna)
        self.assertRegex(first, r"^[0-9a-f]{16}$")
        self.assertEqual(game.game_id(self.db, self.anna), first)
        self.assertNotEqual(game.game_id(self.db, self.ben), first)
        text = self.export(settings=True)
        self.assertNotIn(first, text)   # never in the file: it names the game on this server
        self.import_(text)
        after_import = game.game_id(self.db, self.anna)
        self.assertNotIn(after_import, (None, first))
        self.db.execute("UPDATE accounts SET test_account = 1 WHERE id = ?", (self.anna,))
        game.dev_tool(self.db, self.anna, self.now, "reset")
        self.assertNotIn(game.game_id(self.db, self.anna), (None, first, after_import))

    def test_a_game_from_before_gets_its_id_on_first_use(self):
        self.db.execute("UPDATE player SET game_id = NULL WHERE user_id = ?", (self.anna,))
        made = game.game_id(self.db, self.anna)
        self.assertTrue(made)
        self.assertEqual(game.game_id(self.db, self.anna), made)

    def test_round_trip_keeps_the_game(self):
        self.db.execute("UPDATE player SET trial_day = '2026-12-09'")   # a file must not carry a trial day
        text = self.export()
        before = game.player(self.db, self.anna)
        game.add_quest(self.db, self.anna, self.now, "Added after the backup", "todo")
        messages = self.import_(text)
        self.assertEqual(messages, [game.msg("msg.imported")])
        # An import is a new game (new id), but no first day (no trial day)
        same = lambda row: {k: v for k, v in dict(row).items() if k not in ("game_id", "trial_day")}
        self.assertEqual(same(game.player(self.db, self.anna)), same(before))
        self.assertIsNone(game.player(self.db, self.anna)["trial_day"])
        quests = self.quests(self.anna)
        self.assertNotIn(("todo", "Added after the backup"), quests)
        self.assertEqual(quests["daily", "Read"]["habit_id"], quests["habit", "Read"]["id"])   # the plan still finds its habit
        self.assertFalse(accounts.get(self.db, self.anna)["test_account"])
        last = self.db.execute("SELECT key FROM events WHERE user_id = ? ORDER BY id DESC", (self.anna,)).fetchone()
        self.assertEqual(last["key"], "event.imported")

    def test_a_reward_keeps_its_note(self):
        game.add_reward(self.db, self.anna, "Pizza", 80)
        reward = self.db.execute("SELECT id FROM rewards WHERE user_id = ? AND title = 'Pizza'", (self.anna,)).fetchone()["id"]
        game.edit_reward(self.db, self.anna, reward, "Pizza", 80, "With olives\n- thin")
        self.import_(self.export())
        self.assertEqual(self.db.execute("SELECT note FROM rewards WHERE user_id = ? AND title = 'Pizza'", (self.anna,)).fetchone()["note"],
                         "With olives\n- thin")

    def test_the_trash_bin_travels_and_its_days_start_with_the_import(self):
        project = game.add_quest(self.db, self.anna, self.now, "Garden", "project")
        original = game.add_quest(self.db, self.anna, self.now, "Dig", "todo")
        game.move_quest(self.db, self.anna, self.now, original, project)
        game.delete_quest(self.db, self.anna, self.now, game.add_quest(self.db, self.anna, self.now, "Chair", "todo"))
        self.now += timedelta(days=25)
        game.settle(self.db, self.anna, self.now)
        self.import_(self.export())
        entries = game.trash(self.db, self.anna, self.now)["entries"]
        # The moved original still points at its copy (new ids), so it is no trash
        self.assertEqual([(q["title"], q["left"]) for q in entries], [("Chair", 30)])

    def test_an_old_file_puts_deleted_todos_into_the_trash_bin_and_dailies_into_the_archive(self):
        for title, kind in (("Chair", "todo"), ("Run", "daily")):
            game.delete_quest(self.db, self.anna, self.now, game.add_quest(self.db, self.anna, self.now, title, kind))
        content = json.loads(self.export())
        for q in content["tables"]["quests"]:
            del q["trashed"], q["moved_to"], q["along"]   # as written before v0.15
        self.import_(json.dumps(content))
        self.now += timedelta(days=1)
        game.settle(self.db, self.anna, self.now)
        self.assertEqual([q["title"] for q in game.trash(self.db, self.anna, self.now)["entries"]], ["Chair"])
        self.assertIn("Run", [q["title"] for q in game.archive(self.db, self.anna, self.now)["entries"]])

    def test_a_day_in_the_future_does_not_keep_an_entry_longer_than_the_bin_says(self):
        game.delete_quest(self.db, self.anna, self.now, game.add_quest(self.db, self.anna, self.now, "Chair", "todo"))
        content = json.loads(self.export())
        next(q for q in content["tables"]["quests"] if q["title"] == "Chair")["trashed"] = "2099-01-01"
        self.import_(json.dumps(content))
        self.assertEqual(game.trash(self.db, self.anna, self.now)["entries"][0]["left"], 30)
        self.assertEqual(self.db.execute("SELECT trashed FROM quests WHERE title = 'Chair'").fetchone()[0],
                         game.day_plus(game.today_of(self.db, self.anna, self.now).isoformat(), 1))   # thrown away today

    def test_which_tasks_went_along_with_their_project(self):
        project = game.add_quest(self.db, self.anna, self.now, "Garden", "project")
        gnome, _ = [game.add_quest(self.db, self.anna, self.now, title, "todo", project_id=project) for title in ("Gnome", "Dig")]
        game.delete_quest(self.db, self.anna, self.now, gnome, archive=True)
        game.delete_quest(self.db, self.anna, self.now, project)
        content = json.loads(self.export())
        titles = lambda place: [q["title"] for q in getattr(game, place)(self.db, self.anna, self.now)["entries"]
                                if q["title"] in ("Garden", "Gnome", "Dig")]
        self.import_(json.dumps(content))
        self.assertEqual((titles("archive"), titles("trash")), (["Gnome"], ["Garden"]))
        for q in content["tables"]["quests"]:   # an older file can only tell by the day: both are inside the project
            del q["along"]
        self.import_(json.dumps(content))
        self.assertEqual((titles("archive"), titles("trash")), ([], ["Garden"]))
        for q in content["tables"]["quests"]:   # edited by hand: along, but the project is still there
            q["along"] = 7
            if q["title"] == "Garden":
                q["deleted_from"] = q["trashed"] = None
        self.import_(json.dumps(content))
        self.assertEqual(sorted(titles("archive") + titles("trash")), ["Dig", "Gnome"])

    def test_encounters_travel_and_the_bounty_keeps_its_todo(self):
        old_boxes = self.quests(self.anna)["todo", "Boxes"]["id"]
        game.arrive(self.db, self.anna, "2026-12-08", "witch")
        self.db.execute("INSERT INTO encounters (user_id, key, day, status, answered, until, data)"
                        " VALUES (?, 'bounty', '2026-12-08', 'done', '2026-12-08', '2026-12-08', ?)",
                        (self.anna, json.dumps({"quest_id": old_boxes, "title": "Boxes"})))
        content = json.loads(self.export(key=b"other server"))
        content["tables"]["encounters"].append({"key": "dragon_rider", "day": "2026-12-08", "data": "{}"})
        content["tables"]["encounters"].append({"key": "fairy", "day": "2026-12-08", "status": "left", "data": "[oops"})
        self.import_(json.dumps(content))
        rows = self.db.execute("SELECT * FROM encounters WHERE user_id = ? ORDER BY id", (self.anna,)).fetchall()
        self.assertEqual([r["key"] for r in rows], ["witch", "bounty", "fairy"])   # the unknown one is skipped
        boxes = self.quests(self.anna)["todo", "Boxes"]["id"]
        self.assertEqual(json.loads(rows[1]["data"])["quest_id"], boxes)
        self.assertEqual(json.loads(rows[2]["data"]), {})   # broken data emptied
        self.assertIn("skin", json.loads(rows[0]["data"]))

    def test_moods_and_their_settings_move_along(self):
        """moods has no id column: its rows go back as they are, broken ones are dropped."""
        game.set_mood_log(self.db, self.anna, self.now, True)
        game.set_suggest(self.db, self.anna, "boost", False)
        game.set_mood(self.db, self.anna, self.now, "2026-12-07", 2)
        self.db.commit()
        content = json.loads(self.export(settings=True, key=b"other server"))   # edited: unsigned
        content["tables"]["moods"].append({"day": "2026-12-01", "level": 9})   # a level that doesn't exist
        text = json.dumps(content)
        game.delete_moods(self.db, self.anna)
        game.set_mood_log(self.db, self.anna, self.now, False)
        self.import_(text)
        rows = self.db.execute("SELECT day, level FROM moods WHERE user_id = ?", (self.anna,)).fetchall()
        self.assertEqual([tuple(r) for r in rows], [("2026-12-07", 2)])
        self.assertEqual(game.mood_settings(self.db, self.anna), {"on": True, "rest": True, "boost": False})


    def test_encounter_data_the_game_cant_use_is_let_go(self):
        content = json.loads(self.export(key=b"other server"))
        enc = content["tables"]["encounters"]
        enc += [{"key": "trader", "day": "2026-12-08", "data": "{}"},                         # no goods
                {"key": "healer", "day": "2026-12-08", "data": json.dumps({"price": -500})},  # pays out
                {"key": "letter", "day": "2026-12-08", "status": "done", "answered": "2026-12-08",
                 "until": "2026-12-20", "data": "{}"},                                         # no target
                {"key": "goblin", "day": "2026-12-08", "data": json.dumps({"gold": 40, "skin": 1})}]
        self.import_(json.dumps(content))
        rows = self.db.execute("SELECT key, status, until FROM encounters WHERE user_id = ? ORDER BY id",
                               (self.anna,)).fetchall()
        self.assertEqual([tuple(r) for r in rows], [("trader", "left", None), ("healer", "left", None),
                                                    ("letter", "done", None), ("goblin", "open", None)])
        game.state(self.db, self.anna, self.now)   # the page loads
        game.settle(self.db, self.anna, self.now + timedelta(days=1))   # the day is settled

    def test_badges_travel_and_made_up_ones_are_skipped(self):
        self.db.execute("INSERT INTO achievements (user_id, key, step, day) VALUES (?, 'level', 10, '2026-12-07')",
                        (self.anna,))
        content = json.loads(self.export(key=b"other server"))   # unsigned: may be changed by hand
        content["tables"]["achievements"] += [{"key": "level", "step": 11, "day": "2026-12-07"},
                                              {"key": "laser", "step": 1, "day": "2026-12-07"}]
        content["tables"].pop("discoveries")   # like an older file without a table: still fine
        self.import_(json.dumps(content))
        rows = self.db.execute("SELECT key, step FROM achievements WHERE user_id = ?", (self.anna,)).fetchall()
        self.assertEqual([tuple(r) for r in rows], [("level", 10)])
        self.assertIsNone(game.badge_news(self.db, self.anna))   # imported badges are no news (no toast flood)

    def test_spontaneous_pauses_travel_and_older_files_count_as_planned(self):
        """A spontaneous pause uses the quota: it must stay one after an import, or importing would
        refill the quota. Files from before v0.9 have no such column: their pauses were all planned."""
        self.db.executemany("INSERT INTO pauses (user_id, day, spontaneous) VALUES (?, ?, ?)",
                            [(self.anna, "2026-12-05", 1), (self.anna, "2026-12-20", 0)])
        text = self.export()
        self.import_(text)
        rows = self.db.execute("SELECT day, spontaneous FROM pauses WHERE user_id = ? ORDER BY day", (self.anna,))
        self.assertEqual([tuple(r) for r in rows], [("2026-12-05", 1), ("2026-12-20", 0)])
        content = json.loads(self.export(key=b"other server"))
        for row in content["tables"]["pauses"]:
            row.pop("spontaneous")   # like a file from v0.8
        self.import_(json.dumps(content))
        rows = self.db.execute("SELECT day, spontaneous FROM pauses WHERE user_id = ? ORDER BY day", (self.anna,))
        self.assertEqual([tuple(r) for r in rows], [("2026-12-05", 0), ("2026-12-20", 0)])

    def test_a_file_from_elsewhere_keeps_running_effects_short(self):
        """A changed file from another server can't make a harvest basket or a bard last for years: on import
        every running effect is cut to its normal length from today (2026-12-08). The own server's file keeps them."""
        today = game.today_of(self.db, self.anna, self.now).isoformat()
        self.db.execute("INSERT INTO calendar (user_id, key, day, until) VALUES (?, 'harvest_basket', ?, '2099-01-01')",
                        (self.anna, today))
        self.db.execute("INSERT INTO encounters (user_id, key, day, status, answered, until) VALUES"
                        " (?, 'bard', ?, 'done', ?, '2099-01-01')", (self.anna, today, today))
        self.import_(self.export())
        self.assertEqual(self.db.execute("SELECT until FROM calendar WHERE user_id = ?", (self.anna,)).fetchone()[0],
                         "2099-01-01")   # signed here: trusted as it is
        self.import_(self.export(key=b"other server"))
        until = lambda table: self.db.execute(f"SELECT until FROM {table} WHERE user_id = ?", (self.anna,)).fetchone()[0]
        self.assertEqual(until("calendar"), game.day_plus(today, game.CAL_HARVEST[1] - 1))
        self.assertEqual(until("encounters"), game.day_plus(today, game.ENC_BARD[1] - 1))

    def test_another_account_gets_new_ids(self):
        """Anna's file in Ben's account: the quest ids are Anna's, so Ben's copies get new ones,
        and the battle's attacks point at Ben's quests. The signature is Anna's: no test account for that."""
        game.settle(self.db, self.ben, self.now)
        self.db.execute("INSERT INTO project_checks VALUES (?, '2026-01-02', 3, 1)", (self.quests(self.anna)["project", "Move"]["id"],))
        messages = self.import_(self.export(), uid=self.ben, password="secret456")
        self.assertIn(game.msg("msg.imported_other_account"), messages)   # the preview couldn't tell
        self.assertFalse(accounts.get(self.db, self.ben)["test_account"])
        anna, ben = self.quests(self.anna), self.quests(self.ben)
        self.assertEqual(ben.keys(), anna.keys())
        self.assertNotEqual(ben["habit", "Read"]["id"], anna["habit", "Read"]["id"])
        self.assertEqual(ben["daily", "Read"]["habit_id"], ben["habit", "Read"]["id"])
        self.assertEqual(ben["todo", "Boxes"]["project_id"], ben["project", "Move"]["id"])   # the task finds its project
        kept = self.db.execute("SELECT * FROM project_checks WHERE quest_id = ?", (ben["project", "Move"]["id"],)).fetchall()
        self.assertEqual([tuple(r)[1:] for r in kept], [("2026-01-02", 3, 1)])   # how the project's checks ended
        plan = json.loads(self.db.execute("SELECT plan FROM battles WHERE user_id = ?", (self.ben,)).fetchone()["plan"])
        self.assertEqual([a["quest_id"] for a in plan["attacks"]], [ben["daily", "Walk"]["id"]])
        checklist = self.db.execute("SELECT c.* FROM checklist c JOIN quests q ON q.id = c.quest_id"
                                    " WHERE q.user_id = ?", (self.ben,)).fetchall()
        self.assertEqual([c["text"] for c in checklist], ["forms"])
        self.assertEqual(len(self.quests(self.anna)), 6)   # Anna's game is untouched

    def test_a_lucky_day_from_a_file_is_not_shown(self):
        """The page reads it on every load (game.lucky_news): a made-up boss in there would break them all."""
        self.db.execute("UPDATE battles SET status = 'done', state = ? WHERE user_id = ?",
                        (json.dumps({"log": [], "lucky": {"boss": "nobody", "medal": "tin"}}), self.anna))
        self.import_(self.export(), uid=self.ben, password="secret456")
        state = json.loads(self.db.execute("SELECT state FROM battles WHERE user_id = ?", (self.ben,)).fetchone()["state"])
        self.assertEqual(state, {"log": []})
        self.assertIsNone(game.lucky_news(self.db, self.ben))

    def test_what_a_battle_took_is_checked_like_every_other_value(self):
        """The game hands it out again if the battle's day is marked as an outage day later (game.give_battle): a made-up
        1e13 XP would level the hero up for minutes, inside a request everybody else waits for."""
        key = sorted(ITEMS)[0]
        piece = self.db.execute("INSERT INTO inventory (user_id, item, durability) VALUES (?, ?, 5)", (self.anna, key)).lastrowid
        took = {"xp": 10**9, "gold": 7, "hp": 500, "streak": 3, "sad": "2026-12-09", "more": {"x": 1}, "wear": {str(piece): 2, "999": 9},
                "items": [{"item": key, "durability": 4, "worn": 1}, {"item": "nope", "durability": 1}]}
        self.db.execute("UPDATE battles SET status = 'done', state = ? WHERE user_id = ?",
                        (json.dumps({"log": [], "took": took, "given": 1}), self.anna))
        self.import_(self.export(), uid=self.ben, password="secret456")
        state = json.loads(self.db.execute("SELECT state FROM battles WHERE user_id = ?", (self.ben,)).fetchone()["state"])
        new = self.db.execute("SELECT max(id) FROM inventory WHERE user_id = ?", (self.ben,)).fetchone()[0]   # the newest, as in the file
        self.assertNotEqual(new, piece)
        self.assertEqual(state, {"log": [], "given": True, "took": {
            "xp": 2 * game.xp_needed(game.XP_LEVEL_STEP_UNTIL), "gold": 7, "hp": game.HP_MAX, "streak": 3, "sad": "2026-12-09",
            "wear": {str(new): 2}, "items": [{"item": key, "durability": 4, "worn": 1}]}})
        # Marked afterwards, it is handed out in no time
        self.db.execute("UPDATE battles SET state = ? WHERE user_id = ?", (json.dumps(state | {"given": False}), self.ben))
        battle = self.db.execute("SELECT * FROM battles WHERE user_id = ?", (self.ben,)).fetchone()
        game.give_battle(self.db, self.ben, self.now, battle)
        self.assertLess(game.player(self.db, self.ben)["level"], 30)   # a few levels at most, where 1e9 XP made 246,355
        for odd in ({"xp": 1e300}, {"xp": "many"}, {"gold": [1]}, {"hp": 2.5}, {"sad": "soon"}, {"items": [{"item": key, "durability": "x"}]}):
            self.refused(self.changed("battles", state=json.dumps({"log": [], "took": odd})))
        self.import_(json.dumps(self.changed("battles", state=json.dumps({"log": [], "took": 5}))))   # no such thing: left out
        self.assertEqual(json.loads(self.db.execute("SELECT state FROM battles WHERE user_id = ?", (self.anna,)).fetchone()["state"]), {"log": []})

    def test_a_lists_label_filter_follows_the_labels_new_ids(self):
        """The saved list views hold label ids. The import gives the labels new ones, so the filter is
        mapped: left as it was, it pointed at nothing, or at another label that got the old number."""
        game.add_label(self.db, self.anna, "First", 1)
        bug = game.add_label(self.db, self.anna, "Bug", 3)
        view = prefs.list_default("todo") | {"labels": [0, bug, 999]}   # 999: a label deleted since
        prefs.set_prefs(self.db, self.anna, {"lists": {"todo": view}})
        game.delete_label(self.db, self.anna, game.labels_view(self.db, self.anna)[0]["id"])   # ids shift in the file's order
        self.import_(self.export(settings=True))
        [label] = game.labels_view(self.db, self.anna)
        self.assertNotEqual(label["id"], bug)
        saved = prefs.prefs(accounts.get(self.db, self.anna))["lists"]["todo"]
        self.assertEqual(saved["labels"], [0, label["id"]])

    def test_what_the_calendar_link_shows_and_the_trash_days_come_with_the_game(self):
        """A server that stops between the game and its settings must not hand out the new game's titles, nor
        erase what the file keeps for ever."""
        prefs.set_prefs(self.db, self.anna, {"cal_names": False, "cal_pauses": True, "font": "large", "trash_days": 0})
        text = self.export(settings=True)
        prefs.set_prefs(self.db, self.anna, {"cal_names": True, "cal_pauses": False, "font": "normal", "trash_days": 7})
        with mock.patch("backup.apply_settings", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.import_(text)
        self.db.rollback()
        saved = prefs.prefs(accounts.get(self.db, self.anna))
        self.assertEqual((saved["cal_names"], saved["cal_pauses"], saved["font"], saved["trash_days"]), (False, True, "normal", 0))

    def test_a_file_without_settings_empties_the_label_filters(self):
        """The old game's labels are gone: a filter left alone would point at nothing, or later at a
        new label that gets the old number."""
        bug = game.add_label(self.db, self.anna, "Bug", 3)
        view = prefs.list_default("todo") | {"labels": [0, bug], "sort": "title"}
        prefs.set_prefs(self.db, self.anna, {"lists": {"todo": view}})
        self.import_(self.export())
        saved = prefs.prefs(accounts.get(self.db, self.anna))["lists"]["todo"]
        self.assertEqual((saved["labels"], saved["sort"]), ([], "title"))   # only the filter goes

    def test_too_many_labels_are_cut_not_refused(self):
        """A hand-made file: more labels than LABELS_MAX, a name twice, more than LABELS_PER_QUEST on a
        quest. Cut like a text that is too long, so the page's limits hold after an import too."""
        content = json.loads(self.export())
        walk = next(q["id"] for q in content["tables"]["quests"] if q["title"] == "Walk")
        names = ["Bug", "bug"] + [f"L{i}" for i in range(30)]
        content["tables"]["labels"] = [{"id": i + 1, "name": name, "color": 1, "position": i} for i, name in enumerate(names)]
        content["tables"]["quest_labels"] = [{"quest_id": walk, "label_id": i, "position": i} for i in (1, 2, 3, 4, 5, 32)]
        self.import_(json.dumps(content), uid=self.ben, password="secret456")
        labels = game.labels_view(self.db, self.ben)
        self.assertEqual(len(labels), game.LABELS_MAX)
        self.assertEqual([l["name"] for l in labels[:3]], ["Bug", "L0", "L1"])
        mine = game.quest_label_ids(self.db, self.quests(self.ben)["daily", "Walk"]["id"])
        self.assertEqual(mine, [l["id"] for l in labels[:3]])   # Bug (once, "bug" is the same one), L0, L1
        content["tables"]["quest_labels"] = [{"quest_id": walk, "label_id": 77, "position": 0}]   # points at no label
        with self.assertRaises(game.GameError) as e:
            self.import_(json.dumps(content), uid=self.ben, password="secret456")
        self.assertEqual(e.exception.key, "error.import_bad_file")

    def test_too_many_open_ideas_are_cut_not_refused(self):
        """Gone ideas have no limit in the game either. A label on an idea that is left out goes with it."""
        content = json.loads(self.export())
        content["tables"]["labels"] = [{"id": 1, "name": "Bug", "color": 1, "position": 0}]
        n = game.IDEAS_MAX + 2
        content["tables"]["ideas"] = [{"id": i, "title": f"Idea {i}", "created_day": "2026-01-01", "gone": "2026-01-02" if i == 1 else None}
                                      for i in range(1, n + 1)]
        content["tables"]["idea_labels"] = [{"idea_id": i, "label_id": 1, "position": 0} for i in (1, 2, n)]
        self.import_(json.dumps(content), uid=self.ben, password="secret456")
        ideas = self.db.execute("SELECT title, gone FROM ideas WHERE user_id = ? ORDER BY id", (self.ben,)).fetchall()
        self.assertEqual((len(ideas), ideas[-1]["title"]), (game.IDEAS_MAX + 1, f"Idea {n - 1}"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM idea_labels").fetchone()[0], 2)

    def test_the_trial_run_opens_every_page_and_widget(self):
        text = self.export()
        for page in ("state", "long_notes", "stats", "archive", "trash", "reminders"):
            with mock.patch.object(game, page, side_effect=ValueError), self.assertRaises(game.GameError) as e:
                self.import_(text)
            self.assertEqual(e.exception.key, "error.import_bad_file", page)

    def test_labels_travel_and_find_their_quests(self):
        """In another account the labels get new ids, and each quest still has its own."""
        bug = game.add_label(self.db, self.anna, "Bug", 3)
        quests = self.quests(self.anna)
        game.set_quest_labels(self.db, self.anna, quests["daily", "Walk"]["id"], [bug])
        game.add_label(self.db, self.ben, "Ben's own", 1)   # so Anna's ids are taken in Ben's account
        game.settle(self.db, self.ben, self.now)
        self.import_(self.export(), uid=self.ben, password="secret456")
        [label] = game.labels_view(self.db, self.ben)   # an import replaces the whole game, his own label too
        self.assertEqual((label["name"], label["color"]), ("Bug", 3))
        self.assertNotEqual(label["id"], bug)
        walk = self.quests(self.ben)["daily", "Walk"]["id"]
        self.assertEqual(game.quest_label_ids(self.db, walk), [label["id"]])
        self.assertEqual(game.quest_label_ids(self.db, quests["daily", "Walk"]["id"]), [bug])   # Anna's untouched

    def with_settled_until(self, value):
        """Anna's file with an edited last settled day (as a broken or crafted file might have it)."""
        content = json.loads(self.export())
        content["tables"]["player"][0]["settled_until"] = value
        return json.dumps(content)

    def test_file_that_breaks_the_game_is_refused_and_nothing_changes(self):
        """The trial run in a copy catches what would only fail on the next request. "1900-01-01" would
        catch up 45,000 days and keep the server busy for everyone."""
        for value in ("no date", "1900-01-01"):
            with self.assertRaises(game.GameError) as e:
                self.import_(self.with_settled_until(value))
            self.assertEqual(e.exception.key, "error.import_bad_file")
            self.assertEqual(len(self.quests(self.anna)), 6)   # the real game is untouched

    def test_interval_rhythm_comes_along_and_a_broken_one_is_refused(self):
        content = json.loads(self.export())
        daily = next(q for q in content["tables"]["quests"] if q["kind"] == "daily")
        daily["rhythm"] = "every 3 2026-12-07"
        self.import_(json.dumps(content))
        self.assertIn("every 3 2026-12-07", [q["rhythm"] for q in self.quests(self.anna).values()])
        daily["rhythm"] = "every 1 2026-12-07"   # "every 1" is not allowed: it is simply daily
        with self.assertRaises(game.GameError) as e:
            self.import_(json.dumps(content))
        self.assertEqual(e.exception.key, "error.import_bad_file")

    def test_planned_changes_in_a_file_cannot_name_columns(self):
        """`pending` holds planned edits (see game.edit_quest). Its keys once became column names in
        apply_pending, so a crafted file could run its own SQL at the next day change: here it would
        copy the password hash into a quest title. Only the known keys with their usual checks come in."""
        content = json.loads(self.export())
        walk = next(q for q in content["tables"]["quests"] if q["title"] == "Walk")
        walk["pending"] = json.dumps({"from": "2026-12-08", "weight": 3,
                                     "title = (SELECT password FROM accounts WHERE id = 1), note": "x"})
        self.import_(json.dumps(content))
        self.now += timedelta(days=1)
        game.settle(self.db, self.anna, self.now)
        titles = {q["title"] for q in self.quests(self.anna).values()}
        self.assertNotIn(accounts.get(self.db, self.anna)["password"], titles)
        self.assertEqual(self.quests(self.anna)["daily", "Walk"]["weight"], 3)   # the honest part still counts
        for bad in ({"from": "2026-12-08", "weight": 9}, {"from": "soon", "weight": 2}, {"weight": 2},
                    {"week_goal": 3}, ["weight"], "no json"):
            walk["pending"] = bad if isinstance(bad, str) else json.dumps(bad)
            self.refused(content)

    def test_huge_time_travel_in_a_test_file_is_refused(self):
        content = json.loads(self.export())
        content["account"] = {"test_account": 1, "time_offset": 10**12}   # minutes: far beyond year 9999
        with self.assertRaises(game.GameError) as e:
            self.import_(json.dumps(content))
        self.assertEqual(e.exception.key, "error.import_bad_file")
        self.assertFalse(accounts.get(self.db, self.anna)["test_account"])

    def test_time_travel_in_a_file_cannot_skip_the_limit_of_days(self):
        """A test file's own clock counts for the limit too: else every day up to it is caught up while all others
        wait, twice, and longer the further it is (694 days took 4 s, 19 years more than 3 minutes)."""
        content = json.loads(self.export())
        longest = backup.IMPORT_MAX_AGE_DAYS * 24 * 60
        for minutes in (longest + 24 * 60, 10**7, -10**7):
            content["account"] = {"test_account": 1, "time_offset": minutes}
            with mock.patch.object(game, "settle", side_effect=ValueError) as settle:   # without the limit it would run for minutes
                self.refused(content)
            settle.assert_not_called()
        self.assertFalse(accounts.get(self.db, self.anna)["test_account"])
        self.assertEqual(len(self.quests(self.anna)), 6)   # the real game is untouched
        content["account"]["time_offset"] = longest   # as far as an old backup may lie behind: still fine
        self.import_(json.dumps(content))
        self.assertEqual(accounts.get(self.db, self.anna)["time_offset"], longest)

    def test_a_test_account_far_ahead_keeps_its_clock(self):
        """The limit is about the days to catch up. A test game that travelled for years has none, as long as its
        clock stays within TRAVEL_MAX_DAYS; beyond that nobody can tell what else would count up to there."""
        self.db.execute("UPDATE accounts SET test_account = 1 WHERE id = ?", (self.anna,))
        for days, fine in ((backup.TRAVEL_MAX_DAYS, True), (backup.TRAVEL_MAX_DAYS + 1, False)):
            content = json.loads(self.export())
            there = self.now + timedelta(days=days)
            yesterday = (there - timedelta(days=1)).date().isoformat()
            content["day"] = there.date().isoformat()
            content["tables"]["player"][0]["settled_until"] = yesterday
            content["account"] = {"test_account": 1, "time_offset": days * 24 * 60}
            check = lambda: backup.read(self.db, self.anna, self.now, KEY, json.dumps(content))
            if fine:
                check()
                self.import_(json.dumps(content))
                self.db.execute("UPDATE accounts SET time_offset = 0 WHERE id = ?", (self.anna,))
            else:
                with self.assertRaises(game.GameError) as e:
                    check()   # already before the password
                self.assertEqual(e.exception.key, "error.import_bad_file")

    def test_a_file_from_the_future_is_refused(self):
        """A last settled day after today would mean no day change, no boss and no cost until then: a free
        pause from an edited file, or a locked game from a server whose clock ran ahead."""
        tomorrow = (game.today_of(self.db, self.anna, self.now) + timedelta(days=1)).isoformat()
        content = json.loads(self.export())
        for change in ({"settled_until": tomorrow}, {"died_on": tomorrow}):
            edited = json.loads(json.dumps(content))
            edited["tables"]["player"][0].update(change)
            for check in (lambda t: backup.read(self.db, self.anna, self.now, KEY, t), self.import_):
                with self.assertRaises(game.GameError) as e:
                    check(json.dumps(edited))
                self.assertEqual(e.exception.key, "error.import_future")
        with self.assertRaises(game.GameError) as e:
            self.import_(json.dumps(content | {"day": tomorrow}))
        self.assertEqual(e.exception.key, "error.import_future")
        # A test account's time travel comes along, and with it its later day.
        travelled = self.now + timedelta(days=3)   # the server adds the offset to the clock (accounts.now)
        game.settle(self.db, self.anna, travelled)
        self.db.execute("UPDATE accounts SET test_account = 1, time_offset = ? WHERE id = ?", (3 * 24 * 60, self.anna))
        ahead = backup.export(self.db, self.anna, travelled, KEY, False)
        self.db.execute("UPDATE accounts SET time_offset = 0 WHERE id = ?", (self.anna,))
        self.import_(ahead)
        self.assertEqual(accounts.get(self.db, self.anna)["time_offset"], 3 * 24 * 60)

    def test_backup_older_than_the_limit_is_refused(self):
        text = self.export()
        self.now += timedelta(days=backup.IMPORT_MAX_AGE_DAYS)
        self.import_(text)   # exactly at the limit: still fine
        self.now += timedelta(days=1)
        with self.assertRaises(game.GameError) as e:
            self.import_(text)
        self.assertEqual((e.exception.key, e.exception.params), ("error.import_too_old_backup",
                                                                  {"days": backup.IMPORT_MAX_AGE_DAYS}))

    def test_edited_or_foreign_file_is_not_trusted(self):
        edited = self.export().replace('"gold": ', '"gold": 9')
        self.assertFalse(backup.read(self.db, self.anna, self.now, KEY, edited)[1]["trusted"])
        other_server = self.export(uid=self.ben, key=b"another server")
        self.assertFalse(backup.read(self.db, self.ben, self.now, KEY, other_server)[1]["trusted"])

    def test_origin_tells_the_cases_apart(self):
        def where(text, uid=None, others=True):
            return backup.read(self.db, uid or self.anna, self.now, KEY, text, others)[1]["origin"]
        own = self.export()
        self.assertEqual(where(own), "own")
        # The preview (no password) doesn't try every other account: one HMAC over the file each.
        self.assertEqual(where(own, self.ben, others=False), "this_server")
        self.assertEqual(where(own, others=False), "own")
        self.assertEqual(where(own, self.ben), "other_account")
        self.assertEqual(where(own.replace('"gold": ', '"gold": 9')), "edited")
        self.assertEqual(where(self.export(key=b"another server")), "other_server")
        old = json.loads(own)                                  # a file from before the server mark
        del old["server"]
        old["signature"] = backup.signature(KEY, self.anna, {k: v for k, v in old.items() if k != "signature"})
        self.assertEqual(where(json.dumps(old)), "own")         # old files of your own still fit
        old["tables"]["player"][0]["gold"] += 1
        self.assertEqual(where(json.dumps(old)), "unknown")
        # A deleted account's file is still recognized as another account's, not as edited.
        game.settle(self.db, self.ben, self.now)
        bens = self.export(uid=self.ben)
        accounts.delete(self.db, self.ben)
        self.assertEqual(where(bens), "other_account")

    def test_changed_file_is_taken_without_time_travel(self):
        """A file changed by hand: level 50, a streak of 400, perfect days and a beaten boss in the
        future, time travel. The game takes it (it is the player's own business), the time travel not."""
        content = json.loads(self.export())
        content["tables"]["player"][0].update(level=50, streak=400, best_streak=400)
        content["tables"]["days"].append({"day": "2026-12-20", "planned": 3, "done": 3, "pause": 0})
        content["tables"].setdefault("bosses", []).append({
            "id": 999, "key": next(iter(BOSSES)), "strength": 1, "hp_max": 10, "hp": 0,
            "start_day": "2026-12-20", "end_day": "2026-12-21", "status": "defeated"})
        content["tables"]["bosses"].append({   # beaten today, the import day: counted from today on
            "id": 998, "key": next(iter(BOSSES)), "strength": 1, "hp_max": 10, "hp": 0,
            "start_day": "2026-12-08", "end_day": "2026-12-14", "status": "defeated"})
        content["account"] = {"test_account": 0, "time_offset": 600}
        self.import_(json.dumps(content))
        account = accounts.get(self.db, self.anna)
        self.assertFalse(account["test_account"])
        self.assertEqual(account["time_offset"], 0)                       # no time travel without TEST
        self.assertEqual(game.player(self.db, self.anna)["level"], 50)    # the game is the player's own business
        self.assertIsNone(self.db.execute("SELECT 1 FROM days WHERE user_id = ? AND day >= '2026-12-08'",
                                          (self.anna,)).fetchone())       # made-up days from the import day on
        self.assertIsNone(self.db.execute("SELECT 1 FROM bosses WHERE user_id = ? AND start_day >= '2026-12-08'",
                                          (self.anna,)).fetchone())

    def test_outage_days_come_along_but_never_from_the_future(self):
        """A day without a battle that still pays: a file must not be able to bring one along (game/outage.py)."""
        self.db.executemany("INSERT INTO pauses (user_id, day, outage) VALUES (?, ?, ?)",
                            [(self.anna, "2026-12-05", 1), (self.anna, "2026-12-08", 1), (self.anna, "2026-12-10", 2), (self.anna, "2026-12-11", 0)])
        self.db.execute("UPDATE player SET outage_news = '{}' WHERE user_id = ?", (self.anna,))
        text = self.export()

        def days():
            return [(r["day"][8:], r["outage"]) for r in self.db.execute("SELECT * FROM pauses WHERE user_id = ? ORDER BY day", (self.anna,))]
        self.import_(text)   # this server's own file: today may well be an outage day
        self.assertEqual(days(), [("05", 1), ("08", 1), ("11", 0)])
        self.assertIsNone(game.player(self.db, self.anna)["outage_news"])   # told on the server it happened on
        content = json.loads(text)
        content["tables"]["days"][0]["gold"] = 1   # changed by hand: nothing from the import day on
        self.import_(json.dumps(content))
        self.assertEqual(days(), [("05", 1), ("11", 0)])

    def test_the_days_the_server_was_off_since_the_backup_are_no_missed_days(self):
        """Exported on Tuesday, off from Wednesday to Friday, imported on Saturday."""
        text = self.export()
        utc = lambda day: int(datetime(2026, 12, day, 0, 0).timestamp())
        for gap in (True, False):   # without a gap they were missed, as ever
            with self.subTest(gap=gap):
                self.now = datetime(2026, 12, 12, 9, 0)
                self.db.execute("DELETE FROM outages")
                if gap:
                    self.db.execute("INSERT INTO outages (start, end) VALUES (?, ?)", (utc(9), utc(12)))
                self.import_(text)
                game.settle(self.db, self.anna, self.now)
                off = [r["day"][8:] for r in self.db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = 1 ORDER BY day", (self.anna,))]
                fought = {r["day"][8:] for r in self.db.execute("SELECT day FROM battles WHERE user_id = ?", (self.anna,))}
                self.assertEqual(off, ["09", "10", "11"] if gap else [])
                self.assertEqual(fought & {"09", "10", "11"}, set() if gap else {"09", "10", "11"})

    def test_a_boss_of_an_older_version_comes_along(self):
        """The Grumble Ghost is gone from the game: a beaten one still counts, one that still stands becomes another boss."""
        content = json.loads(self.export())
        ghost = {"key": "grumble_ghost", "strength": 1.15, "hp_max": 90, "hp": 40, "end_day": "2026-12-12"}
        content["tables"]["bosses"] = [ghost | {"id": 1, "hp": 0, "start_day": "2026-11-20", "status": "defeated"},
                                       ghost | {"id": 2, "start_day": "2026-12-06", "status": "active"}]
        text = json.dumps(content)
        self.assertEqual(backup.read(self.db, self.anna, self.now, KEY, text)[1]["unknown"], [])
        self.import_(text)
        bosses = [(r["key"], r["status"], r["hp"]) for r in self.db.execute(
            "SELECT * FROM bosses WHERE user_id = ? ORDER BY id", (self.anna,))]
        self.assertEqual(bosses, [("grumble_ghost", "defeated", 0), ("doomscroll_eye", "active", 40)])

    def test_test_account_stays_test(self):
        self.db.execute("UPDATE accounts SET test_account = 1 WHERE id = ?", (self.anna,))
        text = self.export()
        self.db.execute("UPDATE accounts SET test_account = 0 WHERE id = ?", (self.anna,))
        facts = backup.read(self.db, self.anna, self.now, KEY, text)[1]
        self.assertTrue(facts["trusted"] and facts["test"])
        self.import_(text)
        self.assertTrue(accounts.get(self.db, self.anna)["test_account"])

    def test_wrong_password_changes_nothing(self):
        text = self.export()
        game.add_quest(self.db, self.anna, self.now, "Stays", "todo")
        with self.assertRaises(game.GameError) as e:
            self.import_(text, password="wrong")
        self.assertEqual(e.exception.key, "error.wrong_old_password")
        self.assertIn(("todo", "Stays"), self.quests(self.anna))

    def test_broken_files_are_refused(self):
        content = json.loads(self.export())
        for text in ("no json", "[]", json.dumps({"kwesto": 1}), json.dumps(content | {"kwesto": 0}),
                     json.dumps(content | {"tables": {"quests": "many"}})):
            with self.assertRaises(game.GameError):
                self.import_(text)
        bad_row = json.loads(self.export())
        bad_row["tables"]["quests"][0]["weight"] = 99   # the database's CHECK refuses it
        with self.assertRaises(game.GameError) as e:
            self.import_(json.dumps(bad_row))
        self.assertEqual(e.exception.key, "error.import_bad_file")
        for empty in ("", " ‮ ", 5):   # no title (only a direction marker) or no text at all
            bad_row["tables"]["quests"][0] |= {"weight": 2, "title": empty}
            with self.assertRaises(game.GameError) as e:
                self.import_(json.dumps(bad_row))
            self.assertEqual(e.exception.key, "error.import_bad_file")

    def refused(self, content):
        with self.assertRaises(game.GameError) as e:
            self.import_(json.dumps(content))
        self.assertEqual(e.exception.key, "error.import_bad_file")

    def test_impossible_numbers_are_refused(self):
        """xp = 1e300 once made give_xp loop forever (1e300 - 100 == 1e300) and stopped the server for
        everyone. Numbers are capped, INTEGER columns take whole numbers only, the hero must be possible."""
        for change in ({"xp": 1e300}, {"xp": 10**10}, {"xp": 2.5}, {"xp": 100}, {"xp": -1}, {"level": 3, "xp": 200},
                       {"level": 0}, {"level": None}):
            content = json.loads(self.export())
            content["tables"]["player"][0].update(change)
            self.refused(content)
        content = json.loads(self.export())
        content["tables"]["player"][0].update(level=3, xp=190)   # fine before v0.10 (+50 per level: 200), above today's 180
        self.import_(json.dumps(content))
        self.assertEqual(game.player(self.db, self.anna)["xp"], 190)
        content = json.loads(self.export())
        content["tables"]["player"][0]["gold"] = -5   # a debt (FORMAT 4, game.add_gold): a real game can have one
        self.import_(json.dumps(content))
        self.assertEqual(game.player(self.db, self.anna)["gold"], -5)
        content = json.loads(self.export())
        content["tables"]["pet"] = [{"species": "fox", "name": None, "level": 0, "xp": 0}]   # level 0: endless loop
        self.refused(content)
        content["tables"]["pet"] = [{"species": "fox", "name": None, "level": 2, "xp": 0, "back_on": "soon"}]   # days are counted from it
        self.refused(content)
        content["tables"]["pet"] = [{"species": "fox", "name": None, "level": 2, "xp": 0, "fed_on": "soon"}]
        self.refused(content)
        content["tables"]["pet"] = [{"species": "fox", "name": None, "level": 45, "xp": 4501}]   # too much even for the old curve
        self.refused(content)
        content["tables"]["pet"] = [{"species": "fox", "name": None, "level": 45, "xp": 4300, "fed_on": "2026-12-24"}]
        self.import_(json.dumps(content))   # fine before v0.14 (100 x level), above today's 2,000
        self.assertEqual(game.pet(self.db, self.anna)["xp"], 4300)
        self.assertEqual(len(self.quests(self.anna)), 6)   # the real game is untouched

    def test_a_level_no_game_can_reach_is_refused(self):
        """Work grows with the level: a made-up billion kept the server busy for minutes at every lost battle."""
        pet = {"species": "fox", "name": None, "xp": 0}
        for level, fine in ((backup.LEVEL_MAX, True), (backup.LEVEL_MAX + 1, False), (10**9, False)):
            for table, row in (("player", {"level": level, "best_level": level}), ("pet", pet | {"level": level})):
                content = json.loads(self.export())
                content["tables"][table] = [(content["tables"][table][0] if table == "player" else {}) | row]
                if fine:
                    self.import_(json.dumps(content))
                else:
                    self.refused(content)

    def test_xp_for_thousands_of_levels_at_once_are_refused(self):
        """The old curve had no end, so a high level allowed XP for any number of level-ups at the next tick:
        each one brings a message, a line in the chronicle and an item. Older files may still hold a bit more."""
        old_hero, old_pet = 100 + 50 * (game.XP_LEVEL_STEP_UNTIL - 1), 100 * game.XP_LEVEL_STEP_UNTIL
        for table, most in (("player", old_hero), ("pet", old_pet)):
            for xp, fine in ((most - 1, True), (most, False)):
                content = json.loads(self.export())
                row = content["tables"]["player"][0] if table == "player" else {"species": "fox", "name": None}
                content["tables"][table] = [row | {"level": 5000, "xp": xp}]
                if not fine:
                    self.refused(content)
                    continue
                self.import_(json.dumps(content))
                todo = self.quests(self.anna)["todo", "Boxes"]["id"]
                messages = game.check_quest(self.db, self.anna, self.now, todo)
                self.assertLess(len([m for m in messages if "level_up" in m["key"]]), 6)

    def changed(self, table, row=-1, **values):
        """Anna's file with one row of a table changed."""
        content = json.loads(self.export())
        content["tables"][table][row].update(values)
        return content

    def test_text_where_a_number_belongs_is_refused(self):
        """The page puts numbers into its HTML as they are, so a text there would bring its own markup, and with a
        text as gold the game would not even open."""
        game.active_boss(self.db, self.anna, "2026-12-08", self.now)
        for table, column in (("player", "gold"), ("player", "streak"), ("quests", "streak"), ("days", "done"), ("days", "gold"),
                              ("bosses", "hp"), ("bosses", "strength"), ("completions", "bonus_xp"), ("habit_taps", "taps")):
            content = json.loads(self.export())
            rows = content["tables"][table] or [{"quest_id": content["tables"]["quests"][0]["id"], "day": "2026-12-07"}]
            content["tables"][table] = rows
            self.import_(json.dumps(content))   # fine as it is …
            content = json.loads(json.dumps(content))
            rows[-1][column] = "<i>5</i>"
            self.refused(content | {"tables": content["tables"] | {table: rows}})   # … refused with the text
        with self.assertRaises(ValueError):
            backup.check_value("5", "REAL")
        self.assertEqual([backup.check_value(v, k) for v, k in (("5", "TEXT"), (2.0, "INTEGER"), (1.5, "REAL"), (None, "INTEGER"))],
                         ["5", 2, 1.5, None])

    def test_a_day_that_is_no_date_is_refused(self):
        for table, column in (("quests", "created_day"), ("quests", "due"), ("player", "died_on"), ("battles", "day"),
                              ("battles", "deadline"), ("events", "time"), ("habit_taps", "day"), ("days", "day")):
            for odd in ("<b>soon</b>", 20261207):
                self.refused(self.changed(table, **{column: odd}))
        self.refused(self.changed("events", params="[]"))   # an event's values are always an object
        self.import_(json.dumps(self.changed("quests", due="")))   # empty is no day
        self.assertEqual({q["due"] for q in self.quests(self.anna).values()}, {None})

    def test_every_day_column_is_checked(self):
        """A new column with a game day must go into backup.DAYS, or a file could put anything there."""
        left_out = {("encounters", "until"), ("phases", "start"), ("moods", "day")}   # such a row is let go instead
        files = [self.export()] + [f.read_text() for f in (Path(__file__).parent / "fixtures").glob("*.json")]
        for tables in (json.loads(text)["tables"] for text in files):
            found = {(table, column) for table, rows in tables.items() for row in rows for column, value in row.items()
                     if re.fullmatch(r"\d{4}-\d\d-\d\d", str(value))}
            self.assertEqual({(t, c) for t, c in found - left_out if c not in backup.DAYS.get(t, [])}, set())

    def test_a_battle_without_an_end_is_refused(self):
        """Its deadline is over, so it runs on its own: a billion turns against a boss with a billion HP would keep the
        server busy for hours, for everyone."""
        game.active_boss(self.db, self.anna, "2026-12-08", self.now)
        content = json.loads(self.export())
        content["tables"]["bosses"][-1].update(hp=10**9, hp_max=10**9, start_day="2026-12-07")
        battle = content["tables"]["battles"][-1]
        battle["deadline"] = "2026-12-08T01:00:00"
        plan, state = json.loads(battle["plan"]), json.loads(battle["state"])
        for odd_plan, odd_state in (({"turns": 10**9}, {}), ({}, {"turn_i": -10**9}), ({"turns": "many"}, {}), ({}, {"attack_i": -1})):
            battle.update(plan=json.dumps(plan | odd_plan), state=json.dumps(state | odd_state))
            self.refused(content)
        battle.update(plan=json.dumps(plan), state="{}")   # a battle that forgot where it stands
        self.refused(content)
        battle.update(state=json.dumps(state))
        self.import_(json.dumps(content))
        game.settle(self.db, self.anna, self.now)
        self.assertIsNone(game.open_battle(self.db, self.anna))   # it ran, and it ended

    def test_a_file_that_breaks_later_is_refused(self):
        """The day change works, but the open battle can't be won: only a pet wins alone (Lucky Day), and there is none."""
        game.active_boss(self.db, self.anna, "2026-12-08", self.now)
        content = json.loads(self.export())
        content["tables"]["bosses"][-1].update(hp=0, start_day="2026-12-07")
        battle = content["tables"]["battles"][-1]
        battle["plan"] = json.dumps(json.loads(battle["plan"]) | {"budget": 0})
        self.refused(content)
        self.assertEqual(len(self.quests(self.anna)), 6)   # the real game is untouched

    def test_wishes_without_a_pet_are_dropped(self):
        """Ticking such a quest would thank a pet that isn't there."""
        content = json.loads(self.export())
        walk = next(q["id"] for q in content["tables"]["quests"] if q["title"] == "Walk")
        content["tables"]["wishes"] = [{"quest_id": walk, "day": "2026-12-08"}]
        self.import_(json.dumps(content))
        game.check_quest(self.db, self.anna, self.now, self.quests(self.anna)["daily", "Walk"]["id"])
        self.assertEqual(game.hearts(self.db, self.anna), 0)

    def test_honest_numbers_still_fit(self):
        """3.0 is a whole number (some tools write it so), REAL columns keep their halves, too much HP
        or too many milestones are moved into the range like a long text is cut."""
        content = json.loads(self.export())
        content["tables"]["player"][0].update(xp=99.0, hp=500)
        content["tables"]["days"][0]["done"] = 1.5
        next(q for q in content["tables"]["quests"] if q["kind"] == "project")["milestones"] = 10**6
        self.import_(json.dumps(content))
        hero = game.player(self.db, self.anna)
        self.assertEqual((hero["xp"], type(hero["xp"]), hero["hp"]), (99, int, game.HP_MAX))
        project = self.quests(self.anna)["project", "Move"]
        self.assertEqual(project["milestones"], game.PROJECT_MILESTONES_MAX)
        self.assertIn(1.5, [r["done"] for r in self.db.execute("SELECT done FROM days WHERE user_id = ?", (self.anna,))])

    def test_reminders_come_along_and_old_or_odd_ones_are_off(self):
        """Reminders travel with the backup. A file from before them has none: all off. A value this
        version does not offer turns only that reminder off, the file is still read."""
        walk = self.quests(self.anna)["daily", "Walk"]["id"]
        game.edit_quest(self.db, self.anna, self.now, walk, "Walk", 2, "* * *",
                        reminder={"remind_time": "07:15", "remind_on": True})
        content = json.loads(self.export())
        self.import_(json.dumps(content))
        mine = self.quests(self.anna)
        self.assertEqual((mine["daily", "Walk"]["remind_time"], mine["daily", "Walk"]["remind_on"]), ("07:15", 1))
        for q in content["tables"]["quests"]:   # a file from before reminders
            for column in game.REMIND_COLUMNS:
                q.pop(column, None)
        self.import_(json.dumps(content))
        self.assertEqual({(q["remind_time"], q["remind_on"], q["remind_before"]) for q in self.quests(self.anna).values()},
                         {(None, 0, None)})
        rows = content["tables"]["quests"]
        next(q for q in rows if q["title"] == "Walk").update(remind_time="07:61", remind_on=1)   # no such time
        next(q for q in rows if q["title"] == "Move").update(remind_before=5)                  # not on the list
        next(q for q in rows if q["title"] == "Boxes").update(remind_before=24)                # a task has no due day
        next(q for q in rows if q["title"] == "Read" and q["kind"] == "habit").update(remind_time="08:00", remind_on=1)
        self.import_(json.dumps(content))
        self.assertEqual({(q["remind_time"], q["remind_on"], q["remind_before"]) for q in self.quests(self.anna).values()},
                         {(None, 0, None)})

    def test_texts_are_cleaned_and_cut_like_in_the_app(self):
        content = json.loads(self.export())
        tax = next(q for q in content["tables"]["quests"] if q["title"] == "Tax")
        tax |= {"title": "Tax‮" + "x" * 300, "note": "Line\t1  \n\n\n\nLine 2" + "y" * 5000}
        next(q for q in content["tables"]["quests"] if q["title"] == "Move")["note"] = "p" * 20_000
        content["tables"]["checklist"][0]["text"] = "forms\x00" + "z" * 500
        self.import_(json.dumps(content))
        tax = next(q for (kind, title), q in self.quests(self.anna).items() if title.startswith("Tax"))
        self.assertEqual(tax["title"], "Tax" + "x" * (game.TITLE_MAX - 3))   # marker gone, cut to the limit
        self.assertEqual(len(tax["note"]), game.NOTE_MAX)
        self.assertEqual(len(self.quests(self.anna)["project", "Move"]["note"]), game.PROJECT_NOTE_MAX)
        self.assertTrue(tax["note"].startswith("Line    1\n\nLine 2y"))   # tab → spaces, one empty line
        text = self.db.execute("SELECT text FROM checklist WHERE quest_id = ?", (tax["id"],)).fetchone()["text"]
        self.assertEqual(text, "forms" + "z" * (game.CHECKLIST_TEXT_MAX - 5))

    def test_an_erased_quest_travels_without_its_texts_and_stays_erased(self):
        tax = self.quests(self.anna)["todo", "Tax"]
        game.to_trash(self.db, self.anna, self.now, tax["id"])
        game.purge_quest(self.db, self.anna, self.now, tax["id"])   # done yesterday: in the archive
        text = self.export()
        self.assertNotIn('"Tax"', text)
        self.assertNotIn("forms", text)   # its checklist is gone too
        content = json.loads(text)
        erased = next(q for q in content["tables"]["quests"] if q["purged"])
        erased |= {"title": "Tax again", "note": "back?"}   # an edited file can't bring a text back either
        self.import_(json.dumps(content))
        q = self.db.execute("SELECT * FROM quests WHERE user_id = ? AND purged IS NOT NULL", (self.anna,)).fetchone()
        self.assertEqual((q["title"], q["note"], q["kind"], q["done_day"]), ("", None, "todo", tax["done_day"]))
        self.assertEqual(game.archive(self.db, self.anna, self.now)["entries"], [])

    def test_a_finish_in_the_chronicle_follows_the_project_to_its_new_id(self):
        """Otherwise taking the last task back on the same day would leave the finish in the chronicle."""
        game.settle(self.db, self.ben, self.now)
        move = game.add_quest(self.db, self.ben, self.now, "Garden", "project")
        task = game.add_quest(self.db, self.ben, self.now, "Dig", "todo", project_id=move)
        game.check_quest(self.db, self.ben, self.now, task)   # finished today
        text = backup.export(self.db, self.ben, self.now, KEY, False)
        self.import_(text)   # into Anna's account: every quest gets a new id
        new = self.quests(self.anna)
        game.check_quest(self.db, self.anna, self.now, new["todo", "Dig"]["id"])   # taken back
        self.assertIsNone(self.db.execute("SELECT 1 FROM events WHERE user_id = ? AND key = 'event.project_done'",
                                          (self.anna,)).fetchone())

    def test_unknown_things_are_listed_and_skipped(self):
        content = json.loads(self.export())
        content["tables"]["inventory"].append({"id": 999, "item": "laser_sword", "durability": 100, "equipped": 1})
        content["tables"]["quests"][0]["color"] = "red"
        content["tables"]["moons"] = []
        content["kwesto"] = backup.FORMAT + 1
        text = json.dumps(content)
        facts = backup.read(self.db, self.anna, self.now, KEY, text)[1]
        self.assertTrue(facts["newer"])
        self.assertEqual(sorted(facts["unknown"]), ["item:laser_sword", "quests.color", "table:moons"])
        self.import_(text)
        items = [r["item"] for r in self.db.execute("SELECT item FROM inventory WHERE user_id = ?", (self.anna,))]
        self.assertNotIn("laser_sword", items)
        self.assertEqual(len(self.quests(self.anna)), 6)

    def test_settings_travel_in_the_all_kind(self):
        prefs.set_language(self.db, self.anna, "en")
        prefs.set_prefs(self.db, self.anna, {"font": "large"})
        game.set_battle_deadline(self.db, self.anna, 20)
        prefs.set_custom_css(self.db, self.anna, "h1 { color: gold }")
        self.assertNotIn('"settings"', self.export())
        content = json.loads(self.export(settings=True))
        content["settings"]["timezone"] = "Mars/Base"   # unknown here: skipped and named
        self.import_(json.dumps(content), uid=self.ben, password="secret456")
        ben = accounts.get(self.db, self.ben)
        self.assertEqual((ben["language"], ben["battle_deadline_hour"]), ("en", 20))
        self.assertEqual(prefs.prefs(ben)["font"], "large")
        self.assertEqual(ben["custom_css"], "h1 { color: gold }")
        self.assertEqual(ben["timezone"], "")
        # A file from a newer server may hold a display setting this one doesn't know: only that one is left out.
        content["settings"]["prefs"] |= {"hover_cards": True, "font": "huge", "calm": True}
        messages = self.import_(json.dumps(content), uid=self.ben, password="secret456")
        kept = prefs.prefs(accounts.get(self.db, self.ben))
        self.assertTrue(kept["calm"])
        self.assertEqual(kept["font"], "large")   # the old value stays when the new one is unknown
        self.assertNotIn("hover_cards", kept)
        self.assertIn(game.msg("msg.import_setting_skipped", setting="display"), messages)
        # Files from before the own CSS existed have no custom_css: Ben's stays as it is.
        del content["settings"]["custom_css"]
        self.import_(json.dumps(content), uid=self.ben, password="secret456")
        self.assertEqual(accounts.get(self.db, self.ben)["custom_css"], "h1 { color: gold }")


if __name__ == "__main__":
    unittest.main()
