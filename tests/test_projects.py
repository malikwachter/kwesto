"""Tests for the game rules: Projects, their archive, and "keep working on" dailies.
Run with:  python3 -m unittest discover tests
"""
import json
import re
from unittest import mock
from datetime import timedelta

from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402
import items  # noqa: E402


class TestProjects(Basics):
    """Projects: to-dos inside, bonus and critical hit at the end, attacks after the deadline.
    Monday 2026-12-07 is today; every task weighs 2 (20 XP, 8 gold)."""

    def project(self, due=None, tasks=2, milestones=None):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=due, milestones=milestones)
        return pid, [game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid) for i in range(tasks)]

    def check(self, quest_id):
        return game.check_quest(self.db, UID, self.now, quest_id)

    def row(self, quest_id):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()

    def plan(self, day):
        b = self.db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return game.read_plan(b) if b else None

    def project_attacks(self, day):
        plan = self.plan(day)
        return sum(1 for a in plan["attacks"] if a["title"] == "Move") if plan else 0

    def test_last_task_finishes_the_project_and_taking_it_back_takes_the_bonus_back(self):
        pid, (a, b) = self.project()
        self.check(a)
        messages = self.check(b)
        self.assertEqual(self.row(pid)["done_day"], "2026-12-07")
        # Bonus: half of what the tasks paid (2 × 8 gold → 8 gold), no deadline = no boost
        self.assertIn(game.msg("msg.project_done", title="Move", xp=20, gold=8), messages)
        self.assertEqual(self.p()["gold"], 8 + 8 + 8)
        self.check(b)   # taken back on the same day
        self.assertIsNone(self.row(pid)["done_day"])
        self.assertEqual(self.p()["gold"], 8)

    def raid(self, pid):
        today = game.today_of(self.db, UID, self.now).isoformat()
        return next(q for q in game.visible_quests(self.db, UID, today) if q["id"] == pid)["raid"]

    def test_raid_boss_hp_are_the_stars_of_the_open_tasks(self):
        pid, (a, b) = self.project()   # two tasks with 2 stars each
        heavy = game.add_quest(self.db, UID, self.now, "Heavy", "todo", 3, project_id=pid)
        self.assertEqual(self.raid(pid), {"hp": 7, "hp_max": 7})
        self.check(heavy)
        self.assertEqual(self.raid(pid), {"hp": 4, "hp_max": 7})
        game.delete_quest(self.db, UID, self.now, a)   # a deleted task leaves the boss entirely
        self.assertEqual(self.raid(pid), {"hp": 2, "hp_max": 5})

    def test_raid_boss_of_an_empty_project_has_no_hp(self):
        pid, _ = self.project(tasks=0)
        self.assertEqual(self.raid(pid), {"hp": 0, "hp_max": 0})

    def chronicle(self, key):
        return [json.loads(r[0]) for r in self.db.execute("SELECT params FROM events WHERE key = ?", (key,))]

    def test_a_finish_lands_in_the_chronicle_and_leaves_it_when_taken_back(self):
        pid, (a, b) = self.project()
        self.check(a), self.check(b)
        self.assertEqual(self.chronicle("event.project_done"), [{"id": pid, "title": "Move", "xp": 20, "gold": 8}])
        self.assertEqual(game.stats(self.db, UID, self.now)["totals"]["projects"], 1)
        self.check(b)   # taken back on the same day: it wasn't a finish after all
        self.assertEqual(self.chronicle("event.project_done"), [])
        self.assertEqual(game.stats(self.db, UID, self.now)["totals"]["projects"], 0)

    def test_extending_lands_in_the_chronicle_earlier_does_not(self):
        pid, _ = self.project(due="2026-12-27")   # 20 days left: -10 %
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2027-01-31")
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2026-12-10")   # earlier: free, no entry
        self.assertEqual(self.chronicle("event.project_extended"), [{"title": "Move", "percent": 10}])

    def hourglasses(self):
        return self.db.execute("SELECT COUNT(*) FROM inventory WHERE item = 'hourglass'").fetchone()[0]

    def test_hourglass_moves_the_deadline_up_to_seven_days_for_free(self):
        pid, _ = self.project(due="2026-12-10")   # 3 days left: normally -25 % and one attack tonight
        game.add_item(self.db, UID, self.now, "hourglass")
        game.add_item(self.db, UID, self.now, "hourglass")
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2026-12-17", hourglass=True)
        p = self.row(pid)
        self.assertEqual((p["due"], p["late"], p["extended_day"]), ("2026-12-17", 0, None))
        self.assertEqual(self.hourglasses(), 1)   # one used up, one left: each one is good for one move
        self.assertEqual(self.chronicle("event.hourglass_used"), [{"title": "Move", "days": 7}])
        self.assertEqual(self.chronicle("event.project_extended"), [])

    def test_hourglass_refuses_loopholes_and_keeps_the_item(self):
        pid, _ = self.project(due="2026-12-10", milestones=1)
        game.add_item(self.db, UID, self.now, "hourglass")
        for due, milestones, key in (("2026-12-18", None, "error.hourglass_too_far"),   # 8 days
                                     ("", None, "error.hourglass_later"),               # removing it
                                     ("2026-12-09", None, "error.hourglass_later")):    # earlier is free anyway
            with self.assertRaises(game.GameError) as e:
                game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due=due, milestones=milestones, hourglass=True)
            self.assertEqual(e.exception.key, key)
        self.assertEqual(self.hourglasses(), 1)
        on_the_day = self.now + timedelta(days=3)   # Thursday is the deadline: tonight's attacks must stay
        with self.assertRaises(game.GameError) as e:
            game.edit_quest(self.db, UID, on_the_day, pid, "Move", 2, due="2026-12-12", hourglass=True)
        self.assertEqual(e.exception.key, "error.hourglass_check_day")

    def test_hourglass_needs_one_in_the_inventory(self):
        pid, _ = self.project(due="2026-12-10")
        with self.assertRaises(game.GameError) as e:
            game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2026-12-12", hourglass=True)
        self.assertEqual(e.exception.key, "error.hourglass_missing")
        self.assertEqual(self.row(pid)["due"], "2026-12-10")

    def test_hourglass_is_found_only_with_an_open_deadline(self):
        for _ in range(200):   # boss drops: half of them rare, the hourglass one of those
            game.drop(self.db, UID, self.now, "boss", [])
        self.assertEqual(self.hourglasses(), 0)   # no project with a deadline: it would be a dead find
        self.project(due="2026-12-10")
        for _ in range(200):
            game.drop(self.db, UID, self.now, "boss", [])
        self.assertGreater(self.hourglasses(), 0)

    def test_home_assistant_sees_the_deadline_moved_past_a_pause(self):
        self.project(due="2026-12-08")
        game.set_pause(self.db, UID, self.now, "2026-12-08")   # deadline moves to Wednesday
        tuesday = self.now + timedelta(days=1)
        self.assertNotIn("Move", game.ha_status(self.db, UID, tuesday)["open_titles"])
        self.assertIn("Move", game.ha_status(self.db, UID, tuesday + timedelta(days=1))["open_titles"])

    def test_home_assistant_finds_a_project_by_title(self):
        pid, (a, b) = self.project()
        self.assertEqual(game.ha_project_id(self.db, UID, self.now, "move"), pid)
        self.check(a), self.check(b)   # finished today: still found, a new task opens it again
        self.assertEqual(game.ha_project_id(self.db, UID, self.now, "Move"), pid)
        self.later(days=1)   # gone the next day, like in the app
        with self.assertRaises(game.GameError):
            game.ha_project_id(self.db, UID, self.now, "Move")

    def test_project_itself_cannot_be_checked(self):
        pid, _ = self.project()
        with self.assertRaises(game.GameError):
            self.check(pid)

    def test_new_task_opens_a_project_finished_today(self):
        pid, (a, b) = self.project()
        self.check(a), self.check(b)
        game.add_quest(self.db, UID, self.now, "Forgot this", "todo", project_id=pid)
        self.assertIsNone(self.row(pid)["done_day"])
        self.assertEqual(self.p()["gold"], 16)   # the bonus is gone again

    def test_finished_project_is_locked_once_its_day_is_settled(self):
        pid, (a, b) = self.project()
        self.check(a), self.check(b)
        with self.assertRaises(game.GameError):   # its bonus came from this task
            game.delete_quest(self.db, UID, self.now, a)
        self.later(days=1)
        with self.assertRaises(game.GameError):
            self.check(b)
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "More", "todo", project_id=pid)

    def test_deleting_the_last_open_task_finishes_the_project(self):
        pid, (a, b) = self.project()
        self.check(a)
        messages = game.delete_quest(self.db, UID, self.now, b)
        self.assertIn(game.msg("msg.project_done", title="Move", xp=10, gold=4), messages)

    def test_deadline_day_attacks_per_open_task_at_most_three_then_once_a_day(self):
        pid, _ = self.project(due="2026-12-07", tasks=5)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.project_attacks("2026-12-07"), 3)
        self.later(days=1)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.project_attacks("2026-12-08"), 1)
        self.assertEqual(self.row(pid)["late"], 5)   # one overdue day

    def test_project_attacks_dont_count_for_the_profile_streak(self):
        _, (a, _b, _c) = self.project(due="2026-12-07", tasks=3)
        self.check(a)   # 2 open tasks: 2 attacks, but the done task still counts
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.project_attacks("2026-12-07"), 2)
        streak = self.plan("2026-12-07")["streak"]
        self.assertEqual((streak["done"], streak["needed"], streak["met"]), (1, 1, True))

    def test_two_open_tasks_two_attacks_and_a_finished_project_none(self):
        self.project(due="2026-12-07", tasks=2)
        _, (a,) = self.project(due="2026-12-07", tasks=1)
        self.check(a)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.project_attacks("2026-12-07"), 2)

    def test_without_deadline_no_attacks(self):
        self.project()
        self.later(days=3)
        self.assertEqual(self.project_attacks("2026-12-09"), 0)

    def test_deadline_on_a_pause_day_moves_to_the_next_day(self):
        self.project(due="2026-12-08", tasks=3)
        game.set_pause(self.db, UID, self.now, "2026-12-08")
        self.later(days=2)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.project_attacks("2026-12-09"), 3)   # not just the "after" attack

    def test_critical_hit_needs_three_active_days_and_strikes_once(self):
        pid, tasks = self.project(tasks=3)
        for i, task in enumerate(tasks):
            self.check(task)
            game.close_day(self.db, UID, self.now)
            if i < 2:
                self.later(days=1)
        # 1.2 + 0.02 × 6 weight points + 0.05 × 3 active days
        self.assertEqual(self.plan("2026-12-09")["crits"], [{"title": "Move", "factor": 1.47}])
        self.assertEqual(self.row(pid)["crit_used"], 1)
        self.click_through_battle()   # Tuesday's battle (Monday's ran as an auto battle at Tuesday noon)
        result = game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.assertTrue(any(m.get("crit") and m["damage"] > 0 for m in result["messages"]))
        crit = self.chronicle("event.project_crit")
        self.assertEqual([(c["title"], c["factor"]) for c in crit], [("Move", 1.47)])
        self.assertGreater(crit[0]["damage"], 0)
        # The archive takes it the day after, when it left the quest list
        self.assertEqual(game.archive(self.db, UID, self.now, "project")["entries"], [])
        self.later(days=1)
        self.assertEqual(game.archive(self.db, UID, self.now, "project")["entries"], [
            {"id": pid, "kind": "project", "title": "Move", "weight": 2, "created_day": "2026-12-07",
             "done_day": "2026-12-09", "due": None, "note": False, "xp": 30, "gold": 12,
             "crit": 1.47, "late": 0, "active_days": 3, "tasks": 3, "ideas": 0, "counts": False}])

    def test_archive_lists_done_todos_from_the_next_day_without_deleted_ones_and_tasks(self):
        early = game.add_quest(self.db, UID, self.now, "Taxes", "todo", 3, due="2026-12-10",
                               checklist=[{"text": "Forms"}], note="Ask **Bob**")
        late = game.add_quest(self.db, UID, self.now, "Call", "todo", 1, due="2026-12-07")
        thrown = game.add_quest(self.db, UID, self.now, "Thrown away", "todo")
        _, (task,) = self.project(tasks=1)
        self.check(early), self.check(thrown), self.check(task)
        game.delete_quest(self.db, UID, self.now, thrown)
        self.assertEqual(game.archive(self.db, UID, self.now, "todo")["entries"], [])   # still in the list today
        self.later(days=1)
        self.check(late)   # one day after its due date
        self.later(days=1)
        todos = game.archive(self.db, UID, self.now, "todo")["entries"]
        self.assertEqual([(t["title"], t["weight"], t["early"]) for t in todos], [("Call", 1, -1), ("Taxes", 3, 3)])

    def test_archive_pages_go_on_after_a_bookmark_even_when_new_entries_arrive(self):
        with mock.patch.object(game.chronicle, "ARCHIVE_SIZE", 2):
            for i in range(3):
                self.check(game.add_quest(self.db, UID, self.now, f"Done {i}", "todo"))
            self.later(days=1)
            first = game.archive(self.db, UID, self.now)
            self.assertEqual([t["title"] for t in first["entries"]], ["Done 2", "Done 1"])   # newest first
            self.assertIsNotNone(first["next"])
            # Meanwhile something new lands in the archive: the next page still starts after "Done 1"
            self.check(game.add_quest(self.db, UID, self.now, "Newer", "todo"))
            self.later(days=1)
            second = game.archive(self.db, UID, self.now, before=first["next"])
        self.assertEqual([t["title"] for t in second["entries"]], ["Done 0"])
        self.assertIsNone(second["next"])   # nothing left: no "load more"

    def test_archive_mixes_all_kinds_newest_first(self):
        pid, tasks = self.project(tasks=1)
        self.check(tasks[0])
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        habit = game.add_quest(self.db, UID, self.now, "Snack", "habit", 1, bad=True)
        water = game.add_quest(self.db, UID, self.now, "Water", "habit")
        game.add_quest(self.db, UID, self.now, "Plan", "daily", habit_id=water)   # goes along with its habit
        self.check(daily)
        game.tap_habit(self.db, UID, self.now, habit)
        game.tap_habit(self.db, UID, self.now, habit)
        self.later(days=1)
        todo = game.add_quest(self.db, UID, self.now, "Taxes", "todo")
        self.check(todo)
        for quest_id in (daily, habit, water):
            game.delete_quest(self.db, UID, self.now, quest_id, archive=True)
        self.assertEqual([e["title"] for e in game.archive(self.db, UID, self.now)["entries"]],
                         ["Water", "Snack", "Run", "Move"])   # at once; the done to-do is still in the quest list
        self.later(days=1)
        entries = game.archive(self.db, UID, self.now)["entries"]
        # Same day: the newer quest first. The plan is not listed on its own.
        self.assertEqual([(e["kind"], e["title"]) for e in entries],
                         [("todo", "Taxes"), ("habit", "Water"), ("habit", "Snack"), ("daily", "Run"), ("project", "Move")])
        snack, run = entries[2], entries[3]
        self.assertEqual((snack["removed_day"], snack["count"], snack["bad"], snack["rhythm_parts"]),
                         ("2026-12-08", 2, True, None))
        self.assertEqual((run["created_day"], run["removed_day"], run["count"], run["weight"]), ("2026-12-07", "2026-12-08", 1, 3))
        self.assertIsNotNone(run["rhythm_parts"])
        # The filters show one kind each
        self.assertEqual([e["title"] for e in game.archive(self.db, UID, self.now, "project")["entries"]], ["Move"])

    def test_archive_leaves_out_what_went_along_and_unfinished_projects(self):
        done_pid, (task,) = self.project(tasks=1)
        game.add_quest(self.db, UID, self.now, "Work", "daily", work_of=done_pid)
        self.check(task)
        open_pid, _ = self.project(tasks=1)
        game.delete_quest(self.db, UID, self.now, open_pid)   # its tasks and daily go along, it was never finished
        self.later(days=1)
        game.delete_quest(self.db, UID, self.now, done_pid, archive=True)
        self.later(days=1)
        entries = game.archive(self.db, UID, self.now)["entries"]
        self.assertEqual([(e["kind"], e["id"]) for e in entries], [("project", done_pid)])

    def test_archive_search_finds_title_or_note_in_any_case_also_beyond_the_first_page(self):
        game.add_quest(self.db, UID, self.now, "Äpfel kaufen", "todo")
        game.add_quest(self.db, UID, self.now, "Shop", "todo", note="Buy ÄPFEL and 50% off")
        for quest_id in [r["id"] for r in self.db.execute("SELECT id FROM quests WHERE kind = 'todo'")]:
            self.check(quest_id)
        with mock.patch.object(game.chronicle, "ARCHIVE_SIZE", 1):
            for i in range(3):
                self.check(game.add_quest(self.db, UID, self.now, f"Other {i}", "todo"))
            self.later(days=1)
            first = game.archive(self.db, UID, self.now, words="  äpfel ")
            self.assertEqual([e["title"] for e in first["entries"]], ["Shop"])   # newest hit first
            second = game.archive(self.db, UID, self.now, words="äpfel", before=first["next"])
            self.assertEqual([e["title"] for e in second["entries"]], ["Äpfel kaufen"])
            self.assertIsNone(second["next"])
            # "%" and "_" are plain characters, no wildcards
            self.assertEqual([e["title"] for e in game.archive(self.db, UID, self.now, words="50%")["entries"]], ["Shop"])
            self.assertEqual(game.archive(self.db, UID, self.now, words="_")["entries"], [])
            self.assertEqual(game.archive(self.db, UID, self.now, "project", words="äpfel")["entries"], [])

    def test_archive_refuses_broken_input_and_never_shows_another_account(self):
        self.check(game.add_quest(self.db, UID, self.now, "Mine", "todo", note="secret"))
        self.later(days=1)
        for show, before, words in [("nope", None, None), ("all", "x", None), ("all", "2026-12-09,abc", None),
                                    ("all", "2026-13-01,1", None), ("all", None, "x" * 101), ("all", None, ["x"])]:
            with self.assertRaises(game.GameError):
                game.archive(self.db, UID, self.now, show, before, words)
        game.settle(self.db, 2, self.now)
        self.assertEqual(game.archive(self.db, 2, self.now)["entries"], [])
        self.assertEqual(game.archive(self.db, 2, self.now, words="secret")["entries"], [])

    def test_archived_project_shows_its_note_and_tasks_and_nothing_else_is_reachable(self):
        pid, (a, b) = self.project()
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, note="Boxes from **Bob**")
        self.check(a), self.check(b)
        with self.assertRaises(game.GameError):
            game.opened(self.db, UID, self.now, pid)   # finished today: not in the archive yet
        self.later(days=1)
        detail = game.opened(self.db, UID, self.now, pid)
        self.assertEqual(detail["note"], "Boxes from **Bob**")
        self.assertEqual([t["title"] for t in detail["task_list"]], ["Task 0", "Task 1"])
        for quest_id in (a, 10**6, "x"):   # a task is no project
            with self.assertRaises(game.GameError):
                game.opened(self.db, UID, self.now, quest_id)
        with self.assertRaises(game.GameError):   # someone else's archive
            game.settle(self.db, 2, self.now)
            game.opened(self.db, 2, self.now, pid)

    def test_archived_copy_gives_the_form_values_of_todos_dailies_and_habits_but_not_projects(self):
        todo = game.add_quest(self.db, UID, self.now, "Taxes", "todo", 3, due="2026-12-09", note="Form A",
                              checklist=[{"text": "Receipts"}, {"text": "Sign"}])
        game.check_item(self.db, UID, self.now, game.checklist_rows(self.db, todo)[0]["id"])
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", rhythm_expr="every 3 2026-12-07")
        habit = game.add_quest(self.db, UID, self.now, "Snack", "habit", 1, bad=True, week_goal=3)
        pid, (task,) = self.project(tasks=1)
        for quest_id in (todo, task):
            self.check(quest_id)
        with self.assertRaises(game.GameError):   # not in the archive yet
            game.opened(self.db, UID, self.now, todo)
        game.delete_quest(self.db, UID, self.now, daily)
        game.delete_quest(self.db, UID, self.now, habit)
        self.later(days=1)
        copy = game.opened(self.db, UID, self.now, todo)
        self.assertEqual((copy["kind"], copy["title"], copy["weight"], copy["due"], copy["note"]),
                         ("todo", "Taxes", 3, "2026-12-09", "Form A"))
        self.assertEqual(copy["checklist"], [{"text": "Receipts"}, {"text": "Sign"}])   # texts only, no ticks
        self.assertEqual(game.opened(self.db, UID, self.now, daily)["rhythm"], "every 3 2026-12-07")
        snack = game.opened(self.db, UID, self.now, habit)
        self.assertEqual((snack["bad"], snack["week_goal"]), (True, None))   # the limit waits in `pending` until next week
        self.assertNotIn("title", game.opened(self.db, UID, self.now, pid))   # a project: no values for a copy
        for quest_id in (task, 10**6):   # a task (it is in its project's view), nothing
            with self.assertRaises(game.GameError):
                game.opened(self.db, UID, self.now, quest_id)
        game.settle(self.db, 2, self.now)
        with self.assertRaises(game.GameError):   # someone else's archive
            game.opened(self.db, 2, self.now, todo)

    def test_purge_erases_the_texts_for_good_and_changes_nothing_else(self):
        pid, (a, b) = self.project()
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, note="Secret plan")
        game.set_checklist(self.db, a, [{"text": "Boxes"}])
        game.add_quest(self.db, UID, self.now, "Work", "daily", work_of=pid)
        self.check(a), self.check(b)
        water = game.add_quest(self.db, UID, self.now, "Water", "habit")
        plan = game.add_quest(self.db, UID, self.now, "Plan", "daily", habit_id=water)
        self.check(plan)
        todo = game.add_quest(self.db, UID, self.now, "Taxes", "todo")
        self.check(todo)
        with self.assertRaises(game.GameError):   # done today: it may still be taken back
            game.to_trash(self.db, UID, self.now, todo)
            game.purge_quest(self.db, UID, self.now, todo)
        self.later(days=1)
        game.delete_quest(self.db, UID, self.now, water, archive=True)
        self.later(days=1)

        def counted():
            """Everything that counts: the game's numbers, days, battles, streaks, done days.
            Only titles go: the statistics' nemesis and the battles' plans and logs lose them."""
            stats = re.sub(r'("nemesis": \{"title": )"[^"]*"', r'\1"…"', json.dumps(game.stats(self.db, UID, self.now)))
            return (stats, dict(game.player(self.db, UID)),
                    [tuple(r) for r in self.db.execute("SELECT * FROM days ORDER BY day")],
                    [(r["day"], r["status"], r["deadline"], blank(r["plan"]), blank(r["state"]))
                     for r in self.db.execute("SELECT * FROM battles ORDER BY day")],
                    [tuple(r) for r in self.db.execute("SELECT * FROM completions ORDER BY quest_id, day")],
                    [tuple(r) for r in self.db.execute(
                        "SELECT id, kind, weight, done_day, deleted_from, streak, best_streak FROM quests ORDER BY id")])
        def blank(value, key=None):
            """A stored battle (JSON text) with every title blanked, as erasing leaves it."""
            if isinstance(value, str) and key is None:
                return blank(json.loads(value), "")
            if isinstance(value, dict):
                return {k: blank(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [blank(v, key) for v in value]
            return "" if isinstance(value, str) and key in game.TITLE_KEYS else value
        before = counted()
        texts = lambda: "".join(r[0] + r[1] for r in self.db.execute("SELECT plan, state FROM battles")) + \
            "".join(r[0] for r in self.db.execute("SELECT params FROM events"))  # noqa: E731
        events = self.db.execute("SELECT count(*) FROM events").fetchone()[0]
        for quest_id in (pid, water, todo):
            game.to_trash(self.db, UID, self.now, quest_id)
            game.purge_quest(self.db, UID, self.now, quest_id)
        self.assertEqual(counted(), before)
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone()[0], events)   # no entry goes
        for title in ("Move", "Water", "Taxes", "Secret plan"):
            self.assertNotIn(title, texts())   # not in old battles or the chronicle either
        # Texts gone, also of what went along (tasks, "keep working on", the habit's plan)
        rows = self.db.execute("SELECT title, note, purged FROM quests").fetchall()
        self.assertEqual({(r["title"], r["note"], r["purged"]) for r in rows}, {("", None, "2026-12-09")})
        self.assertEqual(self.db.execute("SELECT count(*) FROM checklist").fetchone()[0], 0)
        self.assertEqual(game.archive(self.db, UID, self.now)["entries"], [])   # never in the archive again
        for call in (game.purge_quest, game.to_trash, game.opened):
            with self.assertRaises(game.GameError):
                call(self.db, UID, self.now, pid)
        with self.assertRaises(game.GameError):   # not editable: that could bring a text back
            game.edit_quest(self.db, UID, self.now, todo, "Back", 2)

    def test_purge_only_reaches_this_accounts_archive(self):
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily")
        todo = game.add_quest(self.db, UID, self.now, "Taxes", "todo")
        self.later(days=1)
        for quest_id in (daily, todo, 10**6, "x"):   # still in the quest list, or nothing
            with self.assertRaises(game.GameError):
                game.purge_quest(self.db, UID, self.now, quest_id)
        self.check(todo)
        self.later(days=1)
        game.settle(self.db, 2, self.now)
        with self.assertRaises(game.GameError):
            game.purge_quest(self.db, 2, self.now, todo)
        self.assertEqual(self.db.execute("SELECT title FROM quests WHERE id = ?", (todo,)).fetchone()[0], "Taxes")

    def test_milestones_land_in_the_chronicle(self):
        _, tasks = self.project(due="2026-12-10", tasks=4, milestones=3)   # checks Tue (1 due), Wed (2), Thu (4)
        self.check(tasks[0])
        for _ in range(3):
            game.close_day(self.db, UID, self.now)
            self.later(days=1)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.chronicle("event.milestone_met"), [{"title": "Move", "k": 1, "n": 3}])
        self.assertEqual(self.chronicle("event.milestone_missed"), [{"title": "Move", "k": 2, "n": 3, "missing": 1}])
        self.assertEqual(self.chronicle("event.deadline_missed"), [{"title": "Move", "missing": 3}])
        self.later(days=1)
        game.close_day(self.db, UID, self.now)   # after the deadline: attacks, but no entry every day
        self.assertEqual(len(self.chronicle("event.deadline_missed")), 1)

    def test_a_milestone_with_nothing_due_is_no_achievement(self):
        self.project(due="2026-12-10", tasks=1, milestones=3)   # 1 × 1/3 and 1 × 2/3 round down to 0
        for _ in range(2):
            self.later(days=1)
            game.close_day(self.db, UID, self.now)
        self.assertEqual(self.chronicle("event.milestone_met") + self.chronicle("event.milestone_missed"), [])

    def test_a_late_check_off_keeps_the_critical_hit(self):
        """The plan's crits are taken once (crit_used). Resettling the day after a late tick asked again and
        got nothing, so the hit was gone for good."""
        pid, tasks = self.project(tasks=3)
        daily = game.add_quest(self.db, UID, self.now, "Walk", "daily", 1)
        for i, task in enumerate(tasks):
            self.check(task)
            if i < 2:
                game.check_quest(self.db, UID, self.now, daily)
                game.close_day(self.db, UID, self.now)
                self.later(days=1)
        self.later(days=1)   # Thursday morning: Wednesday's battle waits, untouched, Walk attacks
        crits = [{"title": "Move", "factor": 1.47}]
        self.assertEqual(self.plan("2026-12-09")["crits"], crits)
        game.check_late(self.db, UID, self.now, daily, "2026-12-09")
        self.assertEqual(self.plan("2026-12-09")["crits"], crits)

    def test_no_critical_hit_for_a_project_of_one_day(self):
        _, tasks = self.project(tasks=3)
        for task in tasks:
            self.check(task)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.plan("2026-12-07")["crits"], [])

    def test_early_boost_grows_with_the_time_left(self):
        pid, (a, b) = self.project(due="2026-12-11")   # 4 days for 2 tasks of 2 stars: 1 star a day
        p = self.row(pid)
        self.assertEqual(game.deadline_factor(self.db, p, "2026-12-10"), 1.25)   # 1 of 4 days left
        self.assertEqual(game.deadline_factor(self.db, p, "2026-12-07"), 1.5)    # capped at +50 %
        self.check(a)
        self.assertIn(game.msg("msg.project_done", title="Move", xp=30, gold=12), self.check(b))

    def test_a_loose_deadline_does_not_pay_the_full_boost(self):
        """L17: 4 stars of tasks with 40 days to go asks 0.1 stars a day: a tenth of the boost."""
        pid, _ = self.project(due="2027-01-16")   # 40 days
        self.assertEqual(game.deadline_factor(self.db, self.row(pid), "2026-12-08"), 1.05)   # 0.5 × 0.1

    def test_extending_costs_more_the_closer_the_deadline(self):
        pid, _ = self.project(due="2026-12-27")   # 20 days left
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2027-01-31")
        self.assertEqual((self.row(pid)["late"], self.row(pid)["extended_day"]), (10, None))
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2026-12-10")   # earlier: free
        self.assertEqual(self.row(pid)["late"], 10)
        self.assertEqual(self.row(pid)["first_due"], "2026-12-10")   # the boost counts from the earliest deadline
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due=None)   # removing it = extending, 3 days left
        self.assertEqual((self.row(pid)["late"], self.row(pid)["extended_day"]), (35, "2026-12-07"))
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.project_attacks("2026-12-07"), 1)
        self.assertEqual(game.deadline_factor(self.db, self.row(pid), "2026-12-08"), 0.65)   # no deadline: no boost

    def attacks_on(self, pid, day):
        return game.project_attacks(self.db, self.row(pid), day)

    def test_milestones_split_the_time_and_the_goal_adds_up(self):
        pid, tasks = self.project(due="2026-12-27", tasks=8, milestones=4)   # 20 days: a check every 5 days
        self.assertEqual([c[1:] for c in game.check_days(self.db, self.row(pid))],
                         [("2026-12-12", 1, 4), ("2026-12-17", 2, 4), ("2026-12-22", 3, 4), ("2026-12-27", 4, 4)])
        self.assertEqual(self.attacks_on(pid, "2026-12-11"), 0)   # no check that day
        self.assertEqual(self.attacks_on(pid, "2026-12-12"), 2)   # 2 of 8 due, none done
        self.check(tasks[0])
        self.assertEqual(self.attacks_on(pid, "2026-12-12"), 1)
        self.assertEqual(self.attacks_on(pid, "2026-12-17"), 3)   # 4 due, 1 done: at most 3

    def ha_project(self):
        projects = game.ha_status(self.db, UID, self.now)["projects"]
        return projects[0] if projects else None

    def test_home_assistant_sees_next_check_and_deadline(self):
        pid, tasks = self.project(due="2026-12-27", tasks=8, milestones=4)
        p = self.ha_project()
        self.assertEqual((p["deadline"], p["deadline_days"]), ("2026-12-27", 20))
        self.assertEqual(p["next_check"], {"day": "2026-12-12", "days_left": 5, "k": 1, "n": 4,
                                           "missing": 2, "is_deadline": False})
        self.check(tasks[0])
        self.assertEqual(self.ha_project()["next_check"]["missing"], 1)
        self.later(days=19)   # the deadline itself is the last check
        self.assertEqual(self.ha_project()["next_check"],
                         {"day": "2026-12-27", "days_left": 1, "k": 4, "n": 4, "missing": 7, "is_deadline": True})
        self.later(days=2)    # past the deadline: no check any more, open tasks attack daily
        p = self.ha_project()
        self.assertEqual((p["next_check"], p["deadline_days"], p["overdue_tasks"]), (None, -1, 7))

    def test_home_assistant_deadline_moves_past_pause_days(self):
        self.project(due="2026-12-09")
        game.set_pause(self.db, UID, self.now, "2026-12-09")
        p = self.ha_project()
        self.assertEqual((p["deadline"], p["deadline_days"], p["next_check"]["day"]), ("2026-12-10", 3, "2026-12-10"))

    def test_home_assistant_never_sees_a_purged_project(self):
        pid, tasks = self.project(due="2026-12-27", tasks=1)
        self.check(tasks[0])   # the last task finishes the project
        self.assertIsNone(self.ha_project()["next_check"])   # done today: still shown, nothing to check
        self.later(days=1)
        self.assertIsNone(self.ha_project())   # in the archive now, not in HA
        game.to_trash(self.db, UID, self.now, pid)
        game.purge_quest(self.db, UID, self.now, pid)
        self.assertIsNone(self.ha_project())

    def test_goal_is_rounded_down(self):
        pid, _ = self.project(due="2026-12-22", tasks=5, milestones=3)   # check 1: 5 × 1/3 = 1.67 → 1
        self.assertEqual(self.attacks_on(pid, "2026-12-12"), 1)

    def test_deleting_lowers_the_goal_only_in_the_next_section(self):
        pid, tasks = self.project(due="2026-12-27", tasks=8, milestones=4)
        self.check(tasks[0]), self.check(tasks[1])
        game.delete_quest(self.db, UID, self.now, tasks[2])
        game.delete_quest(self.db, UID, self.now, tasks[3])
        self.assertEqual(self.attacks_on(pid, "2026-12-12"), 0)   # 2 of 8 done
        self.assertEqual(self.attacks_on(pid, "2026-12-17"), 1)   # next section: 6 tasks, 3 due, 2 done

    def test_a_deleted_task_counts_at_most_seven_days(self):
        pid, tasks = self.project(due="2026-12-27", tasks=3)   # one section: only the deadline
        self.check(tasks[0])
        game.delete_quest(self.db, UID, self.now, tasks[1])
        self.assertEqual(self.attacks_on(pid, "2026-12-27"), 1)   # deleted long before: gone
        pid, tasks = self.project(due="2026-12-10", tasks=3)
        self.check(tasks[0])
        game.delete_quest(self.db, UID, self.now, tasks[1])
        self.assertEqual(self.attacks_on(pid, "2026-12-10"), 2)   # deleted 3 days before: still counts

    def test_nothing_open_any_more_meets_the_goal(self):
        pid, tasks = self.project(due="2026-12-27", tasks=4, milestones=4)
        for t in tasks:
            game.delete_quest(self.db, UID, self.now, t)
        self.assertEqual(self.attacks_on(pid, "2026-12-12"), 0)

    def test_deleting_a_project_is_settled_pro_rata(self):
        pid, _ = self.project(due="2026-12-27", tasks=10, milestones=2)   # first check on 12-17
        self.later(days=5)
        game.delete_quest(self.db, UID, self.now, pid)
        self.assertEqual(self.attacks_on(pid, "2026-12-12"), 2)   # a quarter of the time: 10 × 5/20 = 2.5 → 2

    def test_fewer_milestones_count_as_extending_from_the_next_check(self):
        pid, _ = self.project(due="2027-02-05", milestones=6)   # 60 days, next check in 10 days
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2027-02-05", milestones=12)   # more: free
        self.assertEqual(self.row(pid)["late"], 0)
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2027-02-05", milestones=3)
        self.assertEqual((self.row(pid)["late"], self.row(pid)["extended_day"]), (25, "2026-12-07"))   # 5 days left
        with self.assertRaises(game.GameError):
            game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2027-02-05", milestones=13)

    def test_a_later_deadline_counts_from_the_day_it_is_set(self):
        pid, _ = self.project()
        self.later(days=10)
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due="2026-12-27", milestones=2)
        self.assertEqual(self.row(pid)["plan_start"], "2026-12-17")
        self.assertEqual(game.check_days(self.db, self.row(pid))[0][1], "2026-12-22")

    def test_never_more_milestones_than_days(self):
        # 12 wanted, but only 2 days until the deadline: one check a day, shares 1/2 and 2/2
        pid, _ = self.project(due="2026-12-09", milestones=12)
        self.assertEqual(self.row(pid)["milestones"], 2)
        self.assertEqual([c[1:] for c in game.check_days(self.db, self.row(pid))],
                         [("2026-12-08", 1, 2), ("2026-12-09", 2, 2)])
        # An older project that still holds 12 counts the same (it used to ask 11/12 on the first day)
        self.db.execute("UPDATE quests SET milestones = 12 WHERE id = ?", (pid,))
        self.assertEqual([c[1:] for c in game.check_days(self.db, self.row(pid))],
                         [("2026-12-08", 1, 2), ("2026-12-09", 2, 2)])

    def test_closer_deadline_lowers_milestones_for_free(self):
        pid, _ = self.project(due="2026-12-17", milestones=10)
        game.edit_quest(self.db, UID, self.now, pid, "Project", 2, due="2026-12-10", milestones=10)
        self.assertEqual((self.row(pid)["milestones"], self.row(pid)["late"]), (3, 0))
        # Choosing fewer than fit still costs
        game.edit_quest(self.db, UID, self.now, pid, "Project", 2, due="2026-12-10", milestones=2)
        self.assertGreater(self.row(pid)["late"], 0)

    def test_tasks_have_no_due_date_of_their_own(self):
        pid, (a, _) = self.project()
        game.edit_quest(self.db, UID, self.now, a, "Task 0", 2, due="2026-12-08")
        self.assertIsNone(self.row(a)["pending"])
        self.assertIsNone(self.row(a)["due"])

    def move(self, quest_id, project_id):
        return game.move_quest(self.db, UID, self.now, quest_id, project_id)[0]

    def test_moving_a_task_out_counts_like_deleting_it(self):
        pid, tasks = self.project(due="2026-12-10", tasks=3)
        game.edit_quest(self.db, UID, self.now, tasks[1], "Task 1", 2, note="details")
        self.check(tasks[0])
        new = self.move(tasks[1], None)
        self.assertEqual((self.row(new)["project_id"], self.row(new)["title"], self.row(new)["note"]),
                         (None, "Task 1", "details"))
        self.assertEqual(self.row(tasks[1])["deleted_from"], "2026-12-08")
        self.assertEqual(self.attacks_on(pid, "2026-12-10"), 2)   # still counts in its section, as if deleted

    def test_a_todo_moved_into_a_project_loses_its_due_date_but_still_attacks_today(self):
        pid, _ = self.project()
        todo = game.add_quest(self.db, UID, self.now, "Letter", "todo", 2, due="2026-12-07")
        new = self.move(todo, pid)
        self.assertEqual((self.row(new)["project_id"], self.row(new)["due"]), (pid, None))
        self.later(days=1)
        self.assertIn("Letter", [a["title"] for a in self.plan("2026-12-07")["attacks"]])

    def test_moving_keeps_planned_changes_and_only_older_ticks(self):
        pid, (a, _) = self.project()
        todo = game.add_quest(self.db, UID, self.now, "Letter", "todo", 2, checklist=[{"text": "x"}, {"text": "y"}, {"text": "z"}])
        items = [r["id"] for r in game.checklist_rows(self.db, todo)]
        game.check_item(self.db, UID, self.now, items[0])
        self.later(days=1)
        game.check_item(self.db, UID, self.now, items[1])
        game.edit_quest(self.db, UID, self.now, todo, "Letter", 3, due="2026-12-20")
        new = self.move(todo, pid)
        self.assertEqual(self.row(new)["weight"], 2)   # the heavier weight still waits for tomorrow
        self.assertEqual(json.loads(self.row(new)["pending"]), {"weight": 3, "from": "2026-12-09"})
        self.assertEqual([r["done_day"] for r in game.checklist_rows(self.db, new)], ["2026-12-07", None, None])

    def test_done_ones_and_settled_projects_cannot_be_moved(self):
        pid, (a, b) = self.project()
        self.check(a)
        with self.assertRaises(game.GameError):
            self.move(a, None)
        self.check(b)   # finished today: moving in opens it again, like a new task
        todo = game.add_quest(self.db, UID, self.now, "Letter", "todo", 2)
        self.move(todo, pid)
        self.assertIsNone(self.row(pid)["done_day"])
        other, _ = self.project(tasks=1)
        with self.assertRaises(game.GameError):
            self.move(todo, other)   # the original is gone already
        self.assertEqual(self.move(a, pid), a)   # same project: nothing happens


