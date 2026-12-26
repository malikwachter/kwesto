"""Tests for the game rules: a checklist item becomes a to-do, an open to-do or task is split in two."""
import json
import unittest

from game_base import Basics, UID, game


class TestSplit(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def quest(self, quest_id):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()

    def items(self, quest_id):
        return {r["text"]: r for r in game.checklist_rows(self.db, quest_id)}

    def split(self, quest_id, *args, titles=("First", "Second")):
        return game.split_quest(self.db, UID, self.now, quest_id, list(titles), *args)

    def refused(self, key, do, *args, **values):
        with self.assertRaises(game.GameError) as e:
            do(*args, **values)
        self.db.rollback()   # like the server does after an error
        self.assertEqual(e.exception.key, key)

    # ------------------------------------------------------------------ Item -> to-do
    def test_an_item_leaves_its_list_only_with_the_new_quest(self):
        project = self.add("Garden", "project")
        task = self.add("Pond", project_id=project, checklist=[{"text": "Dig"}, {"text": "Fill"}])
        item = self.items(task)["Dig"]["id"]
        self.refused("error.title_missing", self.add, "", from_item=item)
        self.assertEqual(set(self.items(task)), {"Dig", "Fill"})
        new = self.add("Dig the hole", weight=1, project_id=project, from_item=item)
        self.assertEqual(set(self.items(task)), {"Fill"})
        self.assertEqual((self.quest(new)["project_id"], self.quest(new)["due"]), (project, None))
        self.refused("error.item_gone", self.add, "Again", from_item=item)

    def test_the_last_open_item_does_not_tick_the_quest(self):
        task = self.add("Pond", checklist=[{"text": "Dig"}, {"text": "Fill"}])
        game.check_item(self.db, UID, self.now, self.items(task)["Dig"]["id"])
        self.add("Fill", from_item=self.items(task)["Fill"]["id"])
        self.assertIsNone(self.quest(task)["done_day"])

    def test_which_items_can_leave(self):
        daily = self.add("Tidy", "daily", checklist=[{"text": "Desk"}])
        todo = self.add("Pond", checklist=[{"text": "Dig"}, {"text": "Fill"}])
        items = self.items(todo)
        game.check_item(self.db, UID, self.now, items["Dig"]["id"])
        self.refused("error.item_gone", self.add, "x", from_item=self.items(daily)["Desk"]["id"])
        self.refused("error.item_gone", self.add, "x", from_item=items["Dig"]["id"])   # ticked
        self.refused("error.invalid_input", self.add, "x", "daily", from_item=items["Fill"]["id"])
        self.refused("error.item_gone", game.add_quest, self.db, 2, self.now, "x", "todo", from_item=items["Fill"]["id"])
        for odd in ("abc", [1], 10**30):
            self.refused("error.item_gone", self.add, "x", from_item=odd)

    # ------------------------------------------------------------------ Split
    def test_the_stars_are_shared_and_count_at_once(self):
        for weight, big, halves in ((3, 0, (2, 1)), (3, 1, (1, 2)), (2, 1, (1, 1)), (1, 0, (1, 1))):
            q = self.add("Big", weight=weight)
            new = self.split(q, big)
            self.assertEqual((self.quest(q)["weight"], self.quest(new)["weight"]), halves)
            self.assertIsNone(self.quest(q)["pending"])
            self.assertEqual((self.quest(q)["title"], self.quest(new)["title"]), ("First", "Second"))

    def test_items_labels_date_and_note(self):
        label = game.add_label(self.db, UID, "Bug", 1)
        q = self.add("Big", weight=3, due="2026-12-20", note="how", checklist=[{"text": t} for t in "abc"],
                     reminder={"remind_before": 24})
        game.set_quest_labels(self.db, UID, q, [label])
        items = self.items(q)
        game.check_item(self.db, UID, self.now, items["a"]["id"])
        game.edit_quest(self.db, UID, self.now, q, "Big", 3, due="2026-12-22")   # waits until tomorrow, for both halves
        new = self.split(q, 0, [items["a"]["id"], items["c"]["id"]])
        self.assertEqual((set(self.items(q)), set(self.items(new))), ({"b"}, {"a", "c"}))
        self.assertIsNotNone(self.items(new)["a"]["done_day"])
        self.assertEqual((self.quest(q)["note"], self.quest(new)["note"]), ("how", None))
        for half in (self.quest(q), self.quest(new)):
            self.assertEqual((half["due"], json.loads(half["pending"])["due"], half["remind_before"]),
                             ("2026-12-20", "2026-12-22", 24))
        rows = {x["id"]: x["labels"] for x in game.state(self.db, UID, self.now)["quests"]}
        self.assertEqual((rows[q], rows[new]), ([label], [label]))

    def test_an_overdue_one_attacks_with_the_same_stars(self):
        q = self.add("Big", weight=3, due="2026-12-05")
        self.split(q)
        attacks = game.day_balance(self.db, UID, "2026-12-07")[0]
        self.assertEqual(sorted(a["weight"] for a in attacks), [1, 2])

    def test_a_milestone_counts_one_more_task_and_no_deleted_one(self):
        project = self.add("Garden", "project", due="2026-12-20", milestones=2)
        tasks = [self.add(f"T{n}", project_id=project) for n in range(3)]
        self.split(tasks[0])
        p = self.quest(project)
        self.assertEqual(game.milestone_goal(self.db, p, "2026-12-01", "2026-12-14", 1, 2), (2, 0))   # half of 4
        self.assertEqual(self.db.execute("SELECT count(*) FROM quests WHERE deleted_from IS NOT NULL").fetchone()[0], 0)

    def test_when_it_is_refused(self):
        q = self.add("Big", weight=2, checklist=[{"text": "a"}])
        other = self.add("Other", checklist=[{"text": "z"}])
        self.refused("error.title_missing", self.split, q, titles=("First", " "))
        self.refused("error.invalid_input", self.split, q, titles=("First",))
        self.refused("error.invalid_input", self.split, q, 2)
        self.refused("error.invalid_input", self.split, q, 1.0)
        self.refused("error.invalid_input", self.split, q, 0, [self.items(other)["z"]["id"]])
        self.refused("error.quest_not_found", self.split, self.add("Tidy", "daily"))
        self.refused("error.quest_not_found", game.split_quest, self.db, 2, self.now, q, ["a", "b"])
        self.assertEqual((self.quest(q)["title"], self.quest(q)["weight"]), ("Big", 2))   # nothing half done
        game.edit_quest(self.db, UID, self.now, q, "Big", 3)
        self.refused("error.split_pending", self.split, q)
        game.check_quest(self.db, UID, self.now, other)
        self.refused("error.split_done", self.split, other)

    def test_not_with_a_wish_or_a_bounty(self):
        wished, hunted = self.add("Wished"), self.add("Hunted")
        self.db.execute("INSERT INTO wishes (quest_id, day) VALUES (?, '2026-12-07')", (wished,))
        self.refused("error.split_wish", self.split, wished)
        self.db.execute("INSERT INTO encounters (user_id, key, day, answered, until, status, data) VALUES (?, 'bounty', '2026-12-07', '2026-12-07',"
                        " '2026-12-07', 'done', ?)", (UID, json.dumps({"quest_id": hunted})))
        self.db.commit()
        self.refused("error.split_bounty", self.split, hunted)


if __name__ == "__main__":
    unittest.main()
