"""Tests for "several at once" (one quest per line), game.add_quests.
Run with:  python3 -m unittest discover tests
"""
from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402
from unittest import mock


class TestQuickAdd(Basics):
    def quests(self):
        return [(q["title"], q["kind"], q["weight"]) for q in
                self.db.execute("SELECT * FROM quests WHERE user_id = ? ORDER BY id", (UID,))]

    def error(self, lines, kind="todo", **common):
        with self.assertRaises(game.GameError) as e:
            game.add_quests(self.db, UID, self.now, lines, kind, **common)
        return e.exception.key

    def test_one_per_line_with_own_stars(self):
        ids = game.add_quests(self.db, UID, self.now, [{"title": "Fold laundry"}, {"title": "Tax", "weight": 3}], "todo",
                              due="2026-12-10")
        self.assertEqual(len(ids), 2)
        self.assertEqual(self.quests(), [("Fold laundry", "todo", 2), ("Tax", "todo", 3)])
        self.assertEqual({q["due"] for q in self.db.execute("SELECT due FROM quests")}, {"2026-12-10"})

    def test_the_state_sends_the_limit(self):
        # The form cuts its preview at this number; it must be the server's, not a copy in the page.
        self.assertEqual(game.state(self.db, UID, self.now)["quick_max"], game.QUICK_ADD_MAX)

    def test_the_state_sends_the_forms_numbers(self):
        # Reminder steps, hour choices, milestones …: the page draws its choices from these, it keeps no copy.
        limits = game.state(self.db, UID, self.now)["limits"]
        self.assertEqual(limits["remind_step"], game.REMIND_TIME_STEP)
        self.assertEqual(limits["remind_before"], list(game.REMIND_BEFORE_HOURS))
        self.assertEqual(limits["milestones_max"], game.PROJECT_MILESTONES_MAX)
        self.assertEqual(limits["day_change_hours"], list(game.DAY_CHANGE_HOURS))
        self.assertEqual(limits["deadline_hours"], list(game.BATTLE_DEADLINE_HOURS))
        self.assertEqual(limits["weekday_min_days"], game.STATS_WEEKDAY_MIN_DAYS)
        self.assertEqual(limits["quick_max"], game.QUICK_ADD_MAX)
        self.assertEqual((limits["label_colors"], limits["labels_max"], limits["labels_per_quest"], limits["label_name_max"]),
                         (game.LABEL_COLORS, game.LABELS_MAX, game.LABELS_PER_QUEST, game.LABEL_NAME_MAX))

    def test_dailies_share_the_rhythm(self):
        game.add_quests(self.db, UID, self.now, [{"title": "Stretch"}, {"title": "Water"}], "daily",
                        rhythm_expr="every 2 2026-12-07")
        self.assertEqual({q["rhythm"] for q in self.db.execute("SELECT rhythm FROM quests")}, {"every 2 2026-12-07"})

    def test_tasks_of_a_project(self):
        project = game.add_quest(self.db, UID, self.now, "Move", "project")
        game.add_quests(self.db, UID, self.now, [{"title": "Boxes"}, {"title": "Keys"}], "todo", project_id=project)
        rows = self.db.execute("SELECT project_id FROM quests WHERE kind = 'todo'").fetchall()
        self.assertEqual([r["project_id"] for r in rows], [project, project])

    def test_a_bad_line_creates_nothing(self):
        self.assertEqual(self.error([{"title": "Fine"}, {"title": "  "}]), "error.title_missing")
        self.assertEqual(self.error([{"title": "Fine"}, {"title": "Odd", "weight": 4}]), "error.bad_weight")
        self.assertEqual(self.error([{"title": "Fine"}, "text"]), "error.invalid_input")
        self.assertEqual(self.quests(), [])

    def test_a_bad_shared_setting_creates_nothing(self):
        self.error([{"title": "A"}, {"title": "B"}], "daily", rhythm_expr="whenever")
        self.assertEqual(self.quests(), [])

    def test_limits(self):
        self.assertEqual(self.error([]), "error.invalid_input")
        self.assertEqual(self.error([{"title": str(i)} for i in range(game.QUICK_ADD_MAX + 1)]), "error.invalid_input")
        game.add_quests(self.db, UID, self.now, [{"title": str(i)} for i in range(game.QUICK_ADD_MAX)], "todo")

    def test_not_for_projects_plans_or_work(self):
        self.assertEqual(self.error([{"title": "P"}], "project"), "error.invalid_input")
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit")
        self.assertEqual(self.error([{"title": "P"}], "daily", habit_id=habit), "error.invalid_input")
        self.assertEqual(self.error([{"title": "P"}], "daily", work_of=1), "error.invalid_input")

    def test_a_failure_in_the_middle_leaves_nothing_after_the_rollback(self):
        """add_quest committed after every quest, so the server's rollback could not take back the first ones."""
        made = game.add_quest
        calls = []

        def second_fails(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise game.GameError("error.invalid_input")
            return made(*args, **kwargs)
        with mock.patch.object(game.quests, "add_quest", second_fails):
            self.error([{"title": "A"}, {"title": "B"}, {"title": "C"}])
        self.db.rollback()   # what the server does after an error
        self.assertEqual(self.quests(), [])
