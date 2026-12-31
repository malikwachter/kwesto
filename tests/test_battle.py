"""Tests for the game rules: The battle: turns, the jester and the pet's hints, the pet.
Run with:  python3 -m unittest discover tests
"""
import json
import time
from unittest import mock

from game_base import UID, TOMORROW, Basics  # sets the path to app/ first
import game  # noqa: E402
from game import battle  # noqa: E402
from items import BOSSES  # noqa: E402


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

    def test_what_a_lost_auto_battle_took_is_quick_at_any_level(self):
        """The XP of all levels so far once were added up level by level: with a forged level everybody waited."""
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        self.later(days=1)
        for level in (3, 102, 3 * 10**7):
            game.set_player(self.db, UID, level=level, xp=30, hp=1)
            before = time.monotonic()
            self.later(days=1, hours=4 if level == 3 else 0)   # noon: the deadline
            self.assertLess(time.monotonic() - before, 1, level)
            b = self.db.execute("SELECT state FROM battles WHERE status != 'open' ORDER BY day DESC").fetchone()
            self.assertEqual(json.loads(b["state"])["took"]["xp"], 30 + game.xp_needed(level - 1))   # that level and what it had

    def test_boss_victory_brings_egg(self):
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        self.db.execute("UPDATE bosses SET hp = 1")
        game.check_quest(self.db, UID, self.now, q)
        self.later(hours=20)            # Tuesday 8:00, battle for Monday is open
        result = self.click_through_battle()
        self.assertEqual(result["result"], "victory")
        self.assertIsNone(game.any_pet(self.db, UID)["name"])   # no name yet: the app shows the species
        self.assertIsNone(game.pet(self.db, UID))               # and still in its egg

    def bonus(self, days, hits=(), earlier=None):
        """win_bonus for a boss that came on Monday 2026-12-07, after these (planned, done[, pause]) days."""
        self.db.execute("DELETE FROM days")
        self.db.execute("DELETE FROM battles")
        for i, (planned, done, *pause) in enumerate(days):
            day = game.day_plus("2026-12-07", i)
            self.db.execute("INSERT INTO days (user_id, day, planned, done, pause) VALUES (1, ?, ?, ?, ?)", (day, planned, done, *(pause or [0])))
        if earlier is not None:   # the state of Monday's battle
            self.db.execute("INSERT INTO battles (user_id, day, status, deadline, plan, state) VALUES (1, '2026-12-07', 'done', '', '{}', ?)",
                            (json.dumps(earlier),))
        return battle.win_bonus(*battle.win_score(self.db, UID, {"start_day": "2026-12-07"}, game.day_plus("2026-12-07", len(days) - 1), list(hits)))

    def test_win_bonus_follows_the_days_with_the_boss(self):
        self.assertAlmostEqual(self.bonus([(4, 4)] * 4, [1, 0.8]), 1)      # all done, hits of 0.9 count as perfect
        self.assertAlmostEqual(self.bonus([(4, 4)] * 4, [0.45]), 1 / 3)     # score 0.9
        self.assertEqual(self.bonus([(4, 3)] * 4, [1]), 0)                  # 75 % done: the 60 XP of always
        self.assertEqual(self.bonus([(4, 0)] * 4, [0]), 0)                  # never less than that
        self.assertAlmostEqual(self.bonus([(20, 20)] * 6 + [(20, 6)], [1]), self.bonus([(20, 18)] * 7, [1]))   # the average counts
        self.assertEqual(self.bonus([]), 0)

    def test_win_bonus_counts_days_with_something_planned(self):
        self.assertAlmostEqual(self.bonus([(4, 4)], [1]), 0.25)             # beaten on the first day: a quarter
        self.assertAlmostEqual(self.bonus([(4, 4), (0, 0), (4, 0, 1), (4, 4)], [1]), 0.5)   # nothing planned, pause day

    def test_win_bonus_knows_the_hits_of_earlier_battles(self):
        self.assertAlmostEqual(self.bonus([(4, 4)] * 4, [0.9], {"hits": [0.9, 0]}), (0.8 + 0.2 * 2 / 3 - 0.85) / 0.15)
        self.assertAlmostEqual(self.bonus([(4, 4)] * 4, [0.9], {}), 1)      # a battle from before v0.14 has none

    def test_a_good_week_pays_more_for_the_boss(self):
        q = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        game.active_boss(self.db, UID, game.game_day(self.now).isoformat(), self.now)
        for day in range(4):
            self.db.execute("UPDATE bosses SET hp = ?", (1 if day == 3 else 5000,))
            game.check_quest(self.db, UID, self.now, q)
            self.later(days=1)
            result = game.battle_turn(self.db, UID, self.now, "attack", 1.0)
            while not result["over"]:
                result = game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        won = next(m for m in result["messages"] if m["key"] == "battle.boss_defeated")
        self.assertEqual((won["params"]["xp"], won["params"]["gold"]), (90, game.BOSS_WIN_GOLD))
        self.assertEqual(won["params"]["medal"], "gold")
        self.assertEqual(self.db.execute("SELECT medal FROM bosses WHERE status = 'defeated'").fetchone()[0], "gold")

    def test_medals_follow_the_score_not_the_xp(self):
        for difficulty in ("easy", "hardcore"):
            for score, medal in ((0, "bronze"), (0.74, "bronze"), (0.75, "silver"), (0.89, "silver"), (0.9, "gold"), (1, "gold")):
                messages, boss = [], game.active_boss(self.db, UID, "2026-12-07", self.now)
                battle.boss_defeated(self.db, UID, self.now, boss, {"difficulty": difficulty}, messages, score, 7)
                self.assertEqual(messages[0]["params"]["medal"], medal, (difficulty, score))

    def test_a_beaten_boss_sits_out_two_rolls(self):
        def met(key, status):
            self.db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day, status)"
                            " VALUES (1, ?, 1, 9, 0, '2026-12-01', '2026-12-02', ?)", (key, status))
        out = lambda: set(BOSSES) - set(battle.boss_pool(self.db, UID))
        self.assertEqual(out(), set())                # a new game: every kind can come
        met("dust_dragon", "defeated")
        self.assertEqual(out(), {"dust_dragon"})      # the first roll without it
        met("sock_hydra", "defeated")
        self.assertEqual(out(), {"dust_dragon", "sock_hydra"})   # the second one
        met("bin_troll", "fled")
        self.assertEqual(out(), {"sock_hydra"})       # the dragon is back, and one that fled never sits out

    def test_the_next_boss_is_never_the_one_just_beaten(self):
        for day in range(40):
            boss = game.active_boss(self.db, UID, game.day_plus("2026-12-07", day), self.now)
            last = [b["key"] for b in self.db.execute("SELECT key FROM bosses ORDER BY id DESC LIMIT 3")]
            self.assertEqual(len(last), len(set(last)), last)
            self.db.execute("UPDATE bosses SET status = 'defeated' WHERE id = ?", (boss["id"],))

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

    def test_level_curve_grows_by_the_step(self):
        self.assertEqual([game.xp_needed(level) for level in (1, 2, 3, 100, 101, 500)], [100, 140, 180, 4060, 4060, 4060])
        for level in (1, 2, 3, 99, 100, 101, 102, 500):
            self.assertEqual(game.xp_total(level), sum(game.xp_needed(n) for n in range(1, level)), level)
        # XP from an old save above the new curve is not lost: the next XP levels up.
        game.set_player(self.db, UID, level=4, xp=240)   # fine on the old curve (+50: 250 to level 5), above 220
        game.give_xp(self.db, UID, self.now, 140, [])     # 380 = 220 for level 5 + 160 towards level 6
        self.assertEqual((self.p()["level"], self.p()["xp"]), (5, 160))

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


