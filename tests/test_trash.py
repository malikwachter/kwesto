"""Tests for the game rules: into the archive or the trash bin, from one to the other, emptying the bin by hand and by itself."""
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

    def archived(self, show="all"):
        return [q["title"] for q in game.archive(self.db, UID, self.now, show)["entries"]]

    def keep(self, days):
        self.db.execute("UPDATE accounts SET prefs = ?", (json.dumps({"trash_days": days}),))

    def stored(self):
        """Every text the game still holds."""
        return "".join(str(tuple(r)) for table in ("quests", "checklist", "battles", "events")
                       for r in self.db.execute(f"SELECT * FROM {table}"))

    def test_everything_deleted_lands_in_it_the_oldest_first(self):
        water = self.add("Water", "habit")
        self.add("Plan", "daily", habit_id=water)
        project = self.add("Garden", "project")
        self.add("Dig", project_id=project)
        gnome = self.add("Gnome", project_id=project)
        self.delete(self.add("Chair"))
        self.later(days=1)
        self.delete(water, gnome)
        self.later(days=1)
        self.delete(project)
        self.later(days=1)
        page = game.trash(self.db, UID, self.now)
        # The plan went along with its habit, "Dig" with its project; the task deleted on its own names its project
        self.assertEqual([(q["title"], q["left"]) for q in page["entries"]],
                         [("Chair", 28), ("Water", 29), ("Gnome", 29), ("Garden", 30)])
        self.assertEqual((page["entries"][2]["project"], page["entries"][3]["tasks"], page["over"]), ("Garden", 1, 4))
        self.assertEqual(game.archive(self.db, UID, self.now)["entries"], [])
        self.assertEqual([t["title"] for t in game.opened(self.db, UID, self.now, project)["task_list"]], ["Dig"])
        self.assertEqual(game.opened(self.db, UID, self.now, gnome)["title"], "Gnome")   # the values for a copy

    def test_what_still_counts_today_shows_at_once_but_is_not_erased(self):
        chair, desk = self.add("Chair", due="2026-12-07"), self.add("Desk", due="2026-12-06")
        self.delete(chair)
        game.delete_quest(self.db, UID, self.now, desk, archive=True)
        self.assertEqual((self.titles(), self.archived()), (["Chair"], ["Desk"]))   # in neither list before: lost for a day
        page = game.trash(self.db, UID, self.now)
        self.assertEqual((page["entries"][0]["counts"], page["entries"][0]["left"], page["over"]), (True, 30, 0))
        self.assertTrue(game.archive(self.db, UID, self.now)["entries"][0]["counts"])
        game.to_trash(self.db, UID, self.now, desk)   # moving is fine
        game.to_archive(self.db, UID, self.now, chair)
        game.to_trash(self.db, UID, self.now, chair)
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        with self.assertRaises(game.GameError):
            game.purge_quest(self.db, UID, self.now, chair)
        self.later(days=1)   # it attacked with its name
        plan = json.loads(self.db.execute("SELECT plan FROM battles WHERE day = '2026-12-07'").fetchone()["plan"])
        self.assertEqual({a["title"] for a in plan["attacks"]}, {"Chair", "Desk"})
        page = game.trash(self.db, UID, self.now)
        self.assertEqual((page["entries"][0]["counts"], page["over"]), (False, 2))

    def counts(self):
        """Title -> does it still count today? For what lies in the bin and for what is in the list."""
        listed = {q["title"]: q["counts"] for q in game.state(self.db, UID, self.now)["quests"]}
        return {q["title"]: q["counts"] for q in game.trash(self.db, UID, self.now)["entries"]}, listed

    def remove_all(self):
        """Throws everything away and returns self.counts() of the bin. The list has to say the same before."""
        before = self.counts()[1]
        for q in self.db.execute("SELECT * FROM quests WHERE user_id = ? AND project_id IS NULL AND habit_id IS NULL"
                                 " AND deleted_from IS NULL", (UID,)).fetchall():
            self.delete(q["id"])
        after = self.counts()[0]
        self.assertEqual({title: before[title] for title in after}, after)
        return after

    def test_what_is_not_due_today_can_be_erased_at_once(self):
        self.later(days=1)
        self.add("Starts tomorrow", "daily", start="2026-12-09")
        self.add("Not today", "daily", rhythm_expr="* * 5")   # today is a Tuesday
        self.add("No date")
        self.add("Later", due="2026-12-20")
        self.add("Not tapped", "habit")
        project = self.add("No deadline", "project")
        self.add("Its task", project_id=project)
        self.assertEqual(set(self.remove_all().values()), {False})
        page = game.trash(self.db, UID, self.now)
        self.assertEqual((page["over"], {q["left"] for q in page["entries"]}), (6, {30}))
        game.purge_quest(self.db, UID, self.now, project)
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        self.assertEqual(self.titles(), [])
        for text in ("tomorrow", "No date", "Its task"):
            self.assertNotIn(text, self.stored())
        self.later(days=1)
        self.assertIsNone(self.db.execute("SELECT 1 FROM battles WHERE day = '2026-12-08'").fetchone())

    def test_what_tonights_battle_is_about_waits_until_tomorrow(self):
        goal = self.add("Weekly goal", "habit")
        self.db.execute("UPDATE quests SET week_goal = 6 WHERE id = ?", (goal,))   # a new goal waits for next week; this one runs
        self.later(days=1)
        self.add("Open daily", "daily")
        self.add("Overdue", due="2026-12-01")
        for title, kind in (("Done daily", "daily"), ("Done", "todo")):
            game.check_quest(self.db, UID, self.now, self.add(title, kind))
        tapped, planned = self.add("Tapped", "habit"), self.add("Planned", "habit")
        self.add("", "daily", habit_id=planned)   # its plan is due and lies in the habit's entry
        game.tap_habit(self.db, UID, self.now, tapped)
        project = self.add("Task done today", "project")
        game.check_quest(self.db, UID, self.now, self.add("Dig", project_id=project))
        self.add("Plant", project_id=project)
        self.assertEqual({title for title, counts in self.remove_all().items() if not counts}, set())
        self.assertEqual(game.trash(self.db, UID, self.now)["over"], 0)

    def test_a_project_counts_while_it_is_settled_pro_rata(self):
        project = self.add("Garden", "project", due="2026-12-17")
        for k in range(10):
            self.add(f"Bed {k}", project_id=project)
        self.assertEqual(self.counts()[1]["Garden"], False)   # the first day: not one task is missing yet
        self.later(days=5)
        self.assertEqual(self.remove_all(), {"Garden": True})
        self.later(days=1)
        self.assertEqual(self.counts()[0], {"Garden": False})
        plan = json.loads(self.db.execute("SELECT plan FROM battles WHERE day = '2026-12-12'").fetchone()["plan"])
        self.assertEqual({a["title"] for a in plan["attacks"]}, {"Garden"})

    def test_a_moved_todo_counts_as_its_original(self):
        self.later(days=1)
        project, todo = self.add("Garden", "project"), self.add("Dig", due="2026-12-01")
        copy, _ = game.move_quest(self.db, UID, self.now, todo, project)
        self.assertTrue(self.counts()[1]["Dig"])
        self.delete(copy)
        self.assertEqual(self.counts()[0], {"Dig": True})   # the overdue original still attacks, with this name

    def test_nothing_counts_on_a_pause_day(self):
        self.add("Open daily", "daily")
        game.set_pause(self.db, UID, self.now, "2026-12-08", True)
        self.later(days=1)
        self.add("Overdue", due="2026-12-01")
        self.assertEqual(self.remove_all(), {"Open daily": False, "Overdue": False})

    def test_archiving_keeps_every_kind_and_counts_like_deleting(self):
        run, water = self.add("Run", "daily"), self.add("Water", "habit")
        todo, project = self.add("Chair", due="2026-12-07"), self.add("Garden", "project")
        self.add("Dig", project_id=project)
        for quest_id in (run, water, todo, project):
            game.delete_quest(self.db, UID, self.now, quest_id, archive=True)
        balance = game.day_balance(self.db, UID, "2026-12-07")
        self.assertIn("Run", [q["title"] for q in balance[0]])   # still attacks tonight: no milder way out
        self.later(days=40)
        self.assertEqual(self.archived(), ["Garden", "Chair", "Water", "Run"])   # nothing is erased by itself
        self.assertEqual((self.archived("daily"), self.archived("habit")), (["Run"], ["Water"]))
        self.assertEqual(self.titles(), [])
        entry = game.archive(self.db, UID, self.now, "project")["entries"][0]
        self.assertEqual((entry["done_day"], entry["removed_day"], entry["tasks"]), (None, "2026-12-07", 1))

    def test_an_entry_moves_between_archive_and_trash_bin(self):
        todo = self.add("Taxes")
        game.check_quest(self.db, UID, self.now, todo)
        with self.assertRaises(game.GameError):   # done today: still in the list
            game.to_trash(self.db, UID, self.now, todo)
        self.later(days=50)
        self.assertEqual(self.archived(), ["Taxes"])
        game.to_trash(self.db, UID, self.now, todo)
        self.assertEqual((self.archived(), self.titles()), ([], ["Taxes"]))
        self.assertEqual(game.trash(self.db, UID, self.now)["entries"][0]["left"], 30)   # the days start now
        game.to_archive(self.db, UID, self.now, todo)
        self.later(days=50)
        self.assertEqual((self.archived(), self.titles()), (["Taxes"], []))
        with self.assertRaises(game.GameError):   # erased only from the trash bin
            game.purge_quest(self.db, UID, self.now, todo)

    def test_an_archived_task_stays_when_its_project_is_erased(self):
        project = self.add("Garden", "project")
        task = self.add("Gnome", project_id=project)
        self.add("Secret", project_id=project)
        game.delete_quest(self.db, UID, self.now, task, archive=True)
        self.later(days=1)
        self.delete(project)
        self.later(days=1)
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        self.assertEqual(self.archived(), ["Gnome"])
        for text in ("Garden", "Secret"):
            self.assertNotIn(text, self.stored())

    def test_an_archived_task_stays_also_when_its_project_goes_on_the_same_day(self):
        project = self.add("Garden", "project")
        task = self.add("Gnome", project_id=project)
        self.add("Secret", project_id=project)
        game.delete_quest(self.db, UID, self.now, task, archive=True)
        self.delete(project)
        self.assertEqual((self.archived(), self.titles()), (["Gnome"], ["Garden"]))
        self.assertEqual([t["title"] for t in game.opened(self.db, UID, self.now, project)["task_list"]], ["Secret"])
        self.later(days=1)
        game.purge_quest(self.db, UID, self.now, project)
        self.assertEqual(self.archived(), ["Gnome"])
        self.assertNotIn("Secret", self.stored())

    def test_an_open_task_thrown_away_with_a_finished_project_is_an_entry_of_its_own(self):
        project = self.add("Move", "project")
        task, extra = self.add("Boxes", project_id=project), self.add("Extra", project_id=project)
        game.check_quest(self.db, UID, self.now, task)
        self.delete(extra)      # the last open one: the project is done
        self.delete(project)
        self.later(days=1)
        self.assertEqual((self.titles(), self.archived()), (["Move", "Extra"], []))   # the done task is inside "Move"
        self.assertEqual([t["title"] for t in game.opened(self.db, UID, self.now, project)["task_list"]], ["Boxes"])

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
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        self.assertNotIn("Secret", self.stored())   # the original held the same text

    def test_emptying_erases_the_texts_and_changes_no_number(self):
        run = self.add("Run", "daily")
        self.later(days=1)
        self.delete(run, self.add("Chair", checklist=[{"text": "Photo"}]))
        kept = self.add("Shelf", due="2026-12-09")
        self.later(days=1)
        self.delete(kept)   # attacks tonight
        before = json.dumps(game.stats(self.db, UID, self.now)).replace('"Run"', '""')
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        self.assertEqual(json.dumps(game.stats(self.db, UID, self.now)), before)
        for text in ("Run", "Chair", "Photo"):
            self.assertNotIn(text, self.stored())
        self.assertIn("Shelf", self.stored())
        self.assertEqual(game.trash(self.db, UID, self.now)["over"], 0)

    def test_emptying_erases_only_what_the_player_was_asked_about(self):
        self.delete(self.add("Chair"))
        desk = self.add("Desk")
        self.later(days=1)
        seen = game.trash(self.db, UID, self.now)
        game.to_archive(self.db, UID, self.now, self.db.execute("SELECT id FROM quests WHERE title = 'Chair'").fetchone()[0])
        self.delete(desk)
        self.later(days=1)   # another device: one out, one in, so the number is the same
        self.assertEqual(game.trash(self.db, UID, self.now)["over"], seen["over"])
        for mark in (seen["mark"], None):
            with self.assertRaises(game.GameError) as refused:
                game.empty_trash(self.db, UID, self.now, mark)
            self.assertEqual(refused.exception.key, "error.trash_changed")
        self.assertEqual(self.titles(), ["Desk"])
        game.empty_trash(self.db, UID, self.now, game.trash(self.db, UID, self.now)["mark"])
        self.assertEqual((self.titles(), self.archived()), ([], ["Chair"]))

    def test_erasing_one_entry_reaches_only_the_own_bin(self):
        chair, desk = self.add("Chair", due="2026-12-08"), self.add("Desk")
        self.later(days=1)
        self.delete(chair)
        with self.assertRaises(game.GameError):   # still counts today
            game.purge_quest(self.db, UID, self.now, chair)
        self.later(days=1)
        game.settle(self.db, 2, self.now)
        for uid, quest_id in ((2, chair), (UID, desk), (UID, "x")):
            for call in (game.purge_quest, game.opened, game.to_trash, game.to_archive):
                with self.assertRaises(game.GameError):
                    call(self.db, uid, self.now, quest_id)
        game.empty_trash(self.db, 2, self.now, game.trash(self.db, 2, self.now)["mark"])
        self.assertEqual(self.titles(), ["Chair"])
        game.purge_quest(self.db, UID, self.now, chair)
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



