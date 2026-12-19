"""Tests for the game rules. Run with:  python3 -m unittest discover tests

Every test gets a fresh database in memory and a fixed time.
If you change a rule, the tests turn red afterwards if something broke.
"""
import json
import re
import sys
import unittest
from unittest import mock
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import accounts  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402
import items  # noqa: E402
import rhythm  # noqa: E402

MONDAY_MORNING = datetime(2026, 12, 7, 8, 0)
UID = 1                   # the account whose game the tests play
TOMORROW = "2026-12-08"   # for quests that only count from Tuesday on


class Basics(unittest.TestCase):
    def setUp(self):
        game.rng.seed(1)
        self.db = database.connect(":memory:")
        self.now = MONDAY_MORNING
        game.settle(self.db, UID, self.now)

    def tearDown(self):
        self.db.close()

    def later(self, **delta):
        self.now += timedelta(**delta)
        game.settle(self.db, UID, self.now)

    def p(self):
        return game.player(self.db, UID)

    def click_through_battle(self, quality=1.0):
        result = {"over": False}
        while not result["over"]:
            b = game.battle_view(self.db, UID, self.now)
            action = "attack" if b["turns_left"] else "continue"
            result = game.battle_turn(self.db, UID, self.now, action, quality)
        return result


class TestDailyRoutine(Basics):
    def test_game_day_changes_at_4(self):
        self.assertEqual(game.game_day(datetime(2026, 12, 8, 3, 59)).isoformat(), "2026-12-07")
        self.assertEqual(game.game_day(datetime(2026, 12, 8, 4, 0)).isoformat(), "2026-12-08")

    def test_check_gives_xp_and_gold(self):
        q = game.add_quest(self.db, UID, self.now, "Brush teeth", "daily", 2)
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.p()["xp"], 20)
        self.assertEqual(self.p()["gold"], 8)
        game.check_quest(self.db, UID, self.now, q)   # undo
        self.assertEqual(self.p()["xp"], 0)

    def test_undo_after_spending_leaves_a_debt(self):
        """Gold stopped at 0 once: check, spend, undo, check again paid twice, as often as you liked."""
        q = game.add_quest(self.db, UID, self.now, "Brush teeth", "daily", 2)
        game.check_quest(self.db, UID, self.now, q)   # +8 gold
        game.add_reward(self.db, UID, "Cake", 8)
        reward = self.db.execute("SELECT id FROM rewards WHERE user_id = ?", (UID,)).fetchone()["id"]
        game.buy_reward(self.db, UID, self.now, reward)
        game.check_quest(self.db, UID, self.now, q)   # undo: the 8 gold are spent already
        self.assertEqual(self.p()["gold"], -8)
        with self.assertRaises(game.GameError):   # in debt the shop waits
            game.buy_reward(self.db, UID, self.now, reward)
        game.check_quest(self.db, UID, self.now, q)   # checked again: pays the debt, nothing more
        self.assertEqual(self.p()["gold"], 0)

    def test_start_tomorrow_does_not_punish_today(self):
        game.add_quest(self.db, UID, self.now, "Read", "daily", 2, start=TOMORROW)
        self.later(days=1)
        self.assertIsNone(game.open_battle(self.db, UID))

    def test_start_today_punishes_right_away(self):
        game.add_quest(self.db, UID, self.now, "Read", "daily", 2)
        self.later(days=1)
        self.assertEqual(len(json.loads(game.open_battle(self.db, UID)["plan"])["attacks"]), 1)

    def test_start_not_in_the_past(self):
        with self.assertRaises(game.GameError):
            game.add_quest(self.db, UID, self.now, "Read", "daily", 2, start="2026-12-01")

    def test_bad_rhythm_gives_error_key(self):
        with self.assertRaises(game.GameError) as e:
            game.add_quest(self.db, UID, self.now, "Read", "daily", 2, "* *")
        self.assertEqual(e.exception.key, "rhythm.three_fields")

    def test_rhythm_is_respected(self):
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 2, "* * 2,4")   # Tue, Thu
        self.later(days=1)              # Monday: not due, no battle
        self.assertIsNone(game.open_battle(self.db, UID))
        self.later(days=1)              # Tuesday was due
        self.assertIsNotNone(game.open_battle(self.db, UID))

    def test_missed_day_costs_60_percent(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 1, start=TOMORROW)
        game.add_quest(self.db, UID, self.now, "B", "daily", 3, start=TOMORROW)
        self.later(days=1)              # Tuesday: quests count from now on
        self.later(days=1)              # Wednesday: battle for Tuesday
        hp_before = self.p()["hp"]
        self.click_through_battle()
        boss = game.active_boss(self.db, UID, "2026-12-09", self.now)
        loss = hp_before - self.p()["hp"]
        kept = 1 - game.protection_percent(self.db, UID) / 100
        self.assertAlmostEqual(loss, 60 * boss["strength"] * kept, delta=2)

    def test_deleting_on_the_same_day_does_not_help(self):
        q = game.add_quest(self.db, UID, self.now, "Trash", "daily", 2, start=TOMORROW)
        self.later(days=1)
        game.delete_quest(self.db, UID, self.now, q)
        self.later(days=1)
        plan = json.loads(game.open_battle(self.db, UID)["plan"])
        self.assertEqual(len(plan["attacks"]), 1)

    def test_pause_only_in_advance(self):
        with self.assertRaises(game.GameError):
            game.set_pause(self.db, UID, self.now, game.game_day(self.now).isoformat())
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 3, start=TOMORROW)
        game.set_pause(self.db, UID, self.now, "2026-12-08")
        self.later(days=2)              # Tuesday is paused, so no battle for it
        self.assertIsNone(game.open_battle(self.db, UID))

    def test_overdue_todo_attacks_every_day(self):
        game.add_quest(self.db, UID, self.now, "Taxes", "todo", 3, due="2026-12-07")
        self.later(days=1)
        self.assertEqual(len(json.loads(game.open_battle(self.db, UID)["plan"])["attacks"]), 1)
        self.click_through_battle()
        self.later(days=1)
        self.assertEqual(len(json.loads(game.open_battle(self.db, UID)["plan"])["attacks"]), 1)

    def test_due_today_is_not_overdue_yet(self):
        game.add_quest(self.db, UID, self.now, "Taxes", "todo", 3, due="2026-12-07")
        q = game.state(self.db, UID, self.now)["quests"][0]
        self.assertTrue(q["due_is_today"])
        self.assertFalse(q["overdue"])
        self.later(days=1)   # the next day it is overdue and no longer "today"
        q = game.state(self.db, UID, self.now)["quests"][0]
        self.assertFalse(q["due_is_today"])
        self.assertTrue(q["overdue"])

    def test_events_store_key_and_values(self):
        event = self.db.execute("SELECT * FROM events ORDER BY id LIMIT 1").fetchone()
        self.assertEqual(event["key"], "event.welcome")
        self.assertEqual(json.loads(event["params"]), {})


class TestDayChange(Basics):
    """Each account picks its own day change (0-6 o'clock), but never so that a day is skipped or repeated:
    a change that would move today's game day waits for the next one (accounts.set_clock)."""
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'nora', 'x')", (UID,))
        # The account's clock is the test's clock (no time zone, no time travel).
        patcher = mock.patch.object(accounts, "clock", lambda zone: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)

    def account(self):
        return accounts.get(self.db, UID)

    def test_midnight(self):
        self.assertFalse(accounts.set_clock(self.db, UID, hour=0))   # Monday 8:00: same day under 4:00 and 0:00
        self.later(hours=15, minutes=59)                 # Monday 23:59: still Monday
        self.assertEqual(self.p()["settled_until"], "2026-12-06")
        self.later(minutes=1)                            # Tuesday 0:00: Monday is settled, not at 4:00
        self.assertEqual(game.today_of(self.db, UID, self.now).isoformat(), TOMORROW)
        self.assertEqual(self.p()["settled_until"], "2026-12-07")
        self.assertEqual(game.state(self.db, UID, self.now)["day_change_hour"], 0)

    def test_waits_for_the_next_game_day(self):
        self.later(hours=18)                             # Tuesday 2:00: game day Monday under 4:00, Tuesday under 0:00
        self.assertTrue(accounts.set_clock(self.db, UID, hour=0))
        self.assertEqual(game.day_change_hour(self.db, UID), 4)            # Monday stays Monday
        self.assertEqual(accounts.view(self.account())["clock_next"], {"day_change_hour": 0, "timezone": ""})
        self.later(hours=1)                              # 3:00: still not the same day
        accounts.apply_clock(self.db, self.account())
        self.assertEqual(game.day_change_hour(self.db, UID), 4)
        self.later(hours=1)                              # Tuesday 4:00: Tuesday under both clocks
        accounts.apply_clock(self.db, self.account())
        self.assertEqual(game.day_change_hour(self.db, UID), 0)
        self.assertIsNone(self.account()["clock_next"])

    def test_same_day_counts_at_once_and_cancels(self):
        self.later(hours=18)                             # Tuesday 2:00
        accounts.set_clock(self.db, UID, hour=0)         # waits …
        self.assertFalse(accounts.set_clock(self.db, UID, hour=3))   # … 3:00 keeps Monday: counts at once
        self.assertEqual(game.day_change_hour(self.db, UID), 3)
        self.assertIsNone(self.account()["clock_next"])

    def test_bad_values(self):
        for value in (7, -1, True, "3", 2.0):
            with self.assertRaises(game.GameError):
                accounts.set_clock(self.db, UID, hour=value)
        self.assertEqual(game.day_change_hour(self.db, UID), game.DAY_CHANGE_HOUR)


