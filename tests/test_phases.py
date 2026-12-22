"""Tests for Schonzeit ("rest") and Schwungzeit ("boost"), game/phases.py.
Run with:  python3 -m unittest discover tests
"""
import json

from game_base import UID, Basics  # sets the path to app/ first
import backup  # noqa: E402
import game  # noqa: E402

TODAY = "2026-12-07"   # Monday, see game_base.MONDAY_MORNING


class TestStart(Basics):
    def error(self, kind):
        with self.assertRaises(game.GameError) as e:
            game.start_phase(self.db, UID, self.now, kind)
        return e.exception

    def test_starts_today_for_seven_days(self):
        game.start_phase(self.db, UID, self.now, "rest")
        status = game.phase_status(self.db, UID, TODAY)
        self.assertEqual(status["running"], {"kind": "rest", "start": TODAY, "until": "2026-12-13"})
        self.assertEqual(game.phase_on(self.db, UID, "2026-12-13"), "rest")
        self.assertIsNone(game.phase_on(self.db, UID, "2026-12-14"))
        event = self.db.execute("SELECT key, params FROM events WHERE user_id = ? ORDER BY id DESC", (UID,)).fetchone()
        self.assertEqual((event["key"], json.loads(event["params"])), ("event.phase_rest", {"day": "2026-12-13"}))

    def test_unknown_kind(self):
        self.assertEqual(self.error("nap").key, "error.invalid_input")

    def test_one_at_a_time_and_no_early_end(self):
        game.start_phase(self.db, UID, self.now, "boost")
        self.assertEqual(self.error("boost").key, "error.phase_running")
        self.assertEqual(self.error("rest").key, "error.phase_running")   # no switching out of a boost either

    def test_same_kind_only_every_thirty_days(self):
        game.start_phase(self.db, UID, self.now, "rest")
        self.later(days=7)   # over: the other kind may start at once
        self.assertEqual(game.phase_status(self.db, UID, "2026-12-14")["free"], {"rest": "2027-01-06", "boost": None})
        e = self.error("rest")
        self.assertEqual((e.key, e.params), ("error.phase_spacing", {"days": 30, "day": "2027-01-06"}))
        self.later(days=23)   # 2027-01-06: 30 days after the last start
        game.start_phase(self.db, UID, self.now, "rest")

    def test_closed_day_starts_tomorrow(self):
        game.close_day(self.db, UID, self.now)
        game.start_phase(self.db, UID, self.now, "rest")
        self.assertIsNone(game.phase_on(self.db, UID, TODAY))
        self.assertEqual(game.phase_status(self.db, UID, TODAY)["running"]["start"], "2026-12-08")


class TestEffect(Basics):
    def gold_for_tick(self):
        q = game.add_quest(self.db, UID, self.now, "Tidy up", "todo", 3)
        before = self.p()["gold"]
        game.check_quest(self.db, UID, self.now, q)
        return self.p()["gold"] - before

    def test_pay(self):
        self.assertEqual(self.gold_for_tick(), 12)   # 4 gold per weight
        game.start_phase(self.db, UID, self.now, "rest")
        self.assertEqual(self.gold_for_tick(), 10)   # 12 × 0.85

    def test_boost_pays_more(self):
        game.start_phase(self.db, UID, self.now, "boost")
        self.assertEqual(self.gold_for_tick(), 14)   # 12 × 1.15

    def test_taking_a_tick_back_after_the_start_gains_nothing(self):
        q = game.add_quest(self.db, UID, self.now, "Tidy up", "todo", 3)
        before = self.p()["gold"]
        game.check_quest(self.db, UID, self.now, q)   # +12
        game.start_phase(self.db, UID, self.now, "boost")
        game.check_quest(self.db, UID, self.now, q)   # −14
        game.check_quest(self.db, UID, self.now, q)   # +14
        self.assertEqual(self.p()["gold"] - before, 12)

    def test_with_easy_it_multiplies(self):
        self.db.execute("INSERT INTO accounts (id, name, password) VALUES (?, 'nora', 'x')", (UID,))
        game.set_difficulty(self.db, UID, self.now, "easy")
        self.later(days=1)
        game.start_phase(self.db, UID, self.now, "rest")
        self.assertEqual(self.gold_for_tick(), 8)   # 12 × 0.75 × 0.85 = 7.65: no cap (decided 2026-12-20)

    def hp_lost(self, kind):
        """HP the boss takes for one fully missed day, with `kind` started that morning."""
        game.add_quest(self.db, UID, self.now, "Sports", "daily", 3)
        if kind:
            game.start_phase(self.db, UID, self.now, kind)
        self.later(days=1)
        battle = game.open_battle(self.db, UID)
        self.assertEqual(game.read_plan(battle).get("phase"), kind)   # the plan keeps its day's phase
        before = self.p()["hp"]
        self.click_through_battle()
        return before - self.p()["hp"]

    def test_tonights_battle_hits_softer_or_harder(self):
        normal = self.hp_lost(None)
        self.tearDown()   # a fresh game for each kind: close the old database before the next one opens
        self.setUp()
        rest = self.hp_lost("rest")
        self.tearDown()
        self.setUp()
        boost = self.hp_lost("boost")
        self.assertAlmostEqual(rest, normal * 0.75, delta=1)
        self.assertAlmostEqual(boost, normal * 1.15, delta=1)

    def test_old_plans_without_phase(self):
        self.assertEqual(game.phase_factor(None, "damage"), 1.0)
        self.assertEqual(game.phase_factor("unknown", "pay"), 1.0)