class TestBossSize(Basics):
    def battles(self, budget, days):
        for back in range(1, days + 1):
            self.db.execute("INSERT OR REPLACE INTO battles (user_id, day, status, deadline, plan, state)"
                            " VALUES (?, ?, 'done', '', ?, '{}')",
                            (UID, game.day_plus("2026-12-07", -back), json.dumps({"budget": budget})))

    def test_many_todos_make_a_bigger_boss_but_doing_less_never_a_smaller_one(self):
        """L11: one small daily, but 20 stars of to-dos and habits hit every day."""
        game.add_quest(self.db, UID, self.now, "A", "daily", 1)
        by_dailies = game.boss_hp_for(self.db, UID, 1, "2026-12-07")
        self.battles(20, 6)
        self.assertEqual(game.boss_hp_for(self.db, UID, 1, "2026-12-07"), by_dailies)   # fewer than 7 battles: dailies only
        self.battles(20, 14)
        self.assertGreater(game.boss_hp_for(self.db, UID, 1, "2026-12-07"), 5 * by_dailies)
        self.battles(0, 14)   # two weeks of nothing: back to the dailies, never below
        self.assertEqual(game.boss_hp_for(self.db, UID, 1, "2026-12-07"), by_dailies)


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

    def test_weapon_bonus_is_a_percentage_of_the_base_damage(self):
        plan = {"turns": 1, "budget": 1}
        game.set_player(self.db, UID, level=31)          # base damage 10 + 3 × 30 = 100
        self.assertAlmostEqual(game.max_damage(self.db, UID, 31, plan), 105)   # the wooden sword from the start: +5 %
        self.give("crystal_blade", equip=True)           # takes its slot: +20 %
        self.assertAlmostEqual(game.max_damage(self.db, UID, 31, plan), 120)
        self.assertEqual(game.state(self.db, UID, self.now)["player"]["attack"], 120)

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

    def test_no_free_healing_beside_a_running_fight(self):
        """Inside the fight a potion costs the turn; outside it would be free, so once the fight
        has begun it only works in there (L12). Before the first turn it still works anywhere."""
        self.later(days=1)                                # all four missed on Tuesday: a battle waits
        game.set_player(self.db, UID, hp=50)
        game.use_item(self.db, UID, self.now, self.give("healing_potion"))   # not begun yet: fine
        game.set_player(self.db, UID, hp=50)
        game.battle_turn(self.db, UID, self.now, "attack", 1.0)
        potion = self.give("healing_potion")
        with self.assertRaises(game.GameError) as e:
            game.use_item(self.db, UID, self.now, potion)
        self.assertEqual(e.exception.key, "error.item_in_fight")
        game.battle_turn(self.db, UID, self.now, "item", inventory_id=potion)   # in the battle it works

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
        with mock.patch.object(game.battle, "HINT_SAD_FORGET", 1.0):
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


