"""Tests for the game rules: Reminders and widgets of the Android app (GET /api/widget).
Run with:  python3 -m unittest discover tests
"""
import json
from datetime import timedelta
from unittest.mock import patch

from game_base import UID, TOMORROW, Basics  # sets the path to app/ first
import game  # noqa: E402
import items  # noqa: E402


class TestReminders(Basics):
    """Reminders for the Android app. Monday 2026-12-07 8:00, day change 4:00, battle deadline 12:00,
    evening 21:00, morning 8:00. The window reaches 36 hours ahead: until Tuesday 20:00."""

    ALL_ON = {key: True for key in ("remind_battle", "remind_result", "remind_evening", "remind_daily", "remind_due",
                                    "remind_week_goal", "remind_hp", "remind_overdue", "remind_morning",
                                    "remind_encounter", "remind_goal",
                                    "remind_review", "remind_sticky")} | {"remind_hour": 21, "remind_morning_hour": 8}

    def answer(self, **settings):
        return game.reminders(self.db, UID, self.now, self.ALL_ON | settings)

    def found(self, *kinds, **settings):
        return [e for e in self.answer(**settings)["reminders"] if not kinds or e["kind"] in kinds]

    def times(self, *kinds, **settings):
        return [(e["kind"], e["at"], e["count"]) for e in self.found(*kinds, **settings)]

    def test_open_daily_reminds_in_the_evening_and_before_the_battle(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        self.assertEqual(self.times("evening", "battle", "result"),
                         [("evening", "2026-12-07T21:00:00", 1),
                          ("battle", "2026-12-08T10:00:00", 1),    # today's battle: deadline Tue 12:00
                          ("result", "2026-12-08T12:05:00", 1)])   # then the app's request runs the auto battle
        self.assertEqual(self.found("battle")[0]["in"], 26 * 3600)   # seconds from now: the phone's clock may differ

    def test_evening_hour_and_switches(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        self.assertEqual(self.times("evening", remind_hour=19), [("evening", "2026-12-07T19:00:00", 1)])
        self.assertEqual(self.times(**{key: False for key, on in self.ALL_ON.items() if on is True}), [])

    def test_nothing_open_or_day_closed_means_no_evening(self):
        q = game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.times("evening"), [])
        game.close_day(self.db, UID, self.now)   # fought early: the open battle keeps its deadline, no twin
        self.assertEqual(self.times("battle"), [("battle", "2026-12-08T10:00:00", 1)])

    def test_future_times_and_the_last_minutes(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        self.later(hours=13, minutes=10)   # 21:10: still there, so the app's late alarm can check it
        self.assertEqual([(e["kind"], e["in"]) for e in self.found("evening")], [("evening", -600)])
        self.later(minutes=game.REMIND_LATE_MINUTES - 10)   # 21:15: too long ago
        self.assertEqual(self.times("evening"), [])

    def test_pause_day_has_no_evening_and_no_battle(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)   # Tuesday 8:00, paused: only Monday's battle is left
        self.assertEqual(self.times("battle", "evening", "morning"), [("battle", "2026-12-08T10:00:00", 1),
                                                                      ("morning", "2026-12-09T08:00:00", 1)])   # Wednesday

    def test_streak_at_risk_comes_with_the_evening(self):
        for title in ("Sports", "Read"):
            game.add_quest(self.db, UID, self.now, title, "daily", 2)
        self.assertEqual(self.found("evening")[0]["info"], {})   # no streak yet: nothing to lose
        game.set_player(self.db, UID, streak=3)
        self.assertEqual(self.found("evening")[0]["info"], {"streak": 3, "done": 0, "needed": 1})

    def test_daily_at_its_own_time_and_at_night(self):
        pills = game.add_quest(self.db, UID, self.now, "Pills", "daily", 2,
                               reminder={"remind_time": "02:00", "remind_on": True})   # before the day change: night
        game.add_quest(self.db, UID, self.now, "Walk", "daily", 2, reminder={"remind_time": "21:15", "remind_on": True})
        game.add_quest(self.db, UID, self.now, "Quiet", "daily", 2, reminder={"remind_time": "09:00"})   # switch off
        self.assertEqual([(e["day"], e["at"], e["titles"]) for e in self.found("daily")],
                         [("2026-12-07", "2026-12-07T21:15:00", ["Walk"]),
                          ("2026-12-07", "2026-12-08T02:00:00", ["Pills"])])   # still Monday's game day
        game.check_quest(self.db, UID, self.now, pills)   # done: no reminder
        self.assertEqual([e["titles"] for e in self.found("daily")], [["Walk"]])
        self.assertEqual(self.found("daily", remind_daily=False), [])

    def test_ids_and_until_for_the_buttons(self):
        """The app's buttons: "done" needs the quest id, "later" only until the reminder makes sense."""
        walk = game.add_quest(self.db, UID, self.now, "Walk", "daily", 2,
                              reminder={"remind_time": "21:15", "remind_on": True})
        daily = self.found("daily")[0]
        self.assertEqual((daily["ids"], daily["check"]), ([walk], walk))
        self.assertEqual(daily["until"], 20 * 3600)   # until the day change, Tuesday 4:00
        self.assertEqual(self.found("evening")[0]["ids"], [])   # about many quests: no id
        battle, result = self.found("battle")[0], self.found("result")[0]
        self.assertEqual(battle["until"], 28 * 3600)   # the deadline, Tuesday 12:00
        self.assertEqual(result["until"], 44 * 3600)   # the day after the battle's day, until Wednesday 4:00

    def test_only_one_quest_that_can_be_checked_gets_a_check(self):
        tax = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due=TOMORROW, reminder={"remind_before": 4})
        game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=TOMORROW, reminder={"remind_before": 2})
        self.assertEqual({e["at"]: e["check"] for e in self.found("due")},
                         {"2026-12-08T17:00:00": tax, "2026-12-08T19:00:00": None})   # a project: done by its tasks
        game.add_quest(self.db, UID, self.now, "Letter", "todo", 2, due=TOMORROW, reminder={"remind_before": 4})
        self.assertEqual([e["check"] for e in self.found("due") if e["count"] == 2], [None])   # two at once: open the app

    def test_notification_checks_off_only_on_its_day(self):
        walk = game.add_quest(self.db, UID, self.now, "Walk", "daily", 2)
        game.check_quest(self.db, UID, self.now, walk, True, "2026-12-07")
        game.check_quest(self.db, UID, self.now, walk, True, "2026-12-07")   # twice: still done, no toggle
        self.assertTrue(game.is_done(self.db, game.own_quest(self.db, UID, walk), "2026-12-07"))
        self.later(days=1)   # Tuesday: yesterday's notification may not check off today's daily
        with self.assertRaises(game.GameError) as e:
            game.check_quest(self.db, UID, self.now, walk, True, "2026-12-07")
        self.assertEqual(e.exception.key, "error.day_over")

    def test_deadline_hours_before_the_evening_hour(self):
        for title in ("Tax", "Letter"):
            game.add_quest(self.db, UID, self.now, title, "todo", 2, due=TOMORROW, reminder={"remind_before": 4})
        game.add_quest(self.db, UID, self.now, "Bill", "todo", 2, due=TOMORROW, reminder={"remind_before": 24})
        game.add_quest(self.db, UID, self.now, "Silent", "todo", 2, due=TOMORROW)   # no reminder chosen
        self.assertEqual([(e["at"], e["count"], sorted(e["titles"])) for e in self.found("due")],
                         [("2026-12-07T21:00:00", 1, ["Bill"]),             # a day before: Monday 21:00
                          ("2026-12-08T17:00:00", 2, ["Letter", "Tax"])])   # 4 hours before Tuesday 21:00
        self.assertEqual(self.found("due", remind_due=False), [])

    def test_a_deadline_moved_today_reminds_on_its_new_day(self):
        tax = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due=TOMORROW, reminder={"remind_before": 4})
        bill = game.add_quest(self.db, UID, self.now, "Bill", "todo", 2, due="2026-12-07", reminder={"remind_before": 4})
        game.edit_quest(self.db, UID, self.now, tax, "Tax", 2, due="2026-12-20")
        game.edit_quest(self.db, UID, self.now, bill, "Bill", 2, due="2026-12-20")   # tonight it still attacks
        self.assertEqual([(e["at"], e["titles"]) for e in self.found("due")], [("2026-12-07T17:00:00", ["Bill"])])

    def test_milestone_with_tasks_missing(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-13", milestones=3,
                             reminder={"remind_before": 24})
        quiet = game.add_quest(self.db, UID, self.now, "Garden", "project", 2, due="2026-12-13", milestones=3)
        for i in range(3):   # checks Wed (1 of 3), Fri (2), Sun (3)
            game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid)
            game.add_quest(self.db, UID, self.now, f"Bed {i}", "todo", 2, project_id=quiet)
        self.later(days=1)   # Tuesday: Wednesday's check is a day away
        self.assertEqual([(e["day"], e["at"], e["count"], e["titles"]) for e in self.found("milestone")],
                         [("2026-12-09", "2026-12-08T21:00:00", 1, ["Move"])])
        self.assertEqual(self.found("milestone", remind_due=False), [])

    def test_project_reminds_less_early_than_its_shortest_section(self):
        def limit(milestones, due="2026-12-13"):   # from Monday the 7th: 6 days
            pid = game.add_quest(self.db, UID, self.now, "P", "project", 2, due=due, milestones=milestones)
            return game.remind_before_max(self.db, self.db.execute("SELECT * FROM quests WHERE id = ?", (pid,)).fetchone())
        # one section of 6 days: 3 days at most; three of 2 days: 1 day; six of 1 day: 4 hours
        self.assertEqual([limit(1), limit(3), limit(6)], [72, 24, 4])
        self.assertEqual(limit(1, due="2026-12-21"), 168)   # two weeks: a week at most
        self.assertEqual(limit(1, due="2026-12-07"), 4)     # due today: like one day
        self.assertEqual(limit(12, due="2026-12-09"), 4)    # 12 wanted, 2 fit: a day each
        # A week was picked, but the sections are 2 days: it reminds 1 day early, never before the check before
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-13", milestones=3,
                             reminder={"remind_before": 168})
        for i in range(3):   # a third of them is due Wednesday
            game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid)
        self.later(days=1)
        self.assertEqual([(e["day"], e["at"]) for e in self.found("milestone")], [("2026-12-09", "2026-12-08T21:00:00")])

    def test_overdue_project_after_quiet_days(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=TOMORROW)
        for i in range(2):
            game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid)
        self.later(days=3, hours=1)   # Thursday 9:00: 3 quiet days after the deadline are Friday
        self.assertEqual(self.times("overdue"), [("overdue", "2026-12-11T08:00:00", 1)])
        task = self.db.execute("SELECT id FROM quests WHERE project_id = ?", (pid,)).fetchone()["id"]
        game.check_quest(self.db, UID, self.now, task)   # worked on today: quiet again from Thursday
        self.assertEqual(self.times("overdue"), [])

    def test_week_goal_only_when_every_day_left_is_needed(self):
        h = game.add_quest(self.db, UID, self.now, "Read", "habit", 2, week_goal=3)   # counts from 2026-12-14
        self.later(days=10, hours=1)   # Thursday 2026-12-17 9:00: Friday is 2 days before Sunday
        self.assertEqual(self.times("week_goal"), [("week_goal", "2026-12-18T16:00:00", 1)])   # 3 missing, 3 left
        game.tap_habit(self.db, UID, self.now, h)
        self.assertEqual(self.times("week_goal"), [])   # 2 missing, 3 days left: no hurry yet

    def test_week_review_on_the_first_morning(self):
        """The finished week, on the new week's first day at the morning hour. The game starts on Monday 2026-12-07."""
        q = game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        for _ in range(3):   # Monday to Wednesday done, then two weeks with nothing
            game.check_quest(self.db, UID, self.now, q)
            self.later(days=1)
        self.later(days=3)   # Sunday 2026-12-13 8:00: planned for tomorrow, today counts as it stands
        review = self.found("review")
        self.assertEqual([(e["day"], e["at"]) for e in review], [("2026-12-14", "2026-12-14T08:00:00")])
        self.assertEqual((review[0]["info"]["rate"], review[0]["info"]["quests"]), (43, 3))   # 3 of 7
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.found("review")[0]["info"]["rate"], 57)
        self.assertEqual(self.times("review", remind_morning_hour=10), [("review", "2026-12-14T10:00:00", 1)])
        with patch.object(game.widget.Reminders, "review") as review:   # switched off: not even worked out
            self.assertEqual(self.found("review", remind_review=False), [])
        review.assert_not_called()
        self.later(days=1)   # Monday 8:00: Sunday is settled, its battle still open
        self.assertIsNotNone(game.open_battle(self.db, UID))
        info = self.found("review")[0]["info"]
        self.assertEqual(set(info), {"rate", "rate_before", "quests", "bosses", "streak", "boss"})
        self.assertEqual((info["rate"], info["rate_before"], info["quests"]), (57, None, 4))   # no week before it
        self.later(days=1)
        self.assertEqual(self.found("review"), [])   # Tuesday: over
        self.later(days=6)   # Monday 2026-12-21
        info = self.found("review")[0]["info"]
        self.assertEqual((info["rate"], info["rate_before"], info["quests"]), (0, 57, 0))

    def test_week_review_counts_bosses_and_follows_the_week_start(self):
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'nora', 'x')", (UID,))   # keeps the week start
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        for time in ("2026-12-07T03:00", "2026-12-07T09:00", "2026-12-13T12:00", "2026-12-14T03:00", "2026-12-14T05:00"):
            self.db.execute("INSERT INTO events (user_id, time, key, params) VALUES (?, ?, 'event.boss_defeated', '{}')", (UID, time))
        game.set_week_start(self.db, UID, self.now, 6)   # from Monday the 14th on, a bridge week until Saturday
        self.later(days=7)
        self.assertEqual(self.found("review")[0]["info"]["bosses"], 3)   # the day changes at 4:00
        self.later(days=6)   # Sunday 2026-12-20
        self.assertEqual([e["day"] for e in self.found("review")], ["2026-12-20"])

    def test_no_week_review_without_a_settled_day_or_on_a_pause_day(self):
        self.later(days=7)
        self.assertEqual(self.found("review"), [])   # nothing was due all week
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        self.later(days=6)
        self.assertEqual(len(self.found("review")), 1)
        game.set_pause(self.db, UID, self.now, "2026-12-21")
        self.assertEqual(self.found("review"), [])

    def test_hp_low_and_morning_overview(self):
        # Nothing waits today (no quest, no battle open): no overview. Tomorrow's battle of today does.
        self.assertEqual([e["at"] for e in self.found("morning")], ["2026-12-08T08:00:00"])
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due=TOMORROW)
        self.assertEqual(self.found("hp"), [])
        game.set_player(self.db, UID, hp=20)
        self.later(minutes=game.REMIND_LATE_MINUTES + 1)   # today's 8:00 is over: only tomorrow's
        self.assertEqual([(e["at"], e["info"]) for e in self.found("hp")],
                         [("2026-12-08T08:00:00", {"hp": 20, "hp_max": game.HP_MAX})])
        morning = self.found("morning")
        self.assertEqual([(e["at"], e["count"], e["info"]) for e in morning],
                         [("2026-12-08T08:00:00", 2, {"deadlines": 1, "battle": True})])
        self.assertEqual(self.times("morning", remind_morning_hour=10)[0][1], "2026-12-07T10:00:00")

    def test_auto_battle_result_and_lasting_count(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        sticky = self.answer()["sticky"]
        self.assertEqual(sticky["count"], 1)
        self.assertEqual(sticky["until"], 20 * 3600)   # Monday 8:00 until the day change Tuesday 4:00
        self.assertEqual(sticky["day"], "2026-12-07")   # the window checks off on this day only
        self.assertFalse(sticky["promote"])   # the app learns the account's switch here, also in the background
        self.assertTrue(self.answer(remind_promote=True)["sticky"]["promote"])
        self.assertIsNone(self.answer()["last_auto_battle"])
        self.later(days=1, hours=5)   # Tuesday 13:00: Monday's battle ran on its own
        last = self.answer()["last_auto_battle"]
        self.assertEqual((last["day"], last["hp_max"]), ("2026-12-07", game.HP_MAX))
        self.assertIn(last["result"], ("victory", "death", "normal"))
        self.assertIsNone(self.answer(remind_result=False, remind_sticky=False)["last_auto_battle"])
        self.assertIsNone(self.answer(remind_sticky=False)["sticky"])

    def test_battle_report(self):
        """The numbers of the newest auto battle, frozen with it. Monday's battle runs on Tuesday at 12:00."""
        def boss_hp(hp):   # Monday's boss, with this much HP left before the battle
            self.db.execute("UPDATE bosses SET hp = ? WHERE status = 'active'", (hp,))
        report = lambda: self.answer()["last_auto_battle"]["report"]
        done, missed = (game.add_quest(self.db, UID, self.now, t, "daily", 2) for t in ("Sports", "Read"))
        game.check_quest(self.db, UID, self.now, done)
        game.active_boss(self.db, UID, "2026-12-07", self.now)
        boss_hp(1000)
        self.db.execute("UPDATE bosses SET hp_max = 1000")
        self.later(days=1, hours=5)
        r = report()
        self.assertEqual((r["defeated"], r["boss_hp_max"], r["xp"], r["gold"], r["items"], r["level"], r["death"]),
                         (False, 1000, 0, 0, 0, None, None))
        self.assertGreater(r["dealt"], 0)
        self.assertEqual(r["boss_hp"], 1000 - r["dealt"])
        self.assertEqual((r["hp"], r["taken"] > 0), (game.HP_MAX - r["taken"], True))
        self.assertIn(r["boss"], items.BOSSES)
        game.set_player(self.db, UID, hp=5)
        self.assertEqual(report(), r)   # the hero changed, the report does not
        # Wednesday 13:00: the boss had 1 HP left, and the win brings a level
        game.check_quest(self.db, UID, self.now, done)
        boss_hp(1)
        level = self.p()["level"]
        game.set_player(self.db, UID, xp=game.xp_needed(level) - 1)
        self.later(days=1)
        r = report()
        self.assertEqual((r["defeated"], r["boss_hp"], r["level"], r["death"]), (True, 0, level + 1, None))
        self.assertEqual((r["xp"], r["gold"]), (game.BOSS_WIN_XP, game.BOSS_WIN_GOLD))
        self.assertGreaterEqual(r["items"], 2)   # one from the boss, one for the new highest level
        # Thursday 13:00: nothing done, 1 HP left
        level = self.p()["level"]
        game.set_player(self.db, UID, hp=1, gold=100)
        self.later(days=1)
        r = report()
        self.assertEqual((r["defeated"], r["death"]), (False, {"level_before": level, "level": level - 1, "gold_lost": 50}))

    def test_battle_report_needs_the_whole_battle(self):
        """Turns fought by hand count too; a battle begun by an older version has no sums, so no report."""
        for i in range(3):
            game.add_quest(self.db, UID, self.now, f"Quest {i}", "daily", 2)
        self.later(days=1)
        first = game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        taken = sum(m["damage"] for m in first["messages"] if m["who"] == "boss")
        self.assertGreater(taken, 0)
        self.later(hours=5)
        self.assertGreater(self.answer()["last_auto_battle"]["report"]["taken"], taken)
        self.later(hours=19)   # Wednesday 8:00: Tuesday's battle, begun by a version without sums
        game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.db.execute("UPDATE battles SET state = json_remove(state, '$.dealt', '$.taken') WHERE status = 'open'")
        self.later(hours=5)
        last = self.answer()["last_auto_battle"]
        self.assertEqual((last["day"], last["report"]), ("2026-12-08", None))

    def sticky_rows(self):
        return [(e["title"], e["group"]) for e in self.answer()["sticky"]["items"]]

    def test_right_now_groups(self):
        """Monday 8:00: one group each, in the order of rank. The time counts without "notify" too."""
        # Made at 6:00: a daily for a time already over would only count from tomorrow
        pills = game.add_quest(self.db, UID, self.now - timedelta(hours=2), "Pills", "daily", 2, reminder={"remind_time": "07:00"})
        game.add_quest(self.db, UID, self.now, "Walk", "daily", 2, reminder={"remind_time": "09:30", "remind_on": True})
        late = game.add_quest(self.db, UID, self.now, "Late", "daily", 2, reminder={"remind_time": "21:15"})
        game.add_quest(self.db, UID, self.now, "Stretch", "daily", 1)
        game.add_quest(self.db, UID, self.now, "Water", "daily", 3)
        game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-07")
        game.add_quest(self.db, UID, self.now, "Someday", "todo", 2)   # no deadline: never pressing
        game.add_quest(self.db, UID, self.now, "Read", "habit", 2)      # never due
        sticky = self.answer()["sticky"]
        self.assertEqual(self.sticky_rows(), [("Pills", "overdue"), ("Walk", "time"), ("Tax", "due"),
                                              ("Water", "anytime"), ("Stretch", "anytime")])   # free places: both
        first = sticky["items"][0]
        self.assertEqual((first["in"], first["check"], first["reason"]), (-3600, pills, "time"))   # "since 7:00"
        self.assertEqual((sticky["count"], sticky["more"]), (6, 1))   # Late comes later: only counted …
        self.assertEqual((sticky["next"]["id"], sticky["next"]["in"]), (late, 13 * 3600 + 15 * 60))   # … and named
        self.assertIsNone(sticky["done"])

    def test_right_now_common_pot(self):
        """Places a group leaves free go to the others by rank: never more than STICKY_MAX."""
        for i in range(12):
            game.add_quest(self.db, UID, self.now, f"Daily {i}", "daily", 2)
        for i in range(3):
            game.add_quest(self.db, UID, self.now, f"Todo {i}", "todo", 2, due="2026-12-07")
        sticky = self.answer()["sticky"]
        groups = [g for _, g in self.sticky_rows()]
        self.assertEqual((groups.count("due"), groups.count("anytime")), (3, 6))   # 2 + 1, then the pot: 1 + 5
        self.assertEqual((len(groups), sticky["more"]), (game.STICKY_MAX, 15 - game.STICKY_MAX))
        self.assertIsNone(self.answer()["home"])   # the widget's list only when the app asks for it

    def test_right_now_home_widget(self):
        """The home screen widget: a longer list in the same order, also with the notification off."""
        for i in range(25):
            game.add_quest(self.db, UID, self.now, f"Daily {i}", "daily", 2)
        home = game.reminders(self.db, UID, self.now, self.ALL_ON | {"remind_sticky": False}, home=True)["home"]
        self.assertEqual((len(home["items"]), home["more"]), (game.STICKY_HOME_MAX, 25 - game.STICKY_HOME_MAX))
        self.assertEqual([e["title"] for e in home["items"][:game.STICKY_MAX]], [t for t, _ in self.sticky_rows()])

    def test_projects_widget(self):
        """The widget "project": only when asked; open projects in the page's order, each with its timeline."""
        self.assertNotIn("projects", self.answer())
        today = game.today_of(self.db, UID, self.now).isoformat()
        due = game.day_plus(today, 10)
        site = game.add_quest(self.db, UID, self.now, "Site", "project", 1, due=due, milestones=2)
        tasks = [game.add_quest(self.db, UID, self.now, f"Page {i}", "todo", 2, project_id=site) for i in range(4)]
        attic = game.add_quest(self.db, UID, self.now, "Attic", "project", 3)
        done = game.add_quest(self.db, UID, self.now, "Done", "project", 3)
        for task in (tasks[0], game.add_quest(self.db, UID, self.now, "All", "todo", 1, project_id=done)):
            game.check_quest(self.db, UID, self.now, task)
        for task in tasks[1:3]:
            game.set_working(self.db, UID, self.now, task, True)

        def shown(**view):
            return game.reminders(self.db, UID, self.now, {"lists": {"project": view}} if view else {}, projects=True)["projects"]
        first, second = shown()
        self.assertEqual(first, {"id": attic, "title": "Attic", "done": 0, "total": 0, "start": today, "deadline": None, "days_left": None,
                                 "plan": None, "behind_days": 0, "asked": 0, "checks": [], "follows": [], "working": None})
        self.assertEqual(second, {"id": site, "title": "Site", "done": 1, "total": 4, "start": today, "deadline": due, "days_left": 10,
                                  "plan": "ahead", "behind_days": 0, "asked": 0, "follows": [], "working": {"id": tasks[2], "title": "Page 2"},
                                  "checks": [{"day": game.day_plus(today, 5), "result": "open", "need": 2, "missing": 0},
                                             {"day": due, "result": "open", "need": 4, "missing": 0}]})
        self.later(days=8)   # day 8 of 10: the third of four tasks still has until tonight, so two are asked for
        self.assertEqual([(p["asked"], p["done"], p["plan"]) for p in shown()], [(0, 0, None), (2, 1, "behind")])
        self.assertEqual([p["title"] for p in shown(sort="weight", rev=True)], ["Site", "Attic"])
        self.assertEqual([p["title"] for p in shown(sort="title", rev=False)], ["Attic", "Site"])
        self.db.execute("UPDATE quests SET title = 'Ätna' WHERE id = ?", (attic,))   # sorted like an A, as on the page
        self.assertEqual([p["title"] for p in shown(sort="title", rev=False)], ["Ätna", "Site"])
        self.db.execute("UPDATE quests SET title = 'Attic' WHERE id = ?", (attic,))
        self.assertEqual([p["title"] for p in shown(sort="created", rev=False)], ["Site", "Attic"])
        for rev in (False, True):   # without a date it comes last either way
            self.assertEqual([p["title"] for p in shown(sort="urgency", rev=rev)], ["Site", "Attic"])

    def test_a_project_names_the_finished_parts_before_it(self):
        """The widget's project is finished: the widget moves on to the part whose "follows" names it."""
        parts = [game.add_quest(self.db, UID, self.now, f"Part {n}", "project", 1) for n in range(4)]
        for part, before in zip(parts[1:], parts):
            self.db.execute("UPDATE quests SET follows_id = ? WHERE id = ?", (before, part))
        self.db.execute("UPDATE quests SET done_day = '2026-12-06', deleted_from = '2026-12-07' WHERE id IN (?, ?)", parts[:2])

        def follows():
            return {p["id"]: p["follows"] for p in game.reminders(self.db, UID, self.now, {}, projects=True)["projects"]}
        self.assertEqual(follows(), {parts[2]: [parts[1], parts[0]], parts[3]: [parts[1], parts[0]]})   # part 2 still runs

    def streak_card(self):
        return game.reminders(self.db, UID, self.now, {}, streak=True)["streak"]

    def streak(self):
        return tuple(self.streak_card()[key] for key in ("days", "done", "needed", "met", "counted"))

    def test_streak_tile(self):
        """The tile "streak": only when asked. days, done, needed, met, counted: the app shows days + 1 if met and not counted."""
        self.assertNotIn("streak", self.answer())
        self.assertEqual(self.streak(), (0, 0, 0, False, False))   # nothing due
        quests = [game.add_quest(self.db, UID, self.now, f"Daily {i}", "daily", 2) for i in range(4)]
        game.set_player(self.db, UID, streak=3)
        game.check_quest(self.db, UID, self.now, quests[0])
        self.assertEqual(self.streak(), (3, 1, 2, False, False))
        game.check_quest(self.db, UID, self.now, quests[1])
        self.assertEqual(self.streak(), (3, 2, 2, True, False))
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.streak(), (3, 2, 2, True, False))   # the battle decides, and it waits
        with patch.object(game.rng, "random", lambda: 0.99):
            result = self.click_through_battle()
        self.assertNotEqual(result["result"], "death")
        self.assertEqual(self.streak(), (4, 2, 2, True, True))    # fought early: never twice
        self.later(days=1)
        self.assertEqual(self.streak(), (4, 0, 2, False, False))

    def test_streak_tile_after_a_win_or_a_death(self):
        """A win counts below the share, dying doesn't count above it."""
        for i in range(4):
            game.add_quest(self.db, UID, self.now, f"Daily {i}", "daily", 2)
        for result, share, met in (("victory", 0, True), ("survived", 0, False), ("death", 4, False)):
            self.db.execute("INSERT OR REPLACE INTO battles (user_id, day, status, deadline, plan, state) VALUES (?, '2026-12-07', 'done', '', '{}', ?)",
                            (UID, json.dumps({"result": result})))
            for q in game.visible_quests(self.db, UID, "2026-12-07")[:share]:
                game.check_quest(self.db, UID, self.now, q["id"])
            self.assertEqual(self.streak()[3:], (met, True), result)

    def test_streak_tile_after_closing_the_day(self):
        """What was stored at "close day" decides, a to-do ticked or taken back after it changes nothing."""
        for before, met in ((False, False), (True, True)):
            todo = game.add_quest(self.db, UID, self.now, "Taxes", "todo", 2)
            game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
            game.set_player(self.db, UID, streak=3, hp=game.HP_MAX)   # neither a win nor a death decides
            game.check_quest(self.db, UID, self.now, todo, before)
            game.close_day(self.db, UID, self.now)
            card = self.streak()
            self.assertEqual((card[0], card[3:]), (3, (met, False)))
            game.check_quest(self.db, UID, self.now, todo, not before)
            self.assertEqual(self.streak(), card)
            with patch.object(game.rng, "random", lambda: 0.99):
                self.assertEqual(self.click_through_battle(quality=0)["result"], "normal")
            self.assertEqual((self.streak()[0], self.streak()[3:]), (4 if met else 0, (met, True)))
            self.db.execute("DELETE FROM quests")
            self.later(days=1)

    def test_streak_tile_says_when_nothing_can_be_filled_any_more(self):
        """closed: only between "close day" and the end of the battle. The app showed "1 quest missing" there."""
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        self.assertIs(self.streak_card()["closed"], False)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.streak_card(), {"days": 0, "done": 0, "needed": 1, "met": False, "counted": False, "closed": True})
        self.click_through_battle()
        self.assertIs(self.streak_card()["closed"], False)
        self.later(days=1)   # a new day, yesterday's battle over
        self.assertIs(self.streak_card()["closed"], False)

    def test_streak_tile_closed_with_nothing_due(self):
        """No battle comes from such a day, so a tick after closing it adds nothing."""
        game.close_day(self.db, UID, self.now)
        game.check_quest(self.db, UID, self.now, game.add_quest(self.db, UID, self.now, "Taxes", "todo", 2))
        self.assertEqual(self.streak(), (0, 0, 0, False, True))
        self.assertIs(self.streak_card()["closed"], False)   # no battle waits
        done = self.answer()["sticky"]["done"]
        self.assertEqual((done["quests"], done["of"], done["streak"]), (1, 1, 0))

    def test_streak_tile_without_a_battle(self):
        """On the trial day and on a pause day nothing is added to the streak, so the app must not add it either."""
        q = game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.check_quest(self.db, UID, self.now, q)
        self.db.execute("UPDATE player SET trial_day = '2026-12-07'")
        self.assertEqual(self.streak(), (0, 1, 1, True, True))
        self.assertEqual(self.answer()["sticky"]["done"]["streak"], 0)
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)
        self.assertEqual((self.streak()[0], self.streak()[4]), (0, True))

    def test_habits_widget(self):
        """The widget "habits": only when asked; good habits first, then by weight; this week's count."""
        self.assertNotIn("habits", self.answer())
        smoke = game.add_quest(self.db, UID, self.now, "Smoke", "habit", 3, bad=True)
        self.db.execute("UPDATE quests SET week_goal = 5 WHERE id = ?", (smoke,))   # a new limit waits for next week
        read = game.add_quest(self.db, UID, self.now, "Read", "habit", 1)
        walk = game.add_quest(self.db, UID, self.now, "Walk", "habit", 2)
        game.tap_habit(self.db, UID, self.now, walk)
        game.tap_habit(self.db, UID, self.now, walk)
        game.tap_habit(self.db, UID, self.now, smoke)
        habits = game.reminders(self.db, UID, self.now, {}, habits=True)["habits"]
        self.assertFalse(habits["closed"])
        self.assertEqual([(h["id"], h["bad"], h["taps"], h["week"]) for h in habits["items"]],
                         [(walk, False, 2, 1), (read, False, 0, 0), (smoke, True, 1, 1)])   # days for good, taps for bad
        self.assertEqual(habits["items"][2]["goal"], 5)
        game.close_day(self.db, UID, self.now)
        self.assertTrue(game.reminders(self.db, UID, self.now, {}, habits=True)["habits"]["closed"])

    def test_today_is_always_there(self):
        today = game.reminders(self.db, UID, self.now, {})["today"]   # every switch off
        self.assertEqual(today, {"day": "2026-12-07", "until": 20 * 3600})   # Monday 8:00, day change 4:00

    def test_hero_widget(self):
        """The widget "hero": only when asked, egg (no pet) first, gold debt stays negative, a sad pet."""
        self.assertIsNone(self.answer()["hero"])
        game.set_player(self.db, UID, level=3, gold=-7, hp=20)
        hero = game.reminders(self.db, UID, self.now, self.ALL_ON, hero=True)["hero"]
        self.assertEqual(hero, {"level": 3, "xp": 0, "xp_needed": game.xp_needed(3), "hp": 20,
                                "hp_max": game.HP_MAX, "gold": -7, "egg": False, "pet": None})
        self.db.execute("INSERT INTO pet (user_id, species, name, sad_until) VALUES (?, 'fox', 'Fuchsi', '2099-01-01')", (UID,))
        pet = game.reminders(self.db, UID, self.now, self.ALL_ON, hero=True)["hero"]["pet"]
        self.assertEqual(pet, {"species": "fox", "age": "grown", "name": "Fuchsi", "level": 1, "sad": True, "mood": None, "until": None,
                               "care": 50, "food": 0, "feed": "care", "feed_care": 75, "birthday": False, "wish": None})   # lonely and overjoyed: test_lonely.py

    def test_boss_widget(self):
        """The widget "boss & encounter": only when asked; open quests threaten, a closed day or a pause day
        doesn't, and then there is no battle to wait for. Nobody after a win: test_battle.py."""
        self.assertIsNone(self.answer()["boss"])
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.add_quest(self.db, UID, self.now, "Read", "daily", 1)
        boss = game.reminders(self.db, UID, self.now, {}, boss=True)["boss"]
        b = self.db.execute("SELECT * FROM bosses WHERE user_id = ? AND status = 'active'", (UID,)).fetchone()
        self.assertEqual(boss, {"key": b["key"], "hp": b["hp"], "hp_max": b["hp_max"], "threatened_hits": 2,
                                "battle_until": 20 * 3600, "paused": False, "days_left": 7})   # Monday 8:00, the battle at the day change 4:00
        game.close_day(self.db, UID, self.now)
        boss = game.reminders(self.db, UID, self.now, {}, boss=True)["boss"]
        self.assertEqual((boss["threatened_hits"], boss["battle_until"], boss["paused"]), (0, None, False))
        self.later(days=1)   # Tuesday: the quests are open again, then paused
        self.assertEqual(game.reminders(self.db, UID, self.now, {}, boss=True)["boss"]["threatened_hits"], 2)
        self.assertFalse(game.reminders(self.db, UID, self.now, {})["paused"])
        game.set_pause(self.db, UID, self.now, "2026-12-08")
        self.assertTrue(game.reminders(self.db, UID, self.now, {})["paused"])   # also without the boss widget
        boss = game.reminders(self.db, UID, self.now, {}, boss=True)["boss"]
        self.assertEqual((boss["threatened_hits"], boss["battle_until"], boss["paused"]), (0, None, True))

    def test_boss_speech_counts_like_the_widget(self):
        """The quest page's boss speech and the app's boss widget count the same: a to-do due today attacks too."""
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.add_quest(self.db, UID, self.now, "Taxes", "todo", 2, due="2026-12-07")
        threat = game.state(self.db, UID, self.now)["boss_threat"]
        widget = game.reminders(self.db, UID, self.now, {}, boss=True)["boss"]
        self.assertEqual(threat, {"open": 2, "due": 2})
        self.assertEqual(widget["threatened_hits"], 2)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(game.state(self.db, UID, self.now)["boss_threat"], {"open": 0, "due": 0})

    def test_home_assistant_sees_encounter_calendar_and_goal(self):
        """Home Assistant gets the same three things as the app: the waiting traveller, today's calendar, the goal."""
        ha = game.ha_status(self.db, UID, self.now)
        self.assertEqual((ha["encounter"], ha["goal"]), (None, None))
        self.assertEqual(ha["calendar"], {"moon": None, "events": [], "season": "winter"})   # a Monday in December
        game.summon(self.db, UID, self.now, "bard")
        game.add_reward(self.db, UID, "Cake", 50)
        game.set_goal(self.db, UID, 1)
        ha = game.ha_status(self.db, UID, self.now)
        self.assertEqual(ha["encounter"], "bard")
        self.assertEqual((ha["goal"]["title"], ha["goal"]["cost"]), ("Cake", 50))

    def test_right_now_overdue_and_milestone(self):
        old = game.add_quest(self.db, UID, self.now, "Old", "todo", 2, due="2026-12-07")
        game.add_quest(self.db, UID, self.now, "Pills", "daily", 2, reminder={"remind_time": "07:00"})
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-13", milestones=3)
        for i in range(3):   # a third of the tasks is due Wednesday: the project presses then
            game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid)
        self.later(days=2)   # Wednesday 8:00
        items = self.answer()["sticky"]["items"]
        self.assertEqual([(e["title"], e["group"], e["days"]) for e in items],
                         [("Pills", "overdue", None), ("Old", "overdue", 2), ("Move", "due", None)])
        self.assertEqual([(e["id"], e["reason"], e["check"]) for e in items[1:]],
                         [(old, "deadline", old), (pid, "milestone", None)])   # a project is done by its tasks
        self.assertEqual(self.answer()["sticky"]["count"], 3)   # the project's tasks are not listed of their own

    def test_right_now_all_done(self):
        sports = game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        note = game.add_quest(self.db, UID, self.now, "Note", "todo", 2)
        read = game.add_quest(self.db, UID, self.now, "Read", "habit", 1)
        for q in (sports, note):
            game.check_quest(self.db, UID, self.now, q)
        for _ in range(2):
            game.tap_habit(self.db, UID, self.now, read)
        two, one = game.pay(self.db, UID, "2026-12-07", 2), game.pay(self.db, UID, "2026-12-07", 1)
        sticky = self.answer()["sticky"]
        self.assertEqual((sticky["count"], sticky["items"], sticky["battle"]), (0, [], None))
        self.assertEqual(sticky["done"], {"quests": 2, "of": 2, "xp": 2 * two[0] + 2 * one[0],
                                          "gold": 2 * two[1] + 2 * one[1], "taps": 2, "streak": 1,
                                          "perfect": True, "boss": None, "closed": False})
        game.close_day(self.db, UID, self.now)   # now the battle waits until Tuesday 12:00
        sticky = self.answer()["sticky"]
        self.assertEqual((sticky["done"]["closed"], sticky["done"]["streak"]), (True, 1))
        self.assertEqual(sticky["battle"], {"day": "2026-12-07", "until": 28 * 3600})

    def test_right_now_closed_with_quests_left_and_pause(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.close_day(self.db, UID, self.now)
        done = self.answer()["sticky"]["done"]
        self.assertEqual((done["quests"], done["of"], done["perfect"], done["closed"]), (0, 1, False, True))
        self.assertFalse(self.answer()["sticky"]["pause"])
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)   # a pause day: nothing to do, nothing to celebrate, and the app says why
        sticky = self.answer()["sticky"]
        self.assertEqual((sticky["items"], sticky["done"], sticky["pause"]), ([], None, True))

    def test_right_now_after_pausing_today_says_pause(self):
        """Pausing today closes the day, but the list says "paused", not "closed": also on the home widget."""
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2)
        game.set_pauses(self.db, UID, self.now, game.today_of(self.db, UID, self.now).isoformat())
        answer = game.reminders(self.db, UID, self.now, self.ALL_ON, home=True)
        for list_ in (answer["sticky"], answer["home"]):
            self.assertEqual((list_["count"], list_["done"], list_["pause"]), (0, None, True))