class TestWorkOn(Basics):
    """The daily "keep working on" a project: ticks itself with every ticked task or checklist item.
    Project "Move" weighs 2, so do its tasks (20 XP, 8 gold each)."""
    def setUp(self):
        super().setUp()
        self.pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2)
        self.tasks = [game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=self.pid)
                      for i in range(3)]
        self.work = game.add_quest(self.db, UID, self.now, "", "daily", 1, work_of=self.pid)

    def check(self, quest_id):
        return game.check_quest(self.db, UID, self.now, quest_id)

    def today(self):
        return game.game_day(self.now).isoformat()

    def work_done(self):
        return game.is_done(self.db, self.row(self.work), self.today())

    def row(self, quest_id):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()

    def plan(self, day):
        b = self.db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return game.read_plan(b) if b else None   # a day without attacks and hits has no battle

    def test_a_task_ticks_it_and_it_pays_only_its_streak_bonus(self):
        messages = self.check(self.tasks[0])
        self.assertTrue(self.work_done())
        self.assertIn(game.msg("msg.work_done", title="Move", xp=0, gold=0), messages)   # streak 0: no bonus yet
        self.assertEqual(self.p()["gold"], 8)   # the task's reward, nothing twice
        self.check(self.tasks[0])   # taken back: nothing else today, so the daily is open again
        self.assertFalse(self.work_done())
        with self.assertRaises(game.GameError):   # never by hand
            self.check(self.work)

    def test_home_assistant_by_title_finds_the_task_not_the_daily(self):
        task = game.add_quest(self.db, UID, self.now, "Move", "todo", 2, project_id=self.pid)   # same title as the daily
        game.ha_complete(self.db, UID, self.now, title="Move")
        self.assertIsNotNone(self.row(task)["done_day"])

    def test_statistics_count_a_task_once_not_also_as_a_daily(self):
        self.check(self.tasks[0])
        totals = game.stats(self.db, UID, self.now)["totals"]
        self.assertEqual((totals["dailies"], totals["todos"], totals["done"]), (0, 1, 1))

    def test_a_checklist_item_of_a_task_counts_too(self):
        game.edit_quest(self.db, UID, self.now, self.tasks[0], "Task 0", 2, checklist=[{"text": "a"}, {"text": "b"}])
        item = game.checklist_rows(self.db, self.tasks[0])[0]["id"]
        game.check_item(self.db, UID, self.now, item)
        self.assertTrue(self.work_done())
        game.check_item(self.db, UID, self.now, item)
        self.assertFalse(self.work_done())

    def test_it_counts_once_in_battle_and_attacks_when_missed(self):
        self.check(self.tasks[0]), self.check(self.tasks[1])
        self.later(days=1)
        plan = self.plan("2026-12-07")
        self.assertEqual(plan["budget"], 4)   # daily (2) + second task (2): the first task is the daily
        self.assertEqual(self.row(self.work)["streak"], 1)   # its own streak, a project has none
        game.close_day(self.db, UID, self.now)   # nothing done on 12-08
        self.assertEqual([a["title"] for a in self.plan("2026-12-08")["attacks"]], ["Move"])

    def test_streak_bonus_on_the_next_day(self):
        self.check(self.tasks[0])
        self.later(days=1)
        self.click_through_battle()
        messages = self.check(self.tasks[1])
        bonus_xp, bonus_gold = game.pay(self.db, UID, self.today(), 2, game.QUEST_STREAK_BONUS)
        self.assertIn(game.msg("msg.work_done", title="Move", xp=bonus_xp, gold=bonus_gold), messages)

    def test_one_per_project_not_after_close_day_and_not_a_task(self):
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "", "daily", work_of=self.pid)
        shown = {q["id"]: q for q in game.visible_quests(self.db, UID, self.today())}
        self.assertEqual(shown[self.pid]["tasks"]["total"], 3)   # the daily is no task
        self.assertTrue(shown[self.pid]["has_work"])
        game.close_day(self.db, UID, self.now)
        self.check(self.tasks[0])   # to-dos may still be ticked, but the battle is set up already
        self.assertFalse(self.work_done())

    def test_one_deleted_on_a_free_day_makes_room_at_once(self):
        game.delete_quest(self.db, UID, self.now, self.work)
        with self.assertRaises(game.GameError):   # today is one of its days: it attacks tonight
            game.add_quest(self.db, UID, self.now, "", "daily", work_of=self.pid)
        self.db.execute("UPDATE quests SET rhythm = '* * 5' WHERE id = ?", (self.work,))
        self.work = game.add_quest(self.db, UID, self.now, "", "daily", work_of=self.pid)
        self.check(self.tasks[0])
        self.assertTrue(self.work_done())   # the new one ticks itself, not the one that is gone
        self.later(days=1)
        self.assertEqual((self.plan("2026-12-07")["attacks"], self.plan("2026-12-07")["budget"]), ([], 2))

    def test_it_ends_with_its_project(self):
        for t in self.tasks:
            self.check(t)
        self.assertEqual(self.row(self.pid)["done_day"], "2026-12-07")
        self.later(days=1)
        game.close_day(self.db, UID, self.now)
        self.assertIsNone(self.plan("2026-12-08"))   # nothing due, no attack from the ended daily
        self.assertNotIn(self.work, [q["id"] for q in game.visible_quests(self.db, UID, self.today())])

    def test_deleting_the_project_deletes_it(self):
        game.delete_quest(self.db, UID, self.now, self.pid)
        self.assertIsNotNone(self.row(self.work)["deleted_from"])

    def test_activity_map_counts_the_task_once(self):
        self.check(self.tasks[0])
        day = self.today()
        self.assertEqual([r[2] for r in game.star_rows(self.db, UID, day, day)], [2])   # the task's weight, not 2 + 1

    def test_boss_hp_leaves_it_out(self):
        # In battle it only takes the place of a task's hit, so it must not make the boss stronger.
        day, level = self.today(), self.p()["level"]
        with_it = game.boss_hp_for(self.db, UID, level, day)
        self.db.execute("DELETE FROM quests WHERE id = ?", (self.work,))
        self.assertEqual(game.boss_hp_for(self.db, UID, level, day), with_it)

    def test_statistics_show_the_project_title_and_drops_it_once_ended(self):
        self.check(self.tasks[0])
        self.later(days=1)
        self.click_through_battle()
        game.edit_quest(self.db, UID, self.now, self.pid, "Big move", 2)   # renamed: the list follows
        dailies = game.stats(self.db, UID, self.now)["quests"]["dailies"]
        self.assertEqual([(d["title"], d["project_id"]) for d in dailies], [("Big move", self.pid)])
        for t in self.tasks[1:]:
            self.check(t)   # the project is finished today: the daily still counts today
        self.assertEqual(len(game.stats(self.db, UID, self.now)["quests"]["dailies"]), 1)
        self.later(days=1)
        self.assertEqual(game.stats(self.db, UID, self.now)["quests"]["dailies"], [])
