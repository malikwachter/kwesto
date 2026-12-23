"""For new players: the trial day (no battle on a new game's first day), the practice fight against
the training dummy (changes nothing) and the tour pref (which pages' tours were seen)."""
import json
import unittest

from game_base import Basics, TOMORROW, UID
import accounts
import game
import prefs


class TestTrialDay(Basics):
    def setUp(self):
        super().setUp()
        self.db.execute("UPDATE player SET trial_day = ?", (self.now.date().isoformat(),))   # undo game_base

    def test_a_new_game_starts_with_a_trial_day(self):
        fresh = 2
        game.settle(self.db, fresh, self.now)
        self.assertEqual(game.player(self.db, fresh)["trial_day"], "2026-12-07")
        self.assertTrue(game.state(self.db, fresh, self.now)["trial_today"])

    def test_no_battle_after_the_trial_day_but_done_quests_paid(self):
        missed = game.add_quest(self.db, UID, self.now, "Dishes", "daily")
        done = game.add_quest(self.db, UID, self.now, "Walk", "daily")
        game.check_quest(self.db, UID, self.now, done)
        state = game.state(self.db, UID, self.now)
        self.assertEqual(state["boss_threat"]["open"], 0)   # the boss says nobody attacks tonight
        xp = self.p()["xp"]
        self.assertGreater(xp, 0)
        self.later(days=1)
        self.assertIsNone(game.battle_view(self.db, UID, self.now))
        self.assertEqual((self.p()["hp"], self.p()["xp"]), (100, xp))
        streaks = {r["id"]: r["streak"] for r in self.db.execute("SELECT id, streak FROM quests")}
        self.assertEqual((streaks[done], streaks[missed]), (1, 0))   # the streaks still count
        self.assertFalse(game.state(self.db, UID, self.now)["trial_today"])

    def test_the_apps_widget_and_reminders_know_the_trial_day(self):
        """Like the page's boss card: nothing threatens tonight, and no battle or result to remind of."""
        game.active_boss(self.db, UID, "2026-12-07", self.now)
        game.add_quest(self.db, UID, self.now, "Dishes", "daily")
        on = {"remind_battle": True, "remind_result": True, "remind_evening": True, "remind_hour": 21}
        answer = game.reminders(self.db, UID, self.now, on, boss=True)
        self.assertEqual((answer["boss"]["threatened_hits"], answer["boss"]["battle_until"]), (0, None))
        self.assertEqual([r["kind"] for r in answer["reminders"]], ["evening"])   # closing the day still works
        self.later(days=1)                                         # Tuesday: a day like any other
        answer = game.reminders(self.db, UID, self.now, on, boss=True)
        self.assertEqual(answer["boss"]["threatened_hits"], 1)
        self.assertEqual([r["kind"] for r in answer["reminders"]], ["evening", "battle", "result"])

    def test_the_first_boss_stays_a_day_longer(self):
        """The trial day has no battle: with one more day the first boss can be fought on 7 days too."""
        first = game.active_boss(self.db, UID, "2026-12-07", self.now)
        self.assertEqual((first["start_day"], first["end_day"]), ("2026-12-07", "2026-12-14"))
        self.db.execute("UPDATE bosses SET status = 'fled'")
        second = game.active_boss(self.db, UID, "2026-12-15", self.now)
        self.assertEqual(second["end_day"], "2026-12-21")

    def test_the_second_day_has_its_battle(self):
        game.add_quest(self.db, UID, self.now, "Dishes", "daily", start=TOMORROW)
        self.later(days=2)
        self.assertIsNotNone(game.battle_view(self.db, UID, self.now))


class TestPractice(Basics):
    def test_practice_changes_nothing(self):
        before = dict(self.p())
        inventory = self.db.execute("SELECT * FROM inventory").fetchall()
        events = self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        view = game.practice_view(self.db, UID, self.now)
        self.assertEqual((view["practice"], view["turns"], view["turns_left"], view["boss"]["key"]),
                         (True, game.PRACTICE_MISSED, game.PRACTICE_MISSED, "training_dummy"))
        hp = view["boss"]["hp"]
        for turn in range(1, game.PRACTICE_MISSED + 1):
            r = game.practice_turn(self.db, UID, self.now, turn, 0.15, hp)
            hp = r["hp"]
        self.assertTrue(r["over"])
        self.assertGreater(hp, 0)   # weak hits: the dummy stands
        self.assertEqual(r["messages"][-1]["who"], "boss")
        self.assertEqual(dict(self.p()), before)
        self.assertEqual([tuple(x) for x in self.db.execute("SELECT * FROM inventory")], [tuple(x) for x in inventory])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0], events)

    def test_good_hits_beat_the_dummy(self):
        hp = game.practice_view(self.db, UID, self.now)["boss"]["hp"]
        for turn in range(1, game.PRACTICE_MISSED + 1):
            r = game.practice_turn(self.db, UID, self.now, turn, 1.0, hp)
            hp = r["hp"]
            if r["over"]:
                break
        self.assertEqual((r["hp"], r["messages"][-1]["key"]), (0, "practice.won"))

    def test_bad_input_is_refused(self):
        for turn, quality, hp in ((0, 1, 10), (game.PRACTICE_MISSED + 1, 1, 10), (1, True, 10), (1, "x", 10),
                                  (1, 1, 0), (1, 1, None), ("1", None, 10)):
            with self.assertRaises(game.GameError):
                game.practice_turn(self.db, UID, self.now, turn, quality, hp)


class TestTourPref(unittest.TestCase):
    def setUp(self):
        import db as database
        self.db = database.connect(":memory:")
        self.uid = accounts.create(self.db, "Anna", "secret123")

    def tearDown(self):
        self.db.close()

    def prefs(self):
        return prefs.prefs(accounts.get(self.db, self.uid))

    def test_a_new_account_gets_the_tour_an_old_one_not(self):
        prefs.set_prefs(self.db, self.uid, {"font": "large"})   # the first save: a new account
        self.assertEqual(self.prefs()["tour"], [])
        prefs.set_prefs(self.db, self.uid, {"tour": ["quests", "hero"]})
        self.assertEqual(self.prefs()["tour"], ["quests", "hero"])
        self.db.execute("UPDATE accounts SET prefs = ?", (json.dumps({"font": "large"}),))   # saved before the tour
        self.assertEqual(self.prefs()["tour"], ["skip"])

    def test_only_known_pages_once_each(self):
        for bad in (["quests", "quests"], ["nowhere"], "quests", [1], None):
            with self.assertRaises(game.GameError):
                prefs.set_prefs(self.db, self.uid, {"tour": bad})


if __name__ == "__main__":
    unittest.main()
