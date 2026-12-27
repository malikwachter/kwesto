"""Tests for the game rules: Habits: taps, plans, weekly goals and limits, the first day of the week.
Run with:  python3 -m unittest discover tests
"""
import json
from datetime import date

from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402


class TestHabits(Basics):
    def habit(self, bad=False, weight=2):
        return game.add_quest(self.db, UID, self.now, "Habit", "habit", weight, bad=bad)

    def tap(self, q, times=1, undo=False):
        for _ in range(times):
            game.tap_habit(self.db, UID, self.now, q, undo)

    def plan(self):
        return json.loads(game.open_battle(self.db, UID)["plan"])

    def streak(self, q):
        return self.db.execute("SELECT streak FROM quests WHERE id = ?", (q,)).fetchone()["streak"]

    def test_good_habit_pays_only_the_first_taps(self):
        q = self.habit()
        self.tap(q, game.HABIT_REWARDED_TAPS + 2)   # no farming: taps 4 and 5 pay nothing
        self.assertEqual(self.p()["xp"], game.HABIT_REWARDED_TAPS * 20)
        self.tap(q, undo=True)                      # taking back an unpaid tap takes nothing
        self.assertEqual(self.p()["xp"], game.HABIT_REWARDED_TAPS * 20)
        self.tap(q, 4, undo=True)                   # one more undo than there are taps: no harm
        self.assertEqual(self.p()["xp"], 0)

    def test_good_habit_counts_once_in_the_budget_and_never_dilutes_attacks(self):
        game.add_quest(self.db, UID, self.now, "Read", "daily", 2)
        self.tap(self.habit(weight=3), 5)
        self.later(days=1)
        plan = self.plan()
        self.assertEqual(plan["budget"], 3)                 # once, not five times
        self.assertEqual(plan["attacks"][0]["share"], 1.0)  # the missed daily hurts as much as without the habit

    def test_bad_habit_attacks_once_per_tap_at_most_three_times(self):
        q = self.habit(bad=True)
        self.tap(q, 5)
        self.assertEqual(self.p()["xp"], 0)   # no reward for a bad habit
        self.later(days=1)
        self.assertEqual(len(self.plan()["attacks"]), game.HABIT_BAD_MAX_ATTACKS)

    def test_not_tapping_costs_nothing(self):
        self.habit()
        self.habit(bad=True)
        self.later(days=1)
        self.assertIsNone(game.open_battle(self.db, UID))

    def test_habits_dont_count_for_the_profile_streak(self):
        game.add_quest(self.db, UID, self.now, "Read", "daily", 2)
        self.tap(self.habit())
        self.later(days=1)
        self.assertEqual(self.plan()["streak"]["done"], 0)   # the tap does not save the day

    def test_own_streak_good_tapped_bad_clean(self):
        good, bad = self.habit(), self.habit(bad=True)
        self.tap(good)
        self.later(days=1)
        self.assertEqual((self.streak(good), self.streak(bad)), (1, 1))   # tapped / clean day
        game.close_day(self.db, UID, self.now)                          # day 2: nothing tapped
        self.later(days=1)
        self.tap(bad)
        game.close_day(self.db, UID, self.now)
        self.assertEqual((self.streak(good), self.streak(bad)), (0, 0))

    def test_no_tapping_after_the_day_is_closed(self):
        q = self.habit(bad=True)
        self.tap(q)
        game.close_day(self.db, UID, self.now)
        with self.assertRaises(game.GameError):
            self.tap(q, undo=True)   # you cannot take the bad tap back before the battle

    def test_habits_are_tapped_not_checked(self):
        with self.assertRaises(game.GameError):
            game.check_quest(self.db, UID, self.now, self.habit())

    def test_deleted_today_still_attacks_tonight(self):
        q = self.habit(bad=True)
        self.tap(q)
        game.delete_quest(self.db, UID, self.now, q)
        self.later(days=1)
        self.assertEqual(len(self.plan()["attacks"]), 1)


