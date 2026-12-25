"""Tests for the game rules: a project's timeline, with the results of its past checks."""
import unittest

from game_base import Basics, UID, game


class TestTimeline(Basics):
    """Monday 2026-12-07 is today."""

    def project(self, due="2026-12-17", tasks=10, milestones=2):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=due, milestones=milestones)
        return pid, [game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid) for i in range(tasks)]

    def check(self, *tasks):
        for task in tasks:
            game.check_quest(self.db, UID, self.now, task)

    def line(self, pid):
        row = self.db.execute("SELECT * FROM quests WHERE id = ?", (pid,)).fetchone()
        return game.timeline(self.db, row, game.today_of(self.db, UID, self.now).isoformat())

    def wait(self, days):
        """Days pass, each one is settled like the server does it."""
        for _ in range(days):
            self.later(days=1)
            game.settle(self.db, UID, self.now)

    def edit(self, pid, due, milestones):
        game.edit_quest(self.db, UID, self.now, pid, "Move", 2, due=due, milestones=milestones)

    def results(self, pid):
        return [(c["day"], c["result"], c["need"]) for c in self.line(pid)["checks"]]

    def plan(self, pid):
        line = self.line(pid)
        return line["plan"], line["behind_days"], line["asked"]

    def test_without_a_deadline_there_is_none(self):
        self.assertIsNone(self.line(self.project(due=None)[0]))

    def test_open_checks_and_what_they_need(self):
        pid, _ = self.project()
        self.assertEqual(self.results(pid), [("2026-12-12", "open", 5), ("2026-12-17", "open", 10)])
        self.assertEqual(self.line(pid)["start"], "2026-12-07")

    def test_behind_only_once_the_day_is_over(self):   # 10 tasks in 10 days: one a day
        pid, tasks = self.project()
        self.assertEqual(self.plan(pid), ("ok", 0, 0))
        self.wait(1)   # the first one is asked for by tonight
        self.assertEqual(self.plan(pid), ("ok", 0, 0))
        self.wait(2)
        self.assertEqual(self.plan(pid), ("behind", 2, 2))
        self.check(*tasks[:2])
        self.assertEqual(self.plan(pid), ("ok", 0, 2))
        self.check(*tasks[2:4])
        self.assertEqual(self.plan(pid), ("ahead", 0, 2))

    def test_rounded_down_like_the_check(self):   # 3 tasks in 10 days: the first one from day 4 on
        pid, _ = self.project(tasks=3)
        self.wait(4)
        self.assertEqual(self.plan(pid), ("ok", 0, 0))
        self.wait(1)
        self.assertEqual(self.plan(pid), ("behind", 1, 1))

    def test_a_met_check_is_never_behind(self):
        for tasks in range(1, 14):
            for days in (3, 7, 10):
                with self.subTest(tasks=tasks, days=days):
                    pid, ids = self.project(due=game.day_plus("2026-12-07", days), tasks=tasks, milestones=3)
                    row = self.db.execute("SELECT * FROM quests WHERE id = ?", (pid,)).fetchone()
                    for _, day, k, n in game.check_days(self.db, row)[:-1]:
                        self.db.execute("UPDATE quests SET done_day = '2026-12-07' WHERE id IN "
                                        f"({','.join(map(str, ids[:tasks * k // n])) or 0})")
                        self.assertNotEqual(game.timeline(self.db, row, game.day_plus(day, 1))["plan"], "behind")

    def test_past_results_stay_when_the_deadline_moves(self):
        pid, tasks = self.project()
        self.wait(6)   # the check of 12/12 is over: 5 were due
        before = self.results(pid)[0]
        self.assertEqual(before, ("2026-12-12", "missed", 5))
        self.edit(pid, "2026-12-27", 2)
        self.assertEqual(self.results(pid), [before, ("2026-12-17", "open", 5), ("2026-12-27", "open", 10)])
        self.check(*tasks[:6])   # caught up now, the check stays missed like in the chronicle
        self.assertEqual(self.results(pid)[0], before)

    def test_an_older_project_is_worked_out_and_then_kept(self):
        pid, _ = self.project()
        self.wait(6)
        before = self.results(pid)
        self.db.execute("DELETE FROM project_checks")
        self.db.execute("UPDATE quests SET checks_kept = 0")
        self.assertEqual(self.results(pid), before)
        self.edit(pid, "2026-12-27", 2)
        self.assertEqual(self.results(pid)[0], before[0])
        self.assertEqual(len(self.results(pid)), 3)

    def test_a_new_check_day_in_the_past_never_shows(self):
        pid, _ = self.project(due="2026-12-27", milestones=1)
        self.wait(6)
        self.edit(pid, "2026-12-17", 5)   # its parts end on 12/9, 12/11, 12/13, 12/15 and 12/17
        self.assertEqual([c[0] for c in self.results(pid)], ["2026-12-13", "2026-12-15", "2026-12-17"])

    def test_a_deadline_set_anew_starts_a_new_line(self):
        pid, _ = self.project()
        self.wait(6)
        self.edit(pid, None, 1)
        self.wait(1)
        self.edit(pid, "2026-12-24", 1)
        self.assertEqual(self.results(pid), [("2026-12-24", "open", 10)])

    def test_past_the_deadline(self):
        pid, tasks = self.project(due="2026-12-09", tasks=2, milestones=1)
        self.wait(4)
        self.assertEqual(self.results(pid), [("2026-12-09", "missed", 2)])
        self.assertEqual(self.plan(pid)[0], "behind")
        self.check(*tasks)
        self.assertEqual(self.plan(pid)[:2], (None, 0))

    def test_no_tasks_and_a_deadline_today(self):
        self.assertEqual(self.plan(self.project(tasks=0)[0]), ("ok", 0, 0))
        self.assertEqual(self.plan(self.project(due="2026-12-07", milestones=1)[0]), ("ok", 0, 0))

    def test_closing_the_day_fixes_todays_check(self):
        pid, _ = self.project()
        self.wait(5)
        self.assertEqual(self.results(pid)[0][1], "open")
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.results(pid)[0][1], "missed")


if __name__ == "__main__":
    unittest.main()
