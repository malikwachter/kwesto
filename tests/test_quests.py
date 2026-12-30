"""Tests for the game rules: Quests: editing, checklists, checking input, the week preview.
Run with:  python3 -m unittest discover tests
"""
import json

from game_base import UID, TOMORROW, Basics  # sets the path to app/ first
import game  # noqa: E402
import items  # noqa: E402


class TestEditQuest(Basics):
    def quest(self, qid):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (qid,)).fetchone()

    def attacks(self):
        return game.read_plan(game.open_battle(self.db, UID))["attacks"]

    def test_title_changes_right_away(self):
        q = game.add_quest(self.db, UID, self.now, "Old", "daily", 2)
        game.edit_quest(self.db, UID, self.now, q, "New", 2, "* * *")
        self.assertEqual(self.quest(q)["title"], "New")
        self.assertIsNone(self.quest(q)["pending"])   # nothing else changed, nothing planned

    def test_rhythm_change_cannot_dodge_todays_battle(self):
        q = game.add_quest(self.db, UID, self.now, "Gym", "daily", 3)
        game.edit_quest(self.db, UID, self.now, q, "Gym", 1, "* * 7")   # Sundays only, lighter
        self.later(days=1)
        self.assertEqual([(a["title"], a["weight"]) for a in self.attacks()], [("Gym", 3)])
        self.assertEqual((self.quest(q)["weight"], self.quest(q)["rhythm"]), (1, "* * 7"))

    def test_every_x_days_attacks_only_on_its_days(self):
        game.add_quest(self.db, UID, self.now, "Water plants", "daily", 2, rhythm_expr="every 2 2026-12-07")
        self.later(days=1)   # Monday was due and missed
        self.assertEqual(len(self.attacks()), 1)
        self.click_through_battle()
        self.later(days=1)   # Tuesday was not due
        self.assertIsNone(game.open_battle(self.db, UID))

    def test_every_x_days_first_date_within_one_step(self):
        """Choosing the first date further away would be a hidden pause."""
        with self.assertRaises(game.GameError) as e:
            game.add_quest(self.db, UID, self.now, "Filter", "daily", rhythm_expr="every 3 2026-12-10")
        self.assertEqual(e.exception.key, "rhythm.every_too_late")
        game.add_quest(self.db, UID, self.now, "Filter", "daily", rhythm_expr="every 3 2026-12-09")

    def test_interval_starting_later_stays_editable(self):
        """A daily that starts in 3 weeks counts from its start: one step from there, not from tomorrow."""
        q = game.add_quest(self.db, UID, self.now, "Filter", "daily", rhythm_expr="every 3 2026-12-28",
                           start="2026-12-28")
        game.edit_quest(self.db, UID, self.now, q, "Clean filter", 2, "every 3 2026-12-28")
        self.assertIsNone(self.quest(q)["pending"])
        game.edit_quest(self.db, UID, self.now, q, "Clean filter", 2, "every 3 2026-12-30")   # within one step
        with self.assertRaises(game.GameError) as e:
            game.edit_quest(self.db, UID, self.now, q, "Clean filter", 2, "every 3 2026-12-31")
        self.assertEqual(e.exception.key, "rhythm.every_too_late")

    def test_same_interval_with_its_next_date_is_no_change(self):
        """The form sends the next date as anchor: that must not plan a change."""
        q = game.add_quest(self.db, UID, self.now, "Water", "daily", 2, rhythm_expr="every 2 2026-12-07")
        game.edit_quest(self.db, UID, self.now, q, "Water", 2, "every 2 2026-12-09")
        self.assertIsNone(self.quest(q)["pending"])
        game.edit_quest(self.db, UID, self.now, q, "Water", 2, "every 2 2026-12-08")   # moved by one day
        self.assertEqual(json.loads(self.quest(q)["pending"]), {"rhythm": "every 2 2026-12-08", "from": TOMORROW})
        self.later(days=1)
        self.assertEqual(len(self.attacks()), 1)   # Monday still had the old rhythm

    def test_weight_trick_with_check_mark_gives_nothing(self):
        q = game.add_quest(self.db, UID, self.now, "Read", "daily", 3)
        game.check_quest(self.db, UID, self.now, q)
        game.edit_quest(self.db, UID, self.now, q, "Read", 1, "* * *")
        game.check_quest(self.db, UID, self.now, q)   # undo: takes back what was given
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (0, 0))

    def test_postponed_todo_still_attacks_today(self):
        q = game.add_quest(self.db, UID, self.now, "Taxes", "todo", 2, due=self.now.date().isoformat())
        game.edit_quest(self.db, UID, self.now, q, "Taxes", 2, due="2026-12-20")
        self.later(days=1)
        self.assertEqual(len(self.attacks()), 1)
        self.assertEqual(self.quest(q)["due"], "2026-12-20")

    def test_setting_back_cancels_the_plan(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        game.edit_quest(self.db, UID, self.now, q, "Walk", 3, "* * *")
        self.assertEqual(json.loads(self.quest(q)["pending"]), {"weight": 3, "from": TOMORROW})
        game.edit_quest(self.db, UID, self.now, q, "Walk", 2, "* * *")
        self.assertIsNone(self.quest(q)["pending"])

    def test_after_closing_the_day_the_change_waits_for_tomorrow(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        game.close_day(self.db, UID, self.now)
        game.edit_quest(self.db, UID, self.now, q, "Walk", 3, "* * *")
        self.later(days=1)   # Tuesday: change applied, Tuesday's battle not set up yet
        self.assertEqual(self.quest(q)["weight"], 3)

    def test_streak_stays(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        game.check_quest(self.db, UID, self.now, q)
        game.edit_quest(self.db, UID, self.now, q, "Walk", 2, "* * 1-5")
        self.later(days=1)
        self.assertEqual((self.quest(q)["streak"], self.quest(q)["rhythm"]), (1, "* * 1-5"))

    def test_bad_values_and_other_players_quests(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        for args in [("", 2, "* * *"), ("Walk", 5, "* * *"), ("Walk", 2, "nonsense")]:
            with self.assertRaises(game.GameError):
                game.edit_quest(self.db, UID, self.now, q, *args)
        with self.assertRaises(game.GameError):
            game.edit_quest(self.db, 2, self.now, q, "Mine now", 2, "* * *")

    def test_long_project_notes_come_apart_from_the_state(self):
        long = "goal " * 1999 + "ende."   # 10,000 characters
        p = game.add_quest(self.db, UID, self.now, "Move", "project", note=long)
        q = next(q for q in game.state(self.db, UID, self.now)["quests"] if q["id"] == p)
        self.assertEqual((len(q["note"]), game.long_notes(self.db, UID)["quests"][p]),
                         (2000, {"rev": q["note_rev"], "note": long}))
        game.edit_quest(self.db, UID, self.now, p, "Move", 2)   # the page couldn't load it: note=None keeps all of it
        self.assertEqual(self.quest(p)["note"], long)
        for kind, extra in (("todo", {}), ("project", {"project_id": p})):   # a task is never a project
            with self.assertRaises(game.GameError):
                game.add_quest(self.db, UID, self.now, "Task", kind, note=long, **extra)
        with self.assertRaises(game.GameError):
            game.edit_quest(self.db, UID, self.now, p, "Move", 2, note=long + "!")
        game.edit_quest(self.db, UID, self.now, p, "Move", 2, note="short")
        self.assertEqual(game.long_notes(self.db, UID)["quests"], {})
        self.assertNotIn("note_rev", next(q for q in game.state(self.db, UID, self.now)["quests"] if q["id"] == p))

    def test_note_keeps_lines_and_changes_right_away(self):
        q = game.add_quest(self.db, UID, self.now, "Taxes", "todo", note="  https://example.org \r\n\n\n‮step 2\t ")
        self.assertEqual(self.quest(q)["note"], "https://example.org\n\nstep 2")   # one empty line, no tricks
        game.edit_quest(self.db, UID, self.now, q, "Taxes", 2, note="```\nif x:\n\tgo()  \n```")
        self.assertEqual(self.quest(q)["note"], "```\nif x:\n    go()\n```")   # Markdown code keeps its indent
        game.edit_quest(self.db, UID, self.now, q, "Taxes", 2, note="  https://example.org \n\n\nstep 2")
        game.edit_quest(self.db, UID, self.now, q, "Taxes", 2)   # note=None: an old client keeps the note
        self.assertEqual(self.quest(q)["note"], "https://example.org\n\nstep 2")
        game.edit_quest(self.db, UID, self.now, q, "Taxes", 2, note=" \n ")
        self.assertIsNone(self.quest(q)["note"])
        self.assertIsNone(self.quest(q)["pending"])   # a note never waits for tomorrow
        for bad in ["x" * (game.NOTE_MAX + 1), ["list"], 5]:
            with self.assertRaises(game.GameError):
                game.edit_quest(self.db, UID, self.now, q, "Taxes", 2, note=bad)

    def test_a_daily_for_a_time_already_over_counts_from_tomorrow(self):
        """It is Monday 8:00, the game day changes at 4:00."""
        def start(at, day=None, rhythm="* * *"):
            q = self.quest(game.add_quest(self.db, UID, self.now, "Run", "daily", rhythm_expr=rhythm, start=day,
                                          reminder={"remind_time": at}))
            return q["start_day"], q["rhythm"]
        self.assertEqual(start("07:59")[0], "2026-12-08")
        self.assertEqual(start("08:00")[0], "2026-12-07")    # right now is not over yet
        self.assertEqual(start("01:00")[0], "2026-12-07")    # the night at the end of today
        self.assertEqual(start(None)[0], "2026-12-07")
        self.assertEqual(start("07:00", "2026-12-10")[0], "2026-12-10")   # a chosen day stays
        self.assertEqual(start("07:00", rhythm="every 3 2026-12-07"), ("2026-12-08", "every 3 2026-12-08"))
        self.assertEqual(start("07:07", rhythm="* * 1"), ("2026-12-08", "* * 1"))

    def test_changing_the_time_never_moves_a_daily_that_counts(self):
        q = game.add_quest(self.db, UID, self.now, "Run", "daily")
        game.edit_quest(self.db, UID, self.now, q, "Run", 2, "* * *", reminder={"remind_time": "07:00"})
        self.assertEqual(self.quest(q)["start_day"], "2026-12-07")

    def test_first_day_later(self):
        def later(**kw):
            return game.first_day_later(self.db, game.add_quest(self.db, UID, self.now, "Run", **kw), "2026-12-07")
        self.assertIsNone(later(kind="daily"))
        self.assertIsNone(later(kind="todo", due="2026-12-10"))
        self.assertEqual(later(kind="daily", start="2026-12-09"), "2026-12-09")
        self.assertEqual(later(kind="daily", rhythm_expr="* * 5"), "2026-12-11")   # Fridays, made on a Monday

    def test_reminder_settings_change_right_away_and_only_where_they_fit(self):
        """A daily rings at a time (to the minute, the switch keeps the time), a to-do or project
        some hours before its due day's evening. A task, a habit and an unknown value get none."""
        d = game.add_quest(self.db, UID, self.now, "Pills", "daily", reminder={"remind_time": "08:15", "remind_on": True})
        self.assertEqual((self.quest(d)["remind_time"], self.quest(d)["remind_on"]), ("08:15", 1))
        game.edit_quest(self.db, UID, self.now, d, "Pills", 2, "* * *", reminder={"remind_on": False})
        self.assertEqual((self.quest(d)["remind_time"], self.quest(d)["remind_on"]), ("08:15", 0))   # time kept
        game.edit_quest(self.db, UID, self.now, d, "Pills", 2, "* * *")   # an older app: nothing changes
        self.assertEqual(self.quest(d)["remind_time"], "08:15")
        self.assertIsNone(self.quest(d)["pending"])   # no waiting for tomorrow: reminders do nothing in the game
        game.edit_quest(self.db, UID, self.now, d, "Pills", 2, "* * *", reminder={"remind_on": True, "remind_time": ""})
        self.assertEqual((self.quest(d)["remind_time"], self.quest(d)["remind_on"]), (None, 0))   # on without a time is off
        t = game.add_quest(self.db, UID, self.now, "Taxes", "todo", due="2026-12-31", reminder={"remind_before": 24})
        self.assertEqual(self.quest(t)["remind_before"], 24)
        game.edit_quest(self.db, UID, self.now, t, "Taxes", 2, due="2026-12-31", reminder={"remind_before": None})
        self.assertIsNone(self.quest(t)["remind_before"])
        p = game.add_quest(self.db, UID, self.now, "Move", "project", reminder={"remind_before": 0, "remind_time": "09:00"})
        task = game.add_quest(self.db, UID, self.now, "Boxes", "todo", project_id=p, reminder={"remind_before": 4})
        habit = game.add_quest(self.db, UID, self.now, "Water", "habit", reminder={"remind_time": "09:00", "remind_on": 1})
        self.assertEqual((self.quest(p)["remind_before"], self.quest(p)["remind_time"]), (0, None))
        self.assertEqual([self.quest(q)["remind_before"] for q in (task, habit)], [None, None])
        self.assertEqual(self.quest(habit)["remind_on"], 0)
        for bad in [{"remind_time": "8:15"}, {"remind_time": "08:60"}, {"remind_time": "24:00"}, {"remind_time": 815}]:
            with self.assertRaises(game.GameError):
                game.edit_quest(self.db, UID, self.now, d, "Pills", 2, "* * *", reminder=bad)
        for bad in [{"remind_before": 3}, {"remind_before": "24"}, {"remind_before": True}, {"remind_before": -1}]:
            with self.assertRaises(game.GameError):
                game.edit_quest(self.db, UID, self.now, t, "Taxes", 2, reminder=bad)

    def test_note_of_a_project_task_and_a_plan_is_its_own(self):
        p = game.add_quest(self.db, UID, self.now, "Move", "project", note="flat")
        t = game.add_quest(self.db, UID, self.now, "Boxes", "todo", project_id=p, note="ask Bea")
        w = game.add_quest(self.db, UID, self.now, "", "daily", work_of=p, note="30 minutes")
        shown = {x["id"]: x for x in game.visible_quests(self.db, UID, game.today_of(self.db, UID, self.now).isoformat())}
        self.assertEqual((shown[p]["note"], shown[t]["note"], shown[w]["note"]), ("flat", "ask Bea", "30 minutes"))

    def test_search_finds_every_active_quest(self):
        """The search in the browser only looks through the state's quest list, so that list must hold
        every active quest with its note: dailies not due today, habits, projects, their tasks and to-dos
        done today. Yesterday's done to-dos and deleted quests are archive only, never found."""
        sunday = game.add_quest(self.db, UID, self.now, "Laundry", "daily", rhythm_expr="* * 0", note="whites")
        habit = game.add_quest(self.db, UID, self.now, "Water", "habit", note="2 litres")
        p = game.add_quest(self.db, UID, self.now, "Move", "project")
        task = game.add_quest(self.db, UID, self.now, "Boxes", "todo", project_id=p)
        old = game.add_quest(self.db, UID, self.now, "Taxes", "todo")
        gone = game.add_quest(self.db, UID, self.now, "Gone", "todo")
        game.check_quest(self.db, UID, self.now, old)
        game.delete_quest(self.db, UID, self.now, gone)
        self.later(days=1)
        today = game.add_quest(self.db, UID, self.now, "Post", "todo")
        game.check_quest(self.db, UID, self.now, today)
        shown = {q["id"]: q for q in game.visible_quests(self.db, UID, game.today_of(self.db, UID, self.now).isoformat())}
        self.assertFalse(shown[sunday]["due_today"])   # Tuesday: shown all the same
        self.assertEqual((shown[sunday]["note"], shown[habit]["note"]), ("whites", "2 litres"))
        self.assertTrue({p, task, today} <= shown.keys())
        self.assertTrue(shown[today]["done"])
        self.assertFalse({old, gone} & shown.keys())


class TestChecklist(Basics):
    def items(self, qid):
        q = next(q for q in game.visible_quests(self.db, UID, game.game_day(self.now).isoformat()) if q["id"] == qid)
        return q["checklist"], q["done"]

    def make(self, kind="daily", texts=("A", "B")):
        q = game.add_quest(self.db, UID, self.now, "Morning", kind, 2, checklist=[{"text": t} for t in texts])
        return q, [i["id"] for i in self.items(q)[0]]

    def test_last_item_completes_the_quest_without_extra_xp(self):
        q, (a, b) = self.make()
        self.assertEqual(game.check_item(self.db, UID, self.now, a), [])   # items give nothing themselves
        self.assertEqual(self.p()["xp"], 0)
        game.check_item(self.db, UID, self.now, b)
        self.assertTrue(self.items(q)[1])
        self.assertEqual(self.p()["xp"], 20)

    def test_taking_an_item_back_reopens_the_quest(self):
        q, (a, b) = self.make()
        game.check_item(self.db, UID, self.now, a)
        game.check_item(self.db, UID, self.now, b)
        game.check_item(self.db, UID, self.now, a)
        self.assertFalse(self.items(q)[1])
        self.assertEqual(self.p()["xp"], 0)

    def test_checking_the_quest_ticks_all_and_undo_keeps_the_items(self):
        q, _ = self.make()
        game.check_quest(self.db, UID, self.now, q)
        self.assertTrue(all(i["done"] for i in self.items(q)[0]))
        game.check_quest(self.db, UID, self.now, q)   # undo
        items, done = self.items(q)
        self.assertFalse(done)
        self.assertTrue(all(i["done"] for i in items))

    def test_daily_list_is_fresh_every_day_todo_keeps_ticks(self):
        d, (a, _) = self.make("daily")
        t, (c, _) = self.make("todo")
        game.check_item(self.db, UID, self.now, a)
        game.check_item(self.db, UID, self.now, c)
        self.later(days=1)
        self.assertEqual([i["done"] for i in self.items(d)[0]], [False, False])
        self.assertEqual([i["done"] for i in self.items(t)[0]], [True, False])

    def test_edit_keeps_ticks_adds_and_deletes(self):
        q, (a, b) = self.make()
        game.check_item(self.db, UID, self.now, a)
        game.edit_quest(self.db, UID, self.now, q, "Morning", 2, "* * *",
                        checklist=[{"id": a, "text": "A2"}, {"text": "C"}, {"text": "  "}])
        self.assertEqual([(i["text"], i["done"]) for i in self.items(q)[0]], [("A2", True), ("C", False)])

    def test_locks_and_other_players(self):
        q, (a, _) = self.make()
        with self.assertRaises(game.GameError):
            game.check_item(self.db, 2, self.now, a)   # someone else's item
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "Long", "todo", checklist=[{"text": "x"}] * 31)
        game.close_day(self.db, UID, self.now)
        with self.assertRaises(game.GameError):
            game.check_item(self.db, UID, self.now, a)


class TestInput(Basics):
    """Whatever arrives from outside: wrong types, odd characters, too long, absurd numbers."""

    def error(self, function, *args, **kwargs):
        with self.assertRaises(game.GameError) as e:
            function(self.db, UID, self.now, *args, **kwargs)
        return e.exception.key

    def test_wrong_types_get_a_message_not_a_crash(self):
        self.assertEqual(self.error(game.add_quest, ["a"], "todo"), "error.invalid_input")
        self.assertEqual(self.error(game.add_quest, "Ok", "todo", weight=True), "error.bad_weight")
        self.assertEqual(self.error(game.check_quest, {"id": 1}), "error.quest_not_found")
        self.assertEqual(self.error(game.equip, 10**30), "error.item_not_found")

    def test_invisible_characters_are_removed(self):
        qid = game.add_quest(self.db, UID, self.now, "  Read\n\tbook‮\x00 👨‍👩‍👧 ", "todo")
        title = self.db.execute("SELECT title FROM quests WHERE id = ?", (qid,)).fetchone()[0]
        self.assertEqual(title, "Read book 👨‍👩‍👧")   # the emoji keeps its joiners
        self.assertEqual(self.error(game.add_quest, "‮​", "todo"), "error.title_missing")

    def test_too_long_is_refused_not_cut(self):
        game.add_quest(self.db, UID, self.now, "x" * game.TITLE_MAX, "todo")
        with self.assertRaises(game.GameError) as e:
            game.add_quest(self.db, UID, self.now, "x" * (game.TITLE_MAX + 1), "todo")
        self.assertEqual((e.exception.key, e.exception.params), ("error.text_too_long", {"max": game.TITLE_MAX}))
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "List", "todo",
                           checklist=[{"text": "y" * (game.CHECKLIST_TEXT_MAX + 1)}])
        with self.assertRaises(game.GameError):
            game.rename_pet(self.db, UID, "z" * (game.PET_NAME_MAX + 1))

    def test_reward_numbers_within_limits(self):
        for price in (0, -5, 10**30, float("inf"), float("nan"), "abc", None):
            with self.assertRaises(game.GameError, msg=price):
                game.add_reward(self.db, UID, "Cake", price)
        game.add_reward(self.db, UID, "Cake", "25")   # a number as text is fine


class TestWeekPreview(Basics):
    """The week preview: Tuesday 2026-12-08 to Monday 2026-12-14, seen on Monday 2026-12-07."""

    def preview(self):
        return {d["day"]: d for d in game.week_preview(self.db, UID, self.now)["days"]}

    def test_shows_the_coming_days_as_they_will_be(self):
        gym = game.add_quest(self.db, UID, self.now, "Gym", "daily", 2, "* * *")
        game.edit_quest(self.db, UID, self.now, gym, "Gym", 2, "* * 3")   # from tomorrow on: Wednesdays only
        tax = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-10")
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-14", milestones=2)
        task = game.add_quest(self.db, UID, self.now, "Box", "todo", 2, project_id=pid)
        game.add_quest(self.db, UID, self.now, "Pack", "todo", 2, project_id=pid)
        game.check_quest(self.db, UID, self.now, task)
        read = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        self.db.execute("UPDATE quests SET week_goal = 3 WHERE id = ?", (read,))   # counts this week already
        game.tap_habit(self.db, UID, self.now, read)
        game.set_pause(self.db, UID, self.now, "2026-12-10")   # Thursday off: the to-do and the check move on
        days = self.preview()
        self.assertEqual(list(days), [game.day_plus("2026-12-07", i) for i in range(1, 8)])
        self.assertEqual([d for d, v in days.items() if gym in v["dailies"]], ["2026-12-09"])   # the new rhythm
        self.assertTrue(days["2026-12-10"]["pause"])
        self.assertEqual(days["2026-12-11"]["todos"], [tax])
        self.assertEqual(days["2026-12-11"]["checks"], [{"id": pid, "k": 1, "n": 2, "goal": 1, "done": 1}])
        self.assertEqual(days["2026-12-14"]["checks"], [{"id": pid, "k": 2, "n": 2, "goal": 2, "done": 1}])
        self.assertEqual(days["2026-12-13"]["week_goals"], [{"id": read, "done": 1, "goal": 3}])
        self.assertEqual(sum(len(v["week_goals"]) for v in days.values()), 1)   # only on the week's last day

    def test_dailies_by_time_and_what_comes_every_day_once(self):
        """The heaviest quest stood on top, whatever its time. What comes every day is named once more on its own."""
        late = game.add_quest(self.db, UID, self.now, "Bins", "daily", 3, "* * 2,3", reminder={"remind_time": "19:30"})
        free = game.add_quest(self.db, UID, self.now, "Words", "daily", 3, "* * *")
        early = game.add_quest(self.db, UID, self.now, "Tea", "daily", 1, "* * *", reminder={"remind_time": "07:00"})
        new = game.add_quest(self.db, UID, self.now, "Bath", "daily", 1, "* * *", reminder={"remind_time": "08:00"})
        self.db.execute("UPDATE quests SET start_day = '2026-12-09' WHERE id = ?", (new,))   # not yet on Tuesday
        game.set_pause(self.db, UID, self.now, "2026-12-10")
        week = game.week_preview(self.db, UID, self.now)
        self.assertEqual(week["every_day"], [early, free])   # the pause day doesn't count against them
        self.assertEqual([d["dailies"] for d in week["days"][:4]],
                         [[early, late, free], [early, new, late, free], [], [early, new, free]])
        for i in range(1, 8):
            game.set_pause(self.db, UID, self.now, game.day_plus("2026-12-07", i))
        self.assertEqual(game.week_preview(self.db, UID, self.now)["every_day"], [])   # nothing comes at all

    def test_a_date_changed_today_shows_at_once(self):
        tax = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-09")
        free = game.add_quest(self.db, UID, self.now, "Shelf", "todo", 2, due="2026-12-09")
        game.edit_quest(self.db, UID, self.now, tax, "Tax", 2, due="2026-12-12")   # counts from tomorrow on
        game.edit_quest(self.db, UID, self.now, free, "Shelf", 2, due=None)
        self.assertEqual({d: v["todos"] for d, v in self.preview().items() if v["todos"]}, {"2026-12-12": [tax]})

    def test_leaves_out_what_is_done(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-09", milestones=1)
        game.add_quest(self.db, UID, self.now, "Work", "daily", 2, work_of=pid)
        task = game.add_quest(self.db, UID, self.now, "Box", "todo", 2, project_id=pid)
        game.check_quest(self.db, UID, self.now, task)   # the project is done today
        todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-09")
        game.check_quest(self.db, UID, self.now, todo)
        days = self.preview().values()
        self.assertFalse(any(v["dailies"] or v["todos"] or v["checks"] for v in days))


class TestUntickLater(Basics):
    def test_a_done_todo_is_final_from_the_next_day_on(self):
        """Ticked every evening and unticked every morning, an overdue to-do never attacked, and the untick
        took back that day's pay, not the pay of the day it was ticked (less on a pause day). The archive
        treats a done to-do as final from the next day on; the server now does too."""
        q = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2)
        game.check_quest(self.db, UID, self.now, q)
        gold = self.p()["gold"]
        self.later(days=1)
        with self.assertRaises(game.GameError) as e:
            game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(e.exception.key, "error.day_over")
        self.assertEqual(game.check_quest(self.db, UID, self.now, q, done=True), [])   # done stays done
        self.assertEqual(self.p()["gold"], gold)
        q2 = game.add_quest(self.db, UID, self.now, "Post", "todo", 1)   # the same day it can still be taken back
        game.check_quest(self.db, UID, self.now, q2)
        game.check_quest(self.db, UID, self.now, q2)
        self.assertIsNone(self.db.execute("SELECT done_day FROM quests WHERE id = ?", (q2,)).fetchone()[0])


class TestPetUntick(Basics):
    def test_the_pet_gives_back_its_half_on_an_untick(self):
        """Tick and untick: the hero's XP went back, the pet kept its half. 100 pairs made a level-5 pet."""
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (?, 'fox')", (UID,))
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", 3)
        for _ in range(100):
            game.check_quest(self.db, UID, self.now, q)
            game.check_quest(self.db, UID, self.now, q)
        pet = self.db.execute("SELECT level, xp FROM pet WHERE user_id = ?", (UID,)).fetchone()
        self.assertEqual((pet["level"], pet["xp"]), (1, 0))
