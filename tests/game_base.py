"""What every game test shares: a fresh database in memory, a fixed time, small helpers.
Not a test file itself (the name doesn't start with test_), the test_*.py files import it.

If you change a rule, the tests turn red afterwards if something broke.
Run them with:  python3 -m unittest discover tests
"""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import db as database  # noqa: E402
import game  # noqa: E402

MONDAY_MORNING = datetime(2026, 12, 7, 8, 0)
UID = 1                   # the account whose game the tests play
TOMORROW = "2026-12-08"   # for quests that only count from Tuesday on


class Basics(unittest.TestCase):
    def setUp(self):
        game.rng.seed(1)
        self.db = database.connect(":memory:")
        self.now = MONDAY_MORNING
        game.settle(self.db, UID, self.now)

    def tearDown(self):
        self.db.close()

    def later(self, **delta):
        self.now += timedelta(**delta)
        game.settle(self.db, UID, self.now)

    def p(self):
        return game.player(self.db, UID)

    def click_through_battle(self, quality=1.0):
        result = {"over": False}
        while not result["over"]:
            b = game.battle_view(self.db, UID, self.now)
            action = "attack" if b["turns_left"] else "continue"
            result = game.battle_turn(self.db, UID, self.now, action, quality)
        return result
