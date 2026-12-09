"""Tests for the game rules. Run with:  python3 -m unittest discover tests

Every test gets a fresh database in memory and a fixed time.
If you change a rule, the tests turn red afterwards if something broke.
"""
import json
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import db as database  # noqa: E402
import game  # noqa: E402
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

    def test_events_store_key_and_values(self):
        event = self.db.execute("SELECT * FROM events ORDER BY id LIMIT 1").fetchone()
        self.assertEqual(event["key"], "event.welcome")
        self.assertEqual(json.loads(event["params"]), {})


class TestBattle(Basics):
    def test_joker_saves_streak(self):
        a = game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        game.add_quest(self.db, UID, self.now, "B", "daily", 2, start=TOMORROW)
        self.later(days=1)
        game.check_quest(self.db, UID, self.now, a)
        self.db.execute("INSERT INTO inventory (item) VALUES ('joker')")
        self.later(days=1)
        joker = self.db.execute("SELECT id FROM inventory WHERE item = 'joker'").fetchone()["id"]
        hp = self.p()["hp"]
        game.battle_turn(self.db, UID, self.now, "item", inventory_id=joker)   # costs the single turn
        self.assertEqual(self.p()["hp"], hp)                               # attack blocked
        self.assertEqual(self.p()["streak"], 1)

    def test_death_costs_level_and_gold(self):
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        game.set_player(self.db, UID, level=3, gold=101, hp=5)
        self.later(days=2)
        result = self.click_through_battle()
        self.assertEqual(result["result"], "death")
        p = self.p()
        self.assertEqual((p["level"], p["gold"], p["hp"], p["streak"]), (2, 50, 100, 0))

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
        game.death(self.db, UID, self.now, "2026-12-07", [])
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


if __name__ == "__main__":
    unittest.main()
