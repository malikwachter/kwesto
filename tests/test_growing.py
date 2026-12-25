"""The pet grows up (game/pets.py): baby, grown, old master. It is a moment the player sees, not a silent change."""
import unittest

from game_base import UID, Basics  # sets the path to app/ first

import db as database
import game


class Growing(Basics):

    def pet_with(self, level, age="baby"):
        self.db.execute("DELETE FROM pet")
        self.db.execute("INSERT INTO pet (user_id, species, level, age) VALUES (?, 'fox', ?, ?)", (UID, level, age))
        return self.seen()

    def seen(self):
        pet = game.state(self.db, UID, self.now)["pet"]
        return pet["age"], pet["grows"]

    def events(self):
        return [r["key"] for r in self.db.execute("SELECT key FROM events WHERE key IN ('event.pet_grown', 'event.pet_old')")]

    def test_the_level_decides_when(self):
        for level, grows in ((1, None), (4, None), (5, "grown"), (29, "grown"), (30, "old"), (80, "old")):
            self.assertEqual(self.pet_with(level), ("baby", grows), level)
        self.assertEqual(self.pet_with(29, "grown"), ("grown", None))
        self.assertEqual(self.pet_with(30, "grown"), ("grown", "old"))

    def test_it_looks_as_before_until_you_have_seen_it_grow(self):
        self.pet_with(5)
        hero = lambda: game.reminders(self.db, UID, self.now, {}, hero=True)["hero"]["pet"]["age"]
        self.assertEqual((hero(), game.practice_view(self.db, UID, self.now)["pet"]["age"]), ("baby", "baby"))
        game.grow_pet(self.db, UID, self.now)
        self.assertEqual((self.seen(), hero()), (("grown", None), "grown"))
        game.grow_pet(self.db, UID, self.now)   # a second open page
        self.assertEqual((self.seen(), self.events()), (("grown", None), ["event.pet_grown"]))

    def test_nothing_happens_too_early(self):
        self.pet_with(4)
        game.grow_pet(self.db, UID, self.now)
        self.db.execute("DELETE FROM pet")
        game.grow_pet(self.db, UID, self.now)   # no pet at all
        self.assertEqual(self.events(), [])

    def test_it_never_gets_younger(self):
        """A pet from before there were babies is grown, also on level 2."""
        self.assertEqual(self.pet_with(2, "grown"), ("grown", None))
        self.assertEqual(self.pet_with(3, "old"), ("old", None))
        self.assertEqual(self.pet_with(12, "ancient"), ("ancient", None))   # from a backup of a later version

    def test_pets_from_before_are_grown(self):
        self.pet_with(31)
        # The table as v0.13 had it. Not DROP COLUMN: an older SQLite cuts at the last comma before the column's
        # name, and that one stands in a comment of the schema
        self.db.execute("CREATE TABLE old_pet AS SELECT user_id, name, species, level, xp, sad_until FROM pet")
        self.db.execute("DROP TABLE pet")
        self.db.execute("ALTER TABLE old_pet RENAME TO pet")
        database.upgrade(self.db)
        self.assertEqual(self.seen(), ("grown", "old"))   # the headband comes with its moment


if __name__ == "__main__":
    unittest.main()
