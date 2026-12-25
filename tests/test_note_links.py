"""Tests for the game rules: links in notes ([[#12]] shows the title of quest 12)."""
import json
import unittest
from datetime import timedelta

from game_base import Basics, UID, game
import api   # after game_base: it adds app/ to the path
import backup


class TestNoteLinks(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")
        self.task = self.add("Buy paint")

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def target(self, number=None):
        number = number or self.task
        return game.link_targets(self.db, UID, f"First [[#{number}]], then").get(number)

    def test_the_state_brings_the_titles(self):
        self.add("Paint", note=f"First [[#{self.task}]]. Not #{self.task} and not [[#999]].")
        self.assertEqual(game.state(self.db, UID, self.now)["note_links"],
                         {self.task: {"id": str(self.task), "title": "Buy paint", "done": False}})
        game.check_quest(self.db, UID, self.now, self.task)
        self.assertTrue(self.target()["done"])

    def test_it_follows_a_moved_task_and_an_idea(self):
        project = self.add("Kitchen", "project")
        moved, _ = game.move_quest(self.db, UID, self.now, self.task, project)
        self.assertEqual(self.target()["id"], str(moved))
        idea, _ = game.to_idea(self.db, UID, self.now, moved)
        self.assertEqual(self.target()["id"], f"i{idea}")
        planned = game.plan_idea(self.db, UID, self.now, idea)
        self.assertEqual(self.target()["id"], str(planned))
        self.db.execute("UPDATE quests SET moved_to = ? WHERE id = ?", (self.task, planned))   # a hand-made circle
        self.assertIsNone(self.target())

    def test_erased_or_foreign_ones_lead_nowhere(self):
        self.db.execute("UPDATE quests SET user_id = 2 WHERE id = ?", (self.task,))
        self.assertIsNone(self.target())
        self.db.execute("UPDATE quests SET user_id = ? WHERE id = ?", (UID, self.task))
        game.delete_quest(self.db, UID, self.now, self.task)
        self.assertIsNotNone(self.target())   # in the trash bin it can still be opened
        self.assertEqual(api.api_linked(self.db, UID, self.now, {}, (str(self.task),))["trashed"], True)
        game.erase(self.db, UID, "2026-01-01", [self.task])
        self.assertIsNone(self.target())
        with self.assertRaises(game.GameError):
            game.linked_entry(self.db, UID, self.now, str(self.task))

    def test_a_finished_projects_task_opens_the_project(self):
        project = self.add("Kitchen", "project")
        task = self.add("Paint", project_id=project)
        game.check_quest(self.db, UID, self.now, task)
        found = game.linked_entry(self.db, UID, self.now + timedelta(days=2), str(task))
        self.assertEqual((found["entry"]["id"], found["trashed"]), (project, False))

    def test_a_backup_gives_the_links_their_new_numbers(self):
        project = self.add("Kitchen", "project", note=f"[[#{self.task}]] [[#999]] #{self.task}")
        game.add_ideas(self.db, UID, self.now, [{"title": "Lamp"}], note=f"[[#{project}]]")
        rows = {t: [dict(r) for r in self.db.execute(f"SELECT * FROM {t} WHERE user_id = ?", (UID,))] for t in ("quests", "ideas")}
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (2, 'Ben', '')")
        backup.write_tables(self.db, 2, json.loads(json.dumps(rows)))
        new = {r["title"]: r for r in self.db.execute("SELECT id, title, note FROM quests WHERE user_id = 2")}
        self.assertEqual(new["Kitchen"]["note"], f"[[#{new['Buy paint']['id']}]] #999 #{self.task}")
        self.assertEqual(self.db.execute("SELECT note FROM ideas WHERE user_id = 2").fetchone()[0], f"[[#{new['Kitchen']['id']}]]")


if __name__ == "__main__":
    unittest.main()
