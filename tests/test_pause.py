"""Tests for pause days: planned ranges, a spontaneous pause for today with its quota, check days,
and no pay on pause days.
Run with:  python3 -m unittest discover tests
"""
from game_base import UID, TOMORROW, Basics  # sets the path to app/ first
import game  # noqa: E402

TODAY = "2026-12-07"   # Monday, see game_base.MONDAY_MORNING


class TestPlannedPause(Basics):
    def paused(self):
        return [r["day"] for r in self.db.execute("SELECT day FROM pauses WHERE user_id = ? ORDER BY day", (UID,))]

    def test_range_pauses_every_day_and_no_battle(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 3, start=TOMORROW)
        game.set_pauses(self.db, UID, self.now, "2026-12-08", "2026-12-10")
        self.assertEqual(self.paused(), ["2026-12-08", "2026-12-09", "2026-12-10"])
        self.later(days=4)   # Friday: Tuesday to Thursday were paused
        self.assertIsNone(game.open_battle(self.db, UID))

    def test_range_limits(self):
        for first, last, key in [("2026-12-06", "2026-12-08", "error.pause_past"),
                                 ("2026-12-10", "2026-12-09", "error.pause_order"),
                                 ("2026-12-08", "2027-01-07", "error.pause_too_long"),   # 31 days
                                 ("2027-01-07", "2027-01-08", "error.pause_too_far")]:
            with self.assertRaises(game.GameError) as e:
                game.set_pauses(self.db, UID, self.now, first, last)
            self.assertEqual(e.exception.key, key)
        game.set_pauses(self.db, UID, self.now, "2026-12-08", "2027-01-06")   # exactly 30 days is fine
        self.assertEqual(len(self.paused()), 30)

    def test_taking_back_a_range_only_from_tomorrow(self):
        game.set_pauses(self.db, UID, self.now, "2026-12-08", "2026-12-12")
        game.set_pauses(self.db, UID, self.now, "2026-12-10", "2026-12-11", on=False)
        self.assertEqual(self.paused(), ["2026-12-08", "2026-12-09", "2026-12-12"])
        with self.assertRaises(game.GameError) as e:
            game.set_pauses(self.db, UID, self.now, TODAY, "2026-12-08", on=False)
        self.assertEqual(e.exception.key, "error.pause_today_final")

    def test_one_day_as_before(self):
        game.set_pause(self.db, UID, self.now, "2026-12-09")
        self.assertEqual(self.paused(), ["2026-12-09"])

    def test_ticks_on_a_pause_day_pay_nothing(self):
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)
        q = game.add_quest(self.db, UID, self.now, "Taxes", "todo", 3)
        xp, gold = self.p()["xp"], self.p()["gold"]
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (xp, gold))
        game.check_quest(self.db, UID, self.now, q)   # taking it back takes nothing either
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (xp, gold))

    def test_a_project_finished_on_a_pause_day_gets_no_bonus(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2)
        task = game.add_quest(self.db, UID, self.now, "Boxes", "todo", 2, project_id=pid)
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)
        gold = self.p()["gold"]
        game.check_quest(self.db, UID, self.now, task)
        self.assertEqual(self.p()["gold"], gold)


