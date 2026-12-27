"""Tests for the web server's API: starts the server in the background and talks to it like a browser.
Login and accounts: test_server_login.py; static files, headers and the log: test_server_static.py.
Run with:  python3 -m unittest discover tests
"""
import json
import sqlite3
import time
from unittest import mock

from server_base import ADMIN, ServerCase, courses, server  # sets the path to app/ and the test data folder first


class TestServer(ServerCase):
    """The game's API over HTTP: the routes, their errors, the app's and Home Assistant's answers."""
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

    def test_2_flow(self):
        self.log_in()
        status, body, _ = self.request("/api/quests", {"title": "Brush teeth", "kind": "daily", "weight": 2})
        self.assertEqual(status, 200, body)
        qid = json.loads(body)["id"]
        xp = json.loads(self.request("/api/state")[1])["player"]["xp"]   # other test files play this game, too
        self.assertEqual(self.request(f"/api/quests/{qid}/check", {})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual(state["player"]["xp"], xp + 20)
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

    def test_9_a_gap_is_known_before_the_days_are_settled(self):
        """The server's very first request after it was off for five days: outage days, not five missed days."""
        self.log_in()
        self.assertEqual(self.request("/api/quests", {"title": "Water the plants", "kind": "daily", "weight": 2})[0], 200)
        db, now = server.DB, int(time.time())

        def clean():   # the other tests closed today and go on with this account
            for table in ("battles", "days", "pauses"):
                db.execute(f"DELETE FROM {table} WHERE user_id = 1")
            db.execute("DELETE FROM outages")
            db.execute("UPDATE player SET outage_news = NULL WHERE user_id = 1")
            db.commit()
        clean()
        self.addCleanup(clean)
        db.execute("UPDATE player SET trial_day = NULL, settled_until = date('now', '-7 days') WHERE user_id = 1")
        db.execute("UPDATE quests SET created_day = date('now', '-9 days'), start_day = NULL WHERE title = 'Water the plants'")
        db.execute("UPDATE site SET value = ? WHERE key = 'heartbeat'", (str(now - 5 * 86400),))
        db.commit()
        state = json.loads(self.request("/api/state")[1])
        self.assertGreaterEqual(len(state["outage_news"]["days"]), 4)
        missed = {r["day"] for r in db.execute("SELECT day FROM battles WHERE user_id = 1")}
        self.assertTrue(missed)   # the days before the gap are settled as always
        self.assertEqual(missed & set(state["outage_news"]["days"]), set())
        self.assertGreaterEqual(int(db.execute("SELECT value FROM site WHERE key = 'heartbeat'").fetchone()[0]), now)

    def test_2_health_looks_at_the_database(self):
        self.assertEqual(self.request("/health")[:2], (200, b"ok"))
        with mock.patch.dict(server.snapshots.TROUBLE, damaged="page 5 is broken"):
            self.assertEqual(self.request("/health")[:2], (503, b"not ok"))   # says nothing more to the outside
        with mock.patch.object(server, "DB_FILE", server.DATA / "gone.db"):
            self.assertEqual(self.request("/health")[0], 503)
        with mock.patch.object(server, "HEALTH_WAIT_SECONDS", 0.05), server.LOCK:   # a request hangs
            self.assertEqual(self.request("/health")[0], 503)
        self.assertEqual(self.request("/health")[0], 200)

    def test_2_only_the_admin_sees_how_the_server_is(self):
        self.log_in()
        self.assertEqual(json.loads(self.request("/api/state")[1])["server"], {"copy": None, "failed": None, "damaged": False})
        broken = sqlite3.DatabaseError("database disk image is malformed")
        broken.sqlite_errorcode = sqlite3.SQLITE_CORRUPT
        with mock.patch.dict(server.snapshots.TROUBLE), mock.patch.object(server.game, "state", side_effect=broken):
            self.assertEqual(self.request("/api/state")[0], 500)
            self.assertEqual(server.snapshots.TROUBLE["damaged"], "database disk image is malformed")   # noticed at once
        self.assertIsNone(server.snapshots.TROUBLE["damaged"])

    def test_2_outages_belong_to_the_admin(self):
        self.log_in()
        view = json.loads(self.request("/api/outages")[1])
        self.assertEqual((view["protect"], len(view["days"])), (True, 8))
        self.assertEqual(self.request("/api/outages/protect", {"on": False})[0], 200)
        self.assertFalse(json.loads(self.request("/api/outages")[1])["protect"])
        self.assertEqual(self.request("/api/outages/protect", {"on": True})[0], 200)
        for wrong in ({}, {"on": 1}):
            self.assertEqual(self.request("/api/outages/protect", wrong)[0], 400)
        self.assertEqual(self.request("/api/outages/mark", {"days": ["2020-01-01"]})[0], 400)
        self.assertEqual(self.request("/api/outage/seen", {})[0], 200)
        self.assertEqual(self.request("/api/accounts", {"name": "Player", "password": "secret123"} | ADMIN)[0], 200)
        type(self).cookie = None
        self.assertEqual(self.request("/api/outages")[0], 401)
        self.log_in("Player", "secret123")
        for path, data in (("", None), ("/protect", {"on": False}), ("/mark", {"days": [view["days"][0]["day"]]})):
            self.assertEqual(self.request("/api/outages" + path, data)[0], 403)
        type(self).cookie = None
        self.log_in()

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
        self.assertIn("later", json.loads(body))   # the day the page says "Saved for …", or null
        qid = json.loads(body)["id"]
        self.request(f"/api/quests/{qid}/edit", {"title": "Pills", "weight": 2, "rhythm": "* * *"})
        quest = next(q for q in json.loads(self.request("/api/state")[1])["quests"] if q["id"] == qid)
        self.assertEqual((quest["remind_time"], quest["remind_on"], quest["remind_before"]), ("08:15", 1, None))
        status, body, _ = self.request(f"/api/quests/{qid}/edit", {"title": "Pills", "weight": 2, "rhythm": "* * *",
                                                                   "remind_time": "08:60"})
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

    def test_catch_up_option_and_let_go(self):
        self.log_in()
        new = json.loads(self.request("/api/quests", {"title": "Laundry", "kind": "daily", "rhythm": "* * 1", "catch_up": True})[1])
        quest = next(q for q in json.loads(self.request("/api/state")[1])["quests"] if q["id"] == new["id"])
        self.assertEqual((quest["catch_up"], quest["catch_up_open"]), (1, None))
        self.assertEqual(self.request(f"/api/quests/{new['id']}/let-go", {})[0], 400)   # nothing open to let go
        self.assertTrue(json.loads(self.request("/api/rhythm", {"expression": "* * 1"})[1])["gaps"])
        self.request(f"/api/quests/{new['id']}/delete", {})

    def test_archive_and_trash_bin_routes(self):
        self.log_in()
        post = lambda path: self.request(path, {})[0]
        titles = lambda place: [q["title"] for q in json.loads(self.request(f"/api/{place}")[1])["entries"]]
        quest = json.loads(self.request("/api/quests", {"title": "Old chair", "kind": "todo"})[1])["id"]
        self.assertEqual(post(f"/api/quests/{quest}/archive"), 200)
        server.DB.execute("UPDATE quests SET deleted_from = '2020-01-01' WHERE id = ?", (quest,))   # long ago
        server.DB.commit()
        self.assertIn("Old chair", titles("archive"))
        self.assertEqual(json.loads(self.request(f"/api/archive/{quest}")[1])["quest"]["title"], "Old chair")
        self.assertEqual(post(f"/api/archive/{quest}/trash"), 200)
        self.assertEqual((titles("trash"), json.loads(self.request("/api/archive")[1])["trash"]), (["Old chair"], 1))
        self.assertEqual(post(f"/api/trash/{quest}/archive"), 200)
        self.assertEqual(post(f"/api/trash/{quest}/purge"), 400)   # only in the trash bin
        self.assertEqual(post(f"/api/archive/{quest}/trash"), 200)
        self.assertEqual(post(f"/api/trash/{quest}/purge"), 200)
        self.assertEqual(post("/api/trash/empty"), 400)   # without saying what was seen
        mark = json.loads(self.request("/api/trash")[1])["mark"]
        self.assertEqual(self.request("/api/trash/empty", {"mark": mark})[0], 200)
        self.assertEqual(titles("trash"), [])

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
        self.assertIsInstance(json.loads(self.request("/api/widget?projects=1")[1])["projects"], list)
        # The game's id comes with every answer, the same one as long as the game is not replaced
        self.assertRegex(answer["game"], "^[0-9a-f]{16}$")
        self.assertEqual(json.loads(self.request("/api/widget?habits=1")[1])["game"], answer["game"])
        self.request("/api/settings", {"prefs": {k: True for k in off} | {"remind_sticky": False}})

    def test_4_queued_ticks_and_taps_name_their_game(self):
        """After an import or a new game an old quest id may be another quest: what the app queued in
        the old game is refused before any quest is looked up. Without "game" (older app) as before."""
        self.log_in()   # the tests before talk as Home Assistant, without the cookie
        mine = json.loads(self.request("/api/widget")[1])["game"]
        tick = {"done": True, "day": "2026-01-01", "queued": True}
        tap = {"queued": True, "day": "2026-01-01", "tap": "t1"}
        for path, data in (("/api/quests/999999/check", tick), ("/api/quests/999999/tap", tap)):
            status, body, _ = self.request(path, data | {"game": "0123456789abcdef"})
            self.assertEqual((status, json.loads(body)["error"]), (400, "error.other_game"), path)
            for same in ({"game": mine}, {}):   # the right game, or an app that sends none: on to the usual checks
                self.assertNotEqual(json.loads(self.request(path, data | same)[1])["error"], "error.other_game", path)
        # Not queued: the field is ignored
        self.assertNotEqual(json.loads(self.request("/api/quests/999999/check", {"game": "x"})[1])["error"], "error.other_game")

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
        # The reset takes the labels along: a saved list filter must not keep pointing at their ids
        bug = json.loads(self.request("/api/labels", {"name": "Bug", "color": 3})[1])["id"]
        view = server.prefs.list_default("todo") | {"labels": [bug]}
        self.assertEqual(self.request("/api/settings", {"prefs": {"lists": {"todo": view}}})[0], 200)
        self.assertEqual(self.request("/api/dev/reset", {})[0], 200)
        state = json.loads(self.request("/api/state")[1])
        self.assertEqual((state["labels"], state["account"]["prefs"]["lists"]["todo"]["labels"]), ([], []))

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

    def test_9_stats_hold_no_other_players(self):
        # The leaderboard is gone (v0.12): the statistics are the player's own numbers only.
        self.log_in()
        status, body, _ = self.request("/api/stats")
        self.assertEqual(status, 200)
        self.assertNotIn("leaderboard", json.loads(body))
        # One quest's calendar needs the login too, and answers only for a quest of one's own
        self.assertEqual(self.request("/api/stats/quest/999")[0], 400)