class TestGameSettings(Basics):
    """Battle deadline and difficulty per account. Difficulty counts from tomorrow, so it can't dodge a bad day."""
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'nora', 'x')", (UID,))

    def test_difficulty_from_tomorrow(self):
        a = game.add_quest(self.db, UID, self.now, "A", "todo", 3)
        b = game.add_quest(self.db, UID, self.now, "B", "todo", 3)
        game.set_difficulty(self.db, UID, self.now, "hard")
        s = game.state(self.db, UID, self.now)
        self.assertEqual((s["difficulty"], s["difficulty_tomorrow"]), ("normal", "hard"))
        game.check_quest(self.db, UID, self.now, a)
        self.assertEqual(self.p()["gold"], 12)            # Monday: still normal, 4 gold × weight 3
        self.later(days=1)
        game.check_quest(self.db, UID, self.now, b)
        self.assertEqual(self.p()["gold"], 12 + 15)       # Tuesday: hard, × 1.25
        game.check_quest(self.db, UID, self.now, b)       # taking it back takes exactly that back
        self.assertEqual(self.p()["gold"], 12)

    def test_picking_today_again_cancels(self):
        game.set_difficulty(self.db, UID, self.now, "easy")
        game.set_difficulty(self.db, UID, self.now, "normal")
        self.assertEqual(game.difficulty_on(self.db, UID, TOMORROW), "normal")
        with self.assertRaises(game.GameError):
            game.set_difficulty(self.db, UID, self.now, "godmode")

    def lost_hp(self, level):
        """HP lost when the whole Tuesday is missed, playing on `level` since Tuesday."""
        self.tearDown()   # a fresh game for every level
        self.setUp()
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        game.set_difficulty(self.db, UID, self.now, level)
        self.later(days=2)
        self.assertEqual(game.read_plan(game.open_battle(self.db, UID))["difficulty"], level)
        self.result = self.click_through_battle()["result"]
        return 100 - self.p()["hp"]

    def test_damage_scales(self):
        normal = self.lost_hp("normal")
        self.assertAlmostEqual(self.lost_hp("easy"), normal * 0.5, delta=1)
        self.assertAlmostEqual(self.lost_hp("hard"), normal * 1.5, delta=1)
        self.lost_hp("hardcore")
        self.assertEqual(self.result, "death")            # hardcore: a fully missed day kills

    def test_hardcore_does_not_heal(self):
        for level, healed in (("normal", 60), ("hardcore", 50)):
            self.tearDown()
            self.setUp()
            q = game.add_quest(self.db, UID, self.now, "A", "daily", 2)
            game.set_difficulty(self.db, UID, self.now, level)
            self.later(days=1)                            # the difficulty counts from Tuesday on
            game.set_player(self.db, UID, hp=50)
            game.check_quest(self.db, UID, self.now, q)   # Tuesday without a miss
            self.click_through_battle()                   # Monday's battle (missed, before the change)
            self.later(days=1)
            game.set_player(self.db, UID, hp=50)
            self.click_through_battle()                   # Tuesday's battle: good day
            self.assertEqual(self.p()["hp"], healed)

    def test_old_battles_play_normal(self):
        self.assertEqual(game.read_plan({"plan": "{}"})["difficulty"], "normal")

    def test_battle_deadline(self):
        game.set_battle_deadline(self.db, UID, 20)
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        self.later(days=2)
        self.assertEqual(game.open_battle(self.db, UID)["deadline"], "2026-12-09T20:00:00")
        self.later(hours=11, minutes=59)                  # Wednesday 19:59: still yours
        self.assertIsNotNone(game.open_battle(self.db, UID))
        self.later(minutes=1)
        self.assertIsNone(game.open_battle(self.db, UID))
        for value in (7, 24, True, "12", 12.0):
            with self.assertRaises(game.GameError):
                game.set_battle_deadline(self.db, UID, value)


