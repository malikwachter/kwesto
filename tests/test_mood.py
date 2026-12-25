"""Tests for the mood logbook and its suggestions, game/mood.py.
Run with:  python3 -m unittest discover tests
"""
from game_base import UID, Basics  # sets the path to app/ first
import backup  # noqa: E402
import db as database  # noqa: E402
import game  # noqa: E402

TODAY = "2026-12-07"   # Monday, see game_base.MONDAY_MORNING


class Logbook(Basics):
    def setUp(self):
        super().setUp()
        # Game tests have no account row; the logbook's settings live there.
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'nora', 'x')", (UID,))
        self.db.commit()

    def on(self):
        game.set_mood_log(self.db, UID, self.now, True)

    def mood(self):
        return game.mood_view(self.db, UID, self.now)

    def level(self, day):
        row = self.db.execute("SELECT level FROM moods WHERE user_id = ? AND day = ?", (UID, day)).fetchone()
        return row["level"] if row else None

    def past(self, levels, planned=10.0, done=10.0):
        """Moods (and settled days) for the days before today, the last one in `levels` = yesterday."""
        for back, level in enumerate(reversed(levels), start=1):
            day = game.day_plus(TODAY, -back)
            if level is not None:
                self.db.execute("INSERT OR REPLACE INTO moods (user_id, day, level) VALUES (?, ?, ?)", (UID, day, level))
            self.db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done) VALUES (?, ?, ?, ?)",
                            (UID, day, planned, done))
        self.db.commit()

    def error(self, call):
        with self.assertRaises(game.GameError) as e:
            call()
        return e.exception.key


class TestEntries(Logbook):
    def test_off_by_default_and_says_nothing(self):
        self.assertEqual(self.mood(), {"on": False, "suggest": {"rest": True, "boost": True}})
        self.assertEqual(self.error(lambda: game.set_mood(self.db, UID, self.now, TODAY, 4)), "error.mood_off")

    def test_close_day_stores_the_pick_or_zero(self):
        self.on()
        game.close_day(self.db, UID, self.now)
        game.note_close(self.db, UID, self.now, None)   # closed without a pick: asked, not answered
        self.assertEqual(self.level(TODAY), 0)
        game.note_close(self.db, UID, self.now, 9)      # nonsense counts as no pick
        self.assertEqual(self.level(TODAY), 0)
        game.note_close(self.db, UID, self.now, 5)
        self.assertEqual(self.level(TODAY), 5)
        self.assertEqual(self.mood()["today"], 5)
        game.note_close(self.db, UID, self.now, None)   # no pick keeps a level set before (it was 0 over it)
        self.assertEqual(self.level(TODAY), 5)

    def test_nothing_stored_while_off(self):
        game.close_day(self.db, UID, self.now)
        game.note_close(self.db, UID, self.now, 5)
        self.assertIsNone(self.level(TODAY))

    def test_levels_checked(self):
        self.on()
        for level in (-1, 7, "4", 4.0, None, True):
            self.assertEqual(self.error(lambda: game.set_mood(self.db, UID, self.now, TODAY, level)),
                             "error.invalid_input", level)

    def test_yesterday_only_until_today_is_closed(self):
        self.on()
        self.later(days=1)   # Tuesday: Monday closed by itself
        game.set_mood(self.db, UID, self.now, TODAY, 2)
        self.assertEqual(self.level(TODAY), 2)
        game.close_day(self.db, UID, self.now)
        self.assertEqual(self.error(lambda: game.set_mood(self.db, UID, self.now, TODAY, 3)), "error.mood_too_late")
        self.assertEqual(self.error(lambda: game.set_mood(self.db, UID, self.now, "2026-12-01", 3)),
                         "error.mood_too_late")


