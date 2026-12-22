"""Tests for the game rules: Rhythms of dailies (rhythm.py).
Run with:  python3 -m unittest discover tests
"""
import unittest
from datetime import date

import game_base  # noqa: F401  (sets the path to app/ first)
import rhythm  # noqa: E402


class TestRhythm(unittest.TestCase):
    MON, SAT, FIRST = date(2026, 12, 7), date(2026, 12, 12), date(2026, 12, 1)   # Dec 1 is a Tuesday

    def test_weekdays(self):
        self.assertTrue(rhythm.matches("* * 1-5", self.MON))
        self.assertFalse(rhythm.matches("* * 1-5", self.SAT))
        self.assertTrue(rhythm.matches("* * 0", date(2026, 12, 13)))   # 0 and 7 = Sunday
        self.assertTrue(rhythm.matches("* * 7", date(2026, 12, 13)))

    def test_days_of_month_and_months(self):
        self.assertTrue(rhythm.matches("1,15 * *", self.FIRST))
        self.assertFalse(rhythm.matches("1 1-6 *", self.FIRST))      # only Jan to Jun
        self.assertTrue(rhythm.matches("*/2 * *", date(2026, 12, 3)))   # 1st, 3rd, 5th, …
        self.assertFalse(rhythm.matches("*/2 * *", date(2026, 12, 4)))

    def test_day_or_weekday_like_cron(self):
        self.assertTrue(rhythm.matches("1 * 1", self.FIRST))   # 1st of the month
        self.assertTrue(rhythm.matches("1 * 1", self.MON))     # or Monday
        self.assertFalse(rhythm.matches("1 * 1", self.SAT))

    def test_invalid(self):
        for wrong in ["", "* *", "32 * *", "* 13 *", "a * *", "*/0 * *", "5-1 * *"]:
            with self.assertRaises(rhythm.RhythmError, msg=wrong):
                rhythm.parse(wrong)

    def test_upcoming_and_describe(self):
        self.assertEqual(rhythm.upcoming("* * 1", self.MON, 2), [self.MON, date(2026, 12, 14)])
        self.assertEqual(rhythm.describe("* * 1,3,5"), {"days": [], "weekdays": [1, 3, 5], "months": []})
        self.assertEqual(rhythm.describe("1,15 * *"), {"days": [1, 15], "weekdays": [], "months": []})
        self.assertIsNone(rhythm.describe("nonsense"))

    def test_every_x_days_counts_across_month_ends(self):
        expr = "every 3 2026-11-29"
        self.assertEqual(rhythm.upcoming(expr, date(2026, 11, 1), 3),
                         [date(2026, 11, 29), date(2026, 12, 2), date(2026, 12, 5)])   # never before the anchor
        self.assertEqual(rhythm.describe(expr), {"every": 3, "anchor": "2026-11-29"})
        self.assertEqual(rhythm.frequency("every 90 2026-12-01", self.MON), 1 / 90)

    def test_every_x_days_invalid(self):
        for wrong in ["every", "every 3", "every 1 2026-12-01", "every 366 2026-12-01", "every x 2026-12-01",
                      "every 3 20261201", "every 3 2026-12-01 *"]:
            with self.assertRaises(rhythm.RhythmError, msg=wrong):
                rhythm.check(wrong)

    def test_gaps(self):
        for expr, gaps in (("* * *", False), ("* * 1-7", False), ("* * 1-5", True), ("every 2 2026-12-07", True),
                           ("* 12,1,2 *", True), ("1 * 1", True)):
            self.assertEqual(rhythm.has_gaps(expr, self.MON), gaps, expr)

    def test_same_days(self):
        self.assertTrue(rhythm.same_days("every 3 2026-12-01", "every 3 2026-12-10"))    # 9 days = 3 steps
        self.assertFalse(rhythm.same_days("every 3 2026-12-01", "every 3 2026-12-11"))
        self.assertFalse(rhythm.same_days("every 3 2026-12-01", "every 4 2026-12-01"))
        self.assertFalse(rhythm.same_days("every 3 2026-12-01", "* * *"))