class TestBattle(Basics):
    def test_joker_only_works_equipped_not_in_battle(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        self.db.execute("INSERT INTO inventory (user_id, item) VALUES (?, 'joker')", (UID,))
        self.later(days=2)
        joker = self.db.execute("SELECT id FROM inventory WHERE item = 'joker'").fetchone()["id"]
        with self.assertRaises(game.GameError) as e:
            game.battle_turn(self.db, UID, self.now, "item", inventory_id=joker)
        self.assertEqual(e.exception.key, "error.joker_passive")

    def test_death_costs_level_and_gold(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        game.set_player(self.db, UID, level=3, gold=101, hp=5)
        self.later(days=2)
        result = self.click_through_battle()
        self.assertEqual(result["result"], "death")
        p = self.p()
        self.assertEqual((p["level"], p["gold"], p["hp"], p["streak"]), (2, 50, 100, 0))

    def test_death_keeps_a_debt_whole(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        game.set_player(self.db, UID, level=3, gold=-7, hp=5)
        self.later(days=2)
        self.assertEqual(self.click_through_battle()["result"], "death")
        self.assertEqual(self.p()["gold"], -7)   # -7 // 2 would be -4: dying must not pay off a debt

    def test_armor_wears_down(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        self.later(days=2)
        self.click_through_battle()
        vest = self.db.execute("SELECT durability FROM inventory WHERE item = 'leather_vest'").fetchone()
        self.assertLess(vest["durability"], 100)

    def test_auto_battle_after_deadline(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        self.later(days=2, hours=4)     # Wednesday 12:00 = deadline for Tuesday
        self.assertIsNone(game.open_battle(self.db, UID))
        self.assertLess(self.p()["hp"], 100)

    def test_boss_victory_brings_egg(self):
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        self.db.execute("UPDATE bosses SET hp = 1")
        game.check_quest(self.db, UID, self.now, q)
        self.later(hours=20)            # Tuesday 8:00, battle for Monday is open
        result = self.click_through_battle()
        self.assertEqual(result["result"], "victory")
        self.assertIsNotNone(game.pet(self.db, UID))
        self.assertIsNone(game.pet(self.db, UID)["name"])   # no name yet: the app shows the species

    def test_sadness_depends_on_care(self):
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (1, 'fox')")
        for i in range(1, 8):              # a perfect week
            self.db.execute("INSERT INTO days (user_id, day, planned, done) VALUES (1, ?, 4, 4)",
                            (game.day_plus("2026-12-07", -i),))
        game.death(self.db, UID, self.now, "2026-12-07", {"difficulty": "normal"}, [])
        self.assertEqual(game.pet(self.db, UID)["sad_until"], "2026-12-08")   # only 1 day

    def test_level_drop_only_for_new_highest_level(self):
        game.set_player(self.db, UID, level=2, best_level=5)
        count = self.db.execute("SELECT COUNT(*) FROM inventory").fetchone()[0]
        game.give_xp(self.db, UID, self.now, game.xp_needed(2), [])
        self.assertEqual(self.p()["level"], 3)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM inventory").fetchone()[0], count)

    def test_battle_log_stores_keys(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2)
        game.add_quest(self.db, UID, self.now, "B", "daily", 2)
        self.later(days=1)
        game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        log = game.battle_view(self.db, UID, self.now)["log"]
        self.assertTrue(all("key" in m and "params" in m for m in log))


class TestTurns(Basics):
    def plan(self):
        return json.loads(game.open_battle(self.db, UID)["plan"])

    def test_one_turn_per_missed_quest(self):
        ids = [game.add_quest(self.db, UID, self.now, f"Q{i}", "daily", 2) for i in range(4)]
        game.check_quest(self.db, UID, self.now, ids[0])
        self.later(days=1)
        p = self.plan()
        self.assertEqual((len(p["attacks"]), p["turns"], p["budget"]), (3, 3, 2))

    def test_perfect_day_ten_percent_rounded_up(self):
        for count, turns in [(1, 1), (10, 1), (11, 2), (25, 3)]:
            self.tearDown()   # start over with a fresh database for every case
            self.setUp()
            for i in range(count):
                game.check_quest(self.db, UID, self.now, game.add_quest(self.db, UID, self.now, f"Q{i}", "daily", 1))
            self.later(days=1)
            self.assertEqual(self.plan()["turns"], turns, f"{count} quests")

    def test_bad_day_does_not_deal_more_damage(self):
        """The budget is spread over the turns: more turns do not mean more total damage."""
        good = {"turns": 1, "budget": 10, "attacks": []}
        bad = {"turns": 8, "budget": 2, "attacks": [{}] * 8}
        total = lambda p: game.max_damage(self.db, UID, 1, p) * p["turns"]   # noqa: E731
        self.assertGreater(total(good), total(bad))

    def test_nothing_done_no_damage_to_boss(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2)
        self.later(days=1)
        boss_before = game.active_boss(self.db, UID, "2026-12-07", self.now)["hp"]
        game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.assertEqual(game.active_boss(self.db, UID, "2026-12-07", self.now)["hp"], boss_before)


class TestTwoPlayers(Basics):
    """Every account has its own game. Nothing may leak from one to the other."""
    OTHER = 2

    def setUp(self):
        super().setUp()
        game.settle(self.db, self.OTHER, self.now)

    def test_games_are_separate(self):
        q = game.add_quest(self.db, UID, self.now, "Mine", "todo")
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(game.player(self.db, self.OTHER)["xp"], 0)
        self.assertEqual(game.state(self.db, self.OTHER, self.now)["quests"], [])

    def test_cannot_touch_foreign_things(self):
        q = game.add_quest(self.db, UID, self.now, "Mine", "todo")
        with self.assertRaises(game.GameError):
            game.check_quest(self.db, self.OTHER, self.now, q)
        item = self.db.execute("SELECT id FROM inventory WHERE user_id = ?", (UID,)).fetchone()["id"]
        with self.assertRaises(game.GameError):
            game.equip(self.db, self.OTHER, self.now, item)
        game.delete_quest(self.db, self.OTHER, self.now, q)   # does nothing for a foreign quest
        self.assertEqual(len(game.state(self.db, UID, self.now)["quests"]), 1)

    def test_battles_are_separate(self):
        game.add_quest(self.db, UID, self.now, "Brush teeth", "daily")
        game.close_day(self.db, UID, self.now)
        self.assertIsNotNone(game.battle_view(self.db, UID, self.now))
        self.assertIsNone(game.battle_view(self.db, self.OTHER, self.now))


class TestRhythm(unittest.TestCase):
    MON, SAT, FIRST = date(2026, 12, 7), date(2026, 12, 12), date(2026, 12, 1)   # Dec 1 is a Tuesday

    def test_weekdays(self):
        self.assertTrue(rhythm.matches("* * 1-5", self.MON))
        self.assertFalse(rhythm.matches("* * 1-5", self.SAT))
        self.assertTrue(rhythm.matches("* * 0", date(2026, 12, 13)))   # 0 and 7 = Sunday
        self.assertTrue(rhythm.matches("* * 7", date(2026, 12, 13)))

    def test_days_of_month_and_months(self):
        self.assertTrue(rhythm.matches("1,15 * *", self.FIRST))
        self.assertFalse(rhythm.matches("1 1-6 *", self.FIRST))      # only Jan to Jun
        self.assertTrue(rhythm.matches("*/2 * *", date(2026, 12, 3)))   # 1st, 3rd, 5th, …
        self.assertFalse(rhythm.matches("*/2 * *", date(2026, 12, 4)))

    def test_day_or_weekday_like_cron(self):
        self.assertTrue(rhythm.matches("1 * 1", self.FIRST))   # 1st of the month
        self.assertTrue(rhythm.matches("1 * 1", self.MON))     # or Monday
        self.assertFalse(rhythm.matches("1 * 1", self.SAT))

    def test_invalid(self):
        for wrong in ["", "* *", "32 * *", "* 13 *", "a * *", "*/0 * *", "5-1 * *"]:
            with self.assertRaises(rhythm.RhythmError, msg=wrong):
                rhythm.parse(wrong)

    def test_upcoming_and_describe(self):
        self.assertEqual(rhythm.upcoming("* * 1", self.MON, 2), [self.MON, date(2026, 12, 14)])
        self.assertEqual(rhythm.describe("* * 1,3,5"), {"days": [], "weekdays": [1, 3, 5], "months": []})
        self.assertEqual(rhythm.describe("1,15 * *"), {"days": [1, 15], "weekdays": [], "months": []})
        self.assertIsNone(rhythm.describe("nonsense"))

    def test_every_x_days_counts_across_month_ends(self):
        expr = "every 3 2026-11-29"
        self.assertEqual(rhythm.upcoming(expr, date(2026, 11, 1), 3),
                         [date(2026, 11, 29), date(2026, 12, 2), date(2026, 12, 5)])   # never before the anchor
        self.assertEqual(rhythm.describe(expr), {"every": 3, "anchor": "2026-11-29"})
        self.assertEqual(rhythm.frequency("every 90 2026-12-01", self.MON), 1 / 90)

    def test_every_x_days_invalid(self):
        for wrong in ["every", "every 3", "every 1 2026-12-01", "every 366 2026-12-01", "every x 2026-12-01",
                      "every 3 20261201", "every 3 2026-12-01 *"]:
            with self.assertRaises(rhythm.RhythmError, msg=wrong):
                rhythm.check(wrong)

    def test_same_days(self):
        self.assertTrue(rhythm.same_days("every 3 2026-12-01", "every 3 2026-12-10"))    # 9 days = 3 steps
        self.assertFalse(rhythm.same_days("every 3 2026-12-01", "every 3 2026-12-11"))
        self.assertFalse(rhythm.same_days("every 3 2026-12-01", "every 4 2026-12-01"))
        self.assertFalse(rhythm.same_days("every 3 2026-12-01", "* * *"))


class TestStreaks(Basics):
    def dailies(self, count):
        return [game.add_quest(self.db, UID, self.now, f"Q{i}", "daily", 2, start=TOMORROW) for i in range(count)]

    def quest(self, qid):
        return self.db.execute("SELECT * FROM quests WHERE id = ?", (qid,)).fetchone()

    def test_share_by_count(self):
        status = lambda n_due, n_done: game.streak_status([None] * (n_due - n_done), [None] * n_done)
        self.assertEqual(status(1, 0)["needed"], 1)       # at least 1
        self.assertEqual(status(3, 1)["needed"], 2)       # 35 % of 3 = 1.05, rounded up
        self.assertEqual(status(20, 7)["met"], True)      # 7, not 8: 20 * 0.35 is 7.000000000000001
        self.assertEqual(status(21, 7)["met"], False)     # 7.35 rounds up to 8
        self.assertEqual(status(0, 0)["needed"], 0)       # nothing due: neutral
        self.assertEqual(status(0, 0)["met"], False)

    def joker(self, equip=True):
        self.db.execute("INSERT INTO inventory (user_id, item) VALUES (?, 'joker')", (UID,))
        jid = self.db.execute("SELECT id FROM inventory WHERE item = 'joker'").fetchone()["id"]
        if equip:
            game.equip(self.db, UID, self.now, jid)
        return jid

    def has_joker(self):
        return self.db.execute("SELECT 1 FROM inventory WHERE item = 'joker'").fetchone() is not None

    def test_four_of_ten_keep_the_streak_three_do_not(self):
        ids = self.dailies(10)                            # 35 % of 10 = 3.5, so 4 needed
        self.later(days=1)                                # Tuesday: the quests start
        for done, streak in ((4, 1), (3, 0)):             # Tuesday 4 done, Wednesday 3 done
            for q in ids[:done]:
                game.check_quest(self.db, UID, self.now, q)
            self.later(days=1)                            # next morning: yesterday is settled
            self.assertNotEqual(self.click_through_battle()["result"], "death")   # dying would reset it too
            self.assertEqual(self.p()["streak"], streak)

    def test_nothing_done_breaks_it_unless_a_joker_is_equipped(self):
        self.dailies(2)
        game.set_player(self.db, UID, streak=3)
        self.joker(equip=False)
        self.later(days=2)
        self.click_through_battle()                       # not equipped: does not help
        self.assertEqual(self.p()["streak"], 0)
        self.assertTrue(self.has_joker())

    def test_equipped_joker_saves_it_after_surviving(self):
        self.dailies(2)
        game.set_player(self.db, UID, streak=3)
        self.joker()
        self.later(days=2)
        self.assertTrue(self.has_joker())                 # not yet at the day change …
        self.click_through_battle()
        self.assertEqual(self.p()["streak"], 3)           # … but after the battle: saved
        self.assertFalse(self.has_joker())                # and used up

    def test_joker_stays_when_you_die(self):
        game.DEATH_ITEM_LOSS_CHANCE, old = 0, game.DEATH_ITEM_LOSS_CHANCE   # no random item loss here
        self.addCleanup(setattr, game, "DEATH_ITEM_LOSS_CHANCE", old)
        self.dailies(2)
        game.set_player(self.db, UID, streak=3, hp=5)
        self.joker()
        self.later(days=2)
        self.assertEqual(self.click_through_battle()["result"], "death")
        self.assertEqual(self.p()["streak"], 0)
        self.assertTrue(self.has_joker())                 # the streak is gone anyway, the joker is kept

    def test_beating_the_boss_counts_even_below_the_share(self):
        ids = self.dailies(20)                            # 35 % = 7 needed
        self.later(days=1)
        game.check_quest(self.db, UID, self.now, ids[0])  # only 1 done (with 0 done you deal no damage)
        game.close_day(self.db, UID, self.now)            # fight right away
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)   # the boss appears on first use
        self.db.execute("UPDATE bosses SET hp = 1 WHERE user_id = ?", (UID,))
        self.assertEqual(self.click_through_battle()["result"], "victory")
        self.assertEqual(self.p()["streak"], 1)

    def test_closing_early_is_final_for_that_day(self):
        game.DEATH_ITEM_LOSS_CHANCE, old = 0, game.DEATH_ITEM_LOSS_CHANCE
        self.addCleanup(setattr, game, "DEATH_ITEM_LOSS_CHANCE", old)
        self.dailies(2)
        game.set_player(self.db, UID, streak=3)
        self.joker()
        self.later(days=1)                                # Tuesday 8:00
        game.close_day(self.db, UID, self.now)            # Tuesday, nothing done
        game.set_player(self.db, UID, hp=5)
        self.click_through_battle()                       # died: streak 0, joker kept
        self.later(hours=20)                              # Wednesday 4:00: Tuesday is not checked again
        self.assertEqual(self.p()["streak"], 0)
        self.assertTrue(self.has_joker())
        self.later(days=1)                                # Wednesday missed, streak is 0: joker not wasted
        self.click_through_battle()
        self.assertTrue(self.has_joker())

    def test_quest_streak_counts_scheduled_days_and_resets(self):
        a, b = self.dailies(2)
        self.later(days=1)
        game.check_quest(self.db, UID, self.now, a)
        self.later(days=1)
        self.assertEqual((self.quest(a)["streak"], self.quest(b)["streak"]), (1, 0))
        plan = game.read_plan(game.open_battle(self.db, UID))
        self.assertEqual(plan["attacks"][0]["quest_id"], b)   # so a later item can give it back

    def test_quest_streak_counts_occurrences_not_time(self):
        # Only on Mondays: the days in between neither raise nor break the streak.
        q = game.add_quest(self.db, UID, self.now, "Weekly", "daily", 2, "* * 1", start=TOMORROW)
        for week in (1, 2):
            self.later(days=7 if week == 1 else 6)        # to the next Monday
            game.check_quest(self.db, UID, self.now, q)
            self.later(days=1)                            # Monday is settled on Tuesday
            self.assertEqual(self.quest(q)["streak"], week)
            self.click_through_battle()
        self.later(days=6)                                # Tuesday to Sunday: not scheduled
        self.assertEqual(self.quest(q)["streak"], 2)
        self.later(days=1)                                # this Monday missed: settled on Tuesday
        self.assertEqual(self.quest(q)["streak"], 0)

    def test_streak_bonus_is_shown_apart_and_taken_back_exactly(self):
        (a,) = self.dailies(1)
        self.later(days=1)
        self.db.execute("UPDATE quests SET streak = 4 WHERE id = ?", (a,))   # +20 %
        xp, gold = self.p()["xp"], self.p()["gold"]
        messages = game.check_quest(self.db, UID, self.now, a)
        self.assertEqual([m["key"] for m in messages], ["msg.quest_done", "msg.streak_bonus"])
        self.assertEqual(messages[1]["params"], {"xp": 4, "gold": 2, "days": 4})
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (xp + 24, gold + 10))
        self.db.execute("UPDATE quests SET streak = 9 WHERE id = ?", (a,))   # changed meanwhile
        game.check_quest(self.db, UID, self.now, a)                          # take it back
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (xp, gold))

    def test_bonus_is_capped(self):
        self.assertEqual(game.streak_bonus(self.db, UID, "2026-12-07", {"streak": 30, "weight": 2}), (10, 4))   # +50 % of 20 XP / 8 gold



class TestJesterAndHints(Basics):
    def setUp(self):
        super().setUp()
        self.ids = [game.add_quest(self.db, UID, self.now, f"Q{i}", "daily", 2, start=TOMORROW) for i in range(4)]
        self.later(days=1)                                # Tuesday: the quests start

    def give(self, item, equip=False):
        self.db.execute("INSERT INTO inventory (user_id, item) VALUES (?, ?)", (UID, item))
        iid = self.db.execute("SELECT MAX(id) AS id FROM inventory").fetchone()["id"]
        if equip:
            game.equip(self.db, UID, self.now, iid)
        return iid

    def streak(self, qid):
        return self.db.execute("SELECT streak FROM quests WHERE id = ?", (qid,)).fetchone()["streak"]

    def test_jester_blocks_and_gives_the_streak_back(self):
        self.db.execute("UPDATE quests SET streak = 5")   # all four had a streak of 5 …
        self.later(days=1)                                # … and were missed on Tuesday
        first = game.read_plan(game.open_battle(self.db, UID))["attacks"][0]["quest_id"]
        self.assertEqual(self.streak(first), 0)
        jester = self.give("jester")
        r = game.battle_turn(self.db, UID, self.now, "item", inventory_id=jester)
        self.assertEqual([m["key"] for m in r["messages"]],
                         ["msg.shield_on", "battle.jester_blocks", "battle.jester_restores"])
        self.assertEqual(self.streak(first), 5)
        self.assertEqual(self.p()["hp"], game.HP_MAX)    # blocked
        self.assertEqual(game.battle_view(self.db, UID, self.now)["turns_left"], 3)   # it cost the turn

    def test_jester_is_kept_when_nothing_is_left_to_block(self):
        for q in self.ids:
            game.check_quest(self.db, UID, self.now, q)
        self.later(days=1)                                # perfect day: no boss attack
        jester = self.give("jester")
        with self.assertRaises(game.GameError) as e:
            game.battle_turn(self.db, UID, self.now, "item", inventory_id=jester)
        self.assertEqual(e.exception.key, "error.no_attack_left")
        self.assertIsNotNone(self.db.execute("SELECT 1 FROM inventory WHERE id = ?", (jester,)).fetchone())

    def test_battle_messages_carry_what_the_animation_needs(self):
        self.later(days=1)                                # all four (2 stars) missed on Tuesday
        game.open_battle(self.db, UID)
        half = self.give("half_shield")
        item, boss = game.battle_turn(self.db, UID, self.now, "item", inventory_id=half)["messages"]
        self.assertEqual(item["effect"], "half")
        self.assertEqual((boss["tier"], boss["guard"]), (2, "half"))   # tier = stars of the quest
        me = game.battle_turn(self.db, UID, self.now, "attack", quality=1.0)["messages"]
        self.assertEqual(me[0]["tier"], 3)
        self.assertIsNone(me[-1]["guard"])                # no shield this time

    def test_hit_tier_follows_the_slider(self):
        self.assertEqual([game.hit_tier(q) for q in (0.15, 0.59, 0.6, 0.99, 1.0)], [1, 1, 2, 2, 3])

    def pet_with_glasses(self):
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (?, 'fox')", (UID,))
        self.give("xray_glasses", equip=True)

    def hint(self):
        return game.battle_view(self.db, UID, self.now)["hint"]

    def test_prediction_before_every_attack(self):
        self.pet_with_glasses()
        self.later(days=1)                                # all four missed on Tuesday
        a = [x["title"] for x in game.read_plan(game.open_battle(self.db, UID))["attacks"]]
        first = self.hint()                               # before the first attack: like a green hit
        self.assertEqual((first["level"], len(first["candidates"])), (2, 2))
        self.assertIn(a[0], first["candidates"])
        self.assertEqual(self.hint(), first)              # stored: reloading rolls nothing new
        game.battle_turn(self.db, UID, self.now, "attack", 1.0)    # gold middle: the one attacker
        self.assertEqual(self.hint(), {"level": 3, "candidates": [a[1]], "cards": []})
        game.battle_turn(self.db, UID, self.now, "attack", 0.15)   # miss: still level 1
        h = self.hint()
        self.assertEqual((h["level"], sorted(h["candidates"])), (1, sorted(a[2:])))   # only 2 left
        self.assertEqual([c["kind"] for c in h["cards"]], ["weight"])
        game.battle_turn(self.db, UID, self.now, "attack", 0.7)    # the last attack is predicted too
        self.assertEqual(self.hint()["candidates"], [a[3]])

    def test_no_bubble_without_glasses_and_a_reason_when_the_pet_sees_nothing(self):
        self.later(days=1)
        self.assertIsNone(self.hint())                    # no pet, no glasses: no bubble
        self.db.execute("UPDATE battles SET state = json_remove(state, '$.hint')")
        self.pet_with_glasses()
        game.battle_turn(self.db, UID, self.now, "item", inventory_id=self.give("healing_potion"))
        self.assertEqual(self.hint(), {"reason": "item"})   # it watched you, not the boss
        self.db.execute("UPDATE pet SET sad_until = '2026-12-31'")
        with mock.patch.object(game, "HINT_SAD_FORGET", 1.0):
            game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.assertEqual(self.hint(), {"reason": "sad"})

    def test_hint_level_from_hit_and_care(self):
        day = "2026-12-09"
        level = lambda q: game.hint_level(self.db, UID, day, q)
        self.assertEqual((level(1.0), level(0.7), level(0.15)), (3, 2, 1))   # no history: care 50 %
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause) VALUES (?, '2026-12-08', 8, 2, 0)", (UID,))
        self.assertEqual((level(1.0), level(0.7), level(0.15)), (2, 1, 1))   # care 25 %: one worse, never below 1

    def test_boss_opens_with_the_least_important_quest(self):
        for qid, streak, weight in zip(self.ids, (5, 0, 3, 0), (2, 3, 1, 1)):
            self.db.execute("UPDATE quests SET streak = ?, weight = ? WHERE id = ?", (streak, weight, qid))
        self.later(days=1)
        first = game.read_plan(game.open_battle(self.db, UID))["attacks"][0]
        self.assertEqual(first["quest_id"], self.ids[3])   # streak 0 before weight, then the lightest

    def test_a_quest_attacking_several_times_is_only_once_a_candidate(self):
        self.pet_with_glasses()
        plan = {"attacks": [{"title": "Move"}, {"title": "Q1"}, {"title": "Move"}, {"title": "Move"}]}
        hint = game.make_hint(self.db, UID, "2026-12-08", plan, {"attack_i": 0}, 0.0)   # level 1: up to 3 names
        self.assertEqual(sorted(hint["candidates"]), ["Move", "Q1"])   # "Move" twice would give it away

    def test_glasses_go_on_the_pet_slot(self):
        a, b = self.give("xray_glasses", equip=True), self.give("xray_glasses", equip=True)
        on = [r["id"] for r in self.db.execute("SELECT id FROM inventory WHERE equipped = 1 AND item = 'xray_glasses'")]
        self.assertEqual(on, [b])                         # only one pair at a time



class TestPet(Basics):
    def test_pet_damage_is_spread_over_the_turns(self):
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, 'fox', 4)", (UID,))
        bite = lambda turns: game.pet_damage(self.db, UID, "2026-12-09", turns)
        self.assertEqual(bite(1), 22)                     # (5 + 2.5 × 4) × 50 % care × 3 bites = 22.5
        self.assertEqual(bite(6) * 6, 24)                 # six small bites: about the same in total, not 6× more
        self.db.execute("UPDATE pet SET sad_until = '2026-12-31'")
        self.assertEqual(bite(1), 4)                      # sad: only 20 %

