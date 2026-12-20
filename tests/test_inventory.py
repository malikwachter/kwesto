"""The inventory: selling spare pieces for gold, what dying takes, and how the state sends it."""
import json
import unittest
from unittest import mock

from game_base import Basics, TOMORROW, UID
import game


class TestInventory(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("DELETE FROM inventory")   # no start gear: each test packs its own bag

    def put(self, key, n=1, equipped=False, durability=100):
        for _ in range(n):
            game.add_item(self.db, UID, self.now, key, equipped)
        self.db.execute("UPDATE inventory SET durability = ? WHERE id = (SELECT MAX(id) FROM inventory)", (durability,))

    def pieces(self, key):
        return [dict(r) for r in self.db.execute("SELECT id, durability, equipped FROM inventory WHERE item = ?"
                                                 " ORDER BY id", (key,))]

    def error(self, f, *args):
        with self.assertRaises(game.GameError) as caught:
            f(*args)
        return caught.exception.key

    def test_sell_price_by_rarity_but_at_most_half_the_buy_price(self):
        self.assertEqual([game.sell_price(k) for k in ("rubber_duck", "cat_statue", "pixel_crown")], [10, 25, 60])
        self.assertEqual(game.sell_price("healing_potion"), 10)   # common 10 < half of 30
        self.assertEqual(game.sell_price("parasol"), 25)          # rare 25 < half of the season price 80
        for key, item in game.ITEMS.items():   # buying and selling again never pays
            cost = item.get("price") or item.get("season_price")
            if cost:
                self.assertLessEqual(game.sell_price(key), cost // 2, key)

    def test_sell_one_takes_the_most_worn_spare(self):
        self.put("chainmail", equipped=True, durability=40)
        self.put("chainmail", durability=90)
        self.put("chainmail", durability=20)
        gold = self.p()["gold"]
        m = game.sell(self.db, UID, self.now, "chainmail")
        self.assertEqual(m, game.msg("msg.sold", item="chainmail", n=1, gold=25))
        self.assertEqual(self.p()["gold"], gold + 25)
        self.assertEqual([(p["durability"], p["equipped"]) for p in self.pieces("chainmail")], [(40, 1), (90, 0)])
        last = self.db.execute("SELECT key, params FROM events ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual((last["key"], json.loads(last["params"])),
                         ("event.sold", {"item": "chainmail", "n": 1, "gold": 25}))

    def test_sell_all_but_one_keeps_the_best_or_the_worn_one(self):
        self.put("rubber_duck", 4)
        gold = self.p()["gold"]
        game.sell(self.db, UID, self.now, "rubber_duck", True)
        self.assertEqual(len(self.pieces("rubber_duck")), 1)
        self.assertEqual(self.p()["gold"], gold + 30)
        self.assertEqual(self.error(game.sell, self.db, UID, self.now, "rubber_duck", True), "error.nothing_to_sell")
        # A worn piece is the one that stays: every spare goes
        self.put("iron_sword", equipped=True)
        self.put("iron_sword", 2)
        game.sell(self.db, UID, self.now, "iron_sword", True)
        self.assertEqual([p["equipped"] for p in self.pieces("iron_sword")], [1])

    def test_sell_refuses_worn_missing_and_unknown(self):
        self.put("crystal_blade", equipped=True)
        self.assertEqual(self.error(game.sell, self.db, UID, self.now, "crystal_blade"), "error.item_worn")
        self.assertEqual(self.error(game.sell, self.db, UID, self.now, "pixel_crown"), "error.item_not_found")
        self.assertEqual(self.error(game.sell, self.db, UID, self.now, "no_such_thing"), "error.item_not_found")
        self.assertEqual(self.error(game.sell, self.db, UID, self.now, ["joker"]), "error.item_not_found")
        self.assertEqual(len(self.pieces("crystal_blade")), 1)

    def test_selling_the_last_piece_keeps_the_find_for_badges(self):
        game.drop(self.db, UID, self.now, "boss", [])
        key = self.db.execute("SELECT item FROM inventory").fetchone()["item"]
        game.sell(self.db, UID, self.now, key)
        self.assertEqual(self.pieces(key), [])
        self.assertIn(key, game.found_items(self.db, UID))

    def test_death_picks_a_kind_first(self):
        # 20 potions and one blade: before, a random piece was nearly always a potion
        self.put("healing_potion", 20)
        self.put("crystal_blade", equipped=True)
        game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        game.set_player(self.db, UID, hp=5)
        self.later(days=2)
        rng = game.core.rng
        with mock.patch.object(rng, "random", lambda: 0.0), mock.patch.object(rng, "choice", lambda seq: seq[0]):
            self.assertEqual(self.click_through_battle()["result"], "death")
        self.assertEqual(self.pieces("crystal_blade"), [])   # kinds in order: the blade comes first
        self.assertEqual(len(self.pieces("healing_potion")), 20)

    def test_state_sends_pieces_without_details(self):
        self.put("rubber_duck", 2)
        self.put("leather_cap", equipped=True, durability=70)
        s = game.state(self.db, UID, self.now)
        self.assertEqual({tuple(sorted(i)) for i in s["inventory"]}, {("durability", "equipped", "id", "item")})
        self.assertEqual(s["items"]["rubber_duck"]["sell"], 10)
        self.assertEqual(s["items"]["leather_cap"]["type"], "armor")


if __name__ == "__main__":
    unittest.main()