class TestHabitPlans(Basics):
    """A daily as the firm plan of a good habit: one tap, one count, one streak."""
    def setUp(self):
        super().setUp()
        self.h = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        self.d = game.add_quest(self.db, UID, self.now, "", "daily", 1, habit_id=self.h)

    def plan(self):
        return json.loads(game.open_battle(self.db, UID)["plan"])

    def row(self, q):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (q,)).fetchone()

    def test_checking_the_plan_is_one_tap_on_the_habit(self):
        game.check_quest(self.db, UID, self.now, self.d)
        self.assertEqual(game.habit_taps(self.db, self.h, game.game_day(self.now).isoformat()), 1)
        self.assertEqual(self.p()["xp"], 20)   # paid once, as the habit's tap, not again as a daily
        game.check_quest(self.db, UID, self.now, self.d)   # unchecking takes the tap back
        self.assertEqual(self.p()["xp"], 0)

    def test_tapping_the_habit_fulfils_the_plan_and_counts_once(self):
        game.tap_habit(self.db, UID, self.now, self.h)
        game.tap_habit(self.db, UID, self.now, self.h)
        self.later(days=1)
        plan = self.plan()
        self.assertEqual(plan["attacks"], [])
        self.assertEqual(plan["budget"], 2)   # habit and plan are one thing: not 2 + 2
        self.assertEqual(plan["streak"]["done"], 1)   # the plan counts for the profile streak like a daily

    def test_boss_hp_uses_the_habits_weight_not_the_plans_own(self):
        day = game.game_day(self.now).isoformat()
        hp = game.boss_hp_for(self.db, UID, 1, day)
        self.db.execute("UPDATE quests SET weight = 3 WHERE id = ?", (self.d,))   # the plan's own weight, gone stale
        self.assertEqual(game.boss_hp_for(self.db, UID, 1, day), hp)

    def test_missed_plan_attacks_with_the_habits_title_and_weight(self):
        game.edit_quest(self.db, UID, self.now, self.h, "Read a book", 3)
        self.later(days=1)   # weight 3 counts from today; nothing tapped yesterday
        game.close_day(self.db, UID, self.now)
        self.later(days=1)
        attack = self.plan()["attacks"][0]
        self.assertEqual((attack["title"], attack["weight"]), ("Read a book", 3))

    def test_one_streak_the_habits(self):
        game.check_quest(self.db, UID, self.now, self.d)
        self.later(days=1)
        self.assertEqual((self.row(self.h)["streak"], self.row(self.d)["streak"]), (1, 0))
        shown = next(q for q in game.visible_quests(self.db, UID, game.game_day(self.now).isoformat())
                     if q["id"] == self.d)
        self.assertEqual((shown["title"], shown["streak"]), ("Read", 1))

    def test_one_plan_per_habit_and_none_for_bad_habits(self):
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "", "daily", habit_id=self.h)
        bad = game.add_quest(self.db, UID, self.now, "Smoke", "habit", bad=True)
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "", "daily", habit_id=bad)
        game.delete_quest(self.db, UID, self.now, self.d)   # a deleted plan still counts today
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "", "daily", habit_id=self.h)

    def test_a_plan_deleted_on_a_free_day_makes_room_at_once(self):
        self.db.execute("UPDATE quests SET rhythm = '* * 5' WHERE id = ?", (self.d,))   # today is a Monday
        game.delete_quest(self.db, UID, self.now, self.d)
        new = game.add_quest(self.db, UID, self.now, "", "daily", habit_id=self.h)
        game.tap_habit(self.db, UID, self.now, self.h)
        self.assertTrue(game.is_done(self.db, self.row(new), "2026-12-07"))
        self.later(days=1)
        self.assertEqual((self.plan()["attacks"], self.plan()["budget"]), ([], 2))   # still counted once

    def test_deleting_the_habit_deletes_its_plan(self):
        game.delete_quest(self.db, UID, self.now, self.h)
        self.assertIsNotNone(self.row(self.d)["deleted_from"])

    def test_plan_weight_cannot_be_changed_on_its_own(self):
        game.edit_quest(self.db, UID, self.now, self.d, "Other", 3, "* * 1")
        self.assertEqual(json.loads(self.row(self.d)["pending"]), {"rhythm": "* * 1", "from": "2026-12-08"})


