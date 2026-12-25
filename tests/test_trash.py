"""Tests for the game rules: the trash bin, what is in it, emptying it by hand and by itself."""
import json
import unittest

from game_base import Basics, UID, game


class TestTrash(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")

    def add(self, title, kind="todo", **values):
        return game.add_quest(self.db, UID, self.now, title, kind, **values)

    def delete(self, *ids):
        for quest_id in ids:
            game.delete_quest(self.db, UID, self.now, quest_id)

    def titles(self):
        return [q["title"] for q in game.trash(self.db, UID, self.now)["entries"]]

    def keep(self, days):
        self.db.execute("UPDATE accounts SET prefs = ?", (json.dumps({"trash_days": days}),))

    def stored(self):
        """Every text the game still holds."""
        return "".join(str(tuple(r)) for table in ("quests", "checklist", "battles", "events")
                       for r in self.db.execute(f"SELECT * FROM {table}"))

    def test_everything_deleted_lands_in_it_the_day_after_the_oldest_first(self):
        water = self.add("Water", "habit")
        self.add("Plan", "daily", habit_id=water)
        project = self.add("Garden", "project")
        self.add("Dig", project_id=project)
        gnome = self.add("Gnome", project_id=project)
        self.delete(self.add("Chair"))
        self.assertEqual(self.titles(), [])   # still counts today
        self.later(days=1)
        self.delete(water, gnome)
        self.later(days=1)
        self.delete(project)
        self.later(days=1)
        page = game.trash(self.db, UID, self.now)
        # The plan went along with its habit, "Dig" with its project; the task deleted on its own names its project
        self.assertEqual([(q["title"], q["left"]) for q in page["entries"]],
                         [("Chair", 28), ("Water", 29), ("Gnome", 29), ("Garden", 30)])
        self.assertEqual((page["entries"][2]["project"], page["entries"][3]["tasks"], page["count"]), ("Garden", 1, 4))
        self.assertEqual(game.archive(self.db, UID, self.now)["entries"], [])
        self.assertEqual([t["title"] for t in game.trashed(self.db, UID, self.now, project)["task_list"]], ["Dig"])
        self.assertEqual(game.trashed(self.db, UID, self.now, gnome)["title"], "Gnome")   # the values for a copy

    def test_a_finished_project_deleted_later_stays_in_the_archive(self):
        project = self.add("Move", "project")
        task, extra = self.add("Boxes", project_id=project), self.add("Extra", project_id=project)
        game.check_quest(self.db, UID, self.now, task)
        self.delete(extra)      # the last open one: the project is done
        self.delete(project)
        self.later(days=1)
        self.assertEqual(self.titles(), ["Extra"])   # never done, so the archive doesn't show it
        self.assertEqual([q["title"] for q in game.archive(self.db, UID, self.now)["entries"]], ["Move"])

    def test_a_done_todo_that_was_deleted_is_in_the_bin_and_not_in_the_archive(self):
        todo = self.add("Taxes")
        game.check_quest(self.db, UID, self.now, todo)
        self.delete(todo)
        self.later(days=1)
        self.assertEqual(self.titles(), ["Taxes"])
        self.assertEqual(game.archive(self.db, UID, self.now)["entries"], [])

    def test_a_moved_todo_is_no_trash_and_its_original_is_erased_with_the_copy(self):
        project = self.add("Garden", "project")
        moved, _ = game.move_quest(self.db, UID, self.now, self.add("Secret"), project)
        self.later(days=1)
        self.assertEqual(self.titles(), [])
        self.delete(moved)
        self.later(days=1)
        game.empty_trash(self.db, UID, self.now)
        self.assertNotIn("Secret", self.stored())   # the original held the same text

    def test_emptying_erases_the_texts_and_changes_no_number(self):
        run = self.add("Run", "daily")
        self.later(days=1)
        self.delete(run, self.add("Chair", checklist=[{"text": "Photo"}]))
        kept = self.add("Shelf")
        self.later(days=1)
        self.delete(kept)   # deleted today: not in the bin yet
        before = json.dumps(game.stats(self.db, UID, self.now)).replace('"Run"', '""')
        game.empty_trash(self.db, UID, self.now)
        self.assertEqual(json.dumps(game.stats(self.db, UID, self.now)), before)
        for text in ("Run", "Chair", "Photo"):
            self.assertNotIn(text, self.stored())
        self.assertIn("Shelf", self.stored())
        self.assertEqual(game.trash(self.db, UID, self.now)["count"], 0)

    def test_erasing_one_entry_reaches_only_the_own_bin(self):
        chair, desk = self.add("Chair"), self.add("Desk")
        self.later(days=1)
        self.delete(chair)
        with self.assertRaises(game.GameError):   # still counts today
            game.purge_trashed(self.db, UID, self.now, chair)
        self.later(days=1)
        game.settle(self.db, 2, self.now)
        for uid, quest_id in ((2, chair), (UID, desk), (UID, "x")):
            for call in (game.purge_trashed, game.trashed):
                with self.assertRaises(game.GameError):
                    call(self.db, uid, self.now, quest_id)
        game.empty_trash(self.db, 2, self.now)
        self.assertEqual(self.titles(), ["Chair"])
        game.purge_trashed(self.db, UID, self.now, chair)
        self.assertEqual(self.titles(), [])

    def test_an_entry_is_erased_by_itself_after_30_days_or_the_chosen_number(self):
        self.delete(self.add("Chair"))
        self.later(days=30)
        self.assertEqual(game.trash(self.db, UID, self.now)["entries"][0]["left"], 1)
        self.later(days=1)
        self.assertNotIn("Chair", self.stored())

        self.delete(self.add("Desk"))
        self.keep(0)   # never
        self.later(days=400)
        self.assertEqual([q["left"] for q in game.trash(self.db, UID, self.now)["entries"]], [None])
        self.keep(7)   # shorter: not at once, it goes with the next day change
        self.assertEqual([q["left"] for q in game.trash(self.db, UID, self.now)["entries"]], [1])
        self.later(days=1)
        self.assertEqual(self.titles(), [])

    def test_closing_the_day_cleans_too(self):
        self.keep(7)
        self.delete(self.add("Chair"))
        self.later(days=7)
        self.assertEqual(self.titles(), ["Chair"])
        game.close_day(self.db, UID, self.now)
        self.later(days=1)
        self.assertEqual(self.titles(), [])

    def test_after_an_update_the_days_start_anew(self):
        self.keep(0)
        self.delete(self.add("Old"))
        self.later(days=100)
        self.db.execute("UPDATE player SET trash_from = ?", (self.now.date().isoformat(),))   # what db.to_v0_15 does
        self.keep(30)
        self.assertEqual(game.trash(self.db, UID, self.now)["entries"][0]["left"], 30)
        self.later(days=29)
        self.assertEqual(self.titles(), ["Old"])
        self.later(days=1)
        self.assertEqual(self.titles(), [])

    def test_pages_go_on_after_the_bookmark(self):
        self.delete(*[self.add(f"Todo {i:02}") for i in range(game.ARCHIVE_SIZE + 2)])
        self.later(days=1)
        first = game.trash(self.db, UID, self.now)
        second = game.trash(self.db, UID, self.now, first["next"])
        self.assertEqual([q["title"] for q in second["entries"]], ["Todo 15", "Todo 16"])
        self.assertIsNone(second["next"])
        for bookmark in ("x", "2026-12-08,x", "2026-12-08"):
            with self.assertRaises(game.GameError):
                game.trash(self.db, UID, self.now, bookmark)

    def test_a_circle_from_a_hand_made_backup_ends(self):
        a, b = self.add("A"), self.add("B")
        self.db.execute("UPDATE quests SET moved_to = ? WHERE id = ?", (b, a))
        self.db.execute("UPDATE quests SET moved_to = ? WHERE id = ?", (a, b))
        game.erase(self.db, UID, "2026-12-09", [a])
        self.assertEqual(self.db.execute("SELECT count(*) FROM quests WHERE purged IS NOT NULL").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