class TestPetNumbers(Basics):
    """What the pages show of the pet: its bite, the XP it needs, its birthday."""

    def shown(self):
        return game.state(self.db, UID, self.now)["pet"]

    def test_bite_and_xp(self):
        self.db.execute("INSERT INTO pet (user_id, species, level, xp) VALUES (?, 'fox', 4, 120)", (UID,))
        pet, day = self.shown(), self.now.date().isoformat()
        self.assertEqual(pet["xp_needed"], 400)
        # The number on the page is the bite of the battle: three turns = one full bite each
        self.assertEqual(pet["bite"], game.pet_damage(self.db, UID, day, 3))
        self.db.execute("UPDATE pet SET sad_until = ?", (day,))
        self.assertLess(self.shown()["bite"], pet["bite"])   # sad: weaker, on the page too
        self.assertGreaterEqual(self.shown()["bite"], 1)

    def test_birthday(self):
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (?, 'fox')", (UID,))
        self.assertFalse(self.shown()["birthday"])   # hatched before the chronicle knew it: no day to celebrate
        for time, birthday in (("2025-12-07T05:00", True), ("2025-12-08T05:00", False), ("2026-12-07T05:00", False)):
            self.db.execute("DELETE FROM events WHERE key = 'event.pet_hatched'")
            self.db.execute("INSERT INTO events (user_id, time, key, params) VALUES (?, ?, 'event.pet_hatched', '{}')", (UID, time))
            self.assertEqual(self.shown()["birthday"], birthday, time)