class TestWeekGoal(Basics):
    """A good habit with a weekly goal ("read 3 days a week"). The tests start on Monday 2026-12-07;
    a goal set then counts from Monday 2026-12-14, whose Sunday is 2026-12-20."""
    def setUp(self):
        super().setUp()
        self.h = game.add_quest(self.db, UID, self.now, "Read", "habit", 2, week_goal=3)

    def row(self):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (self.h,)).fetchone()

    def tap(self, undo=False):
        return game.tap_habit(self.db, UID, self.now, self.h, undo)

    def keys(self, messages):
        return [m["key"] for m in messages]

    def next_week(self):
        self.later(days=7)   # Monday 2026-12-14: the goal counts now

    def attacks_on(self, day):
        row = self.db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return [a["title"] for a in json.loads(row["plan"])["attacks"]] if row else []

    def tap_days(self, days):
        """Taps once on each of the next `days` days, starting today."""
        for _ in range(days):
            self.tap()
            self.later(days=1)

    def test_goal_starts_next_monday(self):
        self.assertIsNone(self.row()["week_goal"])   # a begun week never gets a goal
        self.assertEqual(json.loads(self.row()["pending"]), {"week_goal": 3, "week_from": "2026-12-14"})
        self.tap_days(3)
        self.assertEqual(self.row()["streak"], 3)    # without a goal yet: days in a row as before
        self.later(days=4)
        self.assertEqual(self.row()["week_goal"], 3)
        self.assertEqual(self.row()["streak"], 0)    # days and weeks are different things: start at 0

    def test_reaching_the_goal_pays_a_bonus_and_one_week(self):
        self.next_week()
        self.tap_days(2)
        xp = self.p()["xp"]
        messages = self.tap()   # Wednesday, third day: goal reached
        self.assertIn("msg.week_goal_reached", self.keys(messages))
        self.assertEqual(self.p()["xp"], xp + 20 + 30)   # the tap, plus 10 XP × weight 2 × 3 days × 0.5
        self.assertEqual(self.row()["streak"], 1)
        self.tap(undo=True)                              # taking the tap back takes the bonus back
        self.assertEqual(self.p()["xp"], xp)
        self.assertEqual(self.row()["streak"], 0)
        self.tap()
        self.assertNotIn("msg.week_goal_reached", self.keys(self.tap()))   # a second tap is still one day
        self.later(days=1)
        self.assertNotIn("msg.week_goal_reached", self.keys(self.tap()))   # day 4: only once a week

    def test_missed_goal_attacks_on_sunday_capped(self):
        game.edit_quest(self.db, UID, self.now, self.h, "Read", 2, week_goal=6)
        self.next_week()
        self.tap()   # 1 of 6: 5 missing, but at most 3 attacks
        self.later(days=7)
        self.assertEqual(self.attacks_on("2026-12-20"), ["Read"] * game.WEEK_GOAL_MAX_ATTACKS)
        self.assertEqual(self.attacks_on("2026-12-14"), [])   # only Sunday settles the week

    def test_missed_goal_ends_the_week_streak(self):
        self.next_week()
        self.tap_days(3)
        self.assertEqual(self.row()["streak"], 1)
        self.later(days=4)
        self.assertEqual(self.row()["best_streak"], 1)       # raised when the week was settled
        self.tap()    # second week: only 1 of 3
        self.later(days=7)
        self.assertEqual(self.attacks_on("2026-12-27"), ["Read", "Read"])
        self.assertEqual(self.row()["streak"], 0)

    def test_paused_sunday_settles_on_saturday(self):
        self.next_week()
        game.set_pause(self.db, UID, self.now, "2026-12-20")
        self.later(days=7)
        self.assertEqual(self.attacks_on("2026-12-19"), ["Read"] * 3)

    def test_pause_days_lower_the_goal(self):
        game.edit_quest(self.db, UID, self.now, self.h, "Read", 2, week_goal=5)
        self.next_week()
        for day in ("2026-12-16", "2026-12-17", "2026-12-18", "2026-12-19"):   # 4 days off: 3 days left
            game.set_pause(self.db, UID, self.now, day)
        self.tap_days(2)   # Monday and Tuesday: 1 of the 3 possible days missing
        self.later(days=5)
        self.assertEqual(self.attacks_on("2026-12-20"), ["Read"])

    def test_deleting_counts_the_missing_days(self):
        self.next_week()
        self.tap()
        game.delete_quest(self.db, UID, self.now, self.h)   # Monday: no escape from 2 missing days
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-14"), ["Read", "Read"])

    def test_changing_the_goal_waits_for_next_monday(self):
        self.next_week()
        self.later(days=5)   # Saturday: lowering the goal now would take the sting out of this week
        game.edit_quest(self.db, UID, self.now, self.h, "Read", 3, week_goal=1)
        self.assertEqual(json.loads(self.row()["pending"]),
                         {"weight": 3, "from": "2026-12-20", "week_goal": 1, "week_from": "2026-12-21"})
        self.later(days=1)   # Sunday: the weight counts, the goal still waits
        self.assertEqual((self.row()["weight"], self.row()["week_goal"]), (3, 3))
        self.assertEqual(json.loads(self.row()["pending"]), {"week_goal": 1, "week_from": "2026-12-21"})
        game.edit_quest(self.db, UID, self.now, self.h, "Read", 3)   # editing the title keeps the planned goal
        self.assertEqual(json.loads(self.row()["pending"]), {"week_goal": 1, "week_from": "2026-12-21"})
        self.later(days=1)
        self.assertEqual(self.row()["week_goal"], 1)
        self.assertIsNone(self.row()["pending"])

    def test_wrong_goals(self):
        for goal in (7, -1, "x", True):
            with self.assertRaises(game.GameError):
                game.add_quest(self.db, UID, self.now, "Run", "habit", 2, week_goal=goal)


