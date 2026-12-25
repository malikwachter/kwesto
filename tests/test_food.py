"""The pet's food (game/pets.py): finding it, feeding, the animal friend, the pet's level curve, care after a pause."""
import unittest
from unittest import mock

from game_base import UID, Basics  # sets the path to app/ first

import game
import items


class Food(Basics):
    """Monday 2026-12-07 8:00 with a fox on level 4."""

    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO pet (user_id, species, level, xp) VALUES (?, 'fox', 4, 150)", (UID,))
        self.today = "2026-12-07"

    def pet(self):
        return game.state(self.db, UID, self.now)["pet"]

    def care(self, percent):
        """The last 7 days with this completion rate."""
        for back in range(1, 8):
            self.db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, 100, ?, 0, 0)",
                            (UID, game.day_plus(self.today, -back), percent))

    def bowl(self, n=1):
        for _ in range(n):
            game.add_item(self.db, UID, self.now, "pet_food")

    def feed(self):
        row = self.db.execute("SELECT id FROM inventory WHERE item = 'pet_food'").fetchone()
        return game.use_item(self.db, UID, self.now, row["id"])

    def bowls(self):
        return game.food_left(self.db, UID)

    def refused(self, key):
        """Feeding is refused with this error, and the food stays."""
        before = self.bowls()
        with self.assertRaises(game.GameError) as e:
            self.feed()
        self.assertEqual((e.exception.key, self.bowls()), (key, before))


class TestFeeding(Food):
    def test_a_bowl_fills_up_to_the_next_level(self):
        self.care(80)
        self.bowl()
        self.assertEqual((self.pet()["food"], self.pet()["feed"]), (1, "now"))
        self.assertEqual(self.feed()["params"]["level"], 5)
        pet = self.pet()
        self.assertEqual((pet["level"], pet["xp"], pet["food"], pet["feed"]), (5, 0, 0, "fed"))
        self.assertEqual(self.db.execute("SELECT key FROM events ORDER BY id DESC").fetchone()["key"], "event.pet_fed")

    def test_with_full_care_one_level_more(self):
        self.care(100)
        self.bowl()
        self.feed()
        self.assertEqual(self.pet()["level"], 6)

    def test_only_from_75_percent_care_on(self):
        self.care(74)
        self.bowl()
        self.assertEqual(self.pet()["feed"], "care")
        self.refused("error.feed_care")
        self.care(75)
        self.feed()

    def test_the_care_shown_is_the_care_that_counts(self):
        """74.6 % is shown as 75 %: then feeding works."""
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, '2026-12-06', 1000, 746, 0, 0)", (UID,))
        self.assertEqual((self.pet()["care"], self.pet()["feed"]), (75, "now"))

    def test_once_a_day(self):
        self.care(80)
        self.bowl(2)
        self.feed()
        self.refused("error.feed_fed")
        self.db.execute("UPDATE pet SET fed_on = '2026-12-06'")   # that was yesterday
        self.feed()
        self.assertEqual(self.pet()["level"], 6)

    def test_a_lonely_pet_does_not_eat(self):
        self.care(80)
        self.bowl()
        self.db.execute("UPDATE pet SET lonely_since = '2026-12-06'")
        self.assertEqual(self.pet()["feed"], "lonely")
        self.refused("error.feed_lonely")

    def test_it_eats_on_the_day_it_notices_you(self):
        """The page shows it overjoyed with "can eat" as soon as today counts for the streak: then it does."""
        self.care(80)
        self.bowl(2)
        self.db.execute("UPDATE pet SET lonely_since = '2026-12-06'")
        quest = game.add_quest(self.db, UID, self.now, "Read", "daily", 1)
        game.check_quest(self.db, UID, self.now, quest)
        self.assertEqual((self.pet()["mood"], self.pet()["feed"]), ("overjoyed", "now"))
        self.feed()
        self.assertEqual((self.pet()["level"], self.pet()["feed"]), (5, "fed"))
        game.check_quest(self.db, UID, self.now, quest, False)
        self.assertEqual(self.pet()["feed"], "lonely")
        self.refused("error.feed_lonely")

    def test_nobody_to_feed(self):
        self.care(80)
        self.bowl()
        self.db.execute("UPDATE pet SET met = 0")   # its egg is still closed
        self.refused("error.no_pet")
        self.db.execute("DELETE FROM pet")
        self.refused("error.no_pet")

    def test_food_is_not_offered_in_battle(self):
        game.add_quest(self.db, UID, self.now, "Read", "daily", 1)
        self.bowl()
        self.later(days=1)
        self.assertNotIn("pet_food", [i["item"] for i in game.battle_view(self.db, UID, self.now)["items"]])

    def test_it_is_never_loot_and_never_sold_in_the_shop(self):
        self.assertNotIn("pet_food", items.LOOT)
        self.assertNotIn("pet_food", [i["key"] for i in game.state(self.db, UID, self.now)["shop"]])
        for _ in range(300):
            game.drop(self.db, UID, self.now, "boss", [])
        self.assertEqual(self.bowls(), 0)


