"""The lonely pet and its joy when you come back (battle.settle_pet, pets.pet_today, the reminder)."""
import unittest
from unittest import mock

from game_base import UID, Basics  # sets the path to app/ first

import game


class TestLonely(Basics):
    """Monday 2026-12-07 8:00 with a fox and three dailies: one done is 33 %, two are a streak day (35 %)."""

    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, 'fox', 4)", (UID,))
        for title in ("Read", "Sports", "Cook"):
            game.add_quest(self.db, UID, self.now, title, "daily", 1)
        self.ids = [r["id"] for r in self.db.execute("SELECT id FROM quests ORDER BY id")]

    def pet(self):
        return game.state(self.db, UID, self.now)["pet"]

    def tick(self, count, done=True):
        for quest_id in self.ids[:count]:
            game.check_quest(self.db, UID, self.now, quest_id, done)

    def make_lonely(self):
        self.later(days=3)   # Monday to Wednesday with nothing done: it is Thursday

    def test_three_days_with_nothing_done(self):
        self.later(days=2)
        self.assertIsNone(self.pet()["mood"])
        self.later(days=1)
        self.assertEqual((self.pet()["mood"], self.pet()["sad"], self.pet()["bite"]), ("lonely", True, 0))

    def test_a_lonely_pet_does_not_bite(self):
        self.make_lonely()
        # Wednesday's battle made it lonely and is still open: nobody bites, the hint says why
        self.assertEqual(game.battle_view(self.db, UID, self.now)["pet"]["mood"], "lonely")
        r = game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.assertNotIn("pet", [m["who"] for m in r["messages"]])
        # … but it was not lonely yet on Tuesday, whenever that battle is fought
        pet = game.pet(self.db, UID)
        self.assertGreater(game.full_bite(self.db, UID, pet, "2026-12-08"), 0)
        r = game.practice_turn(self.db, UID, self.now, 1, 1.0, 10**6)
        self.assertNotIn("pet", [m["who"] for m in r["messages"]])

    def test_pauses_and_empty_days_neither_count_nor_break_the_row(self):
        self.later(days=2)
        game.set_pause(self.db, UID, self.now, "2026-12-10")   # Thursday; Wednesday is the third day
        self.later(days=1)
        self.assertEqual(self.pet()["mood"], "lonely")
        self.db.execute("UPDATE pet SET alone = 2, lonely_since = NULL")
        self.later(days=1)   # the pause day is over
        self.assertEqual((self.pet()["mood"], self.pet()["alone"]), (None, 2))
        self.db.execute("UPDATE quests SET created_day = '2027-01-01'")   # nothing is due any more
        self.later(days=3)
        self.assertEqual((self.pet()["mood"], self.pet()["alone"]), (None, 2))

    def test_one_small_thing_breaks_the_row(self):
        self.later(days=2)
        self.tick(1)
        self.later(days=1)
        self.assertEqual((self.pet()["mood"], self.pet()["alone"]), (None, 0))
        self.later(days=2)
        self.assertIsNone(self.pet()["mood"])

    def test_only_a_streak_day_ends_it(self):
        self.make_lonely()
        self.tick(1)
        self.assertEqual(self.pet()["mood"], "lonely")
        self.later(days=1)   # Friday
        self.assertEqual(self.pet()["mood"], "lonely")
        self.tick(2)
        pet = self.pet()     # it notices you at once, not only after the day change
        self.assertEqual((pet["mood"], pet["until"], pet["sad"]), ("overjoyed", "2026-12-16", False))
        self.tick(2, done=False)
        self.assertEqual(self.pet()["mood"], "lonely")

    def test_joy_bites_harder_for_that_battle_and_five_more_days(self):
        self.make_lonely()
        self.db.execute("UPDATE pet SET sad_until = '2026-12-14'")   # the deaths meanwhile
        self.tick(2)
        shown = self.pet()["bite"]
        self.later(days=1)   # Friday; Thursday's battle is open
        pet, full = game.pet(self.db, UID), game.PET_BITE_BASE + game.PET_BITE_PER_LEVEL * 4
        self.assertIsNone(pet["sad_until"])
        for day in ("2026-12-10", "2026-12-15"):
            self.assertEqual(game.full_bite(self.db, UID, pet, day), full * game.PET_JOY_BITE, day)
        self.assertEqual(shown, round(full * game.PET_JOY_BITE))
        self.assertLess(game.full_bite(self.db, UID, pet, "2026-12-16"), full)   # over: care decides again
        self.assertEqual(game.full_bite(self.db, UID, pet, "2026-12-09"), 0)     # an older battle: still lonely then

    def test_dying_does_not_sadden_a_lonely_or_overjoyed_pet(self):
        self.make_lonely()
        self.db.execute("UPDATE pet SET sad_until = NULL")   # Monday's and Tuesday's battles could still sadden it
        plan = {"difficulty": "normal"}
        for day, sad in (("2026-12-09", False), ("2026-12-12", False), ("2026-12-20", True)):
            game.battle.death(self.db, UID, self.now, day, plan, [])
            self.assertEqual(game.pet(self.db, UID)["sad_until"] is not None, sad, day)
            self.db.execute("UPDATE pet SET back_on = '2026-12-10', sad_until = NULL")

    def test_late_tick_from_the_phone(self):
        self.make_lonely()
        game.check_late(self.db, UID, self.now, self.ids[0], "2026-12-09")   # made offline on Wednesday
        self.assertEqual((self.pet()["mood"], self.pet()["alone"]), (None, 0))

    def test_late_ticks_after_the_return(self):
        """Back on Thursday, then the phone sends Wednesday's ticks: it was never that long alone. Before, the return
        moved to the day that made it lonely, and it stayed lonely although you were back."""
        self.make_lonely()
        self.tick(2)
        self.later(days=1)   # Friday
        self.assertEqual(self.pet()["mood"], "overjoyed")
        for quest_id in self.ids[:2]:
            game.check_late(self.db, UID, self.now, quest_id, "2026-12-09")
        pet = game.pet(self.db, UID)
        self.assertEqual((self.pet()["mood"], pet["lonely_since"], pet["back_on"]), (None, None, None))

    def test_an_open_battle_keeps_its_joy_when_it_gets_lonely_again(self):
        self.make_lonely()
        self.tick(2)   # back on Thursday, and nobody opens the app until Monday: all days are settled at once
        self.later(days=4)
        pet, full = game.pet(self.db, UID), game.PET_BITE_BASE + game.PET_BITE_PER_LEVEL * 4
        self.assertEqual((self.pet()["mood"], pet["lonely_since"], pet["back_on"]), ("lonely", "2026-12-13", "2026-12-10"))
        self.assertEqual([game.full_bite(self.db, UID, pet, day) for day in ("2026-12-10", "2026-12-12", "2026-12-13")],
                         [full * game.PET_JOY_BITE] * 2 + [0])
        with mock.patch("game.wishes.WISH_CHANCE", 1):
            self.assertFalse(game.wants_wish(self.db, UID, "2026-12-14"))   # waiting again, the old return doesn't count
        game.check_late(self.db, UID, self.now, self.ids[0], "2026-12-12")
        pet = game.pet(self.db, UID)
        self.assertEqual((pet["lonely_since"], pet["back_on"]), (None, "2026-12-10"))   # not alone: Thursday's joy stays

    def test_no_friendly_animal_for_a_lonely_pet(self):
        self.assertTrue(game.encounters.situation(self.db, UID, "2026-12-07")["pet"])
        self.make_lonely()
        self.assertFalse(game.encounters.situation(self.db, UID, "2026-12-10")["pet"])

    def misses(self, **settings):
        r = game.reminders(self.db, UID, self.now, {"remind_lonely": True, "remind_morning_hour": 8} | settings)
        return [(e["day"], e["info"]) for e in r["reminders"] if e["kind"] == "lonely"]

    def test_reminder_twice_then_silence(self):
        fox = {"name": None, "species": "fox"}
        self.now = self.now.replace(hour=7)
        found = []
        for _ in range(25):
            found += self.misses()
            self.later(days=1)
        # The window reaches 36 hours ahead, so each one is found the day before too
        self.assertEqual(sorted({day for day, _ in found}), ["2026-12-10", "2026-12-20"])
        self.assertEqual(found[0][1], fox)

    def test_reminder_not_when_switched_off_or_back_or_paused(self):
        self.now = self.now.replace(hour=7)
        self.make_lonely()
        self.assertEqual(len(self.misses()), 1)
        self.assertEqual(self.misses(remind_lonely=False), [])
        self.tick(2)
        self.assertEqual(self.misses(), [])
        self.tick(2, done=False)
        game.set_pause(self.db, UID, self.now, "2026-12-10")
        self.assertEqual(self.misses(), [])

    def test_widget(self):
        self.make_lonely()
        pet = game.reminders(self.db, UID, self.now, {}, hero=True)["hero"]["pet"]
        self.assertEqual((pet["mood"], pet["until"], pet["sad"]), ("lonely", None, True))
        self.assertEqual(pet["feed_care"], game.FEED_CARE)   # so the app knows no number of ours
        self.tick(2)
        pet = game.reminders(self.db, UID, self.now, {}, hero=True)["hero"]["pet"]
        self.assertEqual((pet["mood"], pet["until"], pet["sad"]), ("overjoyed", "2026-12-15", False))


if __name__ == "__main__":
    unittest.main()
