"""Tests for the calendar: moon, seasons, festivals, seasonal goods, New Year's resolution, anniversary.
Run with:  python3 -m unittest discover tests
"""
import json
from datetime import datetime

from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402
from items import ITEMS  # noqa: E402

TODAY = "2026-12-07"
SEASONAL = {k for k, v in ITEMS.items() if v.get("season")}


class TestCalendar(Basics):
    def go_to(self, when):
        """Jumps the game clock to `when` (the days in between are settled)."""
        self.now = when
        game.settle(self.db, UID, self.now)

    def items(self):
        return [r["item"] for r in self.db.execute("SELECT item FROM inventory WHERE user_id = ? ORDER BY id", (UID,))]

    def events(self, key):
        return [json.loads(r["params"]) for r in
                self.db.execute("SELECT params FROM events WHERE user_id = ? AND key = ? ORDER BY id", (UID, key))]

    # ----------------------------------------------------------------- moon and seasons
    def test_moon_only_on_the_days_it_matters(self):
        self.assertEqual(game.moon("2026-12-09"), "new")
        self.assertEqual(game.moon("2026-12-24"), "full")
        self.assertIsNone(game.moon("2026-12-16"))
        days = [game.day_plus("2026-01-01", i) for i in range(365)]
        fulls = [d for d in days if game.is_full_moon(d)]
        self.assertIn(len(fulls), (12, 13))   # one a lunar month, never two days in a row
        self.assertTrue(all(game.day_plus(a, 1) != b for a, b in zip(fulls, fulls[1:])))

    def test_seasons_are_meteorological(self):
        for day, season in [("2026-12-01", "winter"), ("2027-02-28", "winter"), ("2027-03-01", "spring"),
                            ("2027-06-01", "summer"), ("2027-09-01", "autumn"), ("2027-11-30", "autumn")]:
            self.assertEqual(game.season(day), season, day)

    def test_full_moon_makes_the_pet_bite_harder_but_not_on_top_of_the_playmate(self):
        self.db.execute("INSERT INTO pet (user_id, species) VALUES (?, 'fox')", (UID,))
        normal = game.pet_damage(self.db, UID, "2026-12-16", 1)
        full = game.pet_damage(self.db, UID, "2026-12-24", 1)
        self.assertAlmostEqual(full / normal, game.CAL_FULL_MOON_BITE, delta=0.1)
        self.db.execute("INSERT INTO encounters (user_id, key, day, status, answered, until)"
                        " VALUES (?, 'playmate', '2026-12-23', 'done', '2026-12-23', '2026-12-25')", (UID,))
        self.assertEqual(game.pet_damage(self.db, UID, "2026-12-24", 1), full)

    # ----------------------------------------------------------------- festivals
    def test_festival_gift_once_and_goods_at_half_price(self):
        self.go_to(datetime(2026, 12, 21, 10))
        game.set_player(self.db, UID, gold=100)
        view = game.calendar_view(self.db, UID, "2026-12-21")
        self.assertEqual(view["festival"], {"key": "night_of_lights", "season": "winter", "gift": False,
                                            "item": "hot_water_bottle", "price": 25, "left": 2})
        self.assertIn("night_of_lights", view["events"])
        before = len(self.items())
        game.answer_festival(self.db, UID, self.now, "gift")
        self.assertEqual(len(self.items()), before + 1)
        with self.assertRaises(game.GameError):
            game.answer_festival(self.db, UID, self.now, "gift")
        game.answer_festival(self.db, UID, self.now, "buy")
        game.answer_festival(self.db, UID, self.now, "buy")
        self.assertEqual(self.p()["gold"], 50)
        with self.assertRaises(game.GameError):
            game.answer_festival(self.db, UID, self.now, "buy")
        view = game.calendar_view(self.db, UID, "2026-12-21")["festival"]
        self.assertEqual((view["gift"], view["left"]), (True, 0))

    def test_no_festival_no_answer(self):
        with self.assertRaises(game.GameError):
            game.answer_festival(self.db, UID, self.now, "gift")
        self.assertIsNone(game.calendar_view(self.db, UID, TODAY)["festival"])

    def test_merchant_sells_the_seasons_good_and_drops_never_do(self):
        game.arrive(self.db, UID, TODAY, "trader")
        offers = json.loads(game.open_encounter(self.db, UID, TODAY)["data"])["offers"]
        self.assertEqual(offers["hot_water_bottle"], [50, 1])
        for _ in range(300):
            game.drop(self.db, UID, self.now, "level", [])
        self.assertFalse(SEASONAL & set(self.items()))
        shop = {s["key"] for s in game.state(self.db, UID, self.now)["shop"]}
        self.assertFalse(SEASONAL & shop)

    # ----------------------------------------------------------------- seasonal goods
    def use(self, item):
        game.add_item(self.db, UID, self.now, item)
        row = self.db.execute("SELECT id FROM inventory WHERE user_id = ? AND item = ? ORDER BY id DESC",
                              (UID, item)).fetchone()
        return game.use_item(self.db, UID, self.now, row["id"])

    def test_harvest_basket_pays_more_for_three_days(self):
        self.use("harvest_basket")
        for back, gold in [(0, 1.2), (2, 1.2), (3, 1.0)]:
            self.assertAlmostEqual(game.encounter_pay(self.db, UID, game.day_plus(TODAY, back), 2)[1], gold)
        with self.assertRaises(game.GameError):   # one at a time
            self.use("harvest_basket")

    def test_hot_water_bottle_warms_the_next_seven_mornings(self):
        self.use("hot_water_bottle")
        game.set_player(self.db, UID, hp=50)
        game.calendar_morning(self.db, UID, game.day_plus(TODAY, -1), self.now)   # today's morning: not yet
        self.assertEqual(self.p()["hp"], 50)
        for back in range(7):
            game.calendar_morning(self.db, UID, game.day_plus(TODAY, back), self.now)
        self.assertEqual(self.p()["hp"], 85)
        game.calendar_morning(self.db, UID, game.day_plus(TODAY, 7), self.now)
        self.assertEqual(self.p()["hp"], 85)

    def test_parasol_and_herbs_work_like_shield_and_potion(self):
        self.assertEqual(ITEMS["parasol"]["effect"], "half")
        game.set_player(self.db, UID, hp=20)
        self.use("spring_herbs")
        self.assertEqual(self.p()["hp"], 70)
        with self.assertRaises(game.GameError):   # only in battle, like the half shield
            self.use("parasol")

    # ----------------------------------------------------------------- New Year's resolution
    def start_resolution(self):
        game.calendar_morning(self.db, UID, "2026-12-31", self.now)
        return self.db.execute("SELECT * FROM calendar WHERE user_id = ? AND key = 'resolution'", (UID,)).fetchone()

    def result(self):
        row = self.db.execute("SELECT data FROM calendar WHERE user_id = ? AND key = 'resolution'", (UID,)).fetchone()
        return json.loads(row["data"]).get("result")

    def play_january(self, planned=1):
        """A settled day for each of the resolution's 30 days, with `planned` quests due."""
        for i in range(30):
            self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, ?, ?, 0, 0)",
                            (UID, game.day_plus("2027-01-01", i), planned, planned))

    def test_resolution_kept_brings_a_boss_find(self):
        row = self.start_resolution()
        self.play_january()
        self.assertEqual((row["day"], row["until"]), ("2027-01-01", "2027-01-30"))
        self.assertEqual(game.calendar_view(self.db, UID, "2027-01-12")["resolution"]["day"], 12)
        before = len(self.items())
        game.calendar_morning(self.db, UID, "2027-01-29", self.now)
        self.assertIsNone(self.result())   # the last day isn't settled yet
        game.calendar_morning(self.db, UID, "2027-01-30", self.now)
        self.assertEqual(self.result(), "won")
        self.assertEqual(len(self.items()), before + 1)
        game.calendar_morning(self.db, UID, "2027-01-31", self.now)
        self.assertEqual(len(self.items()), before + 1)   # decided once

    def test_resolution_waits_for_an_open_battle(self):
        self.start_resolution()
        self.db.execute("INSERT INTO battles (user_id, day, status, deadline, plan, state)"
                        " VALUES (?, '2027-01-30', 'open', '2027-01-31T10:00', '{}', '{}')", (UID,))
        game.calendar_morning(self.db, UID, "2027-01-30", self.now)
        self.assertIsNone(self.result())

    def test_one_broken_day_ends_the_resolution(self):
        self.start_resolution()
        plan = {"streak": {"done": 0, "needed": 1, "met": False, "percent": 50}}
        game.settle_profile_streak(self.db, UID, self.now, "2027-01-05", plan, "defeat", [])   # streak was 0
        game.calendar_morning(self.db, UID, "2027-01-06", self.now)
        self.assertEqual(self.result(), "lost")
        self.assertEqual(self.events("event.cal.resolution_broken"), [{"day": "2027-01-05"}])
        self.assertNotIn("resolution", game.calendar_view(self.db, UID, "2027-01-07")["events"])

    def test_a_saved_streak_keeps_the_resolution(self):
        self.start_resolution()
        self.play_january()
        game.set_player(self.db, UID, streak=5)
        game.add_item(self.db, UID, self.now, "joker", equipped=True)
        plan = {"streak": {"done": 0, "needed": 1, "met": False, "percent": 50}}
        game.settle_profile_streak(self.db, UID, self.now, "2027-01-05", plan, "defeat", [])
        game.calendar_morning(self.db, UID, "2027-01-30", self.now)
        self.assertEqual(self.result(), "won")

    def test_too_many_pause_days_lose_the_resolution(self):
        self.start_resolution()
        self.play_january()
        for i in range(11):
            self.db.execute("INSERT INTO pauses (user_id, day) VALUES (?, ?)", (UID, game.day_plus("2027-01-10", i)))
        game.calendar_morning(self.db, UID, "2027-01-30", self.now)
        self.assertEqual(self.result(), "lost")
        self.assertEqual(self.events("event.cal.resolution_paused"), [{"days": 19, "need": 20}])

    def test_days_with_nothing_due_do_not_count_as_played(self):
        """No dailies, no dated to-dos: no day can break, but nothing was played either (L14)."""
        self.start_resolution()
        self.play_january(planned=0)
        before = len(self.items())
        game.calendar_morning(self.db, UID, "2027-01-30", self.now)
        self.assertEqual(self.result(), "lost")
        self.assertEqual(len(self.items()), before)
        self.assertEqual(self.events("event.cal.resolution_paused"), [{"days": 0, "need": 20}])

    # ----------------------------------------------------------------- anniversary
    def test_anniversary_once_a_year(self):
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, '2025-12-08', 1, 1, 0, 0)",
                        (UID,))
        before = len(self.items())
        game.calendar_morning(self.db, UID, TODAY, self.now)   # the morning of 2026-12-08
        game.calendar_morning(self.db, UID, TODAY, self.now)
        self.assertEqual(len(self.items()), before + 1)
        self.assertEqual(self.events("event.cal.anniversary"), [{"years": 1}])
        self.assertIn("anniversary", game.calendar_view(self.db, UID, "2026-12-08")["events"])

    def test_leap_day_start_counts_on_28_february(self):
        self.db.execute("INSERT INTO days (user_id, day, planned, done, pause, gold) VALUES (?, '2024-02-29', 1, 1, 0, 0)",
                        (UID,))
        self.assertEqual(game.anniversary(self.db, UID, "2025-02-28"), 1)
        self.assertEqual(game.anniversary(self.db, UID, "2028-02-29"), 4)
        self.assertEqual(game.anniversary(self.db, UID, "2024-02-29"), 0)

    def test_weekend_market_in_the_view(self):
        self.assertEqual(game.calendar_view(self.db, UID, "2026-12-12")["events"], ["market"])
        self.assertEqual(game.calendar_view(self.db, UID, TODAY)["events"], [])

    def test_widget_tells_the_app_the_calendar(self):
        self.go_to(datetime(2026, 12, 21, 10))
        card = game.reminders(self.db, UID, self.now, {})["calendar"]
        self.assertEqual(card, {"day": "2026-12-21", "moon": None, "events": ["night_of_lights"], "season": "winter"})