class TestClosedFirst(Basics):
    """Closing the day and deleting afterwards: what is only settled on deleting attacks in the next battle instead."""

    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (1, 'Anna', '')")

    def attacks(self):
        """day -> how many attacks its battle has"""
        return {b["day"]: len(json.loads(b["plan"])["attacks"]) for b in self.db.execute("SELECT * FROM battles ORDER BY day")}

    def garden(self):
        project = game.add_quest(self.db, UID, self.now, "Garden", "project", 2, due="2026-12-17")
        for k in range(10):
            game.add_quest(self.db, UID, self.now, f"Bed {k}", "todo", 1, project_id=project)
        self.later(days=2)   # Wednesday: 2 of 10 days, so 2 beds are missing
        return project

    def reading(self):
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        self.db.execute("UPDATE quests SET week_goal = 5 WHERE id = ?", (habit,))   # a new goal only starts next week
        self.later(days=2)
        return habit

    def counts(self):
        state, bin_ = game.state(self.db, UID, self.now), game.trash(self.db, UID, self.now)
        return [q["counts"] for q in state["quests"] if q["kind"] in ("project", "habit")], [q["counts"] for q in bin_["entries"]]

    def test_the_same_attacks_come_a_day_later(self):
        for make, count in ((self.garden, 2), (self.reading, 3)):
            with self.subTest(make.__name__):
                self.tearDown(), self.setUp()
                quest = make()
                game.delete_quest(self.db, UID, self.now, quest)
                self.later(days=2)
                self.assertEqual(self.attacks(), {"2026-12-09": count})
                self.tearDown(), self.setUp()
                quest = make()
                game.close_day(self.db, UID, self.now)
                self.assertEqual(self.counts(), (["next"], []))
                game.delete_quest(self.db, UID, self.now, quest)
                self.assertEqual(self.counts(), ([], ["next"]))
                self.later(days=3)
                self.assertEqual(self.attacks(), {"2026-12-10": count})   # once, and not one more for the day waited

    def test_its_name_stays_until_that_battle_is_set_up(self):
        project = self.garden()
        game.close_day(self.db, UID, self.now)
        game.delete_quest(self.db, UID, self.now, project)
        for counts in ("next", True):
            self.assertEqual(self.counts()[1], [counts])
            with self.assertRaises(game.GameError):
                game.purge_quest(self.db, UID, self.now, project)
            self.later(days=1)
        self.assertEqual(self.counts()[1], [False])
        plan = json.loads(self.db.execute("SELECT plan FROM battles").fetchone()["plan"])
        self.assertEqual({a["title"] for a in plan["attacks"]}, {"Garden"})
        game.purge_quest(self.db, UID, self.now, project)

    def test_a_pause_tomorrow_only_delays_them(self):
        project = self.garden()
        game.set_pauses(self.db, UID, self.now, "2026-12-10", "2026-12-11")
        game.close_day(self.db, UID, self.now)
        game.delete_quest(self.db, UID, self.now, project)
        self.later(days=1)
        self.assertEqual(self.counts()[1], ["next"])
        self.later(days=3)
        self.assertEqual(self.attacks(), {"2026-12-12": 2})

    def test_a_pause_for_today_is_no_way_out_either(self):
        project = self.garden()
        game.set_pause(self.db, UID, self.now, "2026-12-09")
        game.delete_quest(self.db, UID, self.now, project)
        self.later(days=2)
        self.assertEqual(self.attacks(), {"2026-12-10": 2})

    def test_free_where_deleting_was_free_before(self):
        project = self.garden()   # on a planned pause day nothing is settled, closed or not
        game.set_pause(self.db, UID, self.now, "2026-12-10")
        self.later(days=1)
        game.delete_quest(self.db, UID, self.now, project)
        self.later(days=2)
        self.assertEqual(self.attacks(), {})

    def test_what_attacked_in_the_closed_battle_does_not_attack_twice(self):
        project = self.garden()
        self.later(days=8)   # the deadline
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.attacks(), {"2026-12-17": 3})
        self.assertEqual(self.counts()[0], [True])   # tonight's battle, nothing more after it
        game.delete_quest(self.db, UID, self.now, project)
        self.later(days=2)
        self.assertEqual(self.attacks(), {"2026-12-17": 3})


if __name__ == "__main__":
    unittest.main()
