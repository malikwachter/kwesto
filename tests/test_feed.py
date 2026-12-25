"""Tests for the calendar feed: which entries it has (game/feed.py), the file (ical.py), and the link
over HTTP. Run with:  python3 -m unittest discover tests"""
import json
import unittest
from datetime import timedelta
from unittest import mock

from game_base import UID, Basics, game
from server_base import ServerCase, server

import ical


def unfolded(file):
    """The file's lines as a calendar app reads them: a line starting with a space belongs to the one before."""
    return file.replace("\r\n ", "").split("\r\n")


class TestEntries(Basics):   # it is Monday, 2026-12-07
    def entries(self, **show):
        return game.feed_entries(self.db, UID, self.now, **show)

    def days(self, **show):
        return [(e["id"], e["first"]) for e in self.entries(**show)]

    def move(self, due="2026-12-19", milestones=3, tasks=4):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=due, milestones=milestones)
        return pid, [game.add_quest(self.db, UID, self.now, f"Box {i}", "todo", 2, project_id=pid) for i in range(tasks)]

    def test_project_todo_and_pause(self):
        pid, (box, *_) = self.move()
        game.check_quest(self.db, UID, self.now, box)
        tax = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-09")
        game.add_quest(self.db, UID, self.now, "Someday", "todo", 2)
        game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        game.set_pauses(self.db, UID, self.now, "2026-12-20", "2026-12-22")
        game.set_pause(self.db, UID, self.now, "2026-12-24")
        self.assertEqual(self.days(), [(f"todo-{tax}", "2026-12-09"), (f"project-{pid}-1", "2026-12-11"),
                                       (f"project-{pid}-2", "2026-12-15"), (f"project-{pid}", "2026-12-19"),
                                       ("pause-2026-12-20", "2026-12-20"), ("pause-2026-12-24", "2026-12-24")])
        self.assertEqual([(e["kind"], e["done"], e["goal"]) for e in self.entries(todos=False, pauses=False)],
                         [("milestone", 1, 1), ("milestone", 1, 2), ("deadline", 1, 4)])
        self.assertEqual([e["last"] for e in self.entries(projects=False, todos=False)], ["2026-12-22", "2026-12-24"])
        self.assertEqual(self.days(projects=False, pauses=False), [(f"todo-{tax}", "2026-12-09")])

    def test_what_is_done_deleted_or_settled_goes(self):
        pid, _ = self.move()
        late, done, gone = (game.add_quest(self.db, UID, self.now, t, "todo", 2, due="2026-12-09") for t in ("A", "B", "C"))
        game.check_quest(self.db, UID, self.now, done)
        game.delete_quest(self.db, UID, self.now, gone)
        self.later(days=5)   # Saturday the 12th, without settling: the first milestone is over, the to-do overdue
        self.assertEqual(self.days(), [(f"todo-{late}", "2026-12-09"), (f"project-{pid}-2", "2026-12-15"),
                                       (f"project-{pid}", "2026-12-19")])
        self.later(days=10)   # the project's deadline has passed with open tasks: it stays on its day
        self.assertEqual(self.days(todos=False), [(f"project-{pid}", "2026-12-19")])
        self.assertEqual((self.entries(todos=False)[0]["done"], self.entries(todos=False)[0]["goal"]), (0, 4))

    def test_days_move_with_pauses_and_changed_dates(self):
        tax = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-09")
        game.set_pause(self.db, UID, self.now, "2026-12-09")
        self.assertEqual(self.days(pauses=False), [(f"todo-{tax}", "2026-12-10")])   # the same id: the entry moves
        game.edit_quest(self.db, UID, self.now, tax, "Tax", 2, due="2026-12-18")     # counts from tomorrow, shows now
        self.assertEqual(self.days(pauses=False), [(f"todo-{tax}", "2026-12-18")])

    def test_a_running_pause_keeps_its_first_day(self):
        game.set_pauses(self.db, UID, self.now, "2026-12-08", "2026-12-10")
        self.later(days=2)
        self.assertEqual(self.days(), [("pause-2026-12-08", "2026-12-08")])
        self.later(days=2)
        self.assertEqual(self.days(), [])

    def test_only_reads(self):
        self.move()
        game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        self.now += timedelta(days=3)   # not later(): that would settle the days first
        before = list(self.db.iterdump())
        self.entries()
        self.assertEqual(list(self.db.iterdump()), before)   # no day settled, no battle begun


