"""Tests for the game rules: sections, a project's tasks in named groups."""
import json
import unittest

from game_base import Basics, UID, game
import api   # after game_base: it adds app/ to the path
import backup
import db as database


class TestSections(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")
        self.garden = self.add("Garden", "project")

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def section(self, name="Pond", project=None):
        return game.add_section(self.db, UID, project or self.garden, name)

    def names(self):
        return [s["name"] for s in game.sections_view(self.db, UID).get(self.garden, [])]

    def of(self, quest_id):
        return self.db.execute("SELECT section_id FROM quests WHERE id = ?", (quest_id,)).fetchone()[0]

    def edit(self, quest_id, **data):
        return api.api_edit(self.db, UID, self.now, {"title": "Dig", "weight": 2, **data}, (str(quest_id),))

    def refused(self, key, do, *args, **values):
        with self.assertRaises(game.GameError) as e:
            do(*args, **values)
        self.db.rollback()   # like the server does after an error
        self.assertEqual(e.exception.key, key)

    def test_the_route_knows_only_own_sections(self):
        """Without any of its keys it changed nothing, but said "ok" to every number."""
        self.assertIsNone(api.api_section_edit(self.db, UID, self.now, {}, (str(self.section()),)))
        self.refused("error.section_not_found", api.api_section_edit, self.db, UID, self.now, {}, ("999",))
        self.refused("error.section_not_found", api.api_section_edit, self.db, 2, self.now, {}, (str(self.section("Hut")),))

    def test_names_order_and_limit(self):
        first, second = self.section("Pond"), self.section("Äste")
        self.refused("error.section_exists", self.section, " äste ")
        self.refused("error.section_name_missing", self.section, "  ")
        game.rename_section(self.db, UID, second, "ÄSTE")   # its own name may change its case
        game.move_section(self.db, UID, second, up=True)
        game.move_section(self.db, UID, second, up=True)   # already the first
        self.assertEqual(self.names(), ["ÄSTE", "Pond"])
        game.move_section(self.db, UID, second, up=False)
        self.assertEqual(self.names(), ["Pond", "ÄSTE"])
        self.section("Pond", self.add("Attic", "project"))   # another project may use the name too
        for i in range(game.SECTIONS_MAX - 2):
            self.section(f"Bed {i}")
        self.refused("error.sections_full", self.section, "One more")
        self.refused("error.project_not_found", self.section, "Pond", self.add("No project"))
        self.assertTrue(first)

    def test_the_archive_knows_a_projects_groups(self):
        section, label = self.section(), game.add_label(self.db, UID, "Wet", 1)
        task = self.add("Dig", project_id=self.garden, section_id=section)
        game.set_quest_labels(self.db, UID, task, [label])
        game.check_quest(self.db, UID, self.now, task)
        self.db.execute("UPDATE quests SET done_day = '2020-01-01' WHERE id IN (?, ?)", (self.garden, task))
        full = game.opened(self.db, UID, self.now, self.garden)
        self.assertEqual([s["name"] for s in full["sections"]], ["Pond"])
        self.assertEqual([(t["section_id"], t["labels"]) for t in full["task_list"]], [(section, [label])])

    def test_only_a_section_of_the_own_project(self):
        section = self.section()
        elsewhere = self.section("Roof", self.add("Attic", "project"))
        task = self.add("Dig", project_id=self.garden, section_id=section)
        self.assertEqual(self.of(task), section)
        self.refused("error.section_not_found", self.add, "Dig", project_id=self.garden, section_id=elsewhere)
        self.refused("error.section_not_found", self.add, "Dig", section_id=section)   # a to-do without a project
        self.refused("error.section_not_found", self.edit, task, section_id=elsewhere)
        self.refused("error.section_not_found", game.own_section, self.db, 2, section)   # another account's
        self.edit(task)   # not sent: it stays
        self.assertEqual(self.of(task), section)
        self.edit(task, section_id=None)
        self.assertIsNone(self.of(task))

    def test_moving_drops_it_or_takes_one_of_the_new_project(self):
        attic = self.add("Attic", "project")
        roof = self.section("Roof", attic)
        a, b = (self.add("Dig", project_id=self.garden, section_id=self.section(name)) for name in ("A", "B"))
        self.assertIsNone(self.of(self.edit(a, project_id=attic)["id"]))
        self.assertEqual(self.of(self.edit(b, project_id=attic, section_id=roof)["id"]), roof)

    def test_splitting_keeps_it(self):
        section = self.section()
        task = self.add("Dig", project_id=self.garden, section_id=section)
        new = game.split_quest(self.db, UID, self.now, task, ["One", "Two"])
        self.assertEqual((self.of(task), self.of(new)), (section, section))

    def test_deleting_keeps_the_tasks(self):
        section = self.section()
        task = self.add("Dig", project_id=self.garden, section_id=section)
        game.delete_section(self.db, UID, section)
        self.assertEqual((self.of(task), self.names()), (None, []))

    def test_folding(self):
        section = self.section()
        for folded in (True, False, None):
            game.fold_section(self.db, UID, section, folded)
            self.assertIs(game.sections_view(self.db, UID)[self.garden][0]["folded"], folded)
        self.refused("error.invalid_input", game.fold_section, self.db, UID, section, "yes")

    def test_erasing_the_project_erases_the_names(self):
        self.add("Dig", project_id=self.garden, section_id=self.section("Secret"))
        game.delete_quest(self.db, UID, self.now, self.garden)
        self.later(days=2)
        game.settle(self.db, UID, self.now)
        game.purge_quest(self.db, UID, self.now, self.garden)
        self.assertEqual(self.db.execute("SELECT count(*) FROM sections").fetchone()[0], 0)

    def test_a_backup_takes_them_along(self):
        self.section("First")
        second = self.section("Second")
        self.add("Dig", project_id=self.garden, section_id=second)
        game.fold_section(self.db, UID, second, True)
        rows = {t: [dict(r) for r in self.db.execute(f"SELECT * FROM {t}")] for t in ("quests", "sections")}
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (2, 'Ben', '')")
        # A hand-made file: a to-do in a section of a project that isn't its own
        rows["quests"].append({**rows["quests"][-1], "id": 99, "title": "Odd", "project_id": None})
        backup.write_tables(self.db, 2, json.loads(json.dumps(rows)))
        found = self.db.execute("SELECT s.name, s.folded, q.project_id = s.project_id AS own FROM quests q"
                                " JOIN sections s ON s.id = q.section_id WHERE q.user_id = 2").fetchall()
        self.assertEqual([tuple(r) for r in found], [("Second", 1, 1)])
        database.delete_game(self.db, 2)
        self.assertEqual(len(game.sections_view(self.db, UID)[self.garden]), 2)
        self.assertEqual(game.sections_view(self.db, 2), {})


if __name__ == "__main__":
    unittest.main()