class TestWeekLimit(Basics):
    """A bad habit with a weekly limit ("snacks at most 3 times a week"), stored in `week_goal`.
    Like the weekly goal it counts from the next week on: Monday 2026-12-14 to Sunday 2026-12-20."""
    def setUp(self):
        super().setUp()
        self.h = game.add_quest(self.db, UID, self.now, "Snack", "habit", 2, bad=True, week_goal=3)

    def row(self):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (self.h,)).fetchone()

    def tap(self, times=1, undo=False):
        messages = []
        for _ in range(times):
            messages = game.tap_habit(self.db, UID, self.now, self.h, undo)
        return messages   # those of the last tap

    def attacks_on(self, day):
        row = self.db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return [a["title"] for a in json.loads(row["plan"])["attacks"]] if row else []

    def test_limit_starts_next_week(self):
        self.assertIsNone(self.row()["week_goal"])   # free taps in a begun week would be a way out
        self.assertEqual(json.loads(self.row()["pending"]), {"week_goal": 3, "week_from": "2026-12-14"})
        self.tap(2)
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-07"), ["Snack", "Snack"])   # without a limit: every tap

    def test_taps_above_the_limit_attack_the_same_evening(self):
        self.later(days=7)
        self.assertEqual(self.tap(2)[0], game.msg("msg.habit_free", left=1, limit=3))
        self.later(days=1)
        self.tap()                                 # third tap of the week: still free
        self.assertEqual(self.tap()[0]["key"], "msg.habit_bad")   # fourth: attacks tonight
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-14"), [])
        self.assertEqual(self.attacks_on("2026-12-15"), ["Snack"])

    def test_at_most_three_attacks_a_day_and_undo(self):
        self.later(days=7)
        self.tap(9)                                # 6 above the limit, but at most 3 a day
        self.tap(5, undo=True)                     # 4 left: 1 above the limit
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-14"), ["Snack"])
        self.tap(4)                                # Tuesday: the free taps are used up
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-15"), ["Snack"] * game.HABIT_BAD_MAX_ATTACKS)

    def test_streak_counts_weeks_within_the_limit(self):
        self.later(days=7)
        self.tap(3)
        self.later(days=1)
        self.assertEqual(self.row()["streak"], 0)  # a free tap breaks nothing, but the week is not over
        self.later(days=6)
        self.assertEqual(self.row()["streak"], 1)  # (the best streak still holds the 7 clean days before the limit)
        self.tap(4)                                # second week: above the limit
        self.later(days=7)
        self.assertEqual(self.row()["streak"], 0)

    def test_taps_on_pause_days_use_no_free_taps(self):
        game.set_pause(self.db, UID, self.now, "2026-12-15")
        self.later(days=7)
        self.tap(3)
        self.later(days=1)                         # Tuesday, a pause day: no battle, no free tap used
        self.tap(2)
        self.later(days=1)
        self.tap()                                 # Wednesday: the fourth counting tap
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-16"), ["Snack"])

    def test_changing_the_limit_waits_for_next_monday(self):
        self.later(days=12)   # Saturday: raising the limit now would make today's taps free
        game.edit_quest(self.db, UID, self.now, self.h, "Snack", 2, week_goal=20)
        self.assertEqual(json.loads(self.row()["pending"]), {"week_goal": 20, "week_from": "2026-12-21"})
        self.tap(4)
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-19"), ["Snack"])
        game.edit_quest(self.db, UID, self.now, self.h, "Snack", 2, week_goal=0)   # no limit any more
        self.later(days=1)
        self.assertIsNone(self.row()["week_goal"])
        self.assertEqual(self.row()["streak"], 0)   # weeks and clean days are different things

    def test_home_assistant_sees_free_taps_and_raid_hp(self):
        self.assertEqual(game.ha_status(self.db, UID, self.now)["limits"], [])   # the limit starts next week
        self.later(days=7)
        self.tap(4)
        self.assertEqual(game.ha_status(self.db, UID, self.now)["limits"],
                         [{"title": "Snack", "taps": 4, "limit": 3, "free_left": 0}])
        p = game.add_quest(self.db, UID, self.now, "Shed", "project")
        game.add_quest(self.db, UID, self.now, "Wood", "todo", 3, project_id=p)
        self.assertEqual(game.ha_status(self.db, UID, self.now)["projects"],
                         [{"id": p, "title": "Shed", "hp": 3, "hp_max": 3, "deadline": None, "deadline_days": None,
                           "next_check": None, "overdue_tasks": 0}])   # no deadline: no checks

    def test_no_week_preview_and_wrong_limits(self):
        self.later(days=7)
        days = game.week_preview(self.db, UID, self.now)["days"]
        self.assertEqual([d["week_goals"] for d in days if d["week_goals"]], [])
        self.assertIsNotNone(game.add_quest(self.db, UID, self.now, "Smoke", "habit", 2, bad=True,
                                            week_goal=game.WEEK_LIMIT_MAX))
        for limit in (game.WEEK_LIMIT_MAX + 1, -1, "x", True):
            with self.assertRaises(game.GameError):
                game.add_quest(self.db, UID, self.now, "Smoke", "habit", 2, bad=True, week_goal=limit)