class TestDevMode(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password, role) VALUES (?, 'tina', 'x', 'tester')", (UID,))

    def dev(self, tool, **data):
        return game.dev_tool(self.db, UID, self.now, tool, **data)

    def keys(self):
        return [e["key"] for e in self.db.execute("SELECT key FROM events WHERE user_id = ?", (UID,))]

    def test_tools_only_after_switching_on(self):
        with self.assertRaises(game.GameError) as e:
            self.dev("gold")
        self.assertEqual(e.exception.key, "error.dev_off")
        game.dev_enable(self.db, UID, self.now)
        self.assertTrue(game.is_test_account(self.db, UID))

    def test_tools_change_the_game_and_the_chronicle(self):
        game.dev_enable(self.db, UID, self.now)
        gold = self.p()["gold"]
        self.dev("gold")
        self.assertEqual(self.p()["gold"], gold + game.DEV_GOLD)
        self.dev("level")
        self.assertEqual(self.p()["level"], 2)
        game.set_player(self.db, UID, hp=10)
        self.dev("heal")
        self.assertEqual(self.p()["hp"], game.HP_MAX)
        self.dev("item", item="joker")
        self.assertTrue(self.db.execute("SELECT 1 FROM inventory WHERE item = 'joker'").fetchone())
        with self.assertRaises(game.GameError):
            self.dev("item", item="nonsense")
        for key in ["event.dev_enabled", "event.dev_gold", "event.dev_level", "event.dev_heal", "event.dev_item"]:
            self.assertIn(key, self.keys())

    def test_time_travel_only_forward_and_settles_the_day(self):
        game.dev_enable(self.db, UID, self.now)
        game.add_quest(self.db, UID, self.now, "Brush teeth", "daily", 2)
        self.dev("time", step="day_change")           # Monday 8:00 -> Tuesday 4:00
        self.assertEqual(game.time_offset(self.db, UID), 20 * 60)
        self.later(minutes=game.time_offset(self.db, UID))
        self.assertEqual(game.game_day(self.now).isoformat(), TOMORROW)
        self.assertIsNotNone(game.open_battle(self.db, UID))   # the missed Monday is settled
        with self.assertRaises(game.GameError):
            self.dev("time", step="back")

    def test_reset_keeps_the_test_badge(self):
        game.dev_enable(self.db, UID, self.now)
        game.add_quest(self.db, UID, self.now, "Brush teeth", "daily", 2)
        self.dev("level")
        self.dev("time", step="day")
        self.now += timedelta(days=1)                 # the time the server would pass in now
        self.dev("reset")
        self.assertEqual(self.p()["level"], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM quests").fetchone()[0], 0)
        self.assertEqual(game.time_offset(self.db, UID), 0)
        self.assertTrue(game.is_test_account(self.db, UID))
        self.assertEqual(self.keys(), ["event.welcome", "event.dev_reset"])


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

    def test_reminder_settings_change_right_away_and_only_where_they_fit(self):
        """A daily rings at a time (in 15 minute steps, the switch keeps the time), a to-do or project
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
        for bad in [{"remind_time": "8:15"}, {"remind_time": "08:10"}, {"remind_time": "24:00"}, {"remind_time": 815}]:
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


class TestStats(Basics):
    def today(self):
        return game.game_day(self.now).isoformat()

    def test_activity_counts_stars_and_only_good_habits(self):
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 1)
        good = game.add_quest(self.db, UID, self.now, "Water", "habit", 2)
        bad = game.add_quest(self.db, UID, self.now, "Snack", "habit", 3, bad=True)
        game.check_quest(self.db, UID, self.now, daily)
        game.check_quest(self.db, UID, self.now, todo)
        for _ in range(5):   # only the first HABIT_REWARDED_TAPS taps count, like their reward
            game.tap_habit(self.db, UID, self.now, good)
        game.tap_habit(self.db, UID, self.now, bad)   # a bad habit never makes the map greener
        s = game.stats(self.db, UID, self.now)
        today = s["heatmap"]["days"][-1]
        self.assertEqual(today["day"], self.today())
        self.assertEqual(today["stars"], 3 + 1 + 2 * game.HABIT_REWARDED_TAPS)
        self.assertEqual(today["level"], 1)   # the only active day
        self.assertEqual(s["heatmap"]["first"], (game.game_day(self.now) - timedelta(
            days=game.game_day(self.now).weekday(), weeks=game.HEATMAP_WEEKS - 1)).isoformat())
        self.assertEqual(s["totals"], {"created": 4, "done": 1 + 1 + 5, "dailies": 1, "todos": 1, "habit_taps": 5,
                                       "projects": 0})

    def test_habit_plan_counts_once(self):
        habit = game.add_quest(self.db, UID, self.now, "Read", "habit", 2)
        plan = game.add_quest(self.db, UID, self.now, "Read", "daily", 2, habit_id=habit)
        game.check_quest(self.db, UID, self.now, plan)
        self.assertEqual(game.stats(self.db, UID, self.now)["heatmap"]["days"][-1]["stars"], 2)

    def test_shades_follow_your_own_days(self):
        cuts = game.heat_cuts([0, 1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual([game.heat_level(v, cuts) for v in (0, 1, 2, 3, 4, 5, 6, 7, 8)], [0, 1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual(game.heat_level(5, game.heat_cuts([5])), 1)   # one active day: the first shade
        self.assertEqual(game.heat_cuts([0, 0]), [])

    def test_lives_from_the_chronicle(self):
        self.later(days=10)
        game.event(self.db, UID, self.now, "event.died")
        self.later(days=3)
        life = game.stats(self.db, UID, self.now)["life"]
        self.assertEqual((life["deaths"], life["alive_days"], life["longest_alive_days"]), (1, 3, 10))

    def test_logbooks(self):
        game.state(self.db, UID, self.now)   # the boss turns up when the app is opened
        s = game.stats(self.db, UID, self.now)
        found = {e["key"] for e in s["items"]["logbook"] if e["found"]}
        self.assertEqual(found, {item for item, _ in game.START_ITEMS})
        self.assertEqual(len(s["items"]["logbook"]), len(game.ITEMS))   # undiscovered ones are listed too
        self.assertEqual(sum(1 for e in s["bosses"]["logbook"] if e["found"]), 1)   # the first boss is met
        # A potion used up stays in the logbook.
        potion = self.db.execute("SELECT id FROM inventory WHERE item = 'healing_potion'").fetchone()[0]
        game.use_item(self.db, UID, self.now, potion)
        entry = next(e for e in game.stats(self.db, UID, self.now)["items"]["logbook"] if e["key"] == "healing_potion")
        self.assertEqual((entry["found"], entry["owned"]), (self.today(), 0))

    def test_old_games_get_their_logbook(self):
        game.state(self.db, UID, self.now)
        self.db.execute("DELETE FROM discoveries")
        database.backfill_discoveries(self.db)
        kinds = [r[0] for r in self.db.execute("SELECT kind FROM discoveries")]
        self.assertEqual((kinds.count("item"), kinds.count("boss")), (len(game.START_ITEMS), 1))

    def test_streak_lists_are_split_by_kind(self):
        for title, kind, bad in [("Run", "daily", False), ("Water", "habit", False), ("Snack", "habit", True)]:
            q = game.add_quest(self.db, UID, self.now, title, kind, 1, bad=bad)
            self.db.execute("UPDATE quests SET streak = 2, best_streak = 4 WHERE id = ?", (q,))
        st = game.stats(self.db, UID, self.now)["streak"]
        self.assertEqual([[q["title"] for q in st[k]] for k in ("dailies", "good_habits", "bad_habits")],
                         [["Run"], ["Water"], ["Snack"]])

    def fill_days(self, count, rate_of):
        """Settled days 1 to `count` days back; rate_of(day) gives the share done
        (planned is always 2), None leaves the day out."""
        self.db.execute("DELETE FROM days")
        for back in range(1, count + 1):
            day = game.game_day(self.now) - timedelta(days=back)
            if rate_of(day) is None:   # no settled day here
                continue
            self.db.execute("INSERT INTO days (user_id, day, planned, done) VALUES (?, ?, 2, ?)",
                            (UID, day.isoformat(), 2 * rate_of(day)))

    def test_review_ends_yesterday_and_compares_only_full_periods(self):
        self.fill_days(14, lambda day: 1 if (game.game_day(self.now) - day).days <= 7 else 0.5)
        daily = game.add_quest(self.db, UID, self.now, "Run", "daily", 3)
        game.check_quest(self.db, UID, self.now, daily)
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["rate"], week["before"]["rate"], week["partial"]), (100, 50, False))
        self.assertEqual(week["now"]["stars"], 0)   # today is not part of it yet
        month = game.stats(self.db, UID, self.now)["reviews"]["month"]
        self.assertTrue(month["partial"])
        self.assertIsNone(month["before"])   # days before the first game day are no "bad month"
        self.now += timedelta(days=1)   # one day later (without settling: stats only reads)
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["stars"], week["now"]["best_day"]["stars"]), (3, 3))

    def test_review_counts_bosses_and_deaths_of_the_period(self):
        self.fill_days(14, lambda day: 1)
        game.event(self.db, UID, self.now - timedelta(days=2), "event.boss_defeated", boss="x")
        game.event(self.db, UID, self.now - timedelta(days=10), "event.died")
        week = game.stats(self.db, UID, self.now)["reviews"]["week"]
        self.assertEqual((week["now"]["bosses"], week["now"]["deaths"]), (1, 0))
        self.assertEqual((week["before"]["bosses"], week["before"]["deaths"]), (0, 1))

    def test_nemesis_counts_by_quest_and_shows_todays_title(self):
        run = game.add_quest(self.db, UID, self.now, "Run", "daily", 1)
        tax = game.add_quest(self.db, UID, self.now, "Tax", "daily", 1)
        plans = [[run, tax], [run], [None]]   # None: an old battle from before quest_id was stored
        for back, attackers in enumerate(plans, start=1):
            day = (game.game_day(self.now) - timedelta(days=back)).isoformat()
            attacks = [{"title": "Old", "weight": 1, "share": 1} if q is None else
                       {"title": "Run" if q == run else "Tax", "weight": 1, "share": 1, "quest_id": q}
                       for q in attackers]
            self.db.execute("INSERT OR REPLACE INTO battles (user_id, day, deadline, plan, state) VALUES (?, ?, '', ?, '{}')",
                            (UID, day, json.dumps({"turns": 1, "budget": 0, "attacks": attacks})))
        self.db.execute("UPDATE quests SET title = 'Jog' WHERE id = ?", (run,))   # renamed later
        nemesis = game.stats(self.db, UID, self.now)["reviews"]["week"]["now"]["nemesis"]
        self.assertEqual(nemesis, {"title": "Jog", "attacks": 2})

    def test_best_weekday_needs_enough_days(self):
        def rate_of(day):
            if day.weekday() == 1:   # Tuesday: one perfect day only, that is not enough to be the best
                return 1 if (game.game_day(self.now) - day).days <= 7 else None
            return 1 if day.weekday() == 0 else 0.5
        self.fill_days(28, rate_of)
        days = game.stats(self.db, UID, self.now)["weekdays"]
        self.assertEqual(days["best"], 0)   # Monday, 4 perfect days
        self.assertEqual([days["days"][i]["rate"] for i in (0, 1, 2)], [100, 100, 50])

    def test_week_bars_leave_weeks_before_the_start_empty(self):
        self.fill_days(7, lambda day: 0.5)
        weeks = game.stats(self.db, UID, self.now)["weeks"]
        self.assertEqual(len(weeks), game.STATS_WEEKS)
        self.assertEqual(weeks[-1]["week"], game.game_day(self.now).isoformat())   # the test starts on a Monday
        self.assertEqual([w["rate"] for w in weeks[-3:]], [None, 50, None])

    def test_leaderboard_without_test_and_hidden_accounts(self):
        for uid, name, test, shown in [(1, "Anna", 0, 1), (2, "Tess", 1, 1), (3, "Hide", 0, 0)]:
            self.db.execute("INSERT INTO accounts (id, name, password, test_account, on_leaderboard)"
                            " VALUES (?, ?, 'x', ?, ?)", (uid, name, test, shown))
            game.settle(self.db, uid, self.now)
        board = game.stats(self.db, UID, self.now)["leaderboard"]
        self.assertEqual([(e["name"], e["me"]) for e in board], [("Anna", True)])
        self.assertNotIn("title", str(board))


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
             "crit": 1.47, "late": 0, "active_days": 3, "tasks": 3}])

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
        with mock.patch.object(game, "ARCHIVE_SIZE", 2):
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

    def test_archive_mixes_projects_todos_and_deleted_dailies_and_habits_newest_first(self):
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
        game.delete_quest(self.db, UID, self.now, daily)
        game.delete_quest(self.db, UID, self.now, habit)
        game.delete_quest(self.db, UID, self.now, water)
        self.assertEqual([e["title"] for e in game.archive(self.db, UID, self.now)["entries"]], ["Move"])  # deleted today: still counts
        self.later(days=1)
        entries = game.archive(self.db, UID, self.now)["entries"]
        # Same day: the newer quest first. The plan is not listed on its own.
        self.assertEqual([(e["kind"], e["title"]) for e in entries],
                         [("todo", "Taxes"), ("habit", "Water"), ("habit", "Snack"), ("daily", "Run"), ("project", "Move")])
        snack, run = entries[2], entries[3]
        self.assertEqual((snack["deleted_day"], snack["count"], snack["bad"], snack["rhythm_parts"]),
                         ("2026-12-08", 2, True, None))
        self.assertEqual((run["created_day"], run["deleted_day"], run["count"], run["weight"]), ("2026-12-07", "2026-12-08", 1, 3))
        self.assertIsNotNone(run["rhythm_parts"])
        # The filters show one kind each
        self.assertEqual([e["title"] for e in game.archive(self.db, UID, self.now, "deleted")["entries"]], ["Water", "Snack", "Run"])
        self.assertEqual([e["title"] for e in game.archive(self.db, UID, self.now, "project")["entries"]], ["Move"])

    def test_archive_leaves_out_what_went_along_and_unfinished_projects(self):
        done_pid, (task,) = self.project(tasks=1)
        game.add_quest(self.db, UID, self.now, "Work", "daily", work_of=done_pid)
        self.check(task)
        open_pid, _ = self.project(tasks=1)
        game.delete_quest(self.db, UID, self.now, open_pid)   # its tasks and daily go along, it was never finished
        self.later(days=1)
        game.delete_quest(self.db, UID, self.now, done_pid)
        self.later(days=1)
        entries = game.archive(self.db, UID, self.now)["entries"]
        self.assertEqual([(e["kind"], e["id"]) for e in entries], [("project", done_pid)])

    def test_archive_search_finds_title_or_note_in_any_case_also_beyond_the_first_page(self):
        game.add_quest(self.db, UID, self.now, "Äpfel kaufen", "todo")
        game.add_quest(self.db, UID, self.now, "Shop", "todo", note="Buy ÄPFEL and 50% off")
        for quest_id in [r["id"] for r in self.db.execute("SELECT id FROM quests WHERE kind = 'todo'")]:
            self.check(quest_id)
        with mock.patch.object(game, "ARCHIVE_SIZE", 1):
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
            self.assertEqual(game.archive(self.db, UID, self.now, "deleted", words="äpfel")["entries"], [])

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
            game.archived_project(self.db, UID, self.now, pid)   # finished today: not in the archive yet
        self.later(days=1)
        detail = game.archived_project(self.db, UID, self.now, pid)
        self.assertEqual(detail["note"], "Boxes from **Bob**")
        self.assertEqual([t["title"] for t in detail["task_list"]], ["Task 0", "Task 1"])
        self.assertEqual(detail["tasks"], 2)   # still the number, like in the list
        for quest_id in (a, 10**6, "x"):   # a task is no project
            with self.assertRaises(game.GameError):
                game.archived_project(self.db, UID, self.now, quest_id)
        with self.assertRaises(game.GameError):   # someone else's archive
            game.settle(self.db, 2, self.now)
            game.archived_project(self.db, 2, self.now, pid)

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
            game.archived_copy(self.db, UID, self.now, todo)
        game.delete_quest(self.db, UID, self.now, daily)
        game.delete_quest(self.db, UID, self.now, habit)
        self.later(days=1)
        copy = game.archived_copy(self.db, UID, self.now, todo)
        self.assertEqual((copy["kind"], copy["title"], copy["weight"], copy["due"], copy["note"]),
                         ("todo", "Taxes", 3, "2026-12-09", "Form A"))
        self.assertEqual(copy["checklist"], [{"text": "Receipts"}, {"text": "Sign"}])   # texts only, no ticks
        self.assertEqual(game.archived_copy(self.db, UID, self.now, daily)["rhythm"], "every 3 2026-12-07")
        snack = game.archived_copy(self.db, UID, self.now, habit)
        self.assertEqual((snack["bad"], snack["week_goal"]), (True, None))   # the limit waits in `pending` until next week
        for quest_id in (pid, task, 10**6):   # a project, a task (it is in its project's view), nothing
            with self.assertRaises(game.GameError):
                game.archived_copy(self.db, UID, self.now, quest_id)
        game.settle(self.db, 2, self.now)
        with self.assertRaises(game.GameError):   # someone else's archive
            game.archived_copy(self.db, 2, self.now, todo)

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
            game.purge_quest(self.db, UID, self.now, todo)
        self.later(days=1)
        game.delete_quest(self.db, UID, self.now, water)
        self.later(days=1)

        def counted():
            """Everything that counts: the game's numbers, days, battles, streaks, done days.
            Only the statistics' nemesis loses its title (it shows the quest's title of today)."""
            stats = re.sub(r'("nemesis": \{"title": )"[^"]*"', r'\1"…"', json.dumps(game.stats(self.db, UID, self.now)))
            return (stats, dict(game.player(self.db, UID)),
                    [tuple(r) for r in self.db.execute("SELECT * FROM days ORDER BY day")],
                    [tuple(r) for r in self.db.execute("SELECT * FROM battles ORDER BY day")],
                    [tuple(r) for r in self.db.execute("SELECT * FROM completions ORDER BY quest_id, day")],
                    [tuple(r) for r in self.db.execute(
                        "SELECT id, kind, weight, done_day, deleted_from, streak, best_streak FROM quests ORDER BY id")])
        before = counted()
        events = self.db.execute("SELECT count(*) FROM events").fetchone()[0]
        for quest_id in (pid, water, todo):
            game.purge_quest(self.db, UID, self.now, quest_id)
        self.assertEqual(counted(), before)
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone()[0], events)   # the chronicle stays
        # Texts gone, also of what went along (tasks, "keep working on", the habit's plan)
        rows = self.db.execute("SELECT title, note, purged FROM quests").fetchall()
        self.assertEqual({(r["title"], r["note"], r["purged"]) for r in rows}, {("", None, "2026-12-09")})
        self.assertEqual(self.db.execute("SELECT count(*) FROM checklist").fetchone()[0], 0)
        self.assertEqual(game.archive(self.db, UID, self.now)["entries"], [])   # never in the archive again
        for call in (game.purge_quest, game.archived_copy, game.archived_project):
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

    def test_leaderboard_counts_projects_once_final_and_after_a_move_only_new_ones(self):
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'Anna', 'x')", (UID,))
        _, (a, b) = self.project()
        self.check(a), self.check(b)

        def projects():
            return game.stats(self.db, UID, self.now)["leaderboard"][0]["projects"]
        self.assertEqual(projects(), 0)   # today it can still be taken back
        self.later(days=1)
        self.assertEqual(projects(), 1)
        game.start_ranking(self.db, UID, game.today_of(self.db, UID, self.now))   # as after importing a changed file
        _, (c,) = self.project(tasks=1)
        self.check(c)   # finished on the import day: could come from the file, does not count
        self.later(days=1)
        self.assertEqual(projects(), 0)

    def test_no_critical_hit_for_a_project_of_one_day(self):
        _, tasks = self.project(tasks=3)
        for task in tasks:
            self.check(task)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.plan("2026-12-07")["crits"], [])

    def test_early_boost_grows_with_the_time_left(self):
        pid, (a, b) = self.project(due="2026-12-17")   # 10 days
        p = self.row(pid)
        self.assertEqual(game.deadline_factor(p, "2026-12-15"), 1.2)   # 2 of 10 days left
        self.assertEqual(game.deadline_factor(p, "2026-12-07"), 1.5)   # capped at +50 %
        self.check(a)
        self.assertIn(game.msg("msg.project_done", title="Move", xp=30, gold=12), self.check(b))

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
        self.assertEqual(game.deadline_factor(self.row(pid), "2026-12-08"), 0.65)   # no deadline: no boost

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
        self.assertEqual(game.stars_by_day(self.db, UID, day, day), {day: 2})   # the task's weight, not 2 + 1

    def test_boss_hp_leaves_it_out(self):
        # In battle it only takes the place of a task's hit, so it must not make the boss stronger.
        day, level = self.today(), self.p()["level"]
        with_it = game.boss_hp_for(self.db, UID, level, day)
        self.db.execute("DELETE FROM quests WHERE id = ?", (self.work,))
        self.assertEqual(game.boss_hp_for(self.db, UID, level, day), with_it)

    def test_streak_list_shows_the_project_title_and_drops_it_once_ended(self):
        self.check(self.tasks[0])
        self.later(days=1)
        self.click_through_battle()
        game.edit_quest(self.db, UID, self.now, self.pid, "Big move", 2)   # renamed: the list follows
        dailies = game.stats(self.db, UID, self.now)["streak"]["dailies"]
        self.assertEqual([(d["title"], d["project_id"]) for d in dailies], [("Big move", self.pid)])
        for t in self.tasks[1:]:
            self.check(t)   # the project is finished today: the daily still counts today
        self.assertEqual(len(game.stats(self.db, UID, self.now)["streak"]["dailies"]), 1)
        self.later(days=1)
        self.assertEqual(game.stats(self.db, UID, self.now)["streak"]["dailies"], [])


if __name__ == "__main__":
    unittest.main()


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
        self.assertEqual(date.fromisoformat(s["heatmap"]["first"]).weekday(), 6)
        self.assertEqual(s["weeks"][-1]["week"], "2026-12-13")   # the Sunday-week today lies in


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

    def test_leaves_out_what_is_done(self):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due="2026-12-09", milestones=1)
        game.add_quest(self.db, UID, self.now, "Work", "daily", 2, work_of=pid)
        task = game.add_quest(self.db, UID, self.now, "Box", "todo", 2, project_id=pid)
        game.check_quest(self.db, UID, self.now, task)   # the project is done today
        todo = game.add_quest(self.db, UID, self.now, "Tax", "todo", 2, due="2026-12-09")
        game.check_quest(self.db, UID, self.now, todo)
        days = self.preview().values()
        self.assertFalse(any(v["dailies"] or v["todos"] or v["checks"] for v in days))


class TestReminders(Basics):
    """Reminders for the Android app. Monday 2026-12-07 8:00, day change 4:00, battle deadline 12:00,
    evening 21:00, morning 8:00. The window reaches 36 hours ahead: until Tuesday 20:00."""

    ALL_ON = {key: True for key in ("remind_battle", "remind_result", "remind_evening", "remind_daily", "remind_due",
                                    "remind_week_goal", "remind_hp", "remind_overdue", "remind_morning",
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

    def test_week_review_on_the_last_day(self):
        self.later(days=6, hours=1)   # Sunday 2026-12-13 9:00
        review = self.found("review")
        self.assertEqual(review[0]["at"], "2026-12-13T18:00:00")
        self.assertEqual(set(review[0]["info"]), {"rate", "streak", "boss"})
        self.assertEqual(self.found("review", remind_review=False), [])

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

    def sticky_rows(self):
        return [(e["title"], e["group"]) for e in self.answer()["sticky"]["items"]]

    def test_right_now_groups(self):
        """Monday 8:00: one group each, in the order of rank. The time counts without "notify" too."""
        pills = game.add_quest(self.db, UID, self.now, "Pills", "daily", 2, reminder={"remind_time": "07:00"})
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

    def test_hero_widget(self):
        """The widget "hero": only when asked, egg (no pet) first, gold debt stays negative, a sad pet."""
        self.assertIsNone(self.answer()["hero"])
        game.set_player(self.db, UID, level=3, gold=-7, hp=20)
        hero = game.reminders(self.db, UID, self.now, self.ALL_ON, hero=True)["hero"]
        self.assertEqual(hero, {"level": 3, "xp": 0, "xp_needed": game.xp_needed(3), "hp": 20,
                                "hp_max": game.HP_MAX, "gold": -7, "pet": None})
        self.db.execute("INSERT INTO pet (user_id, species, name, sad_until) VALUES (?, 'fox', 'Fuchsi', '2099-01-01')", (UID,))
        pet = game.reminders(self.db, UID, self.now, self.ALL_ON, hero=True)["hero"]["pet"]
        self.assertEqual(pet, {"species": "fox", "name": "Fuchsi", "level": 1, "sad": True})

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
        game.set_pause(self.db, UID, self.now, TOMORROW)
        self.later(days=1)   # a pause day: nothing to do, nothing to celebrate
        sticky = self.answer()["sticky"]
        self.assertEqual((sticky["items"], sticky["done"]), ([], None))


class TestAchievements(Basics):
    """Badges: given at the day change or the end of a battle, never twice, never taken back, no reward."""

    def badges(self):
        return {(r["key"], r["step"]) for r in self.db.execute("SELECT key, step FROM achievements WHERE user_id = ?", (UID,))}

    def test_home_assistant_sees_only_earned_badges(self):
        self.assertEqual(game.ha_status(self.db, UID, self.now)["badges"],
                         {"found": 0, "total": len(game.ACHIEVEMENTS), "steps": 0, "last": None})
        game.grant(self.db, UID, self.now, "bosses", 10, "2026-12-01")
        game.grant(self.db, UID, self.now, "bosses", 25, "2026-12-05")
        game.grant(self.db, UID, self.now, "first_pet", 1, "2026-12-03")
        badges = game.ha_status(self.db, UID, self.now)["badges"]
        self.assertEqual((badges["found"], badges["steps"]), (2, 3))   # two badges, three seals in all
        self.assertEqual(badges["last"], {"key": "bosses", "step": 25, "day": "2026-12-05"})

    def test_badge_news_until_shown(self):
        """New badges wait as news until the page (toast) or the app (notification) says it showed them."""
        self.assertIsNone(game.badge_news(self.db, UID))
        game.grant(self.db, UID, self.now, "bosses", 10, "2026-12-01")
        game.grant(self.db, UID, self.now, "first_pet", 1, "2026-12-01")
        news = game.badge_news(self.db, UID)
        self.assertEqual((news["steps"], news["count"]), (2, 2))
        self.assertEqual(news["new"][0], {"key": "first_pet", "step": 1, "day": "2026-12-01", "tier": 6})   # newest first
        self.assertEqual(game.state(self.db, UID, self.now)["badge_news"], news)
        game.grant(self.db, UID, self.now, "level", 10, "2026-12-02")   # comes in while the toast is up
        game.badges_seen(self.db, UID, news["steps"])
        self.assertEqual([b["key"] for b in game.badge_news(self.db, UID)["new"]], ["level"])   # stays news
        game.badges_seen(self.db, UID, 99)   # never above what there is
        self.assertIsNone(game.badge_news(self.db, UID))
        game.grant(self.db, UID, self.now, "streak", 30, "2026-12-03")
        self.assertEqual(game.badge_news(self.db, UID)["count"], 1)

    def test_badge_news_only_the_newest_by_name(self):
        for step in game.ACHIEVEMENTS["bosses"]:
            game.grant(self.db, UID, self.now, "bosses", step, "2026-12-01")
        news = game.badge_news(self.db, UID)
        self.assertEqual(news["count"], len(game.ACHIEVEMENTS["bosses"]))
        self.assertEqual(len(news["new"]), game.BADGE_NEWS_MAX)
        self.assertEqual(news["new"][0]["step"], game.ACHIEVEMENTS["bosses"][-1])

    def test_badge_news_after_a_reset_start_over(self):
        """Dev mode's reset deletes the badges and the player with its marker: new badges still show."""
        game.grant(self.db, UID, self.now, "bosses", 10, "2026-12-01")
        game.badges_seen(self.db, UID)
        database.delete_game(self.db, UID)
        game.settle(self.db, UID, self.now)   # creates the hero again
        game.grant(self.db, UID, self.now, "first_pet", 1, "2026-12-02")
        self.assertEqual(game.badge_news(self.db, UID)["new"][0]["key"], "first_pet")

    def test_badges_from_the_day_change_are_news_for_the_app(self):
        game.set_player(self.db, UID, best_level=10)
        self.later(days=1)
        on = game.reminders(self.db, UID, self.now, {"remind_badge": True})["badges"]
        self.assertEqual(on["new"][0]["key"], "level")
        self.assertIsNone(game.reminders(self.db, UID, self.now, {"remind_badge": False})["badges"])

    def boss_one_hit_from_the_tenth_victory(self):
        for _ in range(9):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, 'shuffle_slime', 1, 10, 0, '2026-12-01', '2026-12-02', 'defeated')")
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        self.db.execute("UPDATE bosses SET hp = 1 WHERE status = 'active'")
        game.check_quest(self.db, UID, self.now, q)

    def test_badges_shown_in_the_battle_are_no_news(self):
        self.boss_one_hit_from_the_tenth_victory()
        self.later(hours=20)
        game.badges_seen(self.db, UID)   # the page showed what the day change brought
        game.player_battle_turn(self.db, UID, self.now, "attack", 1.0)
        self.assertIn(("bosses", 10), self.badges())
        self.assertIsNone(game.badge_news(self.db, UID))

    def test_badges_of_an_auto_battle_stay_news(self):
        """Nobody watched the auto battle: its badges must still reach the player."""
        self.boss_one_hit_from_the_tenth_victory()
        self.later(days=2)   # the deadline passed: auto battle
        self.assertIn(("bosses", 10), self.badges())
        self.assertIn("bosses", [b["key"] for b in game.badge_news(self.db, UID)["new"]])

    def project(self, tasks=5, due="2026-12-17", milestones=1):
        pid = game.add_quest(self.db, UID, self.now, "Move", "project", 2, due=due, milestones=milestones)
        return pid, [game.add_quest(self.db, UID, self.now, f"Task {i}", "todo", 2, project_id=pid) for i in range(tasks)]

    def finish_over_three_days(self, tasks):
        """Ticks the tasks on Monday (2), Tuesday (1) and Wednesday (the rest): three active days."""
        for i, chunk in enumerate((tasks[:2], tasks[2:3], tasks[3:])):
            if i:
                self.later(days=1)
            for t in chunk:
                game.check_quest(self.db, UID, self.now, t)
        self.later(days=1)   # Thursday: Wednesday is settled

    def test_milestones_from_the_data_there_is(self):
        """An old game gets what it earned at its next day change: no backfill needed."""
        game.set_player(self.db, UID, best_level=25, best_streak=31)
        gold = self.p()["gold"]
        self.later(days=1)
        self.assertEqual(self.badges(), {("level", 10), ("level", 20), ("streak", 30)})
        self.assertEqual(self.p()["gold"], gold)   # only a badge, no reward
        self.later(days=1)
        events = self.db.execute("SELECT count(*) FROM events WHERE key = 'event.achievement'").fetchone()[0]
        self.assertEqual(events, 3)   # never twice

    def test_never_taken_back(self):
        game.set_player(self.db, UID, best_level=10)
        self.later(days=1)
        game.set_player(self.db, UID, best_level=1, level=1)   # whatever happens later
        self.later(days=1)
        self.assertIn(("level", 10), self.badges())

    def test_boss_victory_shows_the_badge_in_the_battle(self):
        for _ in range(9):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, 'shuffle_slime', 1, 10, 0, '2026-12-01', '2026-12-02', 'defeated')")
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        self.db.execute("UPDATE bosses SET hp = 1 WHERE status = 'active'")
        game.check_quest(self.db, UID, self.now, q)
        self.later(hours=20)
        result = self.click_through_battle()
        self.assertEqual(result["result"], "victory")
        shown = [m["params"] for m in result["messages"] if m["key"] == "battle.achievement"]
        self.assertEqual(shown, [{"badge": "bosses", "step": 10}, {"badge": "first_pet", "step": 1}])

    def test_bullseye_for_a_project_on_time(self):
        pid, tasks = self.project()
        self.finish_over_three_days(tasks)
        self.assertEqual(self.badges(), {("first_project", 1), ("on_time", 1)})

    def test_small_projects_earn_no_bullseye(self):
        """Four tasks on three days: on time, but too small (ON_TIME_MIN_TASKS)."""
        pid, tasks = self.project(tasks=4)
        self.finish_over_three_days(tasks)
        self.assertEqual(self.badges(), {("first_project", 1)})

    def test_projects_from_before_achievements_never_count(self):
        pid, tasks = self.project()
        self.db.execute("UPDATE quests SET on_time = NULL WHERE id = ?", (pid,))
        self.finish_over_three_days(tasks)
        self.assertNotIn(("on_time", 1), self.badges())

    def test_a_missed_milestone_is_not_on_time(self):
        pid, _ = self.project(tasks=2, due="2026-12-17", milestones=2)
        self.assertEqual(self.db.execute("SELECT on_time FROM quests WHERE id = ?", (pid,)).fetchone()[0], 1)
        self.later(days=9)   # nothing done until the 16th: the half-way check was missed
        self.assertEqual(self.db.execute("SELECT on_time FROM quests WHERE id = ?", (pid,)).fetchone()[0], 0)

    def test_three_in_a_row(self):
        self.assertEqual(game.longest_run([True, True, False, True]), 2)
        self.assertEqual(game.longest_run([]), 0)

    def counts(self, day="2026-12-07"):
        return game.achievement_counts(self.db, UID, day)

    def add_days(self, rows):
        """Settled days straight into the table: (day, planned, done, pause)."""
        self.db.executemany("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause) VALUES (1, ?, ?, ?, ?)", rows)

    def test_week_goal_hero_counts_good_habits_with_three_days_or_more(self):
        """A goal of 2 days and a bad habit's limit (never tapped = weeks for nothing) don't count."""
        for goal, bad, weeks in ((3, 0, 5), (2, 0, 30), (3, 1, 40)):
            q = game.add_quest(self.db, UID, self.now, "Habit", "habit", 2, bad=bool(bad))
            self.db.execute("UPDATE quests SET week_goal = ?, best_streak = ? WHERE id = ?", (goal, weeks, q))
        self.assertEqual(self.counts()["week_goals"], 5)

    def test_unbreakable_counts_days_since_the_last_death_without_pauses(self):
        self.add_days([("2026-11-01", 2, 2, 0), ("2026-11-02", 0, 0, 1), ("2026-11-03", 2, 0, 0), ("2026-11-04", 2, 2, 0)])
        p = self.p()
        self.assertEqual(game.days_without_death(self.db, UID, p, "2026-11-04"), 3)   # never died, pause left out
        self.db.execute("INSERT INTO events (user_id, time, key) VALUES (1, '2026-11-03T12:00', 'event.died')")
        self.assertEqual(game.days_without_death(self.db, UID, self.p(), "2026-11-04"), 1)   # old game: the chronicle
        game.set_player(self.db, UID, died_on="2026-11-01")
        self.assertEqual(game.days_without_death(self.db, UID, self.p(), "2026-11-04"), 2)   # died_on wins

    def test_companion_is_the_pets_level(self):
        self.assertEqual(self.counts()["companion"], 0)
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (1, 'fox', 12)")
        self.assertEqual(self.counts()["companion"], 12)

    def test_collector_counts_only_loot(self):
        """Start kit (in the logbook already), shop and dev tools don't count, a second find neither."""
        found = list(game.ITEMS)[:3]
        for key in found + found[:1]:
            game.event(self.db, UID, self.now, "event.found", item=key)
        game.event(self.db, UID, self.now, "event.dev_item", item=list(game.ITEMS)[5])
        game.event(self.db, UID, self.now, "event.found", item="made_up")
        self.assertEqual(self.counts()["collector"], 3)

    def test_monsters_needs_every_kind_of_boss(self):
        def beaten(key, status="defeated"):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, ?, 1, 10, 0, '2026-11-01', '2026-11-02', ?)", (key, status))
        kinds = list(game.BOSSES)
        for key in kinds[:-1]:
            beaten(key)
            beaten(key)
        beaten(kinds[-1], "fled")   # fled is not beaten
        self.assertEqual(self.counts()["monsters"], 0)
        beaten(kinds[-1])
        self.assertEqual(self.counts()["monsters"], 1)

    def test_big_project_counts_at_most_five_tasks_a_day(self):
        pid, tasks = self.project(tasks=25)
        days = ["2026-12-01"] * 9 + ["2026-12-02"] * 4 + ["2026-12-03"] * 4 + ["2026-12-04"] * 4 + ["2026-12-05"] * 4
        for t, d in zip(tasks, days):
            self.db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (d, t))
        self.db.execute("UPDATE quests SET done_day = '2026-12-05' WHERE id = ?", (pid,))
        p = self.db.execute("SELECT * FROM quests WHERE id = ?", (pid,)).fetchone()
        self.assertEqual(game.big_project_tasks(self.db, p), 5 + 4 * 4)   # 9 on the first day: only 5 count
        self.db.execute("UPDATE quests SET done_day = '2026-12-04' WHERE done_day = '2026-12-05' AND id != ?", (pid,))
        self.assertEqual(game.big_project_tasks(self.db, p), 0)   # only 4 active days
        self.assertEqual(self.counts()["big_project"], 0)

    def test_perfect_week(self):
        start, end = game.week_of(self.db, UID, "2027-01-06")
        week = [game.day_plus(start, i) for i in range(7)]
        self.add_days([(d, 2, 2, 0) for d in week])
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 1)
        self.assertEqual(game.perfect_weeks(self.db, UID, week[5]), 0)   # not over yet
        self.add_days([(week[0], 0, 0, 1), (week[1], 0, 0, 0)])   # a pause and an empty day: neutral
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 1)
        self.add_days([(week[2], 0, 0, 1)])   # only 4 days with something due left: too few
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 0)
        self.add_days([(week[2], 2, 2, 0), (week[3], 3, 2.5, 0)])   # one day not fully done
        self.assertEqual(game.perfect_weeks(self.db, UID, end), 0)

    def test_anniversary_counts_on_without_end(self):
        self.assertEqual(game.full_years("2024-02-29", "2025-02-28"), 0)
        self.assertEqual(game.full_years("2024-02-29", "2025-03-01"), 1)
        self.assertEqual(game.full_years(None, "2025-03-01"), 0)
        self.add_days([("2024-12-01", 0, 0, 0)])   # the first game day, two years ago
        self.later(days=1)
        self.assertEqual({s for k, s in self.badges() if k == "anniversary"}, {1, 2})

    def test_single_badges_from_the_data_there_is(self):
        c = self.counts()
        for key in ("rewarded", "namer", "fully_equipped", "comeback", "identity_crisis", "regular"):
            self.assertEqual(c[key], 0, key)
        game.add_reward(self.db, UID, "Cake", 5)
        game.set_player(self.db, UID, gold=1000, streak=7)
        game.buy_reward(self.db, UID, self.now, 1)
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (1, 'fox')")
        game.rename_pet(self.db, UID, "Rex", self.now)
        game.add_item(self.db, UID, self.now, "leather_cap", equipped=True)   # sword and vest come with the start
        c = self.counts()
        self.assertEqual((c["rewarded"], c["namer"], c["saver"]), (1, 1, 995))
        self.assertEqual(c["fully_equipped"], 0)   # no shoes yet
        self.assertEqual(c["comeback"], 0)   # a streak of 7, but never died
        game.add_item(self.db, UID, self.now, "cloth_shoes", equipped=True)
        game.set_player(self.db, UID, died_on="2026-11-01")
        c = self.counts()
        self.assertEqual((c["fully_equipped"], c["comeback"]), (1, 7))

    def test_identity_crisis_counts_real_renames(self):
        """The first name and the same name again are no rename."""
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (1, 'fox')")
        for name in ("A", "B", "B", "C", "D", "E"):
            game.rename_pet(self.db, UID, name, self.now)
        self.assertEqual(self.counts()["identity_crisis"], 4)
        game.rename_pet(self.db, UID, "F", self.now)
        self.later(days=1)
        self.assertIn(("identity_crisis", 5), self.badges())

    def test_regular_counts_the_same_reward(self):
        game.set_player(self.db, UID, gold=1000)
        game.add_reward(self.db, UID, "Cake", 1)
        game.add_reward(self.db, UID, "Film", 1)
        for _ in range(9):
            game.buy_reward(self.db, UID, self.now, 1)
        game.buy_reward(self.db, UID, self.now, 2)
        self.assertEqual(self.counts()["regular"], 9)

    def test_close_call_and_got_up_at_the_end_of_a_battle(self):
        day = "2026-12-07"
        plan = {"done": ["A"], "attacks": []}
        game.set_player(self.db, UID, hp=4)
        game.battle_badges(self.db, UID, self.now, day, plan, {"was_hit": False}, [])
        self.assertEqual(self.badges(), set())   # low HP, but not hit in this battle; the streak never broke
        game.event(self.db, UID, self.now, "event.streak_broken", days=5, day="2026-12-05")
        game.battle_badges(self.db, UID, self.now, day, plan, {"was_hit": True}, [])
        self.assertEqual(self.badges(), {("close_call", 1)})   # broken two days before: not the very next day
        game.event(self.db, UID, self.now, "event.streak_broken", days=5, day="2026-12-06")
        messages = []
        game.battle_badges(self.db, UID, self.now, day, plan, {"was_hit": True}, messages)
        self.assertEqual(self.badges(), {("close_call", 1), ("got_up", 1)})
        self.assertEqual([m["params"]["badge"] for m in messages], ["got_up"])   # close call not twice

    def test_bullseye_counts_gold_hits_over_battles(self):
        for hit in (1.0, 1.0, 0.9, 1.0, 1.0, 1.0, 1.0):
            game.note_bullseye(self.db, UID, self.now, hit, [])
        self.assertEqual(self.p()["gold_row"], 4)   # the 0.9 started over
        self.assertEqual(self.badges(), set())
        game.note_bullseye(self.db, UID, self.now, 1.0, [])
        self.assertEqual(self.badges(), {("bullseye", 5)})

    def test_undecided_needs_five_unchecks_of_one_quest(self):
        game.UNCHECKS.clear()
        q = game.add_quest(self.db, UID, self.now, "A", "todo", 1)
        game.check_quest(self.db, UID, self.now, q)
        for _ in range(4):
            game.check_quest(self.db, UID, self.now, q)   # off
            game.check_quest(self.db, UID, self.now, q)   # on again
        self.assertEqual(self.badges(), set())
        game.check_quest(self.db, UID, self.now, q)
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.badges(), {("undecided", 5)})

    def test_stylish_only_with_own_css_on(self):
        game.check_style(self.db, UID, self.now, False)
        self.assertEqual(self.badges(), set())
        game.check_style(self.db, UID, self.now, True)
        self.assertEqual(self.badges(), {("stylish", 1)})

    def test_back_from_holiday(self):
        self.add_days([("2026-11-0" + str(i), 0, 0, 1) for i in range(1, 8)]
                      + [("2026-11-08", 0, 0, 0), ("2026-11-09", 3, 3, 0)])   # an empty day in between: neutral
        self.assertEqual(game.holiday_return(self.db, UID, "2026-11-30"), 7)
        self.add_days([("2026-11-09", 3, 2, 0)])   # the first day back not fully done
        self.assertEqual(game.holiday_return(self.db, UID, "2026-11-30"), 0)

    def test_weekend_warrior(self):
        self.add_days([("2026-11-07", 2, 2, 0), ("2026-11-08", 1, 0, 0),    # Sunday missed
                       ("2026-11-14", 2, 2, 0), ("2026-11-15", 1, 1, 0),    # a full weekend
                       ("2026-11-21", 0, 0, 1), ("2026-11-22", 1, 1, 0)])   # Saturday paused
        self.assertEqual(game.full_weekends(self.db, UID, "2026-11-30"), 1)

    def test_final_whistle_needs_the_deadline_day_and_a_big_project(self):
        pid, tasks = self.project(due="2026-12-09")   # Monday 7th: finished on Wednesday 9th
        self.finish_over_three_days(tasks)
        self.assertIn(("final_whistle", 1), self.badges())
        self.assertEqual(self.counts("2026-12-10")["final_whistle"], 1)
        self.db.execute("UPDATE quests SET due = '2026-12-10' WHERE id = ?", (pid,))
        self.assertEqual(self.counts("2026-12-10")["final_whistle"], 0)   # a day early is no final whistle

    def test_pet_birthday_and_archivist(self):
        game.event(self.db, UID, self.now, "event.pet_hatched", species="fox")
        self.db.execute("UPDATE events SET time = '2025-12-07T10:00' WHERE key = 'event.pet_hatched'")
        self.assertEqual(self.counts()["pet_birthday"], 1)
        pid, tasks = self.project(tasks=3)
        q = game.add_quest(self.db, UID, self.now, "A", "todo", 1)
        self.db.execute("UPDATE quests SET done_day = '2026-12-07' WHERE id IN (?, ?, ?)", (pid, q, tasks[0]))
        self.assertEqual(self.counts()["archivist"], 2)   # the task is part of the project, not one of its own

    def test_badge_list_shows_only_earned_badges(self):
        game.give_badge(self.db, UID, self.now, "got_up")
        for step in (10, 25):
            game.grant(self.db, UID, self.now, "bosses", step, "2026-12-07")
        game.grant(self.db, UID, self.now, "anniversary", 7, "2026-12-07")
        badges = game.achievement_list(self.db, UID)
        self.assertEqual(badges["total"], len(items.ACHIEVEMENTS))   # only a number: no names of what is missing
        by_key = {e["key"]: e for e in badges["earned"]}
        self.assertEqual(set(by_key), {"got_up", "bosses", "anniversary"})   # one entry per badge
        self.assertEqual((by_key["bosses"]["step"], by_key["bosses"]["tier"], by_key["bosses"]["next"]), (25, 1, 50))
        self.assertEqual((by_key["got_up"]["tier"], by_key["got_up"]["next"]), (6, None))   # emerald, no next step
        self.assertEqual((by_key["anniversary"]["tier"], by_key["anniversary"]["next"]), (5, 8))   # amethyst from year 6

    def test_badge_tier_of_an_older_collector_step(self):
        self.assertEqual(game.achievement_tier("collector", len(items.ITEMS) - 1), 2)   # an old "all": above gold's 20
        self.assertEqual(game.achievement_tier("level", 100), 5)

    def test_chronicle_entry_of_a_badge_knows_its_color(self):
        game.grant(self.db, UID, self.now, "streak", 75, "2026-12-07")
        e = game.state(self.db, UID, self.now)["events"][0]
        self.assertEqual((e["params"]["badge"], e["params"]["tier"]), ("streak", 1))

    def test_known_steps_for_backups(self):
        ok = items.achievement_step_ok
        self.assertTrue(ok("comeback", 7))
        self.assertFalse(ok("comeback", 1))
        self.assertTrue(ok("bosses", 25))
        self.assertFalse(ok("bosses", 26))
        self.assertTrue(ok("anniversary", 7))
        self.assertFalse(ok("anniversary", 0))
        self.assertFalse(ok("anniversary", True))
        self.assertFalse(ok("anniversary", "3"))
        self.assertTrue(ok("collector", len(items.ITEMS) - 1))   # "all" of an older version with fewer items
        self.assertFalse(ok("collector", len(items.ITEMS) + 1))
        self.assertFalse(ok("nonsense", 1))