class TestSpontaneousPause(Basics):
    def test_pause_today_closes_the_day(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 3)
        done = game.add_quest(self.db, UID, self.now, "Taxes", "todo", 3)
        later = game.add_quest(self.db, UID, self.now, "Dishes", "todo", 1)
        game.check_quest(self.db, UID, self.now, done)
        gold = self.p()["gold"]
        game.set_pauses(self.db, UID, self.now, TODAY)
        self.assertEqual(self.p()["settled_until"], TODAY)
        self.assertEqual(self.p()["gold"], gold)   # what was ticked keeps its pay
        for quest in (done, later):   # nothing can be ticked or taken back any more
            with self.assertRaises(game.GameError) as e:
                game.check_quest(self.db, UID, self.now, quest)
            self.assertEqual(e.exception.key, "error.day_paused")
        self.later(days=1)
        self.assertIsNone(game.open_battle(self.db, UID))   # the missed daily does not attack
        self.assertEqual(self.db.execute("SELECT pause FROM days WHERE day = ?", (TODAY,)).fetchone()[0], 1)

    def test_pause_today_is_in_the_chronicle(self):
        game.set_pauses(self.db, UID, self.now, TODAY)
        e = self.db.execute("SELECT key FROM events WHERE user_id = ? ORDER BY id DESC", (UID,)).fetchone()
        self.assertEqual(e["key"], "event.pause_today")

    def test_quota_three_in_thirty_days(self):
        for _ in range(3):
            game.set_pauses(self.db, UID, self.now, game.today_of(self.db, UID, self.now).isoformat())
            self.later(days=1)
        quota = game.pause_quota(self.db, UID, "2026-12-10")
        self.assertEqual((quota["left"], quota["next"]), (0, "2027-01-06"))
        with self.assertRaises(game.GameError) as e:
            game.set_pauses(self.db, UID, self.now, "2026-12-10")
        self.assertEqual(e.exception.key, "error.pause_quota")
        self.later(days=27)   # 6 January 2027: Monday's day has lapsed
        game.set_pauses(self.db, UID, self.now, "2027-01-06")
        self.assertEqual(game.pause_quota(self.db, UID, "2027-01-06")["left"], 0)

    def test_planned_pause_today_costs_no_quota(self):
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)
        game.set_pauses(self.db, UID, self.now, TOMORROW, "2026-12-09")
        self.assertEqual(game.pause_quota(self.db, UID, TOMORROW)["left"], 3)

    def test_range_from_today(self):
        game.set_pauses(self.db, UID, self.now, TODAY, "2026-12-09")
        rows = self.db.execute("SELECT day, spontaneous FROM pauses WHERE user_id = ? ORDER BY day", (UID,))
        self.assertEqual([tuple(r) for r in rows], [(TODAY, 1), ("2026-12-08", 0), ("2026-12-09", 0)])

    def test_not_after_closing_the_day(self):
        game.close_day(self.db, UID, self.now)
        with self.assertRaises(game.GameError) as e:
            game.set_pauses(self.db, UID, self.now, TODAY)
        self.assertEqual(e.exception.key, "error.already_closed")


class TestCheckDays(Basics):
    def refused(self, day):
        with self.assertRaises(game.GameError) as e:
            game.set_pauses(self.db, UID, self.now, day, "2026-12-31")   # a refused today adds no planned days
        self.assertEqual(e.exception.key, "error.pause_check_day")
        self.assertIsNone(self.db.execute("SELECT 1 FROM pauses WHERE user_id = ?", (UID,)).fetchone())

    def test_project_deadline(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=TOMORROW)
        game.add_quest(self.db, UID, self.now, "Boxes", "todo", 2, project_id=pid)
        self.later(days=1)
        self.refused(TOMORROW)

    def test_deleting_a_project_with_a_deadline(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-20")
        game.add_quest(self.db, UID, self.now, "Boxes", "todo", 2, project_id=pid)
        game.delete_quest(self.db, UID, self.now, pid)   # settled pro rata tonight
        self.refused(TODAY)

    def test_project_without_a_check_today(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-20", milestones=1)
        game.add_quest(self.db, UID, self.now, "Boxes", "todo", 2, project_id=pid)
        game.set_pauses(self.db, UID, self.now, TODAY)
        self.assertEqual(self.p()["settled_until"], TODAY)

    def test_weekly_goal_settlement(self):
        game.add_quest(self.db, UID, self.now, "Read", "habit", 2, week_goal=3)   # goal from next Monday
        self.later(days=13)   # Sunday 20 December: that week is settled tonight
        self.refused("2026-12-20")
