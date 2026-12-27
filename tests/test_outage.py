"""Tests for outage days: gaps in the server's heartbeat, clocks that jump, days the admin marks afterwards."""
import json
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock

from game_base import Basics, UID, database, game

import accounts
import outages


class OutageBasics(Basics):
    """An account of its own on UTC, whose clock is self.now. Monday, 2026-12-07, 8:00."""

    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password, timezone) VALUES (1, 'Anna', '', 'UTC')")
        clock = mock.patch.object(accounts, "clock", lambda zone: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.daily = game.add_quest(self.db, UID, self.now, "Water", "daily", 2)
        self.beat()

    def beat(self):
        outages.beat(self.db, self.now.replace(tzinfo=timezone.utc).timestamp())

    def on(self, text):
        """The server runs all the time until then."""
        until = datetime.fromisoformat(text)
        while self.now < until:
            self.now = min(until, self.now + timedelta(minutes=10))
            self.beat()

    def off(self, text):
        """The server is off until then. The next request comes right after its start."""
        self.now = datetime.fromisoformat(text)
        self.beat()
        game.settle(self.db, UID, self.now)

    def visit(self):
        self.beat()
        game.settle(self.db, UID, self.now)

    def outage(self):
        return [r["day"][8:] for r in self.db.execute("SELECT day FROM pauses WHERE user_id = 1 AND outage > 0 ORDER BY day")]

    def battles(self):
        return {b["day"][8:]: b for b in self.db.execute("SELECT * FROM battles WHERE user_id = 1 ORDER BY day")}

    def streak(self, quest):
        return self.db.execute("SELECT streak FROM quests WHERE id = ?", (quest,)).fetchone()["streak"]

    def keys(self):
        return [r["key"] for r in self.db.execute("SELECT key FROM events WHERE user_id = 1 ORDER BY id")]


class TestGaps(OutageBasics):
    def test_the_days_without_a_server_cost_nothing(self):
        self.on("2026-12-07T20:00")
        game.check_quest(self.db, UID, self.now, self.daily)
        before = dict(self.p())
        self.off("2026-12-11T09:00")
        self.assertEqual(self.outage(), ["08", "09", "10"])   # Monday lacked 8 hours, Friday 5
        self.assertEqual({k: self.p()[k] for k in ("hp", "level", "xp", "gold")}, {k: before[k] for k in ("hp", "level", "xp", "gold")})
        self.assertEqual(self.streak(self.daily), 1)
        self.assertEqual(game.outage_news(self.db, UID), {"days": ["2026-12-08", "2026-12-09", "2026-12-10"]})
        self.assertEqual(self.keys().count("event.outage_days"), 1)

    def test_mondays_battle_can_be_fought_until_the_day_after_the_return(self):
        self.on("2026-12-07T20:00")
        self.off("2026-12-11T09:00")
        battle = self.battles()["07"]
        self.assertEqual((battle["status"], battle["deadline"]), ("open", "2026-12-12T12:00:00"))
        self.on("2026-12-12T11:50")
        self.visit()
        self.assertEqual(self.battles()["07"]["status"], "open")
        self.on("2026-12-12T12:00")
        self.visit()
        self.assertEqual(self.battles()["07"]["status"], "done")

    def test_a_battle_that_waited_already_gets_the_same_deadline(self):
        self.on("2026-12-08T05:00")
        self.visit()
        self.assertEqual(self.battles()["07"]["deadline"], "2026-12-08T12:00:00")
        self.off("2026-12-10T10:00")
        self.assertEqual((self.battles()["07"]["status"], self.battles()["07"]["deadline"]), ("open", "2026-12-11T12:00:00"))

    def test_under_twelve_hours_it_is_a_normal_day(self):
        self.on("2026-12-08T08:00")
        self.off("2026-12-08T19:00")
        self.assertEqual(self.outage(), [])
        self.on("2026-12-08T20:00")
        self.off("2026-12-08T21:10")   # with this hour it is 12 in all
        self.assertEqual(self.outage(), ["08"])

    def test_a_restart_is_no_gap(self):
        for _ in range(100):
            self.now += timedelta(minutes=14)
            self.beat()
        self.assertEqual(self.db.execute("SELECT count(*) FROM outages").fetchone()[0], 0)

    def test_every_account_by_its_own_day(self):
        self.db.execute("INSERT INTO accounts (id, name, password, timezone) VALUES (2, 'Ben', '', 'Pacific/Auckland')")   # 13 hours ahead
        game.settle(self.db, 2, self.now + timedelta(hours=13))
        self.on("2026-12-08T04:00")
        self.off("2026-12-08T17:00")
        self.assertEqual(self.outage(), ["08"])
        # There it was 17:00 on Tuesday until 6:00 on Wednesday: 11 hours of Tuesday
        self.assertEqual(self.db.execute("SELECT count(*) FROM pauses WHERE user_id = 2").fetchone()[0], 0)

    def test_a_day_closed_before_stays_played(self):
        self.on("2026-12-08T09:00")
        self.visit()
        game.close_day(self.db, UID, self.now)
        self.off("2026-12-09T09:00")
        self.assertEqual(self.outage(), [])
        self.assertEqual(self.battles()["08"]["deadline"], "2026-12-09T12:00:00")

    def test_switched_off_nothing_is_protected(self):
        outages.set_protected(self.db, False)
        self.on("2026-12-07T20:00")
        self.off("2026-12-10T09:00")
        self.assertEqual((self.outage(), sorted(self.battles())), ([], ["07", "08", "09"]))
        outages.set_protected(self.db, True)
        self.off("2026-12-13T09:00")
        self.assertEqual(self.outage(), ["10", "11", "12"])

    def test_a_week_that_ends_without_a_server(self):
        """Two of three days done by Saturday, Sunday was still to come: nothing is missed."""
        habit = game.add_quest(self.db, UID, self.now, "Run", "habit", 2)
        self.db.execute("UPDATE quests SET streak = 4, week_goal = 3 WHERE id = ?", (habit,))
        for day in ("08", "09"):
            self.on(f"2026-12-{day}T10:00")
            self.visit()
            game.tap_habit(self.db, UID, self.now, habit)
        self.on("2026-12-13T03:00")
        self.visit()
        self.off("2026-12-14T09:00")
        self.assertEqual((self.outage(), self.streak(habit)), (["13"], 4))
        self.assertNotIn("Run", [a["title"] for b in self.battles().values() for a in json.loads(b["plan"])["attacks"]])

    def test_the_boss_waits(self):
        self.on("2026-12-08T09:00")
        self.visit()
        end = game.active_boss(self.db, UID, "2026-12-08", self.now)["end_day"]
        self.off("2026-12-20T09:00")
        boss = game.active_boss(self.db, UID, "2026-12-20", self.now)
        self.assertEqual(boss["end_day"], game.day_plus(end, len(self.outage())))
        self.assertEqual(boss["status"], "active")

    def test_a_planned_pause_stays_one_and_todays_comes_back(self):
        self.on("2026-12-08T06:00")
        self.visit()
        game.set_pause(self.db, UID, self.now, "2026-12-08")
        game.set_pause(self.db, UID, self.now, "2026-12-10")
        self.assertEqual(game.pause_quota(self.db, UID, "2026-12-08")["left"], 2)
        self.off("2026-12-12T06:00")
        self.assertEqual(self.outage(), ["08", "09", "11"])
        self.assertEqual(game.pause_quota(self.db, UID, "2026-12-12")["left"], 3)
        self.assertEqual(game.feed_entries(self.db, UID, self.now, projects=False, todos=False), [])


class TestPlayingOnAnOutageDay(OutageBasics):
    def setUp(self):
        super().setUp()
        self.habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        self.bad = game.add_quest(self.db, UID, self.now, "Smoke", "habit", 2, bad=True)
        self.on("2026-12-08T04:00")
        self.visit()
        self.off("2026-12-08T17:00")   # back in the evening
        self.assertEqual(self.outage(), ["08"])

    def test_ticks_pay_and_lengthen_the_streak_but_nothing_attacks(self):
        gold = self.p()["gold"]
        game.check_quest(self.db, UID, self.now, self.daily)
        game.tap_habit(self.db, UID, self.now, self.habit)
        self.assertGreater(self.p()["gold"], gold)
        self.assertEqual(game.tap_habit(self.db, UID, self.now, self.bad)[0]["params"]["attacks"], 0)
        state = game.state(self.db, UID, self.now)
        self.assertEqual((state["outage_today"], state["pause_today"], state["boss_threat"]), (True, False, {"open": 0, "due": 0}))
        self.on("2026-12-09T05:00")
        self.visit()
        self.assertNotIn("08", self.battles())
        self.assertEqual((self.streak(self.daily), self.streak(self.habit)), (1, 1))
        day = self.db.execute("SELECT * FROM days WHERE day = '2026-12-08'").fetchone()
        self.assertEqual((day["pause"], day["planned"], day["done"]), (1, 0, 0))   # neither a perfect day nor a bad one

    def test_what_is_left_open_keeps_its_streak(self):
        self.db.execute("UPDATE quests SET streak = 4 WHERE id IN (?, ?, ?)", (self.daily, self.habit, self.bad))
        self.on("2026-12-09T05:00")
        self.visit()
        self.assertEqual([self.streak(q) for q in (self.daily, self.habit, self.bad)], [4, 4, 4])

    def test_ticks_and_taps_come_late(self):
        self.db.execute("UPDATE quests SET streak = 4 WHERE id IN (?, ?)", (self.daily, self.habit))
        self.on("2026-12-15T09:00")   # 7 days after it, the last day; the daily was missed since
        self.visit()
        gold = self.p()["gold"]
        game.check_late(self.db, UID, self.now, self.daily, "2026-12-08")
        game.tap_late(self.db, UID, self.now, self.habit, "2026-12-08", "a")
        self.assertGreater(self.p()["gold"], gold)
        self.assertEqual(self.streak(self.daily), 0)
        attack = json.loads(self.battles()["09"]["plan"])["attacks"][0]
        self.assertEqual((attack["title"], attack["streak"]), ("Water", 5))   # Tuesday lengthened the run that ended on Wednesday
        self.assertEqual(self.db.execute("SELECT pause, planned FROM days WHERE day = '2026-12-08'").fetchone()[:], (1, 0))
        self.on("2026-12-16T09:00")
        self.visit()
        with self.assertRaises(game.GameError) as e:
            game.tap_late(self.db, UID, self.now, self.habit, "2026-12-08", "b")
        self.assertEqual((e.exception.key, e.exception.params), ("error.late_too_old", {"days": 7}))

    def test_a_late_tick_goes_on_top_of_a_streak_that_lives(self):
        self.db.execute("UPDATE quests SET streak = 4 WHERE id IN (?, ?)", (self.daily, self.habit))
        self.on("2026-12-09T09:00")
        self.visit()
        game.check_quest(self.db, UID, self.now, self.daily)
        game.tap_habit(self.db, UID, self.now, self.habit)
        self.on("2026-12-10T09:00")
        self.visit()
        game.check_late(self.db, UID, self.now, self.daily, "2026-12-08")
        game.tap_late(self.db, UID, self.now, self.habit, "2026-12-08", "a")
        self.assertEqual((self.streak(self.daily), self.streak(self.habit)), (6, 6))

    def test_the_time_without_a_server_makes_no_tick_too_old(self):
        self.on("2026-12-09T20:00")
        self.visit()
        self.off("2026-12-20T09:00")   # the phone holds a tick from the evening of the 9th
        game.check_late(self.db, UID, self.now, self.daily, "2026-12-09")
        self.assertEqual(json.loads(self.battles()["09"]["plan"])["attacks"], [])
        self.on("2026-12-24T09:00")
        self.visit()
        with self.assertRaises(game.GameError):
            game.tap_late(self.db, UID, self.now, self.habit, "2026-12-09", "a")

    def test_a_festival_is_not_lost(self):
        with mock.patch.object(game.calendar, "festival_on", lambda day: next(iter(game.calendar.FESTIVALS))):
            self.assertIsNotNone(game.calendar_view(self.db, UID, "2026-12-08")["festival"])
            game.answer_festival(self.db, UID, self.now, "gift")


class TestWidget(OutageBasics):
    """What the Android app gets on an outage day: everything can be ticked, nothing threatens."""
    ALL_ON = {f"remind_{kind}": True for kind in ("battle", "result", "evening", "daily", "due", "week_goal", "hp", "overdue", "morning",
                                                  "review", "sticky")} | {"remind_hour": 21, "remind_morning_hour": 8}

    def setUp(self):
        super().setUp()
        self.habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        self.on("2026-12-08T04:00")
        self.visit()
        self.off("2026-12-08T17:00")

    def answer(self):
        return game.reminders(self.db, UID, self.now, self.ALL_ON, home=True, boss=True, habits=True, streak=True)

    def test_the_lists_are_full_and_nothing_threatens(self):
        a = self.answer()
        self.assertEqual((a["outage"], a["paused"], a["sticky"]["pause"], a["home"]["pause"]), (True, False, False, False))
        self.assertEqual([i["title"] for i in a["home"]["items"]], ["Water"])
        self.assertFalse(a["habits"]["closed"])
        self.assertEqual([a["boss"][k] for k in ("paused", "threatened_hits", "battle_until")], [False, 0, None])
        self.assertEqual({k: v for k, v in a["streak"].items() if k != "days"},
                         {"done": 0, "needed": 0, "met": False, "counted": True, "closed": False})

    def test_only_reminders_without_pressure(self):
        self.db.execute("UPDATE player SET hp = 5")
        found = {(e["kind"], e["at"][8:13]) for e in self.answer()["reminders"]}
        self.assertNotIn("evening", {kind for kind, _ in found})
        # Monday's battle can be fought until Wednesday noon: its reminders and Wednesday's own are planned today
        self.assertEqual({f for f in found if f[0] in ("battle", "result", "hp")}, {("battle", "09T10"), ("result", "09T12"), ("hp", "09T08")})

    def test_the_result_lasts_as_long_as_the_deadlines_day(self):
        result = next(e for e in self.answer()["reminders"] if e["kind"] == "result")
        self.assertEqual(self.now + timedelta(seconds=result["until"]), datetime(2026, 12, 10, 4))

    def test_all_done_adds_no_day_to_the_streak(self):
        self.db.execute("UPDATE player SET streak = 3")
        game.check_quest(self.db, UID, self.now, self.daily)
        self.assertEqual(self.answer()["sticky"]["done"]["streak"], 3)

    def test_a_normal_day_says_so(self):
        self.on("2026-12-09T08:00")
        self.visit()
        a = self.answer()
        self.assertEqual((a["outage"], a["boss"]["threatened_hits"]), (False, 1))
        self.assertIn("evening", {e["kind"] for e in a["reminders"]})


class TestClock(OutageBasics):
    def test_a_jump_costs_nothing_and_is_taken_back(self):
        chair = game.add_quest(self.db, UID, self.now, "Chair", "todo", 2)
        game.delete_quest(self.db, UID, self.now, chair)
        self.on("2026-12-09T09:00")
        self.visit()
        before, boss = dict(self.p()), game.active_boss(self.db, UID, "2026-12-09", self.now)["end_day"]
        self.off("2027-01-12T10:00")   # one request with a wrong clock
        self.assertEqual(self.p()["settled_until"], "2027-01-11")
        self.assertEqual([self.p()[k] for k in ("level", "gold", "hp")], [before[k] for k in ("level", "gold", "hp")])
        self.assertEqual(game.trash(self.db, UID, self.now)["entries"][0]["title"], "Chair")   # not erased meanwhile
        self.assertGreater(game.active_boss(self.db, UID, "2026-12-09", self.now)["end_day"], boss)   # it had waited
        self.off("2026-12-09T09:20")
        self.assertEqual((self.p()["settled_until"], self.outage(), game.outage_news(self.db, UID)), ("2026-12-08", [], None))
        self.assertEqual(game.active_boss(self.db, UID, "2026-12-09", self.now)["end_day"], boss)   # to the day, also after 34
        self.assertNotIn("event.outage_days", self.keys())
        self.assertEqual(self.db.execute("SELECT max(day) FROM days").fetchone()[0], "2026-12-08")
        game.check_quest(self.db, UID, self.now, self.daily)   # today is open again
        self.on("2026-12-10T09:00")
        self.visit()
        self.assertEqual((self.streak(self.daily), self.outage()), (1, []))

    def test_a_clock_that_falls_back_into_a_real_outage_erases_nothing(self):
        """The server was off from the 9th to the 12th. Days later its clock says it is the 10th, for a while."""
        self.on("2026-12-09T09:00")
        self.visit()
        self.off("2026-12-12T09:00")
        for day in range(12, 17):
            self.on(f"2026-12-{day}T10:00")
            self.visit()
            game.check_quest(self.db, UID, self.now, self.daily)
        self.on("2026-12-17T10:00")
        self.visit()

        def all_there():
            return (dict(self.p()), self.streak(self.daily), self.outage(), {day: b["state"] for day, b in self.battles().items()},
                    [r["day"] for r in self.db.execute("SELECT day FROM completions ORDER BY day")])
        before = all_there()
        self.assertEqual((before[1], before[2], len(before[4])), (5, ["09", "10", "11"], 5))
        self.off("2026-12-10T10:00")
        self.off("2026-12-17T10:20")
        self.assertEqual(all_there(), before)

    def jump(self, start, back="2026-12-09T09:20", to="2026-12-13T10:00"):
        """From `start` on the clock says `to`, until it is right again. Between the two the player plays."""
        self.on(start)
        self.visit()
        self.off(to)
        yield
        self.off(back)

    def test_what_was_done_with_a_wrong_clock_counts_for_today(self):
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        old, chair = (game.add_quest(self.db, UID, self.now, name, "todo", 2, due="2026-12-10") for name in ("Old", "Chair"))
        self.on("2026-12-09T08:00")
        self.visit()
        game.tap_habit(self.db, UID, self.now, habit)
        for _ in self.jump("2026-12-09T09:00"):
            game.check_quest(self.db, UID, self.now, self.daily)
            game.check_quest(self.db, UID, self.now, old)
            game.tap_habit(self.db, UID, self.now, habit)
            game.delete_quest(self.db, UID, self.now, chair)
            new = game.add_quest(self.db, UID, self.now, "New", "daily", 1)
            game.add_ideas(self.db, UID, self.now, [{"title": "Boat", "weight": 1}])
            gold = self.p()["gold"]
        self.assertEqual(self.p()["gold"], gold)
        today, tomorrow = "2026-12-09", "2026-12-10"
        rows = {q["id"]: q for q in self.db.execute("SELECT * FROM quests")}
        self.assertEqual([r["day"] for r in self.db.execute("SELECT day FROM completions")], [today])
        self.assertEqual([tuple(r) for r in self.db.execute("SELECT day, taps FROM habit_taps")], [(today, 2)])
        self.assertEqual((rows[old]["done_day"], rows[chair]["deleted_from"], rows[chair]["trashed"]), (today, tomorrow, tomorrow))
        self.assertEqual((rows[new]["created_day"], rows[new]["start_day"] or today), (today, today))
        self.assertEqual(self.db.execute("SELECT created_day FROM ideas").fetchone()[0], today)
        self.on("2026-12-10T09:00")
        self.visit()
        self.assertEqual((self.streak(self.daily), self.streak(habit)), (1, 1))
        game.check_quest(self.db, UID, self.now, self.daily)   # the days to come are open

    def test_ticked_today_and_again_with_a_wrong_clock(self):
        """Two ticks, but only one day of the streak, and the week goes on."""
        run, sweets = (game.add_quest(self.db, UID, self.now, name, "habit", 2, bad=bad) for name, bad in (("Run", False), ("Sweets", True)))
        self.db.execute("UPDATE quests SET week_goal = 1, streak = 3 WHERE id IN (?, ?)", (run, sweets))
        self.on("2026-12-09T08:00")
        self.visit()
        game.check_quest(self.db, UID, self.now, self.daily)
        for _ in self.jump("2026-12-09T09:00", to="2026-12-14T10:00"):
            game.check_quest(self.db, UID, self.now, self.daily)
        self.assertEqual([r["day"] for r in self.db.execute("SELECT day FROM completions")], ["2026-12-09"])
        self.assertEqual(self.streak(sweets), 3)
        game.tap_habit(self.db, UID, self.now, run)
        self.assertEqual(self.streak(run), 4)
        self.on("2026-12-10T09:00")
        self.visit()
        self.assertEqual(self.streak(self.daily), 1)

    def test_a_jump_in_the_evening_leaves_today_closed(self):
        """Its open daily attacks tonight, unless it was ticked with the wrong clock."""
        game.add_quest(self.db, UID, self.now, "Sport", "daily", 2)
        self.on("2026-12-09T08:00")
        self.visit()
        self.db.execute("UPDATE quests SET streak = 4, best_streak = 4 WHERE id = ?", (self.daily,))
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        for _ in self.jump("2026-12-09T18:00", back="2026-12-09T18:20"):
            game.tap_habit(self.db, UID, self.now, habit)
            game.check_quest(self.db, UID, self.now, self.daily)
        self.assertEqual(self.p()["settled_until"], "2026-12-09")
        plan = json.loads(self.battles()["09"]["plan"])
        self.assertEqual([a["title"] for a in plan["attacks"]], ["Sport"])
        self.assertEqual(sorted(plan["done"]), ["Read", "Water"])
        self.assertEqual((self.streak(self.daily), self.streak(habit)), (5, 1))

    def test_a_clock_that_starts_in_the_past(self):
        self.on("2026-12-09T09:00")
        self.visit()
        real = self.now
        self.off("1970-01-01T00:00")
        self.assertEqual(self.p()["settled_until"], "2026-12-08")
        self.on("1970-01-01T03:00")
        self.now = real + timedelta(minutes=30)
        self.visit()
        self.assertEqual((self.outage(), self.p()["settled_until"]), ([], "2026-12-08"))
        self.now = real + timedelta(days=2)
        self.visit()
        self.assertEqual(self.outage(), ["09", "10"])   # and after that a real gap counts as always

    def test_real_outage_days_survive_a_wrong_clock(self):
        self.on("2026-12-09T09:00")
        self.off("2026-12-12T09:00")
        days = self.outage()
        self.off("2026-12-13T21:00")
        self.off("2026-12-12T09:10")   # the clock had jumped by a day and a half
        self.assertEqual(self.outage(), days)

    def test_a_waiting_battle_gets_its_deadline_back(self):
        """Else no battle would run by itself until the day the jump had moved it to."""
        self.on("2026-12-09T09:00")
        self.visit()
        self.assertEqual(self.battles()["08"]["deadline"], "2026-12-09T12:00:00")
        self.off("2026-12-13T10:00")
        self.assertEqual(self.battles()["08"]["deadline"], "2026-12-14T12:00:00")   # nobody could have fought it
        self.off("2026-12-09T09:20")
        self.assertEqual(self.battles()["08"]["deadline"], "2026-12-09T12:00:00")
        self.on("2026-12-09T12:10")
        self.visit()
        self.assertEqual(self.battles()["08"]["status"], "done")

    def test_a_wrong_clock_over_a_day_change_breaks_no_streak(self):
        """The server ran on with the wrong clock and settled two days like any others. They are taken back, too."""
        read, sweets, run = (game.add_quest(self.db, UID, self.now, name, "habit", 2, bad=name == "Sweets") for name in ("Read", "Sweets", "Run"))
        self.db.execute("UPDATE quests SET week_goal = 1, streak = 3 WHERE id = ?", (run,))
        for day in ("2026-12-08T08:00", "2026-12-09T08:00"):   # two good days: every streak is 2 on the 9th
            game.check_quest(self.db, UID, self.now, self.daily)
            game.tap_habit(self.db, UID, self.now, read)
            self.on(day)
            self.visit()
        streaks = lambda: [(q["title"], q["streak"], q["goal_week"]) for q in self.db.execute("SELECT * FROM quests ORDER BY id")]
        before, hero = streaks(), [self.p()[k] for k in ("level", "gold", "hp")]
        self.assertEqual(before, [("Water", 2, None), ("Read", 2, None), ("Sweets", 2, None), ("Run", 3, None)])
        for _ in self.jump("2026-12-09T09:00", back="2026-12-09T09:30"):
            self.on("2026-12-15T10:00")   # the 13th and 14th pass, nothing is done, the week ends on the 13th
            self.visit()
            self.assertEqual(streaks(), [("Water", 0, None), ("Read", 0, None), ("Sweets", 4, None), ("Run", 0, "2026-12-07")])
            self.assertEqual(self.battles()["13"]["status"], "done")
        self.assertEqual(streaks(), before)
        self.assertEqual([self.p()[k] for k in ("level", "gold", "hp")], hero)
        self.assertEqual(self.p()["streak"], 2)   # 1, and the battle of the 8th ran meanwhile: a real day's battle stays fought
        self.assertEqual((self.p()["settled_until"], sorted(self.battles())[-1]), ("2026-12-08", "08"))
        game.check_quest(self.db, UID, self.now, self.daily)
        self.on("2026-12-10T09:00")
        self.visit()
        self.assertEqual((self.streak(self.daily), self.streak(read), self.streak(sweets)), (3, 0, 3))

    def test_a_week_the_jump_ended_goes_on(self):
        """And the week before it stays the last one settled: a late tap can't reach its goal any more."""
        run = game.add_quest(self.db, UID, self.now, "Run", "habit", 2)
        self.db.execute("UPDATE quests SET week_goal = 1 WHERE id = ?", (run,))
        week = lambda: self.db.execute("SELECT goal_week FROM quests WHERE id = ?", (run,)).fetchone()[0]
        self.on("2026-12-16T09:00")
        self.visit()
        self.assertEqual(week(), "2026-12-07")
        self.off("2026-12-23T10:00")
        self.assertEqual(week(), "2026-12-14")
        self.off("2026-12-16T09:20")
        self.assertEqual(week(), "2026-12-07")

    def test_nothing_is_left_on_a_day_to_come(self):
        """The mornings of the jumped days had begun the new year's resolution. It begins on 1 January."""
        self.on("2026-12-09T09:00")
        self.visit()
        self.off("2027-01-12T10:00")
        self.assertEqual([tuple(r) for r in self.db.execute("SELECT key, day FROM calendar")], [("resolution", "2027-01-01")])
        self.off("2026-12-09T09:20")
        self.assertEqual(self.db.execute("SELECT count(*) FROM calendar").fetchone()[0], 0)
        self.assertNotIn("event.cal.resolution_start", self.keys())
        self.assertLessEqual(self.db.execute("SELECT max(time) FROM events").fetchone()[0], "2026-12-09T09:20")

    def test_what_was_fought_with_a_wrong_clock_is_told_for_today(self):
        """A battle fought by hand stays fought (you did play), but the chronicle names no day that is still to come."""
        self.on("2026-12-09T09:00")
        self.visit()
        self.off("2026-12-13T10:00")
        game.event(self.db, UID, self.now, "event.battle_over", day="2026-12-12", result="normal")
        self.off("2026-12-09T09:20")
        last = self.db.execute("SELECT time, params FROM events WHERE key = 'event.battle_over' ORDER BY id DESC").fetchone()
        self.assertEqual((last["time"], json.loads(last["params"])), ("2026-12-09T09:20", {"day": "2026-12-09", "result": "normal"}))

    def test_a_bad_habit_tapped_with_a_wrong_clock_attacks_tonight(self):
        """Today stays closed after a jump in the evening. The tap counts for it, like a late one."""
        sweets = game.add_quest(self.db, UID, self.now, "Sweets", "habit", 2, bad=True)
        self.on("2026-12-09T08:00")
        self.visit()
        game.check_quest(self.db, UID, self.now, self.daily)
        for _ in self.jump("2026-12-09T18:00", back="2026-12-09T18:20"):
            game.tap_habit(self.db, UID, self.now, sweets)
        self.assertEqual([a["title"] for a in json.loads(self.battles()["09"]["plan"])["attacks"]], ["Sweets"])
        self.assertEqual(self.streak(sweets), 0)


class TestMarking(OutageBasics):
    """The server ran, only nobody could reach it."""

    def setUp(self):
        super().setUp()
        self.habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        self.todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 3, due="2026-12-09")
        self.on("2026-12-08T09:00")
        self.visit()
        self.db.execute("DELETE FROM battles")
        self.db.execute("DELETE FROM inventory")
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (self.daily,))
        self.db.execute("UPDATE player SET level = 4, best_level = 4, xp = 50, gold = 200, hp = 30, streak = 9")
        game.check_quest(self.db, UID, self.now, self.daily)
        self.before = dict(self.p())

    def mark(self, *days):
        return game.mark_days(self.db, UID, self.now, [f"2026-12-{d}" for d in days])

    @contextmanager
    def copy(self):
        """Plays on in a copy of the game, and the next case starts from the same day again."""
        self.db.commit()
        game_before, now = self.db, self.now
        self.db = database.connect(":memory:")
        game_before.backup(self.db)
        try:
            yield
        finally:
            self.db.close()
            self.db, self.now = game_before, now

    def test_before_the_visit_nothing_happens_at_all(self):
        self.on("2026-12-12T09:00")
        self.assertEqual(self.mark("09", "10", "11"), ["2026-12-09", "2026-12-10", "2026-12-11"])
        self.visit()
        self.assertEqual(sorted(self.battles()), ["08"])
        self.assertEqual(self.battles()["08"]["deadline"], "2026-12-13T12:00:00")
        self.assertEqual([self.p()[k] for k in ("level", "gold", "hp")], [self.before[k] for k in ("level", "gold", "hp")])

    def test_after_the_visit_everything_comes_back(self):
        self.db.execute("INSERT INTO inventory (user_id, item, durability) VALUES (1, 'potion', 40)")
        self.on("2026-12-12T09:00")
        with mock.patch.object(game.battle, "DEATH_ITEM_LOSS_CHANCE", 1.0):
            self.visit()   # settled all at once, every battle but the last fought by itself
        lost = dict(self.p())
        self.assertLess(lost["gold"], self.before["gold"])
        self.assertEqual((lost["streak"], self.streak(self.daily)), (0, 0))
        self.mark("09", "10", "11")
        now, news = dict(self.p()), game.outage_news(self.db, UID)
        self.assertEqual([now[k] for k in ("level", "xp", "gold", "best_level")], [self.before[k] for k in ("level", "xp", "gold", "best_level")])
        self.assertEqual(now["streak"], 10)   # the 8th was a good day, fought by itself: that win stays
        self.assertEqual(self.db.execute("SELECT item, durability FROM inventory").fetchall()[0][:], ("potion", 40))
        self.assertEqual(self.streak(self.daily), 6)
        self.assertEqual(news["days"], ["2026-12-09", "2026-12-10", "2026-12-11"])
        self.assertGreater(news["back"]["gold"], 0)
        self.assertEqual(news["back"].get("hp", 0), now["hp"] - lost["hp"])   # never more than fits
        self.assertTrue(news["marked"])   # the window says "out of reach", not "off"
        self.assertEqual(news["back"].get("levels", 0), self.before["level"] - lost["level"])
        activity = game.stats(self.db, UID, self.now)["activity"]
        self.assertEqual((activity["outages"], activity["pauses"]), (news["days"], []))   # not the player's own pauses
        self.assertEqual(sorted(d for d, b in self.battles().items() if b["status"] == "open"), [])
        self.assertLessEqual({"event.outage_back", "event.outage_streak", "event.outage_item"}, set(self.keys()))
        self.assertEqual(self.mark("09", "10", "11"), [])   # each day once
        self.assertEqual(dict(self.p()) | {"outage_news": None}, now | {"outage_news": None})

    def test_a_lost_item_goes_back_to_its_place(self):
        for other, worn in ((None, 1), ("wooden_sword", 0)):
            with self.subTest(other), self.copy():
                self.db.execute("INSERT INTO inventory (user_id, item, durability, equipped) VALUES (1, 'iron_sword', 40, 1)")
                self.on("2026-12-12T09:00")
                self.db.execute("UPDATE player SET hp = 1")
                with mock.patch.object(game.battle, "DEATH_ITEM_LOSS_CHANCE", 1.0):
                    self.visit()
                self.assertIsNone(self.db.execute("SELECT 1 FROM inventory WHERE item = 'iron_sword'").fetchone())
                if other:   # something else is in its place by now: that one stays
                    self.db.execute("INSERT INTO inventory (user_id, item, durability, equipped) VALUES (1, ?, 40, 1)", (other,))
                self.mark("09", "10", "11")
                self.assertEqual(self.db.execute("SELECT equipped FROM inventory WHERE item = 'iron_sword'").fetchone()[0], worn)

    def test_a_death_that_came_back_never_counts_again(self):
        self.on("2026-12-12T09:00")
        self.db.execute("UPDATE player SET hp = 1")
        self.visit()
        self.assertIn("event.died", self.keys())
        self.assertIsNotNone(self.p()["died_on"])
        self.mark("09", "10", "11")
        self.assertNotIn("event.died", self.keys())   # the chronicle still tells it, as one that doesn't count
        self.assertIn("event.died_back", self.keys())
        self.assertIsNone(self.p()["died_on"])   # so the old veteran doesn't bring the same gold once more
        s = game.stats(self.db, UID, self.now)
        self.assertEqual(s["life"]["deaths"], 0)
        self.assertEqual([entry for entry in s["journey"]["levels"] if entry[2]], [])   # no grave on the journey

    def test_a_marked_day_has_no_battle_and_no_missed_dates(self):
        self.on("2026-12-12T09:00")
        self.visit()
        before = game.quest_history(self.db, UID, self.now, self.daily)
        self.mark("09", "10")
        self.assertEqual(sorted(self.battles()), ["08", "11"])   # like a day the server noticed by itself
        after = game.quest_history(self.db, UID, self.now, self.daily)
        self.assertGreater(after["rate"], before["rate"])

    def test_a_battle_fought_by_hand_stays(self):
        self.on("2026-12-10T09:00")
        self.visit()
        self.assertEqual(self.battles()["09"]["status"], "open")
        self.click_through_battle()
        hero = dict(self.p())
        self.assertEqual(self.mark("09"), [])
        self.assertEqual(dict(self.p()), hero)

    def test_the_admin_sees_what_can_be_marked_and_marks_it_for_everyone(self):
        self.db.execute("INSERT INTO accounts (id, name, password, timezone) VALUES (2, 'Ben', '', 'UTC')")
        game.settle(self.db, 2, self.now)   # Ben starts on the 8th
        self.on("2026-12-10T09:00")
        self.visit()
        game.settle(self.db, 2, self.now)
        view = outages.overview(self.db, UID, self.now)
        self.assertTrue(view["protect"])
        self.assertEqual([(d["day"][8:], d["outage"], d["open"]) for d in view["days"][:4]], [("10", 0, 2), ("09", 0, 2), ("08", 0, 2), ("07", 0, 1)])
        self.assertEqual(outages.mark(self.db, UID, self.now, ["2026-12-09"]), 2)
        self.assertEqual(outages.overview(self.db, UID, self.now)["days"][1], {"day": "2026-12-09", "outage": 2, "open": 0})
        self.assertEqual(outages.mark(self.db, UID, self.now, ["2026-12-09"]), 0)
        for wrong in ([], "2026-12-09", ["2026-12-11"], ["2026-12-01"], ["x"], [5], None):
            with self.assertRaises(game.GameError):
                outages.mark(self.db, UID, self.now, wrong)

    def test_only_seven_days_back_and_never_ahead(self):
        self.on("2026-12-18T09:00")
        self.visit()
        self.assertEqual(self.mark("10", "11", "18", "19"), ["2026-12-11", "2026-12-18"])

    def test_a_battle_from_before_the_update_has_no_note(self):
        self.on("2026-12-12T09:00")
        self.visit()
        self.db.execute("UPDATE battles SET state = json_remove(state, '$.took') WHERE day = '2026-12-09'")
        self.assertEqual(self.mark("09", "10"), ["2026-12-10"])

    def test_the_app_keeps_a_tick_while_its_day_can_still_be_marked(self):
        self.on("2026-12-14T09:00")
        self.visit()
        for day, again in (("2026-12-09", True), ("2026-12-06", False)):
            with self.assertRaises(game.GameError) as e:
                game.check_late(self.db, UID, self.now, self.daily, day)
            self.assertEqual((e.exception.key, e.exception.params), ("error.late_too_old", {"days": 3} | ({"again": True} if again else {})))
        self.mark("09")
        game.check_late(self.db, UID, self.now, self.daily, "2026-12-09")

    def test_a_waiting_tick_and_the_marking_count_the_streak_once(self):
        """The app's ticks from a day without a connection come in before or after the admin marks it. t9 = the tick
        of the 9th, m9 = the 9th gets marked. The streak was 6, and every tick adds one."""
        self.on("2026-12-11T09:00")
        self.visit()
        for steps in ("t9 m9 m10", "m9 m10 t9", "t10 m9 m10", "m9 m10 t10", "t9 t10 m9 m10", "m9 m10 t9 t10", "t9 m9 m10 t10",
                      "t10 t9 m9 m10", "m9 t9 m10", "t9 m9 t10", "t9 t10 m9", "t9 t10 m10"):
            for hour in (9, 13):   # the 10th's battle is still open, or it was fought by itself at noon
                with self.subTest(steps, hour=hour), self.copy():
                    self.now = datetime(2026, 12, 11, hour)
                    self.visit()
                    for step in steps.split():
                        day = f"{int(step[1:]):02}"
                        if step[0] == "m":
                            self.assertEqual(self.mark(day), [f"2026-12-{day}"])
                        else:
                            game.check_late(self.db, UID, self.now, self.daily, f"2026-12-{day}")
                    q = self.db.execute("SELECT streak, best_streak FROM quests WHERE id = ?", (self.daily,)).fetchone()
                    self.assertEqual(tuple(q), (6 + steps.count("t"),) * 2)

    def test_a_weekly_goal_with_a_waiting_tap_and_a_marked_day(self):
        """Two of three days, the last one was tapped without a connection: the weeks come back once, in both orders."""
        self.db.execute("UPDATE quests SET streak = 4, best_streak = 4, week_goal = 3 WHERE id = ?", (self.habit,))
        for day in ("09", "10"):
            self.on(f"2026-12-{day}T10:00")
            self.visit()
            game.tap_habit(self.db, UID, self.now, self.habit)
        self.on("2026-12-14T13:00")
        self.visit()
        self.assertEqual(self.streak(self.habit), 0)
        for tap_first in (True, False):
            with self.subTest(tap_first=tap_first), self.copy():
                if not tap_first:
                    self.mark("13")
                game.tap_late(self.db, UID, self.now, self.habit, "2026-12-13", "a")
                if tap_first:
                    self.mark("13")
                self.assertEqual(self.streak(self.habit), 4)


if __name__ == "__main__":
    unittest.main()
