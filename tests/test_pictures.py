"""Tests for the pixel pictures: everything the server names has a picture, and every picture has its colors.
Run with:  python3 -m unittest discover tests

app/items.py only holds the name of a picture. A typo there, or a letter without a color, would show an egg or a
hole in the page and nobody would notice. These tests read app/static/sprites.js and creatures.js as text.
"""
import re
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tools")]
import icons  # noqa: E402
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
    """The rows of one picture of a creature (look, low, baby, baby_low, mess), [] if it has none."""
    found = re.search(rf"^    {name}: ([\[{{].*?[\]}}]),$", body, re.M | re.S)
    return rows(found.group(1)) if found else []


def changes(body, name):
    """The rows a pet's picture replaces in another one (joy, baby_joy, old, old_low): row number -> row"""
    found = re.search(rf"^    {name}: \{{(.*?)\}},$", body, re.M | re.S)
    return {int(y): row for y, row in re.findall(r'(\d+): "([^"]*)"', found.group(1))} if found else {}


class TestPictures(unittest.TestCase):

    def test_everything_from_the_server_has_a_picture(self):
        sprites = set(re.findall(r"^  (\w+): \[", SPRITES, re.M)) | set(re.findall(r"^SPRITES\.(\w+) = ", SPRITES, re.M))
        for table in (ITEMS, ENCOUNTERS):
            for key, info in table.items():
                self.assertIn(info["image"], sprites, key)
        for key in [info["image"] for info in BOSSES.values()] + PETS:
            self.assertIn(key, creatures())
        self.assertEqual(len(creatures()), len(BOSSES) + len(PETS))   # nothing left over

    def test_the_icons_show_the_hero_of_the_game(self):
        """tools/icons.py has a copy of the hero: once the game's changed and the browser tab kept the old one."""
        hero = re.search(r"^  hero: \[\n(.*?)^  \],$", SPRITES, re.M | re.S).group(1)
        self.assertEqual(icons.HERO, rows(hero))
        colors = letters(re.search(r"^const COLORS = \{(.*?)^\};", SPRITES, re.M | re.S).group(1))
        colors.update(letters(re.search(r"^const HERO_COLORS = \{(.*?)^\};", SPRITES, re.M | re.S).group(1)))
        self.assertEqual(icons.COLORS, {char: colors[char] for char in icons.COLORS})
        for name, pixels in icons.pictures().items():   # compared unpacked: another zlib may pack differently
            def packed(png):
                return zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8])
            self.assertEqual(packed((STATIC / "icons" / name).read_bytes()), packed(icons.png(pixels)), f"{name}: run tools/icons.py")

    def test_pets_have_three_looks_at_every_age_and_bosses_leave_a_mess(self):
        for name, body in creatures().items():
            with self.subTest(name):
                self.assertTrue(part(body, "look"))
                if name in PETS:
                    for picture in ("low", "joy", "baby", "baby_low", "baby_joy", "old", "old_low"):
                        self.assertTrue(part(body, picture), picture)
                else:
                    self.assertRegex(body, r"(?m)^    mess: ")
                    named = re.search(r'^    mess: "(\w+)",$', body, re.M)
                    if named:
                        self.assertRegex(SPRITES, rf"(?m)^  st_{named.group(1)}: \[")

    def test_creatures_are_whole_and_colored(self):
        base = letters(re.search(r"^const COLORS = \{(.*?)^\};", SPRITES, re.M | re.S).group(1))
        band = letters(re.search(r"^const BAND = \{(.*?)\};", CREATURES, re.M).group(1))
        for name, body in creatures().items():
            colors = letters(re.search(r"^    colors: \{(.*?)\},$", body, re.M | re.S).group(1))
            for letter, color in colors.items():   # a color, or the part whose edge it is
                self.assertTrue(re.fullmatch("#[0-9a-f]{6}", color) or color in base | colors, f"{name}: {letter}")
            look = part(body, "look")
            whole = [part(body, picture) for picture in ("look", "low", "baby", "baby_low", "mess")]
            for picture in whole:
                self.assertLessEqual(len({len(row) for row in picture}), 1, f"{name}: rows of different length")
            faces = [(changes(body, "joy"), look), (changes(body, "baby_joy"), part(body, "baby"))]
            for rows, picture in faces:
                for y, row in rows.items():
                    self.assertEqual(len(row), len(picture[y]), f"{name}: happy, row {y}")
            used = set("".join(sum(whole, []) + [row for rows, _ in faces for row in rows.values()])) - {"."}
            self.assertLessEqual(used, set(base) | set(colors), f"{name}: letters without a color")
            for old, picture in ((changes(body, "old"), look), (changes(body, "old_low"), part(body, "low"))):
                for y, row in old.items():
                    self.assertGreaterEqual(len(row), len(picture[y]), f"{name}: headband, row {y}")
                    self.assertLessEqual(len(row), 24, name)
                self.assertLessEqual(set("".join(old.values())) - {"."}, set(base) | set(colors) | set(band), name)
            if name in PETS:
                self.assertFalse(set(band) & (set(base) | set(colors)), f"{name}: a letter of the headband has another color")
            self.assertLessEqual(len(look[0]), 28 if name not in PETS else 24, name)   # what the stage has room for
            self.assertLessEqual(len(look), 28 if name not in PETS else 21, name)

    def test_every_pet_can_blink(self):
        """closeEyes() in creatures.js finds the open eyes by their pixels. A pet drawn differently would
        just never blink, and nobody would notice."""
        for name in PETS:
            body = creatures()[name]
            look, baby = part(body, "look"), part(body, "baby")
            old = [changes(body, "old").get(y, row) for y, row in enumerate(look)]
            for age, grid in (("grown", look), ("baby", baby), ("old", old)):
                eyes = [(x, y) for y, row in enumerate(grid[:-1]) for x in range(len(row) - 1)
                        if row[x:x + 2] == "kk" and grid[y + 1][x:x + 2] in ("kh", "hk")]
                self.assertEqual(len(eyes), 2, f"{name}, {age}")
                self.assertEqual(len({y for _, y in eyes}), 1, f"{name}, {age}: one eye higher than the other")
            ring = re.search(r'^    ring: "(\w)(\w)",$', body, re.M)
            if ring:   # the ring's letter stands in the picture, else the eye would close without it
                self.assertIn(ring.group(1), "".join(look), name)

    def test_every_boss_and_pet_has_a_name(self):
        for language in ("en", "de"):
            text = (STATIC / f"i18n-{language}.js").read_text(encoding="utf-8")
            for key in [f"boss.{k}" for k in [*BOSSES, *OLD_BOSSES]] + [f"pet.{k}" for k in PETS]:
                self.assertIn(f'"{key}": ', text, language)


if __name__ == "__main__":
    unittest.main()
