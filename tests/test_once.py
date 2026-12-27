"""Tests for answers that got lost (app/once.py): the same request sent again counts once, over HTTP like the page.
Run with:  python3 -m unittest discover tests
"""
import json
import re
import unittest
from pathlib import Path

from server_base import ServerCase, server  # sets the path to app/ and the test data folder first

import api
import game
import once

STATIC = Path(server.__file__).parent / "static"


class OnceTest(ServerCase):
    def send(self, path, data, sent=None, status=200):
        code, body, _ = self.request(path, data, {once.HEADER: sent} if sent else None)
        self.assertEqual(code, status, body)
        return json.loads(body)

    def state(self):
        return json.loads(self.request("/api/state")[1])

    def setUp(self):
        self.log_in()
        self.uid = server.DB.execute("SELECT id FROM accounts ORDER BY id LIMIT 1").fetchone()[0]
        server.DB.execute("UPDATE player SET gold = 5000, hp = 50 WHERE user_id = ?", (self.uid,))
        server.DB.commit()

    def test_buying_twice(self):
        def potions():
            state = self.state()
            return len([i for i in state["inventory"] if i["item"] == item]), state["player"]["gold"]
        item = min(self.state()["shop"], key=lambda offer: offer["price"])["key"]
        have, gold = potions()
        first = self.send(f"/api/shop/{item}/buy", {}, "a" * 32)
        one = potions()
        self.assertEqual(one[0], have + 1)
        self.assertLess(one[1], gold)
        self.assertEqual(self.send(f"/api/shop/{item}/buy", {}, "a" * 32), first)   # the very same answer
        self.assertEqual(potions(), one)
        self.send(f"/api/shop/{item}/buy", {}, "b" * 32)   # a new tap, meant as one
        self.assertEqual(potions()[0], have + 2)
        self.send(f"/api/shop/{item}/buy", {})   # without an id (a script, an older page): as always
        self.send(f"/api/shop/{item}/buy", {}, "short")
        self.assertEqual(potions()[0], have + 4)

    def test_creating_twice(self):
        for path, data, there in (
                ("/api/quests", {"title": "Call the dentist", "kind": "todo", "weight": 1}, lambda s: len(s["quests"])),
                ("/api/quests/many", {"lines": [{"title": "One", "weight": 1}, {"title": "Two", "weight": 1}], "kind": "todo"}, lambda s: len(s["quests"])),
                ("/api/ideas", {"title": "Learn to juggle"}, lambda s: len(s["ideas"])),
                ("/api/labels", {"name": "Garden", "color": 1}, lambda s: len(s["labels"])),
                ("/api/rewards", {"title": "Ice cream", "price": 20}, lambda s: len(s["rewards"]))):
            with self.subTest(path):
                first = self.send(path, data, "c" * 20 + re.sub(r"\W", "_", path))
                after = there(self.state())
                self.assertEqual(self.send(path, data, "c" * 20 + re.sub(r"\W", "_", path)), first)
                self.assertEqual(there(self.state()), after)

    def test_a_habit_and_a_split_quest(self):
        habit = self.send("/api/quests", {"title": "Drink water", "kind": "habit", "weight": 1})["id"]
        for sent in ("d" * 32, "d" * 32, "e" * 32):
            answer = self.send(f"/api/quests/{habit}/tap", {}, sent)
        self.assertEqual(answer["habit"]["taps"], 2)
        todo = self.send("/api/quests", {"title": "Clean the flat", "kind": "todo", "weight": 2})["id"]
        halves = [self.send(f"/api/quests/{todo}/split", {"titles": ["Kitchen", "Bath"]}, "f" * 32) for _ in range(2)]
        self.assertEqual(halves[0], halves[1])
        self.assertEqual([q["title"] for q in self.state()["quests"]].count("Bath"), 1)

    def test_a_refusal_is_not_kept(self):
        """Refused = nothing happened. The next try with the same id must count."""
        server.DB.execute("UPDATE player SET gold = 0 WHERE user_id = ?", (self.uid,))
        server.DB.commit()
        self.send("/api/rewards", {"title": "Cinema", "price": 100})
        reward = next(r["id"] for r in self.state()["rewards"] if r["title"] == "Cinema")
        self.assertEqual(self.send(f"/api/rewards/{reward}/buy", {}, "g" * 32, status=400)["error"], "error.not_enough_gold")
        server.DB.execute("UPDATE player SET gold = 100 WHERE user_id = ?", (self.uid,))
        server.DB.commit()
        self.send(f"/api/rewards/{reward}/buy", {}, "g" * 32)
        self.assertEqual(self.state()["player"]["gold"], 0)

    def test_kept_for_a_day_and_per_account(self):
        self.send("/api/ideas", {"title": "Old"}, "h" * 32)
        self.assertIsNotNone(once.answer(server.DB, self.uid, "h" * 32))
        self.assertIsNone(once.answer(server.DB, self.uid + 1, "h" * 32))
        server.DB.execute("UPDATE answers SET at = at - ?", (once.KEEP_SECONDS + 1,))
        self.send("/api/ideas", {"title": "New"}, "i" * 32)
        self.assertIsNone(once.answer(server.DB, self.uid, "h" * 32))

    def test_no_secrets_are_kept(self):
        """The answers of these hold a token, a link or codes that the database otherwise only knows as a hash."""
        secret = {api.api_ha_token_new, api.api_calendar_link_new, api.api_totp_setup, api.api_totp_enable, api.api_totp_recovery,
                  api.api_export, api.api_password}
        self.assertFalse(api.ONCE & secret)
        self.assertLessEqual(api.ONCE, {function for method, _, function, who in api.ROUTES if (method, who) == ("POST", "app")})

    def test_the_page_uses_the_same_header(self):
        self.assertIn(f'"{once.HEADER}": id', (STATIC / "core.js").read_text(encoding="utf-8"))


