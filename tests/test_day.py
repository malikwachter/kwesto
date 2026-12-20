"""Tests for the game rules: Daily routine, the day change, game settings, streaks, two players and dev mode.
Run with:  python3 -m unittest discover tests
"""
import json
from unittest import mock
from datetime import datetime, timedelta

from game_base import UID, TOMORROW, Basics  # sets the path to app/ first
import accounts  # noqa: E402
import game  # noqa: E402


class TestDailyRoutine(Basics):
    def test_game_day_changes_at_4(self):
        self.assertEqual(game.game_day(datetime(2026, 12, 8, 3, 59)).isoformat(), "2026-12-07")
        self.assertEqual(game.game_day(datetime(2026, 12, 8, 4, 0)).isoformat(), "2026-12-08")

    def test_clock_change_nights_never_go_back_a_day(self):
        # The game reads the wall clock of the account's zone (accounts.clock). On the night the
        # clocks go back, 2:00-3:00 comes twice: for every allowed day change hour the game day
        # must still only ever move forward, so nothing is settled twice or skipped.
        from zoneinfo import ZoneInfo
        from datetime import timezone
        zone = ZoneInfo("Europe/Berlin")
        for start in (datetime(2026, 3, 28, 21, tzinfo=timezone.utc), datetime(2026, 10, 24, 21, tzinfo=timezone.utc)):
            for hour in game.DAY_CHANGE_HOURS:
                days = [game.game_day((start + timedelta(minutes=m)).astimezone(zone).replace(tzinfo=None), hour)
                        for m in range(0, 9 * 60, 5)]
                self.assertEqual(days, sorted(days), (start, hour))
                self.assertEqual(len(set(days)), 2, (start, hour))   # exactly one day change in the night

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

    def test_pause_never_in_hindsight(self):
        with self.assertRaises(game.GameError):
            game.set_pause(self.db, UID, self.now, "2026-12-06")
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

    def later(self, **delta):
        super().later(**delta)
        accounts.apply_clock(self.db, self.account())   # like the server before every request

    def test_midnight(self):
        self.assertTrue(accounts.set_clock(self.db, UID, hour=0))   # Monday 8:00: counts from Tuesday
        self.assertEqual(game.day_change_hour(self.db, UID), 4)
        self.later(hours=20)                             # Tuesday 4:00: Tuesday under both clocks
        self.assertEqual(game.day_change_hour(self.db, UID), 0)
        self.later(hours=19, minutes=59)                 # Tuesday 23:59: still Tuesday
        self.assertEqual(self.p()["settled_until"], "2026-12-07")
        self.later(minutes=1)                            # Wednesday 0:00: Tuesday is settled, not at 4:00
        self.assertEqual(game.today_of(self.db, UID, self.now).isoformat(), "2026-12-09")
        self.assertEqual(self.p()["settled_until"], "2026-12-08")
        self.assertEqual(game.state(self.db, UID, self.now)["day_change_hour"], 0)

    def test_a_later_day_change_never_stretches_today(self):
        """L18: at 23:00 a day change at 6:00 would give Monday two more hours. It waits for Tuesday."""
        self.later(hours=15)                             # Monday 23:00
        self.assertTrue(accounts.set_clock(self.db, UID, hour=6))
        self.later(hours=5, minutes=30)                  # Tuesday 4:30: Tuesday under 4:00, still Monday under 6:00
        self.assertEqual(game.day_change_hour(self.db, UID), 4)
        self.assertEqual(game.today_of(self.db, UID, self.now).isoformat(), TOMORROW)
        self.later(hours=1, minutes=30)                  # Tuesday 6:00: Tuesday under both
        self.assertEqual(game.day_change_hour(self.db, UID), 6)
        self.assertEqual(game.today_of(self.db, UID, self.now).isoformat(), TOMORROW)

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

    def test_a_new_choice_replaces_the_waiting_one_and_the_old_values_cancel(self):
        self.later(hours=18)                             # Tuesday 2:00
        accounts.set_clock(self.db, UID, hour=0)         # waits …
        self.assertTrue(accounts.set_clock(self.db, UID, hour=3))   # … so does 3:00, even though it keeps Monday
        self.assertEqual(accounts.view(self.account())["clock_next"], {"day_change_hour": 3, "timezone": ""})
        self.assertFalse(accounts.set_clock(self.db, UID, hour=4))  # the current value: nothing waits any more
        self.assertEqual(game.day_change_hour(self.db, UID), 4)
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
        self.enterContext(mock.patch.object(game.battle, "DEATH_ITEM_LOSS_CHANCE", 0))   # no random item loss here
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
        self.enterContext(mock.patch.object(game.battle, "DEATH_ITEM_LOSS_CHANCE", 0))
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


class TestDevMode(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("INSERT INTO accounts (id, name, password, role) VALUES (?, 'tina', 'x', 'tester')", (UID,))

    def dev(self, tool, **data):
        return game.dev_tool(self.db, UID, self.now, tool, **data)

    def keys(self):
        return [e["key"] for e in self.db.execute("SELECT key FROM events WHERE user_id = ? ORDER BY id", (UID,))]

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

    def test_time_jump_to_a_moment(self):
        """The jump goes to a minute of the account's clock (Monday 8:00 now); only ahead, and not too far."""
        game.dev_enable(self.db, UID, self.now)
        self.dev("time", step="at:2026-12-07T21:58")   # two minutes before an evening reminder
        self.assertEqual(game.time_offset(self.db, UID), 13 * 60 + 58)
        for bad in ("at:2026-12-07T07:00", "at:2030-01-01T00:00", "at:soon"):
            with self.assertRaises(game.GameError):
                self.dev("time", step=bad)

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