class TestYesterday(Logbook):
    def test_asks_after_the_day_closed_by_itself(self):
        self.on()
        self.later(days=1)   # Tuesday 8:00, the day change is at 4:00
        self.assertEqual(self.mood()["yesterday"], {"day": TODAY, "minutes": 20 * 60})

    def test_not_for_a_day_before_the_logbook(self):
        self.later(days=1)
        self.on()
        self.assertIsNone(self.mood()["yesterday"])

    def test_a_test_game_put_back_still_asks(self):
        """The logbook switched on while the test clock ran ahead, then the game reset: its start day was in the
        future, so a day closed by itself was never asked about."""
        start = self.now
        game.dev_enable(self.db, UID, self.now)
        self.db.execute("UPDATE accounts SET time_offset = ? WHERE id = ?", (30 * 24 * 60, UID))
        self.later(days=30)
        self.on()
        old = self.db.execute("SELECT mood_since FROM accounts").fetchone()[0]
        game.dev_tool(self.db, UID, self.now, "reset")
        self.assertEqual(self.db.execute("SELECT mood_since FROM accounts").fetchone()[0], TODAY)
        for since in (TODAY, old):   # old: a game reset before this was fixed
            self.db.execute("UPDATE accounts SET mood_since = ?", (since,))
            self.now = start
            self.later(days=1)
            self.assertEqual(self.mood()["yesterday"]["day"], TODAY, since)

    def test_the_question_stays_after_a_late_battle(self):
        """Monday's quest was missed, its battle is fought on Tuesday: that doesn't close Tuesday."""
        self.on()
        game.add_quest(self.db, UID, self.now, "Dishes", "daily")
        self.later(days=1)
        self.assertEqual(self.mood()["yesterday"]["day"], TODAY)
        self.click_through_battle()
        self.assertIsNone(game.open_battle(self.db, UID))
        self.assertEqual(self.mood()["yesterday"]["day"], TODAY)

    def test_answered_skipped_or_closed_without_pick_asks_nothing(self):
        self.on()
        game.close_day(self.db, UID, self.now)
        game.note_close(self.db, UID, self.now, None)
        self.later(days=1)
        self.assertIsNone(self.mood()["yesterday"])

    def test_skip_and_today_closed(self):
        self.on()
        self.later(days=1)
        game.set_mood(self.db, UID, self.now, TODAY, 0)   # "skip yesterday"
        self.assertIsNone(self.mood()["yesterday"])
        self.later(days=1)   # Wednesday: Tuesday open, closing it ends the question
        game.close_day(self.db, UID, self.now)
        self.assertIsNone(self.mood()["yesterday"])


class TestSuggestions(Logbook):
    def suggestion(self):
        return self.mood()["suggestion"]

    def test_rest_after_nine_bad_of_fourteen(self):
        self.on()
        self.past([2, 5, 3, 1, 5, 3, 2, 5, 3, 2, 5, 3])   # 8 bad of 14 (two days without an entry)
        self.assertIsNone(self.suggestion())
        self.db.execute("INSERT INTO moods (user_id, day, level) VALUES (?, ?, 3)", (UID, game.day_plus(TODAY, -14)))
        self.assertEqual(self.suggestion(), {"kind": "rest", "count": 9, "of": 14})

    def test_left_out_days_are_no_bad_days(self):
        self.on()
        self.past([0] * 14)
        self.assertIsNone(self.suggestion())

    def test_boost_needs_good_days_and_done_stars(self):
        self.on()
        self.past([5, 6, 4, 5, 2, 6, 5], planned=10, done=8)   # 6 good of 7, but only 80 % done
        self.assertIsNone(self.suggestion())
        self.past([5, 6, 4, 5, 2, 6, 5], planned=10, done=9.5)
        self.assertEqual(self.suggestion(), {"kind": "boost", "count": 6, "of": 7, "done": 95})

    def test_never_while_off_running_or_switched_off(self):
        self.past([1] * 14)
        self.assertNotIn("suggestion", self.mood())   # logbook off
        self.on()
        game.set_suggest(self.db, UID, "rest", False)
        self.assertIsNone(self.suggestion())
        game.set_suggest(self.db, UID, "rest", True)
        game.start_phase(self.db, UID, self.now, "boost")
        self.assertIsNone(self.suggestion())

    def test_not_while_the_kind_may_not_start(self):
        self.on()
        self.db.execute("INSERT INTO phases (user_id, kind, start) VALUES (?, 'rest', '2026-11-20')", (UID,))
        self.past([1] * 14)
        self.assertIsNone(self.suggestion())   # rest ran 2026-11-20 to 26, again from 2026-12-20

    def test_later_waits_a_week_then_comes_back_if_still_true(self):
        self.on()
        self.past([1] * 14)
        game.answer_suggestion(self.db, UID, self.now, "rest", "later")
        self.assertIsNone(self.suggestion())
        self.later(days=6)
        self.assertIsNone(self.suggestion())
        self.later(days=1)
        self.assertIsNone(self.suggestion())   # the bad days are over 14 days ago now
        self.db.execute("INSERT INTO moods (user_id, day, level) SELECT ?, day, 1 FROM days WHERE user_id = ?"
                        " ON CONFLICT DO UPDATE SET level = 1", (UID, UID))
        self.assertEqual(self.suggestion()["kind"], "rest")

    def test_never_switches_the_kind_off(self):
        self.on()
        self.past([1] * 14)
        game.answer_suggestion(self.db, UID, self.now, "rest", "never")
        self.assertEqual(self.mood()["suggest"], {"rest": False, "boost": True})

    def test_start_starts_the_phase(self):
        self.on()
        self.past([1] * 14)
        game.answer_suggestion(self.db, UID, self.now, "rest", "start")
        self.assertEqual(game.phase_on(self.db, UID, TODAY), "rest")
        self.assertIsNone(self.suggestion())

    def test_start_only_what_is_suggested(self):
        self.on()
        self.past([1] * 14)   # rest is suggested, boost is not
        self.assertEqual(self.error(lambda: game.answer_suggestion(self.db, UID, self.now, "boost", "start")),
                         "error.phase_not_suggested")
        self.assertIsNone(game.phase_on(self.db, UID, TODAY))

    def test_no_start_without_the_logbook(self):
        self.assertEqual(self.error(lambda: game.answer_suggestion(self.db, UID, self.now, "rest", "start")),
                         "error.phase_not_suggested")

    def test_bad_answers(self):
        for kind, action in [("nap", "start"), ("rest", "maybe")]:
            self.assertEqual(self.error(lambda: game.answer_suggestion(self.db, UID, self.now, kind, action)),
                             "error.invalid_input")


