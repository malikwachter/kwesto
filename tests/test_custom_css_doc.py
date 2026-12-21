"""Tests for the guides to writing own CSS: app/static/custom-css.md (handed to an AI) and
app/static/custom-css.html / custom-css.de.html (for people, English / German).
Run with:  python3 -m unittest discover tests

The guides name variables, classes and ids. If one of them is renamed in style.css, pages.css, themes.css or index.html,
a guide would quietly point to something that no longer exists. These tests notice.
"""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"

CODE = re.compile(r"`([^`]+)`")                      # everything in `backticks`
VARIABLE = re.compile(r"--[a-z][a-z0-9-]*")          # --night
CLASS = re.compile(r"(?<!\d)\.([a-z][a-z0-9-]*)")    # .card, also .gold in `.btn.gold` (not .4 in a number)
ID = re.compile(r"#([a-z][a-z0-9-]*)")               # #header
HEX_COLOR = re.compile(r"[0-9a-f]{3,8}")              # #ffd700 looks like an id but is a color
NOT_AN_ID = {"nocss"}                                 # the emergency exit in the address, not an element


HTML_CODE = re.compile(r"<(code|pre)>(.*?)</\1>", re.S)   # <code>…</code> and <pre>…</pre>


def ai_guide():
    """The code parts of custom-css.md: `backticks` in the prose and the code blocks."""
    # Split at the ``` fences: even parts are prose, odd parts code blocks. The fences would
    # confuse the search for `backticks`, so that only runs on the prose.
    parts = (STATIC / "custom-css.md").read_text(encoding="utf-8").split("```")
    return " ".join(CODE.findall(" ".join(parts[0::2]))) + " " + " ".join(parts[1::2])


def human_guide(name):
    """The code parts of a guide for people: everything in <code> and <pre>."""
    html = (STATIC / name).read_text(encoding="utf-8")
    return " ".join(text for _, text in HTML_CODE.findall(html))


def named(text, pattern):
    return set(pattern.findall(text))


class TestCustomCssGuides(unittest.TestCase):
    """Both guides: for an AI (custom-css.md) and for people (custom-css.html)."""
    def setUp(self):
        # The page's CSS is two files: layout and default colors, then the color schemes.
        self.css = "\n".join((STATIC / name).read_text(encoding="utf-8") for name in ("style.css", "pages.css", "themes.css"))
        self.html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.guides = {"custom-css.md": ai_guide(), "custom-css.html": human_guide("custom-css.html"),
                       "custom-css.de.html": human_guide("custom-css.de.html")}   # people's guide in German

    def test_variables_exist(self):
        for guide, text in self.guides.items():
            for name in named(text, VARIABLE):
                self.assertIn(name + ":", self.css, f"{name} is in {guide} but not defined in style.css, pages.css or themes.css")

    def test_classes_exist(self):
        for guide, text in self.guides.items():
            for name in named(text, CLASS):
                self.assertRegex(self.css, rf"\.{name}\b", f".{name} is in {guide} but not in style.css, pages.css or themes.css")

    def test_ids_exist(self):
        for guide, text in self.guides.items():
            for name in named(text, ID) - NOT_AN_ID:
                if not HEX_COLOR.fullmatch(name):
                    self.assertIn(f'id="{name}"', self.html, f"#{name} is in {guide} but not in index.html")

    def test_both_guides_name_the_same(self):
        # A new variable or class added to one guide only would leave the others behind.
        ai = self.guides["custom-css.md"]
        for guide, text in self.guides.items():
            for pattern in (VARIABLE, CLASS, ID):
                self.assertEqual(named(ai, pattern), named(text, pattern), f"{guide} differs from custom-css.md")

    def test_finds_something(self):
        # Guards the test itself: if the patterns broke, the tests above would pass with nothing checked.
        for text in self.guides.values():
            self.assertGreater(len(named(text, VARIABLE)), 15)
            self.assertGreater(len(named(text, CLASS)), 10)
            self.assertGreater(len(named(text, ID)), 8)


if __name__ == "__main__":
    unittest.main()