class TestFile(Basics):
    TODO = {"id": "todo-1", "kind": "todo", "first": "2026-12-31", "last": "2026-12-31", "title": "Tax"}
    MILESTONE = {"id": "project-2-1", "kind": "milestone", "first": "2027-01-01", "last": "2027-01-01",
                 "title": "Move house", "k": 1, "n": 4, "goal": 3, "done": 2}

    def lines(self, *entries, **options):
        return unfolded(ical.calendar_file(entries, self.now, "a1b2", **options))

    def test_an_entry_lasts_the_whole_day_and_never_blocks_it(self):
        lines = self.lines(self.TODO)
        for line in ("DTSTART;VALUE=DATE:20261231", "DTEND;VALUE=DATE:20270101", "SUMMARY:Tax",
                     "TRANSP:TRANSPARENT"):
            self.assertIn(line, lines)
        self.assertNotIn("VALARM", "".join(lines))   # reminding is Kwesto's own job
        self.assertEqual((lines[0], lines[-2], lines[-1]), ("BEGIN:VCALENDAR", "END:VCALENDAR", ""))

    def test_two_games_never_share_an_entry(self):
        """Two accounts in one calendar: "todo-1" is in both, and a calendar app keeps only one entry per UID.
        And the UID doesn't tell which quest it is: with neutral titles the link shows only that something is due."""
        def uid(game, entry=self.TODO):
            return next(line for line in unfolded(ical.calendar_file([entry], self.now, game)) if line.startswith("UID"))
        self.assertRegex(uid("a1b2"), r"^UID:[0-9a-f]{24}@kwesto$")
        self.assertEqual(uid("a1b2"), uid("a1b2"))   # fetched again it is the same entry
        self.assertEqual(len({uid("a1b2"), uid("c3d4"), uid("a1b2", self.TODO | {"id": "todo-2"})}), 3)

    def test_names_or_neutral(self):
        address = "https://quests.example.org/"
        named = self.lines(self.MILESTONE, address=address)
        self.assertIn("SUMMARY:Move house: milestone 1/4", named)
        self.assertIn("DESCRIPTION:2 of 3 tasks done\\, 1 to go\\nAs of 12/07\\, 08:00", named)
        self.assertIn("URL:" + address, named)
        neutral = self.lines(self.MILESTONE, address=address, names=False)
        self.assertIn("SUMMARY:Kwesto: milestone", neutral)
        self.assertFalse([line for line in neutral if line.startswith(("DESCRIPTION", "URL")) or "Move" in line])

    def test_a_title_cannot_break_out_of_its_line(self):
        evil = self.TODO | {"title": "a,b;c\\d\r\nEND:VEVENT\nBEGIN:VEVENT\x00\x1b"}
        lines = self.lines(evil)
        self.assertIn("SUMMARY:a\\,b\\;c\\\\d\\nEND:VEVENT\\nBEGIN:VEVENT", lines)
        self.assertEqual(lines.count("BEGIN:VEVENT"), 1)

    def test_long_lines_are_folded_between_characters(self):
        title = "Größe übt Müßiggang " * 10
        file = ical.calendar_file([self.TODO | {"title": title}], self.now, "a1b2")
        self.assertLessEqual(max(len(line.encode()) for line in file.split("\r\n")), 75)
        self.assertIn("SUMMARY:" + title, unfolded(file))

    def test_every_language_has_every_word(self):
        import accounts
        self.assertEqual(set(ical.WORDS), set(accounts.LANGUAGES))
        for language, words in ical.WORDS.items():
            self.assertEqual(set(words), set(ical.WORDS["en"]), language)
            self.lines(self.TODO, self.MILESTONE, language=language)   # every placeholder is known
            self.lines(self.TODO, self.MILESTONE, language=language, names=False)
        self.assertIn("SUMMARY:Tax", self.lines(self.TODO, language=None))   # an unknown one falls back to English


