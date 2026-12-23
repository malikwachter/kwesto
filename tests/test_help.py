"""Tests for the help page's numbers (game.help_view).
Run with:  python3 -m unittest discover tests
"""
from game_base import UID, Basics  # sets the path to app/ first
import game  # noqa: E402


def h_today(test):
    return game.today_of(test.db, UID, test.now).isoformat()


class TestHelp(Basics):
    def test_rule_numbers(self):
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["streak_share"], h["boss_days"], h["pause_spont"], h["level_first"]), (35, 7, 3, 100))
        self.assertEqual((h["rest_damage"], h["rest_pay"], h["boost_damage"], h["boost_pay"]), (25, 15, 15, 15))
        self.assertEqual(h["streak_finds"].split(", ")[:3], ["3", "7", "14"])
        self.assertEqual((h["sell_common"], h["sell_rare"], h["sell_epic"]), (10, 25, 60))
        self.assertEqual((h["labels_per_quest"], h["labels_max"]), (game.LABELS_PER_QUEST, game.LABELS_MAX))
        self.assertEqual(h["catch_up_pay"], 75)

    def test_own_values_follow_the_settings(self):
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["difficulty"], h["full_miss"], h["heal"], h["item_loss"]), ("normal", 60, 10, 30))
        self.assertEqual(h["pause_left"], 3)
        self.db.execute("INSERT INTO accounts (id, name, password, difficulty) VALUES (?, 'nora', 'x', 'hardcore')", (UID,))
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["difficulty"], h["full_miss"], h["heal"], h["item_loss"], h["pay"]), ("hardcore", 120, 0, 60, 150))
        self.assertEqual((h["xp_1"], h["gold_1"], h["xp_3"], h["gold_3"], h["boss_xp"]), (15, 6, 45, 18, 90))

    def test_pay_counts_a_running_phase(self):
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["xp_1"], h["gold_2"], h["boss_gold"]), (10, 8, 40))
        self.db.execute("INSERT INTO phases (user_id, kind, start) VALUES (?, 'rest', ?)", (UID, h_today(self)))
        h = game.help_view(self.db, UID, self.now)
        self.assertEqual((h["pay"], h["full_miss"], h["xp_1"], h["gold_2"]), (85, 45, 8, 7))
