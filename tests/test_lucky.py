"""Lucky Day (game/battle.py lucky_day): nothing done all day, and the pet still beats the boss alone."""
import json
import unittest

from game_base import TOMORROW, UID, Basics  # sets the path to app/ first

import game


class LuckyDay(Basics):
    """Monday 2026-12-07 8:00. The quest counts from Tuesday on, so Tuesday's battle is the first one."""

    def setUp(self):
        super().setUp()
        self.quest = game.add_quest(self.db, UID, self.now, "A", "daily", 2, start=TOMORROW)
        self.db.execute("INSERT INTO pet (user_id, species, level) VALUES (?, 'fox', 1)", (UID,))
        # a good week before: without care the pet hardly bites
        self.db.executemany("INSERT INTO days (user_id, day, planned, done) VALUES (?, ?, 4, 4)",
                            [(UID, f"2026-12-0{i}") for i in range(1, 7)])
        self.later(days=1)

    def to_wednesday(self, boss_hp, hours=0):
        """Wednesday 8:00, the battle for Tuesday is open (from 4 more hours on it has run on its own)."""
        game.active_boss(self.db, UID, TOMORROW, self.now)
        self.db.execute("UPDATE bosses SET hp = ?", (boss_hp,))
        self.later(days=1, hours=hours)

    def shown(self):
        return game.state(self.db, UID, self.now)["lucky"]

    def badges(self):
        return {r["key"] for r in self.db.execute("SELECT key FROM achievements WHERE user_id = ?", (UID,))}

    def test_the_pet_wins_alone_in_your_battle(self):
        self.to_wednesday(1)
        result = self.click_through_battle()
        self.assertEqual(result["result"], "victory")
        self.assertEqual({k: result["lucky"][k] for k in ("day", "xp", "gold")}, {"day": TOMORROW, "xp": 60, "gold": game.BOSS_WIN_GOLD})
        self.assertIn(result["lucky"]["medal"], game.BOSS_MEDALS)
        self.assertEqual(result["lucky"], self.shown())
        self.assertIn("lucky_day", self.badges())
        self.assertIn({"badge": "lucky_day", "step": 1}, [m["params"] for m in result["messages"]])
        self.assertEqual(self.p()["streak"], 1)   # like every win: the day counts

    def test_after_an_auto_battle_it_is_shown_once(self):
        self.to_wednesday(1, hours=5)
        self.assertIsNone(game.open_battle(self.db, UID))
        news = self.shown()
        self.assertEqual(news["day"], TOMORROW)
        game.lucky_seen(self.db, UID, "2026-12-01")   # another day: still news
        self.assertEqual(self.shown(), news)
        game.lucky_seen(self.db, UID, news["day"])
        self.assertIsNone(self.shown())
        event = self.db.execute("SELECT params FROM events WHERE key = 'event.lucky_day'").fetchone()
        self.assertEqual(json.loads(event["params"])["species"], "fox")

    def report(self):
        return game.reminders(self.db, UID, self.now, {"remind_result": True})["last_auto_battle"]["report"]

    def test_the_apps_notification_knows_it(self):
        self.to_wednesday(1, hours=5)
        news = self.shown()
        self.assertEqual((self.report()["defeated"], self.report()["lucky"]), (True, True))
        game.lucky_seen(self.db, UID, news["day"])   # the page was faster: the notification still tells it
        self.assertIs(self.report()["lucky"], True)

    def test_a_normal_auto_battle_is_not_lucky(self):
        self.to_wednesday(5000, hours=5)
        self.assertEqual((self.report()["defeated"], self.report()["lucky"]), (False, False))

    def test_the_next_battle_makes_it_old_news(self):
        self.to_wednesday(1, hours=5)
        self.assertIsNotNone(self.shown())
        self.later(days=1)
        self.assertIsNone(self.shown())
        self.assertIn("lucky_day", self.badges())

    def test_no_luck_with_a_quest_done(self):
        self.to_wednesday(5000)
        self.click_through_battle()
        game.check_quest(self.db, UID, self.now, self.quest)
        self.db.execute("UPDATE bosses SET hp = 1")
        self.later(days=1)
        result = self.click_through_battle()
        self.assertEqual((result["result"], result["lucky"]), ("victory", None))
        self.assertIsNone(self.shown())
        self.assertNotIn("lucky_day", self.badges())

    def test_no_luck_while_the_boss_still_stands(self):
        self.to_wednesday(5000)
        self.assertIsNone(self.click_through_battle()["lucky"])
        self.assertIsNone(self.shown())


if __name__ == "__main__":
    unittest.main()