class TestLink(ServerCase):
    def make(self, password="test"):
        status, body, _ = self.request("/api/calendar-link", {"password": password})
        return status, json.loads(body)

    def fetch(self, path):
        """Like a calendar app: no cookie, no header, only the address."""
        cookie, type(self).cookie = self.cookie, None
        try:
            return self.request(path)
        finally:
            type(self).cookie = cookie

    def account(self):
        return json.loads(self.request("/api/state")[1])["account"]

    def test_1_link_works_until_it_is_deleted(self):
        self.log_in()
        self.request("/api/quests", {"title": "Renew passport", "kind": "todo", "weight": 1, "due": "2099-01-31"})
        self.assertEqual(self.make("wrong")[0], 400)
        path = self.make()[1]["path"]
        self.assertTrue(self.account()["calendar_link"])
        self.assertIsNone(self.account()["calendar_used"])
        status, body, headers = self.fetch(path)
        self.assertEqual((status, headers["Content-Type"], headers["Cache-Control"]),
                         (200, "text/calendar; charset=utf-8", "no-store"))
        self.assertIn("SUMMARY:Renew passport", unfolded(body.decode()))
        self.assertIn(f"URL:{self.url}/", unfolded(body.decode()))
        self.assertTrue(self.account()["calendar_used"])
        self.request("/api/settings", {"prefs": {"cal_names": False}})   # settings count without a new link
        self.assertIn("SUMMARY:Kwesto: to-do", unfolded(self.fetch(path)[1].decode()))
        self.assertIn("SUMMARY:Kwesto: to-do", unfolded(self.fetch(path + "?lang=xx")[1].decode()))
        self.request("/api/settings", {"prefs": {"cal_todos": False, "cal_names": True}})
        self.assertNotIn("Renew passport", self.fetch(path)[1].decode())
        second = self.make()[1]["path"]   # a new link: the old one stops working
        self.assertEqual((self.fetch(path)[0], self.fetch(second)[0]), (404, 200))
        self.assertEqual(self.request("/api/calendar-link/delete", {})[0], 200)
        self.assertEqual(self.fetch(second)[0], 404)
        self.assertFalse(self.account()["calendar_link"])

    def test_2_the_key_opens_nothing_else(self):
        self.log_in()
        key = self.make()[1]["path"].split("/")[-1].removesuffix(".ics")
        type(self).cookie = None
        for path in ("/api/ha/status", "/api/state", "/api/widget"):
            self.assertEqual(self.request(path, headers={"Authorization": f"Bearer {key}"})[0], 401, path)

    def test_3_the_log_never_shows_the_key(self):
        self.log_in()
        path = self.make()[1]["path"]
        key = path.split("/")[-1].removesuffix(".ics")
        self.request("/api/calendar-link/delete", {})
        with self.assertLogs("kwesto", "INFO") as logs:
            self.fetch(path)                     # gone: 404, an error line
            self.request(path, {})               # the wrong method
            self.request(path + "/more")
            with mock.patch.object(server.accounts, "find_by_key", side_effect=RuntimeError("bug")):
                self.fetch(path)                 # a bug: the whole traceback
        text = "\n".join(logs.output)
        self.assertIn("/api/calendar/…", text)
        self.assertIn("internal error", text)
        self.assertNotIn(key, text)
        self.assertNotIn(key, server.log_path(f"code 400, message Bad request syntax ('GET {path} HTTP/x y')"))
        with self.assertLogs("kwesto", "INFO") as logs:   # pasted wrongly: no calendar address any more, but the right key
            for odd in (f"/api/calendar//{key}.ics", f"/API/CALENDAR/{key}.ics", f"/api/calendar%2F{key}.ics",
                        f"/api/calender/{key}.ics", f"/{key.replace('_', '%5F', 1)}"):
                self.assertEqual(self.request(odd)[0], 404, odd)
        self.assertEqual(len(logs.output), 5)
        self.assertNotIn(key[3:], "\n".join(logs.output))

    def test_4_fetching_settles_nothing(self):
        self.log_in()
        path = self.make()[1]["path"]
        with mock.patch.object(server.game, "settle") as settle:
            self.assertEqual(self.fetch(path)[0], 200)
        settle.assert_not_called()

    def test_5_the_page_language_counts_until_one_is_chosen(self):
        self.log_in()
        self.request("/api/accounts", {"name": "carla", "password": "secret123", "role": "user", "admin_password": "test"})
        self.log_in("carla", "secret123")
        self.request("/api/quests", {"title": "Umzug", "kind": "project", "weight": 1, "due": "2099-01-31"})
        path = self.make("secret123")[1]["path"]
        summary = lambda link: [line for line in unfolded(self.fetch(link)[1].decode()) if line.startswith("SUMMARY")]
        self.assertEqual(summary(path + "?lang=de"), ["SUMMARY:Umzug: Frist"])
        self.assertEqual(summary(path), ["SUMMARY:Umzug: deadline"])
        self.request("/api/settings", {"language": "de"})
        self.assertEqual(summary(path + "?lang=en"), ["SUMMARY:Umzug: Frist"])


if __name__ == "__main__":
    unittest.main()
