"""Tests for the imprint and privacy notice (app/legal.py).
Run with:  python3 -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import db as database  # noqa: E402
import game  # noqa: E402
import legal  # noqa: E402


class TestLegal(unittest.TestCase):
    def setUp(self):
        self.db = database.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_nothing_shown_at_first(self):
        self.assertEqual(legal.texts(self.db), {})
        self.assertEqual(legal.shown(self.db), [])

    def test_save_and_switch_off(self):
        legal.save(self.db, {"imprint": "Jane Doe\nMain Street 1  ", "privacy": "  "})
        self.assertEqual(legal.texts(self.db), {"imprint": "Jane Doe\nMain Street 1"})   # cleaned like a note
        self.assertEqual(legal.shown(self.db), ["imprint"])   # empty privacy = no link
        legal.save(self.db, {"privacy": "We store your name.", "imprint": "Jane Doe"})
        self.assertEqual(legal.shown(self.db), ["imprint", "privacy"])   # fixed order
        legal.save(self.db, {"privacy": "We store your name."})   # imprint missing = switched off
        self.assertEqual(legal.texts(self.db), {"privacy": "We store your name."})

    def test_too_long_changes_nothing(self):
        legal.save(self.db, {"imprint": "Jane Doe"})
        with self.assertRaises(game.GameError) as e:
            legal.save(self.db, {"imprint": "New", "privacy": "x" * (legal.LEGAL_MAX + 1)})
        self.assertEqual(e.exception.key, "error.text_too_long")
        self.assertEqual(legal.texts(self.db), {"imprint": "Jane Doe"})

    def test_only_text(self):
        with self.assertRaises(game.GameError):
            legal.save(self.db, {"imprint": ["not", "a", "text"]})


if __name__ == "__main__":
    unittest.main()