class TestOutside(Basics):
    def test_widget_only_while_running(self):
        self.assertNotIn("phase", game.reminders(self.db, UID, self.now, {}))
        game.start_phase(self.db, UID, self.now, "rest")
        self.assertEqual(game.reminders(self.db, UID, self.now, {})["phase"], {"kind": "rest", "until": "2026-12-13"})

    def test_state(self):
        game.start_phase(self.db, UID, self.now, "boost")
        self.assertEqual(game.state(self.db, UID, self.now)["phase"]["running"]["kind"], "boost")

    def test_backup_carries_it_and_checks_rows(self):
        game.start_phase(self.db, UID, self.now, "rest")
        self.assertIn("phases", backup.OWN_TABLES)
        self.assertTrue(game.phase_row_ok("rest", TODAY))
        for kind, start in [("nap", TODAY), ("rest", "2026-13-01"), ("rest", 5), ("boost", "2026-12-7")]:
            self.assertFalse(game.phase_row_ok(kind, start), (kind, start))

    def test_imported_rows_keep_the_rules(self):
        """A file can hold any phase rows: one far ahead, two of a kind 10 days apart, a rest inside a boost.
        Only what start_phase could have made stays; the first of each clash wins."""
        rows = [("rest", "2026-11-01"), ("rest", "2026-11-11"), ("boost", "2026-11-20"), ("rest", "2026-11-23"),
                ("rest", TODAY), ("boost", "2026-12-08"), ("boost", "2027-03-01")]
        self.db.executemany("INSERT INTO phases (user_id, kind, start) VALUES (?, ?, ?)", [(UID, k, s) for k, s in rows])
        game.drop_odd_phases(self.db, UID, TODAY)
        kept = self.db.execute("SELECT kind, start FROM phases WHERE user_id = ? ORDER BY start", (UID,)).fetchall()
        self.assertEqual([tuple(r) for r in kept], [("rest", "2026-11-01"), ("boost", "2026-11-20"), ("rest", TODAY)])

    def test_status_shows_the_running_row(self):
        """last_start took the newest row of a kind, so a row ahead of the running one gave a wrong start."""
        self.db.executemany("INSERT INTO phases (user_id, kind, start) VALUES (?, ?, ?)",
                            [(UID, "rest", "2026-12-05"), (UID, "rest", "2027-02-01")])
        self.assertEqual(game.phase_status(self.db, UID, TODAY)["running"],
                         {"kind": "rest", "start": "2026-12-05", "until": "2026-12-11"})

    def test_delete_game(self):
        game.start_phase(self.db, UID, self.now, "rest")
        import db as database
        database.delete_game(self.db, UID)
        self.assertIsNone(self.db.execute("SELECT 1 FROM phases").fetchone())
