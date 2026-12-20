"""Tests for the help page's numbers (game.help_view).
Run with:  python3 -m unittest discover tests
"""
from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402


class TestHelp(Basics):
    def test_rule_numbers(self):
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["streak_share"], h["boss_days"], h["pause_spont"], h["level_first"]), (35, 7, 3, 100))
        self.assertEqual((h["rest_damage"], h["rest_pay"], h["boost_damage"], h["boost_pay"]), (25, 15, 15, 15))
        self.assertEqual(h["streak_finds"].split(", ")[:3], ["3", "7", "14"])

    def test_own_values_follow_the_settings(self):
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["difficulty"], h["full_miss"], h["heal"], h["item_loss"]), ("normal", 60, 10, 30))
        self.assertEqual(h["pause_left"], 3)
        self.db.execute("INSERT INTO accounts (id, name, password, difficulty) VALUES (?, 'nora', 'x', 'hardcore')", (UID,))
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["difficulty"], h["full_miss"], h["heal"], h["item_loss"], h["pay"]), ("hardcore", 120, 0, 60, 150))
