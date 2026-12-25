"""Dailies that come back when missed ("catch up later if missed"). Run with:  python3 -m unittest discover tests

The laundry is due every Monday; the tests start on a Monday morning (game_base.py).
"""
import json
import unittest

from game_base import MONDAY_MORNING, UID, Basics

import game

MONDAY, TUESDAY, WEDNESDAY = "2026-12-07", "2026-12-08", "2026-12-09"


class TestCatchUp(Basics):
    def laundry(self, rhythm="* * 1", **more):
        return game.add_quest(self.db, UID, self.now, "Laundry", "daily", 2, rhythm, **{"catch_up": True, **more})

    def view(self, qid):
        today = game.today_of(self.db, UID, self.now).isoformat()
        return next(q for q in game.visible_quests(self.db, UID, today) if q["id"] == qid)

    def attacks(self, day):
        row = self.db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return [a["title"] for a in json.loads(row["plan"])["attacks"]] if row else []

    def streak(self, qid):
        return self.db.execute("SELECT streak FROM quests WHERE id = ?", (qid,)).fetchone()[0]

    def check(self, qid, done=None):
        return game.check_quest(self.db, UID, self.now, qid, done)

    # ---- coming back
    def test_comes_back_until_done(self):
        qid = self.laundry()
        self.assertIsNone(self.view(qid)["catch_up_open"])
        self.later(days=1)
        q = self.view(qid)
        self.assertEqual(q["catch_up_open"], {"since": MONDAY, "next": "2026-12-14"})
        self.assertTrue(q["due_today"] and q["overdue"] and not q["done"])
        self.later(days=1)
        self.check(qid)
        q = self.view(qid)
        self.assertTrue(q["done"] and not q["overdue"])
        self.later(days=1)
        self.assertIsNone(self.view(qid)["catch_up_open"])
        self.assertFalse(self.view(qid)["due_today"])

    def test_without_the_option_nothing_changes(self):
        qid = self.laundry(catch_up=False)
        self.later(days=1)
        self.assertIsNone(self.view(qid)["catch_up_open"])
        with self.assertRaises(game.GameError):
            self.check(qid)

    def test_the_next_date_replaces_it(self):
        qid = self.laundry()
        self.later(days=7)   # Monday again: the regular one, never both
        q = self.view(qid)
        self.assertIsNone(q["catch_up_open"])
        self.assertFalse(q["overdue"])
        self.check(qid)
        self.later(days=1)   # done on time: the old one doesn't come back either
        self.assertIsNone(self.view(qid)["catch_up_open"])

    def test_neighbouring_days(self):
        qid = self.laundry("* * 1-5")
        self.later(days=1)
        self.assertIsNone(self.view(qid)["catch_up_open"])   # Tuesday is a date of its own
        self.later(days=4)   # Saturday: Friday's can be caught up
        self.assertEqual(self.view(qid)["catch_up_open"]["since"], "2026-12-11")

    def test_no_row_when_the_next_day_is_a_date_too(self):
        qid = self.laundry("* * *")
        self.later(days=2)   # Wednesday
        rows = lambda: [r["day"] for r in self.db.execute("SELECT day FROM catch_ups WHERE quest_id = ?", (qid,))]
        self.assertEqual(rows(), [])
        # Mondays only from tomorrow on: Wednesday's miss has no date right after it any more
        game.edit_quest(self.db, UID, self.now, qid, "Laundry", 2, "* * 1")
        self.later(days=1)
        self.assertEqual(rows(), [WEDNESDAY])
        self.assertEqual(self.view(qid)["catch_up_open"]["since"], WEDNESDAY)

    def test_plans_and_project_dailies_never_come_back(self):
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit")
        plan = game.add_quest(self.db, UID, self.now, "", "daily", rhythm_expr="* * 1", habit_id=habit, catch_up=True)
        project = game.add_quest(self.db, UID, self.now, "Garage", "project")
        work = game.add_quest(self.db, UID, self.now, "", "daily", rhythm_expr="* * 1", work_of=project, catch_up=True)
        self.later(days=1)
        for qid in (plan, work):
            self.assertIsNone(self.view(qid)["catch_up_open"])

    # ---- battle, pay, streaks
    def test_attacks_every_evening_while_open(self):
        qid = self.laundry()
        self.later(days=2)
        self.assertEqual((self.attacks(MONDAY), self.attacks(TUESDAY)), (["Laundry"], ["Laundry"]))
        self.check(qid)
        self.later(days=1)
        self.assertEqual(self.attacks(WEDNESDAY), [])
        plan = json.loads(self.db.execute("SELECT plan FROM battles WHERE day = ?", (WEDNESDAY,)).fetchone()["plan"])
        self.assertEqual((plan["done"], plan["budget"]), (["Laundry"], 2))   # a hit, like an overdue to-do
        self.assertEqual(plan["streak"]["done"], 1)                          # and it counts for the 35 %

    def test_one_missed_date_in_the_statistics(self):
        """The evenings it attacks while open and the day it gets done are no dates of the quest."""
        qid = self.laundry()
        self.later(days=3)
        self.check(qid)   # Thursday, for Monday
        self.later(days=5)   # Monday the 14th missed too, now it is Tuesday
        self.later(days=1)
        daily = game.stats(self.db, UID, self.now)["quests"]["dailies"][0]
        self.assertEqual((daily["dates"], daily["rate"], daily["last"]), (2, 0, [0, 0]))
        one = game.quest_history(self.db, UID, self.now, qid)
        self.assertEqual((one["marks"][-10:], one["times"], one["rate"]), ("0..1...0..", 1, 0))   # the calendar shows the tick
        self.assertEqual(self.attacks("2026-12-15"), ["Laundry"])   # nothing changes for the battles

    def test_offline_tick_is_no_date_either(self):
        qid = self.laundry()
        self.later(days=3)
        game.check_late(self.db, UID, self.now, qid, "2026-12-08")
        daily = game.stats(self.db, UID, self.now)["quests"]["dailies"][0]
        self.assertEqual((daily["dates"], daily["rate"]), (1, 0))

    def test_pays_75_percent_without_streak_bonus(self):
        qid = self.laundry()
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (qid,))
        self.later(days=1)
        before = dict(self.p())
        messages = self.check(qid)
        self.assertEqual([m["key"] for m in messages], ["msg.quest_done"])
        self.assertEqual(messages[0]["params"], {"xp": 15, "gold": 6})
        self.assertEqual(game.earned_today(self.db, UID, TUESDAY), (15, 6))
        self.check(qid)   # taken back: exactly that, and it is open again
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (before["xp"], before["gold"]))
        self.assertTrue(self.view(qid)["overdue"])

    def test_its_own_streak_waits_for_the_next_regular_date(self):
        qid = self.laundry()
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (qid,))
        self.later(days=1)
        self.assertEqual(self.streak(qid), 0)
        self.check(qid)
        self.later(days=1)
        self.assertEqual(self.streak(qid), 0)
        self.later(days=5)
        self.check(qid)
        self.later(days=1)
        self.assertEqual(self.streak(qid), 1)

    def test_the_jester_gets_no_streak_from_it(self):
        self.laundry()
        self.later(days=2)
        plan = json.loads(self.db.execute("SELECT plan FROM battles WHERE day = ?", (TUESDAY,)).fetchone()["plan"])
        self.assertEqual(plan["attacks"][0]["streak"], 0)

    def test_locked_after_close_day(self):
        qid = self.laundry()
        self.later(days=1)
        game.close_day(self.db, UID, self.now)
        with self.assertRaises(game.GameError):
            self.check(qid)

    # ---- pause days
    def test_comes_back_after_a_pause_and_keeps_the_streak(self):
        self.now = MONDAY_MORNING
        qid = self.laundry()
        self.db.execute("UPDATE quests SET streak = 5 WHERE id = ?", (qid,))
        game.set_pause(self.db, UID, self.now, MONDAY)
        self.later(days=1)
        self.assertEqual(self.view(qid)["catch_up_open"]["since"], MONDAY)
        self.later(days=1)   # it attacks from the first evening on, but breaks no streak: nothing was missed
        self.assertEqual((self.attacks(MONDAY), self.attacks(TUESDAY)), ([], ["Laundry"]))
        self.assertEqual(self.streak(qid), 5)

    # ---- letting go
    def test_let_go_counts_at_once_and_only_for_this_one(self):
        qid = self.laundry()
        self.later(days=1)
        gold = self.p()["gold"]
        game.let_go(self.db, UID, self.now, qid)
        self.assertIsNone(self.view(qid)["catch_up_open"])
        self.assertEqual(self.p()["gold"], gold)
        self.later(days=1)
        self.assertEqual((self.attacks(MONDAY), self.attacks(TUESDAY)), (["Laundry"], []))
        self.later(days=6)   # the next missed Monday comes back as usual
        self.assertEqual(self.view(qid)["catch_up_open"]["since"], "2026-12-14")

    def test_nothing_to_let_go(self):
        qid = self.laundry()
        with self.assertRaises(game.GameError):   # due today is no catch-up quest: no way out of tonight's attack
            game.let_go(self.db, UID, self.now, qid)
        self.later(days=1)
        self.check(qid)
        with self.assertRaises(game.GameError):   # done already
            game.let_go(self.db, UID, self.now, qid)

    def test_after_close_day_tonights_attack_is_fixed(self):
        qid = self.laundry()
        self.later(days=1)
        game.close_day(self.db, UID, self.now)
        with self.assertRaises(game.GameError) as e:
            game.let_go(self.db, UID, self.now, qid)
        self.assertEqual(e.exception.key, "error.day_closed")
        game.edit_quest(self.db, UID, self.now, qid, "Laundry", 2, "* * 1", catch_up=False)
        self.assertIsNotNone(self.view(qid)["catch_up_open"])   # it attacks tonight, so it still shows
        self.later(days=1)
        self.assertEqual(self.attacks(TUESDAY), ["Laundry"])
        self.assertIsNone(self.view(qid)["catch_up_open"])

    def test_switching_the_option(self):
        qid = self.laundry()
        self.later(days=1)
        edit = lambda **more: game.edit_quest(self.db, UID, self.now, qid, "Laundry", 2, "* * 1", **more)
        edit()   # an older app sends nothing about it: it stays
        self.assertIsNotNone(self.view(qid)["catch_up_open"])
        edit(catch_up=False)
        self.assertIsNone(self.view(qid)["catch_up_open"])
        edit(catch_up=True)   # on again: the old one stays gone
        self.assertIsNone(self.view(qid)["catch_up_open"])

    # ---- offline ticks
    def test_offline_tick_for_the_missed_day(self):
        qid = self.laundry()
        self.later(days=2)
        messages = game.check_late(self.db, UID, self.now, qid, MONDAY)
        self.assertEqual(messages[1]["params"], {"xp": 20, "gold": 8})   # it was on time after all
        self.assertIsNone(self.view(qid)["catch_up_open"])
        # Monday's battle ran by itself on Tuesday noon and stays; Tuesday's loses the attack.
        self.assertEqual((self.attacks(MONDAY), self.attacks(TUESDAY)), (["Laundry"], []))

    def test_offline_tick_as_catch_up_quest(self):
        qid = self.laundry()
        self.later(days=2)
        messages = game.check_late(self.db, UID, self.now, qid, TUESDAY)
        self.assertEqual([m["params"] for m in messages if m["key"] == "msg.quest_done"], [{"xp": 15, "gold": 6}])
        self.assertEqual((self.attacks(MONDAY), self.attacks(TUESDAY)), (["Laundry"], []))
        self.assertEqual(self.streak(qid), 0)

    def test_the_same_date_never_pays_twice(self):
        qid = self.laundry()
        self.later(days=1)
        self.check(qid)
        gold = self.p()["gold"]
        self.assertEqual(game.check_late(self.db, UID, self.now, qid, MONDAY), [])
        self.assertEqual(self.p()["gold"], gold)

    def test_two_catch_up_ticks_for_one_missed_date_pay_once(self):
        """The phone ticks it offline on Tuesday, the browser on Wednesday, then the phone's tick arrives."""
        qid = self.laundry()
        self.later(days=2)
        self.check(qid)
        gold = self.p()["gold"]
        self.assertEqual(game.check_late(self.db, UID, self.now, qid, TUESDAY), [])
        self.assertEqual(self.p()["gold"], gold)
        rows = self.db.execute("SELECT day FROM completions WHERE quest_id = ?", (qid,)).fetchall()
        self.assertEqual([r["day"] for r in rows], [WEDNESDAY])

    # ---- the rest
    def test_checklist_can_be_ticked(self):
        qid = self.laundry(checklist=[{"text": "Wash"}])
        self.later(days=1)
        game.check_item(self.db, UID, self.now, self.view(qid)["checklist"][0]["id"])
        self.assertTrue(self.view(qid)["done"])

    def test_right_now_list_and_home_assistant(self):
        qid = self.laundry(reminder={"remind_time": "10:00", "remind_on": True})
        self.later(days=2)
        item = next(e for e in game.Reminders(self.db, UID, self.now, {}).sticky()["items"] if e["id"] == qid)
        self.assertEqual((item["group"], item["reason"], item["days"], item["check"]), ("overdue", "catch_up", 2, qid))
        r = game.Reminders(self.db, UID, self.now, {"remind_daily": True})
        r.evening_and_dailies()   # its own time rings on the catch-up days too: today and tomorrow
        self.assertEqual([k[1].isoformat() for k in r.found if k[0] == "daily"],
                         ["2026-12-09T10:00:00", "2026-12-10T10:00:00"])
        status = game.ha_status(self.db, UID, self.now)
        self.assertEqual((status["overdue"], status["open_titles"]), (1, ["Laundry"]))


if __name__ == "__main__":
    unittest.main()