class TestFindingFood(Food):
    """The pet looks for food in the morning after every settled day."""

    def setUp(self):
        super().setUp()
        self.always = mock.patch.object(game.pets.rng, "random", lambda: 0.0)

    def morning(self, day="2026-12-07"):
        game.pet_morning(self.db, UID, day, self.now)
        return self.bowls()

    def test_the_better_the_care_the_more(self):
        found = {}
        for percent in (40, 100):
            self.care(percent)
            self.db.execute("DELETE FROM inventory WHERE item = 'pet_food'")
            game.rng.seed(5)
            for _ in range(5000):
                game.pet_morning(self.db, UID, "2026-12-06", self.now)
            found[percent] = self.bowls() / 5000
        self.assertAlmostEqual(found[100], game.FOOD_FIND, delta=0.006)
        self.assertAlmostEqual(found[40], game.FOOD_FIND * 0.4, delta=0.004)

    def test_it_is_noted_but_not_as_loot(self):
        self.care(80)
        with self.always:
            self.assertEqual(self.morning(), 1)
        self.assertEqual(self.db.execute("SELECT key FROM events ORDER BY id DESC").fetchone()["key"], "event.food_found")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events WHERE key = 'event.found'").fetchone()[0], 0)

    def test_not_for_an_account_nobody_uses(self):
        with self.always:
            self.assertEqual(self.morning(), 0)   # nothing planned in the last 7 days

    def test_not_on_a_pause_day_nor_while_lonely_nor_before_it_hatched(self):
        self.care(80)
        self.db.execute("INSERT INTO pauses (user_id, day) VALUES (?, '2026-12-08')", (UID,))
        with self.always:
            self.assertEqual(self.morning(), 0)
            self.db.execute("DELETE FROM pauses")
            self.db.execute("UPDATE pet SET lonely_since = '2026-12-07'")
            self.assertEqual(self.morning(), 0)
            self.db.execute("UPDATE pet SET lonely_since = NULL, met = 0")
            self.assertEqual(self.morning(), 0)
            self.db.execute("UPDATE pet SET met = 1")
            self.assertEqual(self.morning(), 1)

    def test_the_day_change_lets_it_look(self):
        game.add_quest(self.db, UID, self.now, "Read", "daily", 1)
        self.care(80)
        with mock.patch.object(game.pets, "FOOD_FIND", 100):
            self.later(days=1)
        self.assertEqual(self.bowls(), 1)

    def test_always_some_on_its_birthday(self):
        self.db.execute("INSERT INTO events (user_id, time, key, params) VALUES (?, '2025-12-08T09:00', 'event.pet_hatched', '{}')", (UID,))
        self.assertEqual(self.morning("2026-12-06"), 0)
        self.assertEqual(self.morning("2026-12-07"), 1)   # tomorrow it turns one, whatever its care is
        self.assertEqual(self.morning("2026-12-08"), 1)

    def test_a_festival_gift_has_some_for_it(self):
        self.now = self.now.replace(day=21)   # the night of lights
        game.settle(self.db, UID, self.now)
        self.db.execute("DELETE FROM inventory WHERE item = 'pet_food'")
        keys = [m["key"] for m in game.answer_festival(self.db, UID, self.now, "gift")]
        self.assertEqual((keys, self.bowls()), (["msg.found", "event.food_festival"], 1))

    def test_no_food_in_the_gift_without_a_pet(self):
        self.db.execute("DELETE FROM pet")
        self.now = self.now.replace(day=21)
        game.settle(self.db, UID, self.now)
        game.answer_festival(self.db, UID, self.now, "gift")
        self.assertEqual(self.bowls(), 0)


