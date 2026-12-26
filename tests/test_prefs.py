"""Tests for the account settings (prefs.py): display prefs, list views, own CSS, language, clock.
Run with:  python3 -m unittest discover tests"""
import json
import sys
import unittest
from unittest import mock
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import fast_hash  # noqa: E402,F401  (cheap password hash, see there)

import accounts  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402
import prefs  # noqa: E402


class TestPrefs(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")

    def tearDown(self):
        self.db.close()

    def error(self, function, *args):
        """Runs the function, expects a GameError and returns its key."""
        with self.assertRaises(game.GameError) as e:
            function(self.db, *args)
        return e.exception.key

    def test_time_zone(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        for zone in ("Mars/Base", 42):
            with self.assertRaises(game.GameError):
                prefs.set_clock(self.db, uid, zone=zone)
        accounts.clock("Pacific/Auckland")   # the real clock works with a real zone
        # A fixed fake clock: the server says 2:00, the zone says 5:00. The game day would jump
        # from Monday (before 4:00) to Tuesday, so the change waits for the next game day.
        night = {"": datetime(2026, 12, 8, 2, 0), "Asia/Tokyo": datetime(2026, 12, 8, 5, 0)}
        with mock.patch.object(accounts, "clock", night.get):
            self.assertTrue(prefs.set_clock(self.db, uid, zone="Asia/Tokyo"))
            self.assertEqual(accounts.get(self.db, uid)["timezone"], "")
        day = {"": datetime(2026, 12, 8, 10, 0), "Asia/Tokyo": datetime(2026, 12, 8, 13, 0)}
        with mock.patch.object(accounts, "clock", day.get):
            account = prefs.apply_clock(self.db, accounts.get(self.db, uid))   # the next request takes it
            self.assertEqual(account["timezone"], "Asia/Tokyo")
            self.assertEqual(accounts.now(account), day["Asia/Tokyo"])
            self.assertTrue(prefs.set_clock(self.db, uid, zone=""))   # empty = back to the server's clock, from tomorrow

    def test_language(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        prefs.set_language(self.db, uid, "de")
        self.assertEqual(accounts.view(accounts.get(self.db, uid))["language"], "de")
        with self.assertRaises(game.GameError):
            prefs.set_language(self.db, uid, "xx")

    def test_display_prefs_live_in_the_account(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        shown = lambda: accounts.view(accounts.get(self.db, uid))["prefs"]
        self.assertIsNone(shown())   # never saved: the browser may hand over its old ones
        prefs.set_prefs(self.db, uid, {"font": "large", "done": "fold"})
        prefs.set_prefs(self.db, uid, {"confirm_delete": False})   # a second change keeps the first
        self.assertEqual(shown() | {"lists": None}, {"lists": None, "start": "quests", "bag": "all", "font": "large", "calm": False, "vibrate": True, "sound": False, "rail": False,
                                   "done": "fold", "confirm_delete": False, "trash_days": 30, "weight": 2, "milestones": 1,
                                   "sort": "weight", "theme": "glut", "bars": "standard", "css": True, "date": "auto", "clock": "24",
                               "cal_projects": True, "cal_todos": True, "cal_pauses": False, "cal_names": True,
                               "remind_battle": True, "remind_result": True, "remind_badge": True, "remind_evening": True, "remind_hour": 21,
                               "remind_daily": True, "remind_due": True, "remind_week_goal": True, "remind_hp": True, "remind_lonely": True,
                               "remind_overdue": True, "remind_encounter": True, "remind_goal": True, "remind_morning": False, "remind_morning_hour": 8,
                               "remind_review": False, "remind_sticky": False, "remind_promote": False, "tour": [],
                               "order": ["daily", "todo", "project", "habit"], "smart": False, "compact": False, "raid_open": False, "task_group": "section"})
        # glut, auto and 24 are the defaults: a color scheme nobody chose yet shows Glut (the new standard)
        prefs.set_prefs(self.db, uid, {"weight": 3, "sort": "title", "theme": "contrast"})
        self.assertEqual((shown()["weight"], shown()["sort"], shown()["theme"]), (3, "title", "contrast"))
        prefs.set_prefs(self.db, uid, {"date": "iso", "clock": "12"})
        self.assertEqual((shown()["date"], shown()["clock"]), ("iso", "12"))
        prefs.set_prefs(self.db, uid, {"vibrate": False})   # on by default, the player can switch it off
        self.assertIs(shown()["vibrate"], False)
        for theme in ("forest", "glut", "ocean", "rubin", "verlies", "arcade", "handheld", "siegel", "kohle"):   # the extra schemes are accepted like the first four
            prefs.set_prefs(self.db, uid, {"theme": theme})
            self.assertEqual(shown()["theme"], theme)
        prefs.set_prefs(self.db, uid, {"bars": "icons"})
        self.assertEqual(shown()["bars"], "icons")
        self.assertEqual(self.error(prefs.set_prefs, uid, {"bars": "dots"}), "error.invalid_input")
        # Old "lava" (from a backup or an old browser) is saved as Glut, and the default is Glut too.
        prefs.set_prefs(self.db, uid, {"theme": "lava"})
        self.assertEqual(shown()["theme"], "glut")
        self.assertEqual(prefs.PREFS["theme"][0], "glut")
        # Unknown names, wrong values and wrong types (1 instead of true) are refused, and then nothing is saved.
        for bad in ({"colour": "red"}, {"font": "huge"}, {"calm": 1}, {"weight": 4}, {"weight": "3"}, {"weight": True},
                    {"sort": "random"}, {"theme": "pink"}, {"font": "small", "start": "x"}, ["font"],
                    {"date": "ymd"}, {"clock": 12}, {"vibrate": 0}, {"milestones": 13}, {"milestones": "4"}):
            self.assertEqual(self.error(prefs.set_prefs, uid, bad), "error.invalid_input")
        self.assertEqual(shown()["font"], "large")
        # The order of the lists on the quest page: always all four, each once
        self.assertEqual(shown()["order"], ["daily", "todo", "project", "habit"])
        prefs.set_prefs(self.db, uid, {"order": ["habit", "todo", "project", "daily"]})
        self.assertEqual(shown()["order"], ["habit", "todo", "project", "daily"])
        for bad in (["daily"], ["daily", "daily", "todo", "habit"], ["daily", "todo", "project", "habit", "task"], "daily", None, [1, 2, 3, 4]):
            self.assertEqual(self.error(prefs.set_prefs, uid, {"order": bad}), "error.invalid_input", bad)

    def test_list_views(self):
        """⇅ and ⏷ above each quest list: saved per list, the others stay; checked like every pref."""
        uid = accounts.create(self.db, "Anna", "secret123")
        lists = lambda: accounts.view(accounts.get(self.db, uid))["prefs"]["lists"]
        prefs.set_prefs(self.db, uid, {"sort": "created"})   # saved before lists existed
        self.assertEqual(lists()["todo"], {"sort": "created", "rev": False, "stars": [1, 2, 3], "today": False, "only": [],
                                           "labels": [], "compact": False})
        daily = {"sort": "streak", "rev": True, "stars": [3], "today": True, "only": ["checklist"]}   # a page before v0.12
        prefs.set_prefs(self.db, uid, {"lists": {"daily": daily}})
        self.assertEqual(lists()["daily"], daily | {"labels": [], "compact": False})
        daily = daily | {"labels": [0, 7], "compact": True}   # 0 = without a label
        prefs.set_prefs(self.db, uid, {"lists": {"daily": daily}})
        self.assertEqual(lists()["daily"], daily)
        self.assertEqual(lists()["habit"]["sort"], "created")   # the others keep the old order
        prefs.set_prefs(self.db, uid, {"sort": "title"})       # the old setting no longer moves them
        self.assertEqual(lists()["daily"]["sort"], "streak")
        good = {"sort": "weight", "rev": False, "stars": [1, 2, 3], "today": False, "only": []}
        for bad in ({"moon": good}, {"daily": good | {"sort": "random"}}, {"habit": good | {"sort": "urgency"}},
                    {"habit": good | {"only": ["checklist"]}}, {"todo": good | {"stars": [4]}},
                    {"todo": good | {"stars": [1, 1]}}, {"todo": good | {"stars": [True]}}, {"todo": good | {"rev": 1}},
                    {"todo": {"sort": "weight"}}, {"todo": good | {"extra": 1}}, ["daily"],
                    {"todo": good | {"compact": 1}}, {"todo": good | {"labels": [1, 1]}},
                    {"todo": good | {"labels": [-1]}}, {"todo": good | {"labels": ["Bug"]}}, {"todo": good | {"labels": [True]}}):
            self.assertEqual(self.error(prefs.set_prefs, uid, {"lists": bad}), "error.invalid_input", bad)
        self.assertEqual(lists()["daily"], daily)
        # Sort by a daily's own time: only dailies have one.
        prefs.set_prefs(self.db, uid, {"lists": {"daily": good | {"sort": "time"}}})
        self.assertEqual(lists()["daily"]["sort"], "time")
        self.assertEqual(self.error(prefs.set_prefs, uid, {"lists": {"todo": good | {"sort": "time"}}}), "error.invalid_input")

    def test_smart_view_and_compact(self):
        """Smart view and compact count for the whole quest page; the old switch per list only decides how it starts."""
        uid = accounts.create(self.db, "Anna", "secret123")
        shown = lambda: accounts.view(accounts.get(self.db, uid))["prefs"]
        prefs.set_prefs(self.db, uid, {"smart": True, "compact": True})
        self.assertEqual((shown()["smart"], shown()["compact"]), (True, True))
        for bad in ({"smart": 1}, {"compact": "yes"}, {"smart": None}):
            self.assertEqual(self.error(prefs.set_prefs, uid, bad), "error.invalid_input", bad)
        view = {"sort": "weight", "rev": False, "stars": [3], "today": False, "only": ["overdue"], "labels": []}
        prefs.set_prefs(self.db, uid, {"lists": {"smart": view}})   # its filter is saved like a list's
        self.assertEqual(shown()["lists"]["smart"]["only"], ["overdue"])
        self.assertEqual(self.error(prefs.set_prefs, uid, {"lists": {"smart": view | {"sort": "title"}}}), "error.invalid_input")
        # Saved before v0.13, with the switch per list: compact only if every list was
        for lists, expected in ((("daily", "todo", "project", "habit"), True), (("daily", "todo"), False)):
            old = {"lists": {name: view | {"only": [], "compact": True} for name in lists}}
            self.db.execute("UPDATE accounts SET prefs = ? WHERE id = ?", (json.dumps(old), uid))
            self.assertIs(shown()["compact"], expected)
            self.assertIs(shown()["smart"], False)

    def test_custom_css(self):
        uid = accounts.create(self.db, "Anna", "secret123")
        css = lambda: accounts.view(accounts.get(self.db, uid))["custom_css"]
        self.assertEqual(css(), "")   # none yet
        prefs.set_custom_css(self.db, uid, "  .card { border-radius: 0 }\n")
        self.assertEqual(css(), ".card { border-radius: 0 }")   # spaces around are trimmed
        prefs.set_prefs(self.db, uid, {"css": False})   # switched off: the text stays
        self.assertEqual(css(), ".card { border-radius: 0 }")
        # Too long or not text is refused, and the old CSS stays.
        for bad in ("x" * (prefs.CUSTOM_CSS_MAX + 1), None, 5, ["a"]):
            self.assertEqual(self.error(prefs.set_custom_css, uid, bad), "error.invalid_input")
        self.assertEqual(css(), ".card { border-radius: 0 }")
        prefs.set_custom_css(self.db, uid, "x" * prefs.CUSTOM_CSS_MAX)   # exactly the limit is fine
        prefs.set_custom_css(self.db, uid, "   ")   # empty = none
        self.assertEqual(css(), "")
        self.assertIsNone(accounts.get(self.db, uid)["custom_css"])