class TestWeekStart(TestWeekGoal):
    """Weeks start on Monday or Sunday. A change waits for the next week; Monday and Sunday weeks
    never fit together, so there is one bridge week of 6 days (to Sunday) or 8 days (to Monday)."""
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'nora', 'x')", (UID,))

    def week(self, day):
        return game.week_of(self.db, UID, day)

    def sunday(self):
        game.set_week_start(self.db, UID, self.now, 6)

    def test_monday_to_sunday_gives_a_6_day_bridge_week(self):
        self.sunday()
        self.assertEqual(self.week("2026-12-09"), ("2026-12-07", "2026-12-13"))   # this week stays
        self.assertEqual(self.week("2026-12-16"), ("2026-12-14", "2026-12-19"))   # Mon to Sat
        self.assertEqual(self.week("2026-12-20"), ("2026-12-20", "2026-12-26"))   # Sun to Sat
        s = game.state(self.db, UID, self.now)
        self.assertEqual((s["week_start"], s["week_start_next"], s["week_start_from"]), (0, 6, "2026-12-14"))

    def test_sunday_to_monday_gives_an_8_day_bridge_week(self):
        self.sunday()
        self.later(days=13)   # Sunday 2026-12-20, weeks start on Sunday now
        game.set_week_start(self.db, UID, self.now, 0)
        self.assertEqual(self.week("2026-12-26"), ("2026-12-20", "2026-12-26"))
        self.assertEqual(self.week("2026-12-27"), ("2026-12-27", "2027-01-03"))   # Sun to the Sun after
        self.assertEqual(self.week("2027-01-04"), ("2027-01-04", "2027-01-10"))

    def test_picking_the_old_start_again_cancels(self):
        self.sunday()
        game.set_week_start(self.db, UID, self.now, 0)
        self.assertIsNone(self.db.execute("SELECT week_starts FROM accounts WHERE id = ?", (UID,)).fetchone()[0])
        self.assertIsNone(game.state(self.db, UID, self.now)["week_start_next"])

    def test_switching_back_in_the_bridge_week_keeps_it(self):
        self.sunday()
        self.later(days=8)   # Tuesday 2026-12-15, in the bridge week
        game.set_week_start(self.db, UID, self.now, 0)
        self.assertEqual(self.week("2026-12-15"), ("2026-12-14", "2026-12-19"))   # the running week stays
        self.assertEqual(self.week("2026-12-22"), ("2026-12-20", "2026-12-27"))   # 8 days back to Monday
        self.assertEqual(self.week("2026-12-28"), ("2026-12-28", "2027-01-03"))
        with self.assertRaises(game.GameError):
            game.set_week_start(self.db, UID, self.now, 3)

    def test_bridge_week_settles_on_its_last_day_with_a_capped_goal(self):
        self.sunday()
        game.edit_quest(self.db, UID, self.now, self.h, "Read", 2, week_goal=6)
        self.next_week()        # Monday 2026-12-14, start of the 6-day bridge week
        self.tap_days(5)        # Mon to Fri: 5 of 6 days, Saturday missed
        self.later(days=1)
        self.assertEqual(self.attacks_on("2026-12-19"), ["Read"])   # 6 days, so only 1 is missing
        self.assertEqual(json.loads(self.row()["pending"] or "{}"), {})
        game.edit_quest(self.db, UID, self.now, self.h, "Read", 2, week_goal=2)
        self.assertEqual(json.loads(self.row()["pending"])["week_from"], "2026-12-27")   # next Sunday

    def test_statistics_follow_the_week_start(self):
        self.sunday()
        self.later(days=7)
        s = game.stats(self.db, UID, self.now)
        first = game.quest_history(self.db, UID, self.now, self.h)["first"]   # a quest's calendar too
        self.assertEqual(date.fromisoformat(first).weekday(), 6)
        self.assertEqual(s["weeks"][-1]["week"], "2026-12-13")   # the Sunday-week today lies in
