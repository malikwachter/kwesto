"""Tests for the pixel pictures: everything the server names has a picture, and every picture has its colors.
Run with:  python3 -m unittest discover tests

app/items.py only holds the name of a picture. A typo there, or a letter without a color, would show an egg or a
hole in the page and nobody would notice. These tests read app/static/sprites.js and creatures.js as text.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
from items import BOSSES, ENCOUNTERS, ITEMS, OLD_BOSSES, PETS  # noqa: E402

STATIC = ROOT / "app" / "static"
SPRITES = (STATIC / "sprites.js").read_text(encoding="utf-8")
CREATURES = (STATIC / "creatures.js").read_text(encoding="utf-8")


def rows(text):
    return re.findall(r'"([^"]*)"', text)


def letters(text):
    """{ o: "#f08a3c", 1: "o" } -> {"o": "#f08a3c", "1": "o"}"""
    return dict(re.findall(r'(\w): "([^"]*)"', text))


def creatures():
    """name -> the text between its braces"""
    return dict(re.findall(r"^  (\w+): \{\n(.*?)^  \},$", CREATURES, re.M | re.S))


def part(body, name):
    """The rows of one picture of a creature (look, low, joy, mess), [] if it has none."""
    found = re.search(rf"^    {name}: ([\[{{].*?[\]}}]),$", body, re.M | re.S)
    return rows(found.group(1)) if found else []


class TestPictures(unittest.TestCase):

    def test_everything_from_the_server_has_a_picture(self):
        sprites = set(re.findall(r"^  (\w+): \[", SPRITES, re.M)) | set(re.findall(r"^SPRITES\.(\w+) = ", SPRITES, re.M))
        for table in (ITEMS, ENCOUNTERS):
            for key, info in table.items():
                self.assertIn(info["image"], sprites, key)
        for key in [info["image"] for info in BOSSES.values()] + PETS:
            self.assertIn(key, creatures())
        self.assertEqual(len(creatures()), len(BOSSES) + len(PETS))   # nothing left over

    def test_pets_have_three_looks_and_bosses_leave_a_mess(self):
        for name, body in creatures().items():
            with self.subTest(name):
                self.assertTrue(part(body, "look"))
                if name in PETS:
                    self.assertTrue(part(body, "low"))
                    self.assertTrue(part(body, "joy"))
                else:
                    self.assertRegex(body, r"(?m)^    mess: ")
                    named = re.search(r'^    mess: "(\w+)",$', body, re.M)
                    if named:
                        self.assertRegex(SPRITES, rf"(?m)^  st_{named.group(1)}: \[")

    def test_creatures_are_whole_and_colored(self):
        base = letters(re.search(r"^const COLORS = \{(.*?)^\};", SPRITES, re.M | re.S).group(1))
        for name, body in creatures().items():
            colors = letters(re.search(r"^    colors: \{(.*?)\},$", body, re.M | re.S).group(1))
            for letter, color in colors.items():   # a color, or the part whose edge it is
                self.assertTrue(re.fullmatch("#[0-9a-f]{6}", color) or color in base | colors, f"{name}: {letter}")
            look = part(body, "look")
            for picture in (look, part(body, "low"), part(body, "mess")):
                self.assertLessEqual(len({len(row) for row in picture}), 1, f"{name}: rows of different length")
            joy = {int(y): row for y, row in re.findall(r'(\d+): "([^"]*)"', re.search(r"^    joy: \{(.*?)\},$", body, re.M).group(1))} \
                if name in PETS else {}
            for y, row in joy.items():
                self.assertEqual(len(row), len(look[y]), f"{name}: joy, row {y}")
            used = set("".join(look + part(body, "low") + part(body, "mess") + list(joy.values()))) - {"."}
            self.assertLessEqual(used, set(base) | set(colors), f"{name}: letters without a color")
            self.assertLessEqual(len(look[0]), 28 if name not in PETS else 24, name)   # what the stage has room for
            self.assertLessEqual(len(look), 28 if name not in PETS else 21, name)

    def test_every_boss_and_pet_has_a_name(self):
        for language in ("en", "de"):
            text = (STATIC / f"i18n-{language}.js").read_text(encoding="utf-8")
            for key in [f"boss.{k}" for k in [*BOSSES, *OLD_BOSSES]] + [f"pet.{k}" for k in PETS]:
                self.assertIn(f'"{key}": ', text, language)


if __name__ == "__main__":
    unittest.main()