class WantedStateTest(ServerCase):
    """Ticks and worn items say what they want, so twice is the same as once."""
    def test_a_tick_stays_a_tick(self):
        self.log_in()
        def post(path, data):
            code, body, _ = self.request(path, data)
            self.assertEqual(code, 200, body)
            return json.loads(body)
        qid = post("/api/quests", {"title": "Pack", "kind": "todo", "weight": 1, "checklist": [{"text": "Socks"}, {"text": "Tent"}]})["id"]
        def quest():
            return next(q for q in json.loads(self.request("/api/state")[1])["quests"] if q["id"] == qid)
        socks = quest()["checklist"][0]["id"]
        for done in (True, True, False, False):
            post(f"/api/checklist/{socks}/check", {"done": done})
            self.assertEqual(quest()["checklist"][0]["done"], done)
        self.assertEqual(self.request(f"/api/checklist/{socks}/check", {"done": "yes"})[0], 400)
        for done in (True, True, False, False):
            post(f"/api/quests/{qid}/check", {"done": done})
            self.assertEqual(quest()["done"], done)
        uid = server.DB.execute("SELECT id FROM accounts ORDER BY id LIMIT 1").fetchone()[0]
        cur = server.DB.execute("INSERT INTO inventory (user_id, item, durability) VALUES (?, 'iron_sword', 10)", (uid,))
        server.DB.commit()
        def worn():
            return server.DB.execute("SELECT equipped FROM inventory WHERE id = ?", (cur.lastrowid,)).fetchone()[0]
        for on in (True, True, False, False):
            post(f"/api/items/{cur.lastrowid}/equip", {"on": on})
            self.assertEqual(bool(worn()), on)
        post(f"/api/items/{cur.lastrowid}/equip", {})   # without a wish: the other state, as before
        self.assertTrue(worn())

    def test_a_tap_with_the_apps_id(self):
        """Tapped with a network, the answer got lost, so the app queues it: once. (game.tap_late)"""
        self.log_in()
        habit = json.loads(self.request("/api/quests", {"title": "Stretch", "kind": "habit", "weight": 1})[1])["id"]
        today = json.loads(self.request("/api/state")[1])["today"]
        def tap(data):
            code, body, _ = self.request(f"/api/quests/{habit}/tap", data)
            return code, json.loads(body)
        self.assertEqual(tap({"tap": "x1"})[1]["habit"]["taps"], 1)
        again = tap({"queued": True, "day": today, "tap": "x1"})[1]
        self.assertEqual((again["messages"], again["habit"]["taps"]), ([], 1))
        self.assertEqual(tap({"tap": "x1"})[1]["habit"]["taps"], 1)
        self.assertEqual(tap({"tap": "x2"})[1]["habit"]["taps"], 2)
        self.assertEqual(tap({"tap": "x2", "undo": True})[0], 400)


if __name__ == "__main__":
    unittest.main()
