"""The pets' talents (game/pets.py talent_strength): finder, lookout, fighter, guardian."""
import json
import unittest
from unittest import mock

from game_base import UID, Basics  # sets the path to app/ first

import game
import items


class Talents(Basics):
    """Monday 2026-12-07 8:00."""

    def pet_is(self, species, level=5):
        self.db.execute("DELETE FROM pet")
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, ?, ?)", (UID, species, level))
        return game.pet(self.db, UID)

    def shown(self):
        return game.state(self.db, UID, self.now)["pet"]

    def test_every_kind_has_exactly_one_talent(self):
        self.assertEqual(sorted(kind for kinds in items.TALENTS.values() for kind in kinds), sorted(items.PETS))

    def test_a_baby_has_none_and_an_old_master_more(self):
        self.pet_is("turtle", 4)
        self.assertIsNone(self.shown()["talent"])
        for level, hp in ((5, 4), (29, 4), (30, 6)):
            pet = self.pet_is("turtle", level)
            self.assertEqual(self.shown()["talent"], {"key": "guardian", "n": hp})
            self.assertEqual(game.catches(pet, "2026-12-07"), hp)
        self.assertEqual(game.catches(self.pet_is("fox"), "2026-12-07"), 0)
        self.assertEqual(game.catches(None, "2026-12-07"), 0)

    def test_the_numbers_on_the_card_are_those_of_the_game(self):
        for level, bite, zone in ((5, 25, 10), (30, 38, 15)):
            fighter = self.pet_is("hedgehog", level)
            self.assertEqual(self.shown()["talent"], {"key": "fighter", "n": bite})
            other = self.pet_is("fox", level)
            self.assertAlmostEqual(game.full_bite(self.db, UID, fighter, "2026-12-07")
                                   / game.full_bite(self.db, UID, other, "2026-12-07"), 1 + bite / 100, places=1)
            lookout = self.pet_is("owl", level)
            self.assertEqual(self.shown()["talent"], {"key": "lookout", "n": zone})
            self.assertAlmostEqual(game.zone_width(lookout, "2026-12-07"), 1 + zone / 100)
            self.assertEqual(game.practice_view(self.db, UID, self.now)["zone"], game.zone_width(lookout, "2026-12-07"))

    def test_a_lonely_pet_rests(self):
        self.pet_is("owl")
        self.db.execute("UPDATE pet SET lonely_since = '2026-12-06'")
        self.assertEqual(game.zone_width(game.pet(self.db, UID), "2026-12-07"), 1)

    def morning(self, roll):
        """The next morning after a day with everything done; every roll of the dice is `roll`."""
        self.db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause, gold) VALUES (?, '2026-12-06', 10, 10, 0, 0)", (UID,))
        before = self.p()["gold"], game.food_left(self.db, UID)
        with mock.patch.object(game.rng, "random", return_value=roll):
            game.pet_morning(self.db, UID, "2026-12-07", self.now)
        return self.p()["gold"] - before[0], game.food_left(self.db, UID) - before[1]

    def test_the_finder_finds_more(self):
        for species, level, roll, found in (("owl", 5, 0.019, (0, 1)), ("owl", 5, 0.03, (0, 0)), ("fox", 4, 0.03, (0, 0)),
                                            ("fox", 5, 0.03, (0, 1)), ("fox", 5, 0.06, (10, 0)), ("fox", 30, 0.06, (0, 1)),
                                            ("fox", 30, 0.09, (15, 0)), ("fox", 30, 0.11, (0, 0))):
            self.pet_is(species, level)
            self.assertEqual(self.morning(roll), found, (species, level, roll))
        event = self.db.execute("SELECT params FROM events WHERE key = 'event.pet_coins'").fetchone()
        self.assertEqual(json.loads(event["params"]), {"gold": 10, "pet_name": None, "species": "fox"})


class Guardian(Basics):
    """The first HP of damage in every battle are the guardian's."""

    def fight(self, species, quests):
        """One battle in which all these quests were missed: (the boss's messages, HP lost)."""
        self.setUp()
        for title, weight in quests:
            game.add_quest(self.db, UID, self.now, title, "daily", weight)
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, ?, 5)", (UID, species))
        self.later(days=1)
        self.db.execute("UPDATE bosses SET hp = 9999, hp_max = 9999")
        before, hits, over = self.p()["hp"], [], False
        while not over:
            b = game.battle_view(self.db, UID, self.now)
            r = game.battle_turn(self.db, UID, self.now, "attack" if b["turns_left"] else "continue", 0.5)
            hits += [m for m in r["messages"] if m.get("who") == "boss"]
            over = r["over"]
        return hits, before - self.p()["hp"]

    def test_only_the_first_hp_of_a_battle(self):
        for quests in ([("A", 2)], [("A", 2), ("B", 2), ("C", 2)]):
            plain, lost = self.fight("hedgehog", quests)   # no finder: its extra roll would change the dice of the day
            hits, less = self.fight("turtle", quests)
            self.assertEqual(lost - less, 4, quests)
            self.assertEqual([h["caught"] for h in hits], [4] + [0] * (len(quests) - 1))
            self.assertEqual(hits[0]["key"], "battle.pet_catches")
            self.assertEqual(sum(h["damage"] for h in hits), less)

    def test_a_small_hit_is_caught_whole_and_the_rest_waits_for_the_next(self):
        with mock.patch("game.battle.DAMAGE_FULL_MISSED_DAY", 0.09):   # three hits of 3 HP
            hits, lost = self.fight("turtle", [("A", 2), ("B", 2), ("C", 2)])
        self.assertEqual([(h["damage"], h["caught"], h["guard"]) for h in hits], [(0, 3, "block"), (2, 1, None), (3, 0, None)])
        self.assertEqual((lost, hits[0]["key"]), (5, "battle.pet_blocks"))


if __name__ == "__main__":
    unittest.main()
