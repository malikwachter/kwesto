"""Tests for random encounters: the morning roll, how long they wait, the answers and their effects.
Run with:  python3 -m unittest discover tests
"""
import json
from unittest import mock

from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402
from items import ENCOUNTERS, SKIN_TONES  # noqa: E402

TODAY = "2026-12-07"


class TestEncounters(Basics):
    def come(self, key, day=TODAY):
        """`key` turns up on `day`, whatever the conditions say. Returns its row."""
        game.arrive(self.db, UID, day, key)
        return self.waiting()

    def waiting(self, day=TODAY):
        return game.open_encounter(self.db, UID, day)

    def answer(self, action="take", **kw):
        return game.answer_encounter(self.db, UID, self.now, self.waiting()["id"], action, **kw)

    def always(self):
        """Somebody comes every morning the brakes allow (the chance is patched to 1)."""
        return mock.patch.object(game.encounters, "chance", lambda c: 1.0)

    def history(self, days, planned=4, done=4):
        """`days` settled days before today: enough played days for the roll to start."""
        for back in range(1, days + 1):
            self.db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause, gold)"
                            " VALUES (?, ?, ?, ?, 0, 0)", (UID, game.day_plus(TODAY, -back), planned, done))

    # ----------------------------------------------------------------- the roll
    def test_nobody_comes_in_the_first_week(self):
        c = game.situation(self.db, UID, TODAY)
        self.assertEqual(game.chance(c), 0.0)
        self.history(7)
        c = game.situation(self.db, UID, TODAY)
        self.assertGreaterEqual(game.chance(c), 0.03)

    def level_up(self, days_ago):
        """The chronicle says: last level-up that many days before TODAY."""
        self.db.execute("INSERT INTO events (user_id, time, key, params) VALUES (?, ?, 'event.level_up', '{}')",
                        (UID, game.day_plus(TODAY, -days_ago) + "T12:00"))

    def fits(self, key):
        """(may come today, its weight)"""
        c = game.situation(self.db, UID, TODAY)
        condition, weight = game.encounters.RULES[key]
        return bool(condition(self.db, UID, c)), weight(c)

    def test_the_chance_depends_on_the_level_not_on_the_pace(self):
        chances = []
        for done in (0, 2, 4):   # nothing, half, everything done: all the same
            self.history(10, planned=4, done=done)
            chances.append(game.chance(game.situation(self.db, UID, TODAY)))
        self.assertEqual(len(set(chances)), 1)
        for level, expected in ((5, 0.03), (10, 0.06), (25, 0.14), (55, 0.22), (75, 0.26), (100, 0.30), (130, 0.30)):
            game.set_player(self.db, UID, level=level)
            self.assertAlmostEqual(game.chance(game.situation(self.db, UID, TODAY)), expected, delta=0.005, msg=level)

    def test_bad_times_bring_more_but_not_in_hardcore(self):
        self.history(10)
        normal = game.chance(game.situation(self.db, UID, TODAY))
        game.set_player(self.db, UID, hp=20)
        c = game.situation(self.db, UID, TODAY)
        self.assertAlmostEqual(game.chance(c), normal + 0.10)
        c["difficulty"] = "hardcore"
        self.assertAlmostEqual(game.chance(c), normal)

    def test_trainer_only_comes_to_the_stuck(self):
        game.set_player(self.db, UID, level=30, gold=1000)
        self.history(20)
        self.assertFalse(self.fits("trainer")[0])        # never levelled up yet
        self.level_up(20)
        self.assertEqual(self.fits("trainer"), (True, 1.5))
        self.history(20, planned=4, done=2)              # missing a lot doesn't call him
        self.assertFalse(self.fits("trainer")[0])
        self.history(20)
        self.level_up(14)
        self.assertEqual(self.fits("trainer"), (True, 1.0))
        self.level_up(6)
        self.assertFalse(self.fits("trainer")[0])

    def test_a_pause_does_not_make_you_look_stuck(self):
        game.set_player(self.db, UID, level=30, gold=1000)
        self.history(20)
        self.level_up(14)
        self.db.execute("UPDATE days SET pause = 1 WHERE user_id = ? AND day >= ? AND day < ?",
                        (UID, game.day_plus(TODAY, -12), game.day_plus(TODAY, -4)))   # 8 of the 14 days
        self.assertEqual(game.situation(self.db, UID, TODAY)["stuck_days"], 6)
        self.assertFalse(self.fits("trainer")[0])

    def test_trainer_price_stops_rising_at_level_100(self):
        self.assertEqual([game.encounters.trainer_price(n) for n in (30, 100, 150)], [150, 360, 360])

    def test_map_also_comes_to_the_best(self):
        self.history(10)
        self.assertTrue(self.fits("map")[0])
        self.history(10, planned=5, done=2)
        self.assertFalse(self.fits("map")[0])

    def test_rewards_for_doing_well_come_in_every_difficulty(self):
        self.history(10)
        game.set_player(self.db, UID, streak=30)
        c = game.situation(self.db, UID, TODAY)
        for key in ("kobold", "librarian"):
            weights = {game.encounters.weight(key, {**c, "difficulty": d}) for d in game.DIFFICULTIES}
            self.assertEqual(len(weights), 1, key)
            self.assertGreater(weights.pop(), 0, key)

    def test_the_morning_roll_brings_someone_with_a_skin_tone(self):
        self.history(10)
        with self.always():
            self.later(days=1)
        row = self.waiting("2026-12-08")
        self.assertEqual(row["day"], "2026-12-08")
        if ENCOUNTERS[row["key"]].get("person"):
            self.assertIn(json.loads(row["data"])["skin"], range(SKIN_TONES))

    def test_every_person_gets_a_random_tone(self):
        tones = set()
        for _ in range(40):
            game.arrive(self.db, UID, TODAY, "veteran")
            tones.add(json.loads(self.db.execute("SELECT data FROM encounters ORDER BY id DESC").fetchone()["data"])["skin"])
        self.assertEqual(tones, set(range(SKIN_TONES)))
        game.arrive(self.db, UID, TODAY, "fairy")
        self.assertNotIn("skin", json.loads(self.db.execute("SELECT data FROM encounters ORDER BY id DESC").fetchone()["data"]))

    def test_at_most_two_a_week_and_two_days_apart(self):
        self.history(10)
        with self.always():
            self.later(days=14)
        days = [r["day"] for r in self.db.execute("SELECT day FROM encounters ORDER BY day")]
        for i, day in enumerate(days):
            self.assertLessEqual(len([d for d in days if game.day_plus(day, -7) < d <= day]), 2)
            if i:
                self.assertGreaterEqual(day, game.day_plus(days[i - 1], 2))
        self.assertGreaterEqual(len(days), 3)

    def test_hardcore_sends_no_help(self):
        game.set_player(self.db, UID, hp=10)
        self.history(10, done=0)
        c = game.situation(self.db, UID, TODAY)
        c["difficulty"] = "hardcore"   # (the tests have no account row to keep a difficulty)
        self.assertTrue(game.RULES["fairy"][0](self.db, UID, c))
        self.assertEqual(game.weight("fairy", c), 0)
        self.assertGreater(game.weight("healer", c), 0)   # trade still comes

    def test_costly_ones_need_luck(self):
        """Nobody is kicked when down: robber, rival, cauldron and goblin need things to go well."""
        game.set_player(self.db, UID, hp=30, gold=5000, level=20)
        self.history(10, done=0)
        c = game.situation(self.db, UID, TODAY)
        for key in ("robber", "rival", "cauldron", "goblin"):
            self.assertFalse(game.RULES[key][0](self.db, UID, c), key)

    # ----------------------------------------------------------------- waiting
    def test_moves_on_after_four_days_and_pauses_stop_the_clock(self):
        self.come("fairy")
        game.set_pause(self.db, UID, self.now, "2026-12-09")
        self.later(days=4)   # mornings 08, 09 (pause), 10, 11
        self.assertEqual(self.waiting("2026-12-11")["waited"], 3)
        self.later(days=1)
        self.assertIsNone(self.waiting("2026-12-12"))
        self.assertEqual(self.db.execute("SELECT status FROM encounters").fetchone()["status"], "left")

    def test_a_robber_not_faced_strikes_when_he_leaves(self):
        game.set_player(self.db, UID, gold=1000)
        self.come("robber")
        stake = json.loads(self.waiting()["data"])["gold"]
        self.assertGreater(stake, 0)
        self.later(days=4)
        self.assertEqual(self.p()["gold"], 1000 - stake)

    def test_robber_cannot_be_declined_and_is_fended_off_by_a_hit(self):
        game.set_player(self.db, UID, gold=1000)
        self.come("robber")
        with self.assertRaises(game.GameError):
            self.answer("decline")
        self.answer("fight", quality=0.8)
        self.assertEqual(self.p()["gold"], 1000)
        self.come("robber")
        stake = json.loads(self.waiting()["data"])["gold"]
        self.answer("fight", quality=0.3)
        self.assertEqual(self.p()["gold"], 1000 - stake)

    def test_a_new_one_replaces_a_waiting_one_from_its_second_day(self):
        self.history(10)
        self.come("fairy", "2026-12-01")
        self.db.execute("UPDATE encounters SET waited = 0")
        with self.always():
            game.roll(self.db, UID, "2026-12-08", self.now, self.waiting("2026-12-07"))   # waited would be 1
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM encounters").fetchone()[0], 1)
        self.db.execute("UPDATE encounters SET waited = 1")
        with self.always():
            game.roll(self.db, UID, "2026-12-08", self.now, self.waiting("2026-12-07"))
        statuses = [r["status"] for r in self.db.execute("SELECT status FROM encounters ORDER BY id")]
        self.assertEqual(statuses, ["replaced", "open"])

    def test_tomorrows_encounter_is_not_shown_today(self):
        game.arrive(self.db, UID, "2026-12-08", "fairy")
        self.assertIsNone(game.state(self.db, UID, self.now)["encounter"])

    # ----------------------------------------------------------------- answers
    def test_help_heals_and_gives(self):
        game.set_player(self.db, UID, hp=10)
        self.come("fairy")
        self.answer()
        self.assertEqual(self.p()["hp"], 50)   # +40 below 20 HP
        self.come("spring")
        self.answer()
        self.assertEqual(self.p()["hp"], 75)
        self.come("kobold")
        self.answer()
        self.assertTrue(self.db.execute("SELECT 1 FROM inventory WHERE item = 'joker'").fetchone())
        self.assertIn("event.enc.kobold", [r["key"] for r in self.db.execute("SELECT key FROM events")])

    def test_gifts_cannot_be_declined_or_answered_twice(self):
        row = self.come("fairy")
        with self.assertRaises(game.GameError):
            self.answer("decline")
        self.answer()
        with self.assertRaises(game.GameError):
            game.answer_encounter(self.db, UID, self.now, row["id"], "take")

    def test_healer_costs_gold(self):
        game.set_player(self.db, UID, hp=40, gold=10)
        self.come("healer")
        with self.assertRaises(game.GameError):
            self.answer("buy")
        game.set_player(self.db, UID, gold=30)
        self.answer("buy")
        self.assertEqual((self.p()["hp"], self.p()["gold"]), (100, 5))

    def test_trader_sells_until_you_go(self):
        game.set_player(self.db, UID, gold=500)
        self.come("trader")
        self.db.execute("UPDATE encounters SET data = ?", (json.dumps({"offers": {"healing_potion": [20, 3], "joker": [180, 1]}}),))
        self.answer("buy", item="joker")
        self.answer("buy", item="healing_potion")
        with self.assertRaises(game.GameError):
            self.answer("buy", item="joker")   # only one
        self.assertEqual(self.p()["gold"], 300)
        self.answer("decline")
        self.assertEqual(self.db.execute("SELECT status FROM encounters").fetchone()["status"], "done")

    def test_veteran_gives_back_part_of_the_death(self):
        game.set_player(self.db, UID, gold=400)
        game.death(self.db, UID, self.now, TODAY, {"difficulty": "normal"}, [])
        c = game.situation(self.db, UID, TODAY)
        self.assertEqual(game.lost_gold(self.db, UID, c), 200)
        self.come("veteran")
        self.answer()
        self.assertEqual(self.p()["gold"], 260)
        self.assertEqual(game.lost_gold(self.db, UID, game.situation(self.db, UID, TODAY)), 0)   # once per death

    def test_apprentice_upgrades_a_piece(self):
        game.set_player(self.db, UID, gold=500)
        self.come("apprentice")
        data = json.loads(self.waiting()["data"])
        self.answer("buy")
        self.assertTrue(self.db.execute("SELECT 1 FROM inventory WHERE item = ? AND equipped = 1", (data["to"],)).fetchone())
        self.assertEqual(self.p()["gold"], 500 - data["price"])

    def test_goblin_bet_wins_or_loses_it(self):
        game.set_player(self.db, UID, gold=1000)
        self.come("goblin")
        bet = json.loads(self.waiting()["data"])["gold"]
        with mock.patch.object(game.encounters.rng, "random", lambda: 0.1):
            self.answer("accept")
        self.assertEqual(self.p()["gold"], 1000 + bet)

    def test_goblin_cheats_the_rich(self):
        odds = [game.encounters.goblin_odds(n) for n in (0, 10, 30, 50, 500)]
        for got, expected in zip(odds, (0.45, 0.45, 0.35, 0.25, 0.25)):
            self.assertAlmostEqual(got, expected)

    def test_goblin_odds_are_fixed_when_he_arrives(self):
        game.set_player(self.db, UID, gold=5000)   # 10 gold a day is the lowest income: far over 50 days
        self.come("goblin")
        game.set_player(self.db, UID, gold=500)    # spending first doesn't help
        with mock.patch.object(game.encounters.rng, "random", lambda: 0.3):   # would win at 45 %
            self.answer("accept")
        self.assertFalse(json.loads(self.db.execute("SELECT data FROM encounters").fetchone()["data"])["won"])

    def test_goblin_from_before_the_odds_keeps_the_old_ones(self):
        game.set_player(self.db, UID, gold=5000)
        self.come("goblin")
        self.db.execute("UPDATE encounters SET data = '{\"gold\": 50}'")
        with mock.patch.object(game.encounters.rng, "random", lambda: 0.4):
            self.answer("accept")
        self.assertEqual(game.player(self.db, UID)["gold"], 5050)

    def test_goblin_odds_stay_secret_and_cannot_be_imported_better(self):
        self.come("goblin")
        self.assertNotIn("odds", game.encounter_view(self.db, UID, TODAY)["encounter"])
        for odds, ok in ((0.25, True), (0.45, True), (1, False), (-1, False), ("x", False), (True, False)):
            self.assertEqual(game.encounters.data_ok("goblin", "open", None, {"gold": 5, "odds": odds}), ok, odds)

    def test_shooting_star_never_drops_common_things(self):
        for _ in range(60):
            messages = []
            game.encounters.do_star(self.db, UID, self.now, TODAY, {}, messages)
            self.assertIn(messages[-1]["params"]["rarity"], ("rare", "epic"))

    def test_rival_loss_never_below_thirty(self):
        game.set_player(self.db, UID, hp=40)
        self.come("rival")
        with self.assertRaises(game.GameError):
            self.answer("fight", quality=0.9)   # three hits needed
        self.answer("fight", quality=[0.2, 0.3, 0.4])
        self.assertEqual(self.p()["hp"], 30)

    # ----------------------------------------------------------------- effects over days
    def test_bard_gives_more_xp_for_three_days(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", weight=2)
        self.come("bard")
        self.answer()
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.p()["xp"], 23)   # 20 × 1.15
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.p()["xp"], 0)    # taken back exactly
        self.assertEqual(game.encounter_pay(self.db, UID, "2026-12-09", 2), (1.15, 1.0))
        self.assertEqual(game.encounter_pay(self.db, UID, "2026-12-10", 2), (1.0, 1.0))

    def test_cauldron_doubles_gold_and_boss_damage(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", weight=2)
        game.add_quest(self.db, UID, self.now, "Read", "daily", weight=2)
        self.come("cauldron")
        self.answer("accept")
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual(self.p()["gold"], 16)
        self.later(days=1)
        plan = game.read_plan(self.db.execute("SELECT * FROM battles WHERE day = ?", (TODAY,)).fetchone())
        self.assertEqual(plan["boss_factor"], 2)

    def test_bounty_pays_twice_only_on_its_day_and_is_taken_back(self):
        q = game.add_quest(self.db, UID, self.now, "Call", "todo", weight=2, due="2026-12-09")
        self.later(days=4)   # 11 Dec: overdue since 10 Dec, so overdue the day before
        self.assertEqual(game.overdue_todo(self.db, UID, "2026-12-11")["id"], q)
        today = "2026-12-11"
        game.arrive(self.db, UID, today, "bounty")
        game.answer_encounter(self.db, UID, self.now, self.waiting(today)["id"], "take")
        xp, gold = self.p()["xp"], self.p()["gold"]
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual((self.p()["xp"] - xp, self.p()["gold"] - gold), (40, 16))
        game.check_quest(self.db, UID, self.now, q)
        self.assertEqual((self.p()["xp"], self.p()["gold"]), (xp, gold))

    def test_erasing_the_todo_blanks_the_bountys_title(self):
        """"Erase for good" reaches the title a bounty kept, but not a reward that carries the same name."""
        q = game.add_quest(self.db, UID, self.now, "Call", "todo", weight=2, due="2026-12-09")
        self.later(days=4)
        game.arrive(self.db, UID, "2026-12-11", "bounty")
        game.answer_encounter(self.db, UID, self.now, self.waiting("2026-12-11")["id"], "take")
        game.check_quest(self.db, UID, self.now, q)
        data = lambda: json.loads(self.db.execute("SELECT data FROM encounters WHERE key = 'bounty'").fetchone()["data"])
        self.assertEqual(data()["title"], "Call")
        self.later(days=1)                                         # done yesterday: in the archive now
        game.to_trash(self.db, UID, self.now, q)
        game.purge_quest(self.db, UID, self.now, q)
        self.assertEqual(data()["title"], "")
        self.assertFalse(self.db.execute("SELECT 1 FROM events WHERE params LIKE '%Call%'").fetchone())

        other = game.add_quest(self.db, UID, self.now, "Cinema", "todo")
        game.check_quest(self.db, UID, self.now, other)
        game.event(self.db, UID, self.now, "event.reward_bought", title="Cinema", price=5)
        self.db.execute("INSERT INTO rewards (user_id, title, price) VALUES (?, 'Cinema', 5)", (UID,))
        self.later(days=1)
        game.to_trash(self.db, UID, self.now, other)
        game.purge_quest(self.db, UID, self.now, other)
        self.assertTrue(self.db.execute("SELECT 1 FROM events WHERE key = 'event.reward_bought'"
                                        " AND params LIKE '%Cinema%'").fetchone())

    def test_bounty_ignores_todos_made_with_a_past_date(self):
        self.later(days=3)
        game.add_quest(self.db, UID, self.now, "Old", "todo", due="2026-12-05")
        self.assertIsNone(game.overdue_todo(self.db, UID, "2026-12-11"))

    def test_map_three_good_days_or_it_tears(self):
        q = game.add_quest(self.db, UID, self.now, "Walk", "daily", weight=2)
        self.come("map")
        self.answer()
        for _ in range(3):
            self.later(days=1)
            game.check_quest(self.db, UID, self.now, q)
        gold = self.p()["gold"]
        self.later(days=1)   # settles the third good day
        self.assertEqual(self.p()["gold"], gold + 40)
        self.assertIn("event.enc.map_won", [r["key"] for r in self.db.execute("SELECT key FROM events")])
        self.come("map", "2026-12-11")
        game.answer_encounter(self.db, UID, self.now, self.waiting("2026-12-11")["id"], "take")
        self.later(days=2)   # 11 Dec (the day it was taken) doesn't count; 12 Dec: nothing done
        self.assertIn("event.enc.map_lost", [r["key"] for r in self.db.execute("SELECT key FROM events")])
        self.assertIsNone(game.running_encounter(self.db, UID, "map", "2026-12-13"))

    def test_playmate_cheers_a_sad_pet(self):
        self.db.execute("INSERT INTO pet (user_id, species, sad_until) VALUES (?, 'fox', '2026-12-20')", (UID,))
        self.come("playmate")
        self.assertFalse(game.state(self.db, UID, self.now)["pet"]["cheered"])
        self.answer()
        self.assertIsNone(game.pet(self.db, UID)["sad_until"])
        self.assertTrue(game.state(self.db, UID, self.now)["pet"]["cheered"])   # its own line on the quest page today

    def test_state_and_logbook(self):
        self.come("witch")
        s = game.state(self.db, UID, self.now)
        self.assertEqual((s["encounter"]["key"], s["encounter"]["stay"]), ("witch", 4))
        self.assertNotIn("inventory_id", s["encounter"])
        self.answer()
        book = {e["key"]: e for e in game.stats(self.db, UID, self.now)["encounters"]["logbook"]}
        self.assertEqual((book["witch"]["found"], book["witch"]["times"]), (TODAY, 1))
        self.assertIsNone(book["robber"]["found"])

    def test_widget_tells_the_app_who_waits(self):
        self.assertIsNone(game.reminders(self.db, UID, self.now, {})["encounter"])
        row = self.come("healer")
        answer = game.reminders(self.db, UID, self.now, {})
        card = answer["encounter"]   # also with its notification off: the boss widget shows it
        self.assertEqual((card["id"], card["key"], card["kind"]), (row["id"], "healer", "trade"))
        self.assertFalse(answer["encounter_notify"])
        self.assertTrue(game.reminders(self.db, UID, self.now, {"remind_encounter": True})["encounter_notify"])
        tomorrow = game.reminders(self.db, UID, self.now, {})["today"]["until"]
        self.assertEqual(card["until"], tomorrow + 3 * 86400)   # today and 3 more days
        self.answer("decline")
        self.assertIsNone(game.reminders(self.db, UID, self.now, {})["encounter"])

    def test_dev_summon(self):
        with mock.patch.object(game.dev, "is_test_account", lambda db, uid: True):
            game.dev_tool(self.db, UID, self.now, "encounter", "star")
        self.assertEqual(self.waiting()["key"], "star")

    # ----------------------------------------------------------------- letter
    def test_a_perfect_past_can_still_be_beaten(self):
        """At 100 % the last 4 weeks, the letter asks for at most 95 %: 100 % again wins it (L13)."""
        self.history(28)
        self.come("letter")
        self.answer()
        row = self.db.execute("SELECT * FROM encounters WHERE user_id = ? AND key = 'letter'", (UID,)).fetchone()
        self.assertEqual(json.loads(row["data"])["target"], 95)
        day = row["answered"]
        while day <= row["until"]:
            self.db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, 4, 4, 0, 0)",
                            (UID, day))
            day = game.day_plus(day, 1)
        game.run_effects(self.db, UID, row["until"], self.now)
        keys = [r["key"] for r in self.db.execute("SELECT key FROM events WHERE user_id = ?", (UID,))]
        self.assertIn("event.enc.letter_won", keys)