class TestAnimalFriend(Food):
    def fits(self):
        c = game.situation(self.db, UID, self.today)
        return bool(game.RULES["friend"][0](self.db, UID, c))

    def come(self):
        game.arrive(self.db, UID, self.today, "friend")
        return game.open_encounter(self.db, UID, self.today)["id"]

    def test_only_when_the_pet_can_eat(self):
        self.care(74)
        self.assertFalse(self.fits())
        self.care(75)
        self.assertTrue(self.fits())
        self.db.execute("UPDATE pet SET lonely_since = '2026-12-06'")
        self.assertFalse(self.fits())
        self.db.execute("DELETE FROM pet")
        self.assertFalse(self.fits())

    def test_feeds_it_directly_and_cheers_it_up(self):
        self.care(80)
        self.bowl()
        self.db.execute("UPDATE pet SET sad_until = '2026-12-10'")
        [message] = game.answer_encounter(self.db, UID, self.now, self.come(), "take")
        self.assertEqual((message["key"], message["params"]["level"]), ("event.enc.friend_cheered", 5))
        self.assertIsNone(game.pet(self.db, UID)["sad_until"])
        self.assertEqual(self.bowls(), 1)   # nothing for the bag, nothing out of it
        self.feed()                         # a gift: today's own feeding is still there
        self.assertEqual(self.pet()["level"], 6)

    def test_he_keeps_his_word_if_the_care_fell_meanwhile(self):
        self.care(80)
        friend = self.come()
        self.care(60)
        [message] = game.answer_encounter(self.db, UID, self.now, friend, "take")
        self.assertEqual((message["key"], self.pet()["level"]), ("event.enc.friend", 5))

    def test_he_waits_while_it_is_lonely(self):
        self.care(80)
        friend = self.come()
        self.db.execute("UPDATE pet SET lonely_since = '2026-12-06'")
        with self.assertRaises(game.GameError) as refused:
            game.answer_encounter(self.db, UID, self.now, friend, "take")
        self.assertEqual(refused.exception.key, "error.feed_lonely")
        self.assertEqual(game.open_encounter(self.db, UID, self.today)["id"], friend)   # still there
        quest = game.add_quest(self.db, UID, self.now, "Read", "daily", 1)
        game.check_quest(self.db, UID, self.now, quest)
        game.answer_encounter(self.db, UID, self.now, friend, "take")
        self.assertEqual(self.pet()["level"], 5)
        self.assertEqual(game.stats(self.db, UID, self.now)["pet"]["meals"], 1)   # his bowl is a meal too

    def test_he_also_comes_in_hardcore_mode(self):
        self.care(100)
        c = game.situation(self.db, UID, self.today)
        self.assertEqual([game.weight("friend", c | {"difficulty": d}) for d in ("easy", "normal", "hard", "hardcore")], [0.8] * 4)


class TestCurve(Food):
    def test_levels_stop_getting_harder_at_20(self):
        self.assertEqual([game.pet_xp_needed(n) for n in (1, 19, 20, 21, 60)], [100, 1900, 2000, 2000, 2000])

    def test_a_pet_from_the_old_curve_catches_up_with_its_next_xp(self):
        self.db.execute("UPDATE pet SET level = 45, xp = 4300")   # fine before v0.14 (4,500 to level 46)
        messages = []
        game.give_xp(self.db, UID, self.now, 10, messages)
        self.assertEqual((self.pet()["level"], self.pet()["xp"]), (47, 305))
        self.assertEqual([m["params"]["level"] for m in messages if m["key"] == "msg.pet_level_up"], [46, 47])

    def test_feeding_it_loses_none_of_them(self):
        self.care(80)
        self.bowl()
        self.db.execute("UPDATE pet SET level = 45, xp = 4300")
        self.assertEqual(self.feed()["params"]["level"], 48)


class TestCareAfterAPause(Food):
    """Care looks at the last 7 days that were no pause days: a holiday changes nothing, for good or bad."""

    def pause(self, days):
        for i in range(days):
            self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, 0, 0, 1, 0)",
                            (UID, game.day_plus(self.today, i)))
        self.today = game.day_plus(self.today, days)

    def test_as_before_the_holiday(self):
        for percent in (90, 20):
            self.care(percent)
            self.pause(14)
            self.assertEqual(game.care_percent(self.db, UID, self.today), percent)

    def test_seven_days_and_no_more(self):
        self.care(100)
        self.db.execute("UPDATE days SET done = 0 WHERE day = '2026-11-30'")   # the oldest of the seven
        self.assertEqual(game.care_percent(self.db, UID, self.today), 86)
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, '2026-12-07', 100, 100, 0, 0)", (UID,))
        self.assertEqual(game.care_percent(self.db, UID, "2026-12-08"), 100)

    def test_nothing_planned_counts_as_half(self):
        self.assertEqual(game.care(self.db, UID, self.today), 0.5)


if __name__ == "__main__":
    unittest.main()
