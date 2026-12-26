"""Tests for the game rules: several open tasks changed in one go."""
import json
import unittest

from game_base import Basics, UID, game


class TestSeveral(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")
        self.garden = self.add("Garden", "project")
        self.tasks = [self.add(t, project_id=self.garden) for t in ("Dig", "Plant", "Water")]

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def change(self, do, ids=None, **data):
        return game.change_several(self.db, UID, self.now, self.tasks[:2] if ids is None else ids, do, data)

    def refused(self, key, *args, **values):
        self.db.commit()
        with self.assertRaises(game.GameError) as e:
            self.change(*args, **values)
        self.db.rollback()   # like the server does after an error
        self.assertEqual(e.exception.key, key)

    def shown(self, project_id):
        return [r["title"] for r in self.db.execute("SELECT title FROM quests WHERE project_id IS ? AND kind = 'todo'"
                                                    " AND deleted_from IS NULL ORDER BY id", (project_id,))]

    def test_moving_keeps_the_order_and_sets_the_section(self):
        attic = self.add("Attic", "project")
        roof = game.add_section(self.db, UID, attic, "Roof")
        self.change("move", self.tasks[1::-1], project_id=attic, section_id=roof)
        self.assertEqual((self.shown(self.garden), self.shown(attic)), (["Water"], ["Dig", "Plant"]))
        self.assertEqual({r[0] for r in self.db.execute("SELECT section_id FROM quests WHERE project_id = ?", (attic,))}, {roof})
        pond = game.add_section(self.db, UID, self.garden, "Pond")
        self.change("move", [self.tasks[2]], project_id=self.garden, section_id=pond)   # only the section: no copy
        self.assertEqual(self.db.execute("SELECT section_id FROM quests WHERE id = ?", (self.tasks[2],)).fetchone()[0], pond)
        self.refused("error.section_not_found", "move", [self.tasks[2]], project_id=self.garden, section_id=roof)
        self.change("move", [self.tasks[2]], project_id=None)
        self.assertEqual(self.shown(None), ["Water"])

    def test_stars_count_from_tomorrow_and_a_planned_date_stays(self):
        todo = self.add("Call", due="2030-01-01")
        game.edit_quest(self.db, UID, self.now, todo, "Call", 2, due="2030-02-02", note="Ask")
        self.change("weight", [todo], weight=3)
        q = self.db.execute("SELECT * FROM quests WHERE id = ?", (todo,)).fetchone()
        pending = json.loads(q["pending"])
        self.assertEqual((q["weight"], q["due"], q["note"]), (2, "2030-01-01", "Ask"))
        self.assertEqual((pending["weight"], pending["due"]), (3, "2030-02-02"))
        self.refused("error.invalid_input", "stars")

    def test_a_label_on_and_off(self):
        wet, *others = [game.add_label(self.db, UID, n, 1) for n in ("Wet", "A", "B", "C")]
        game.set_quest_labels(self.db, UID, self.tasks[0], others[:1])
        self.change("label", label_id=wet, on=True)
        self.change("label", label_id=wet, on=True)   # the one that has it keeps it once
        self.assertEqual([game.quest_label_ids(self.db, i) for i in self.tasks], [[others[0], wet], [wet], []])
        game.set_quest_labels(self.db, UID, self.tasks[1], [wet, others[0]])
        self.change("label", label_id=wet, on=True)   # and its place in the row
        self.assertEqual(game.quest_label_ids(self.db, self.tasks[1]), [wet, others[0]])
        game.set_quest_labels(self.db, UID, self.tasks[1], [wet])
        self.change("label", label_id=wet, on=False)
        self.assertEqual([game.quest_label_ids(self.db, i) for i in self.tasks], [[others[0]], [], []])
        game.set_quest_labels(self.db, UID, self.tasks[1], others)
        self.refused("error.labels_per_quest", "label", label_id=wet, on=True)   # full on the second: none gets it
        self.assertEqual(game.quest_label_ids(self.db, self.tasks[0]), others[:1])

    def test_ideas_archive_and_trash(self):
        self.change("idea", self.tasks[:1])
        self.assertEqual([r[0] for r in self.db.execute("SELECT title FROM ideas")], ["Dig"])
        self.change("archive", self.tasks[1:2])
        self.change("trash", self.tasks[2:])
        rows = {r["title"]: r["trashed"] for r in self.db.execute("SELECT title, trashed FROM quests WHERE deleted_from IS NOT NULL")}
        self.assertIsNone(rows["Plant"])
        self.assertIsNotNone(rows["Water"])

    def test_the_last_open_ones_finish_the_project_once(self):
        game.check_quest(self.db, UID, self.now, self.tasks[2])
        messages = self.change("trash")
        self.assertEqual([m["key"] for m in messages].count("msg.project_done"), 1)

    def test_all_or_nothing(self):
        game.check_quest(self.db, UID, self.now, self.tasks[1])
        self.refused("error.several_done", "trash")
        self.refused("error.quest_not_found", "trash", [self.tasks[0], 999])
        self.refused("error.invalid_input", "trash", [])
        self.refused("error.invalid_input", "trash", [str(self.tasks[0])])
        self.refused("error.invalid_input", "trash", list(range(1, game.SEVERAL_MAX + 2)))
        self.refused("error.project_not_found", "move", [self.tasks[0], self.tasks[2]], project_id=self.tasks[1])
        self.assertEqual(self.shown(self.garden), ["Dig", "Plant", "Water"])

    def test_an_error_in_the_middle_takes_the_first_ones_back(self):
        room = game.IDEAS_MAX - 1
        self.db.executemany("INSERT INTO ideas (user_id, title, weight, created_day) VALUES (?, 'x', 1, '2026-01-01')", [(UID,)] * room)
        self.refused("error.ideas_full", "idea")   # room for one of two
        self.assertEqual(self.db.execute("SELECT count(*) FROM ideas").fetchone()[0], room)
        self.assertEqual(self.shown(self.garden), ["Dig", "Plant", "Water"])


if __name__ == "__main__":
    unittest.main()