class TestPet(Basics):
    def test_pet_damage_is_spread_over_the_turns(self):
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, 'fox', 4)", (UID,))
        bite = lambda turns: game.pet_damage(self.db, UID, "2026-12-09", turns)
        self.assertEqual(bite(1), 22)                     # (5 + 2.5 × 4) × 50 % care × 3 bites = 22.5
        self.assertEqual(bite(6) * 6, 24)                 # six small bites: about the same in total, not 6× more
        self.db.execute("UPDATE pet SET sad_until = '2026-12-31'")
        self.assertEqual(bite(1), 4)                      # sad: only 20 %


class TestNextBoss(Basics):
    """After a win all the land is yours: the next boss comes with the next quest done, at the latest with
    the next game day or for a battle that waits."""

    def setUp(self):
        super().setUp()
        self.quest = game.add_quest(self.db, UID, self.now, "A", "daily", 3)
        self.boss()

    def boss(self):
        return game.state(self.db, UID, self.now)["boss"]

    def win(self):
        """Fights the open battle against a boss with 1 HP."""
        game.battle_view(self.db, UID, self.now)
        self.db.execute("UPDATE bosses SET hp = 1 WHERE status = 'active'")
        self.assertEqual(self.click_through_battle()["result"], "victory")

    def win_in_the_morning(self):
        game.check_quest(self.db, UID, self.now, self.quest)
        self.later(days=1)   # Tuesday 8:00: Monday's battle waits
        self.win()

    def test_nobody_after_a_win(self):
        self.win_in_the_morning()
        self.assertIsNone(self.boss())
        self.assertIsNone(game.reminders(self.db, UID, self.now, {}, boss=True)["boss"])
        ha = game.ha_status(self.db, UID, self.now)
        self.assertEqual((ha["boss"], ha["boss_hp"], ha["boss_hp_max"]), (None, None, None))

    def test_comes_with_the_next_quest(self):
        self.win_in_the_morning()
        game.check_quest(self.db, UID, self.now, self.quest)
        boss = self.boss()
        self.assertEqual((boss["start_day"], boss["end_day"]), ("2026-12-08", "2026-12-14"))
        game.check_quest(self.db, UID, self.now, self.quest)   # taking the tick back doesn't send it away
        self.assertEqual(self.boss()["id"], boss["id"])

    def test_comes_with_a_good_habit_not_with_a_bad_one(self):
        good = game.add_quest(self.db, UID, self.now, "Read", "habit", 1)
        bad = game.add_quest(self.db, UID, self.now, "Sweets", "habit", 1, bad=True)
        self.win_in_the_morning()
        game.tap_habit(self.db, UID, self.now, bad)
        self.assertIsNone(self.boss())
        game.tap_habit(self.db, UID, self.now, good)
        self.assertIsNotNone(self.boss())

    def test_comes_for_the_battle_of_a_day_with_nothing_done(self):
        """Nothing done on Tuesday: Tuesday's battle has a boss all the same, and it counts from Tuesday on."""
        self.win_in_the_morning()
        self.later(days=1)
        self.assertEqual(self.boss()["start_day"], "2026-12-08")

    def test_comes_when_the_day_is_closed_by_hand(self):
        self.win_in_the_morning()
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.boss()["start_day"], "2026-12-08")
        self.assertIsNotNone(game.battle_view(self.db, UID, self.now))

    def test_a_win_in_the_evening_is_yours_until_the_day_changes(self):
        game.check_quest(self.db, UID, self.now, self.quest)
        todo = game.add_quest(self.db, UID, self.now, "Call", "todo", 1)
        self.later(hours=13)   # Monday 21:00
        game.close_day(self.db, UID, self.now)
        self.win()
        game.check_quest(self.db, UID, self.now, todo)   # counts for no battle any more, so it calls nobody
        self.assertIsNone(self.boss())
        self.later(hours=7)    # Tuesday 4:00
        self.assertEqual((self.boss()["start_day"], self.boss()["end_day"]), ("2026-12-08", "2026-12-14"))

    def test_the_boss_stays_for_the_battle_of_its_last_day(self):
        """Seven battles, also for someone who fights in the morning: it flees after the last one, not before."""
        self.db.execute("UPDATE bosses SET hp = 9999, hp_max = 9999, end_day = '2026-12-13'")
        first = self.boss()["id"]
        for _ in range(7):
            self.later(days=1)
            self.assertEqual(self.boss()["id"], first)
            self.assertGreaterEqual(game.reminders(self.db, UID, self.now, {}, boss=True)["boss"]["days_left"], 1)
            game.set_player(self.db, UID, hp=100)
            self.click_through_battle()
        self.assertEqual(self.now.date().isoformat(), "2026-12-14")
        self.assertNotEqual(self.boss()["id"], first)   # fled: the next one comes at once
        self.assertEqual(self.boss()["start_day"], "2026-12-14")

    def test_an_imported_day_far_away_does_not_keep_bosses_out(self):
        self.win_in_the_morning()
        self.db.execute("UPDATE bosses SET quiet_until = '2099-01-01'")
        game.cap_running(self.db, UID, "2026-12-08")
        self.later(days=1)
        self.assertIsNotNone(self.boss())

    def test_nothing_reaches_the_pet_in_a_closed_egg(self):
        """Whoever plays with the widgets only may leave it closed for days: it doesn't bite, learn or feel lonely."""
        self.db.execute("INSERT INTO pet (user_id, species, met) VALUES (?, 'fox', 0)", (UID,))
        quest = game.add_quest(self.db, UID, self.now, "Read", "daily", 2)
        game.check_quest(self.db, UID, self.now, quest)
        self.later(days=1)
        self.assertIsNone(game.battle_view(self.db, UID, self.now)["pet"])
        self.assertNotIn("battle.pet_bites", [m["key"] for m in game.battle_turn(self.db, UID, self.now, "attack", 1)["messages"]])
        self.later(days=4)
        egg = game.any_pet(self.db, UID)
        self.assertEqual((egg["xp"], egg["alone"], egg["lonely_since"]), (0, 0, None))
        self.assertEqual(game.state(self.db, UID, self.now)["pet"]["met"], 0)   # the page can still show it
        self.assertFalse(game.situation(self.db, UID, "2026-12-12")["pet"])     # and nobody comes to play with it

    def test_the_egg_waits_to_be_opened(self):
        self.win_in_the_morning()
        self.assertEqual(game.state(self.db, UID, self.now)["pet"]["met"], 0)
        hero = lambda: game.reminders(self.db, UID, self.now, {}, hero=True)["hero"]
        self.assertEqual((hero()["pet"], hero()["egg"]), (None, True))   # no spoiler
        self.assertIsNone(game.ha_status(self.db, UID, self.now)["pet"])
        game.meet_pet(self.db, UID, "  ", self.now)   # no name is fine
        pet = game.state(self.db, UID, self.now)["pet"]
        self.assertEqual((pet["met"], pet["name"]), (1, None))
        self.assertEqual((hero()["pet"]["species"], hero()["egg"]), (pet["species"], False))
        game.meet_pet(self.db, UID, "Foxy", self.now)
        self.assertEqual(game.pet(self.db, UID)["name"], "Foxy")
        self.assertEqual((pet["age"], pet["grows"]), ("baby", None))   # test_growing.py
