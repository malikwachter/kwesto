"""The pet's wishes and the friendship from them (game/wishes.py)."""
import json
import unittest
from unittest import mock

from game_base import UID, Basics  # sets the path to app/ first

import game


class Wishes(Basics):
    """Monday 2026-12-07 8:00, one daily and one to-do that is due on Tuesday; the pet wishes every morning."""

    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, 'fox', 5)", (UID,))
        self.daily = self.add("Water the plants", "daily")
        chance = mock.patch("game.wishes.WISH_CHANCE", 1)
        chance.start()
        self.addCleanup(chance.stop)

    def add(self, title, kind="daily", **more):
        game.add_quest(self.db, UID, self.now, title, kind, 2, **more)
        return self.db.execute("SELECT max(id) FROM quests").fetchone()[0]

    def pet(self):
        return game.state(self.db, UID, self.now)["pet"]

    def tick(self, quest_id, done=None):
        return [m["key"] for m in game.check_quest(self.db, UID, self.now, quest_id, done)]

    def row(self):
        f = self.pet()["friendship"]
        return f["level"], f["hearts"]

    def wished(self):
        return [tuple(r) for r in self.db.execute("SELECT quest_id, day FROM wishes ORDER BY day")]

    def test_a_wish_that_comes_true_is_one_heart(self):
        self.assertEqual((self.pet()["wish"], self.row()), (None, (1, 0)))   # the first day had no morning
        self.later(days=1)
        self.assertEqual(self.pet()["wish"], {"id": self.daily, "title": "Water the plants", "done": False})
        self.assertIn("msg.wish", self.tick(self.daily))
        self.assertTrue(self.pet()["wish"]["done"])
        self.assertEqual(self.row(), (1, 1))
        self.assertNotIn("msg.wish", self.tick(self.daily))   # the tick taken back: its heart too
        self.assertEqual(self.row(), (1, 0))
        self.tick(self.daily)
        self.assertEqual(self.row(), (1, 1))   # as often as you like, it stays one

    def widget(self):
        """The app's widgets: the wish on the pet, and the titles with a paw in "right now" (notification, home screen)."""
        r = game.reminders(self.db, UID, self.now, {"remind_sticky": True}, home=True, hero=True)
        self.assertEqual(r["hero"]["pet"]["wish"], self.pet()["wish"])   # always the same as on the page
        lists = [[e["title"] for e in (*r[k]["items"], r[k]["next"]) if e and "wish" in e] for k in ("sticky", "home")]
        self.assertEqual(lists[0], lists[1])
        return r["hero"]["pet"]["wish"], lists[0]

    def test_the_widgets_know_the_wish(self):
        self.assertEqual(self.widget(), (None, []))
        self.later(days=1)
        self.add("Other", "daily")
        wish = {"id": self.daily, "title": "Water the plants", "done": False}
        self.assertEqual(self.widget(), (wish, ["Water the plants"]))
        self.db.execute("UPDATE quests SET remind_time = '23:30' WHERE id = ?", (self.daily,))   # much later: only "next"
        self.assertEqual(self.widget(), (wish, ["Water the plants"]))
        self.tick(self.daily)
        self.assertEqual(self.widget(), (wish | {"done": True}, []))   # done: the pet knows, no list has it any more

    def test_the_widgets_show_no_wish_that_can_not_come_true(self):
        self.later(days=1)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.widget(), (None, []))
        with mock.patch("game.day.wants_wish", return_value=False):
            self.later(days=2)   # Wednesday's wish was made when Tuesday was closed, Thursday has none
        self.assertEqual(self.widget(), (None, []))

    def test_a_lonely_pet_has_no_wish_in_the_widgets(self):
        self.later(days=5)   # nothing done all the time
        self.assertEqual(self.pet()["mood"], "lonely")
        self.assertEqual(self.widget(), (None, []))

    def test_not_done_costs_nothing(self):
        self.later(days=1)
        self.tick(self.daily)
        self.later(days=2)
        self.assertEqual(self.row(), (1, 1))
        self.assertEqual(len(self.wished()), 3)

    def test_another_quest_brings_no_heart(self):
        self.later(days=1)
        other = self.add("Tiny", "daily")   # made today: it was never up for the wish
        self.assertEqual(self.wished(), [(self.daily, "2026-12-08")])
        self.assertNotIn("msg.wish", self.tick(other))
        self.assertEqual(self.row(), (1, 0))

    def test_only_plain_quests_that_are_due(self):
        self.db.execute("UPDATE quests SET deleted_from = '2026-12-08' WHERE id = ?", (self.daily,))
        self.add("Read", "habit")
        self.add("Someday", "todo")
        self.add("Sundays", "daily", rhythm_expr="* * 7")
        self.later(days=1)
        self.assertEqual(self.wished(), [])
        due = self.add("Letter", "todo", due="2026-12-09")
        self.later(days=1)
        self.assertEqual(self.wished(), [(due, "2026-12-09")])

    def test_changes_that_wait_for_tomorrow_count(self):
        self.db.execute("DELETE FROM quests")
        put_off, brought_forward = self.add("Tax", "todo", due="2026-12-08"), self.add("Call", "todo", due="2026-12-20")
        game.edit_quest(self.db, UID, self.now, put_off, "Tax", 2, due="2026-12-18")
        game.edit_quest(self.db, UID, self.now, brought_forward, "Call", 2, due="2026-12-08")
        with mock.patch("game.wishes.rng.choice", min):   # the first one, if both were due
            self.later(days=1)
        self.assertEqual(self.wished(), [(brought_forward, "2026-12-08")])

    def test_no_wish_from_an_egg_or_a_lonely_pet_or_on_a_pause_day(self):
        for change in ("UPDATE pet SET met = 0", "UPDATE pet SET lonely_since = '2026-12-01'"):
            with self.subTest(change):
                self.db.execute("SAVEPOINT before")
                self.db.execute(change)
                self.assertFalse(game.wants_wish(self.db, UID, "2026-12-08"))
                self.db.execute("ROLLBACK TO before")
        self.assertTrue(game.wants_wish(self.db, UID, "2026-12-08"))
        self.db.execute("UPDATE pet SET lonely_since = '2026-12-01', back_on = '2026-12-05'")   # you came back
        self.assertTrue(game.wants_wish(self.db, UID, "2026-12-08"))
        self.db.execute("INSERT INTO pauses (user_id, day) VALUES (?, '2026-12-08')", (UID,))
        self.assertFalse(game.wants_wish(self.db, UID, "2026-12-08"))

    def test_about_twice_a_week(self):
        with mock.patch("game.wishes.WISH_CHANCE", game.WISH_CHANCE):
            days = sum(game.wants_wish(self.db, UID, "2026-12-08") for _ in range(2000))
        self.assertTrue(1.8 < days / 2000 * 7 < 2.4, days)

    def test_a_wish_that_can_not_come_true_is_not_shown(self):
        self.later(days=1)
        game.close_day(self.db, UID, self.now)
        self.assertIsNone(self.pet()["wish"])          # today is over
        self.later(days=1)
        self.assertIsNotNone(self.pet()["wish"])
        game.delete_quest(self.db, UID, self.now, self.daily)
        self.assertIsNone(self.pet()["wish"])

    def test_ten_hearts_are_a_level_and_one_line_in_the_chronicle(self):
        lines = lambda: [json.loads(e["params"])["level"] for e in self.db.execute("SELECT params FROM events WHERE key = 'event.friendship'")]
        for n in range(1, 10):
            self.later(days=1)
            self.assertIn("msg.wish", self.tick(self.daily))
            self.assertEqual(self.row(), (1, n))
        self.later(days=1)
        keys = self.tick(self.daily)
        self.assertIn("msg.friendship", keys)
        self.assertNotIn("msg.wish", keys)
        self.assertEqual((self.row(), lines()), ((2, 0), [2]))
        self.tick(self.daily)
        self.assertEqual((self.row(), lines()), ((1, 9), []))
        self.tick(self.daily)
        self.assertEqual((self.row(), lines()), ((2, 0), [2]))
        self.later(days=1)
        self.tick(self.daily)
        self.tick(self.daily)   # taken back in the next row: the full one keeps its line
        self.assertEqual((self.row(), lines()), ((2, 0), [2]))

    def test_a_tick_made_offline_still_brings_the_heart(self):
        self.later(days=1)
        self.later(days=1)      # the next day has its own wish already
        keys = [m["key"] for m in game.check_late(self.db, UID, self.now, self.daily, "2026-12-08")]
        self.assertIn("msg.wish", keys)
        self.assertEqual(self.row(), (1, 1))


if __name__ == "__main__":
    unittest.main()
