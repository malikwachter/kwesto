"""Tests for the game rules: a to-do or task marked "in progress"."""
import unittest

from game_base import Basics, UID, game


class TestWorking(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def mark(self, quest_id, on=True):
        game.set_working(self.db, UID, self.now, quest_id, on)

    def since(self, quest_id):
        return self.db.execute("SELECT working FROM quests WHERE id = ?", (quest_id,)).fetchone()[0]

    def test_on_and_off_keeping_the_first_day(self):
        quest = self.add("Pond")
        today = game.today_of(self.db, UID, self.now).isoformat()
        self.mark(quest)
        self.assertEqual(self.since(quest), today)
        self.db.execute("UPDATE quests SET working = '2020-01-01' WHERE id = ?", (quest,))
        self.mark(quest)   # sent twice
        self.assertEqual(self.since(quest), "2020-01-01")
        self.mark(quest, False)
        self.assertIsNone(self.since(quest))

    def test_it_is_no_work_for_the_project(self):
        project = self.add("Garden", "project")
        task = self.add("Pond", project_id=project)
        daily = self.add("", "daily", work_of=project)
        self.mark(task)
        self.assertFalse(self.db.execute("SELECT 1 FROM completions WHERE quest_id = ?", (daily,)).fetchone())

    def test_ticking_ends_it_and_unticking_does_not_bring_it_back(self):
        quest = self.add("Pond")
        self.mark(quest)
        game.check_quest(self.db, UID, self.now, quest)
        self.assertIsNone(self.since(quest))
        with self.assertRaises(game.GameError) as e:
            self.mark(quest)
        self.assertEqual(e.exception.key, "error.working_done")
        game.check_quest(self.db, UID, self.now, quest)
        self.assertIsNone(self.since(quest))

    def test_deleting_ends_it_and_moving_takes_it_along(self):
        gone, moved = self.add("Old"), self.add("Pond")
        self.mark(gone)
        self.mark(moved)
        game.delete_quest(self.db, UID, self.now, gone)
        self.assertIsNone(self.since(gone))
        new, _ = game.move_quest(self.db, UID, self.now, moved, self.add("Garden", "project"))
        self.assertIsNotNone(self.since(new))
        self.assertIsNone(self.since(moved))

    def test_only_to_dos(self):
        for kind in ("daily", "habit", "project"):
            with self.assertRaises(game.GameError):
                self.mark(self.add("Other", kind))


if __name__ == "__main__":
    unittest.main()