class TestStatsAndPrivacy(Logbook):
    def test_no_card_without_entries(self):
        self.on()
        self.assertIsNone(game.stats(self.db, UID, self.now)["mood"])

    def test_card(self):
        self.on()
        self.past([6, 6, 2, 2] * 4, planned=10, done=5)
        card = game.stats(self.db, UID, self.now)["mood"]
        self.assertEqual(len(card["calendar"]), 22)   # 3 full weeks + today (weeks start Monday)
        self.assertEqual(card["calendar"][-2], {"day": "2026-12-06", "level": 2})
        self.assertEqual(card["rates"], [{"level": 6, "days": 8, "rate": 50}, {"level": 2, "days": 8, "rate": 50}])
        self.assertEqual(card["entries"], 16)
        self.assertIn("weekdays", card["facts"])

    def test_no_facts_below_fourteen_entries(self):
        self.on()
        self.past([6, 2] * 6)
        self.assertEqual(game.stats(self.db, UID, self.now)["mood"]["facts"], {})

    def test_delete_all_and_delete_game(self):
        self.on()
        self.past([3] * 5)
        game.delete_moods(self.db, UID)
        self.assertIsNone(self.db.execute("SELECT 1 FROM moods").fetchone())
        self.past([3] * 5)
        database.delete_game(self.db, UID)
        self.assertIsNone(self.db.execute("SELECT 1 FROM moods").fetchone())

    def test_not_in_the_widget(self):
        self.on()
        self.past([1] * 14)
        self.assertNotIn("mood", game.reminders(self.db, UID, self.now, {}))

    def test_backup_carries_it_and_checks_rows(self):
        self.assertIn("moods", backup.OWN_TABLES)
        self.assertTrue(game.mood_row_ok(TODAY, 0))
        self.assertTrue(game.mood_row_ok(TODAY, 6))
        for day, level in [(TODAY, 7), (TODAY, -1), (TODAY, "3"), ("2026-13-01", 3), (5, 3)]:
            self.assertFalse(game.mood_row_ok(day, level), (day, level))

    def test_settings_round_trip(self):
        self.on()
        game.set_suggest(self.db, UID, "boost", False)
        self.assertEqual(game.mood_settings(self.db, UID), {"on": True, "rest": True, "boost": False})
        backup.apply_mood(self.db, UID, self.now, {"on": False, "rest": False, "boost": True})
        self.assertEqual(game.mood_settings(self.db, UID), {"on": False, "rest": False, "boost": True})

    def test_switching_off_keeps_entries(self):
        self.on()
        self.past([4])
        game.set_mood_log(self.db, UID, self.now, False)
        self.assertEqual(self.level(game.day_plus(TODAY, -1)), 4)
        self.assertEqual(self.error(lambda: game.set_mood_log(self.db, UID, self.now, "yes")), "error.invalid_input")
