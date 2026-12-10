"""Tests for app/static/custom-css.md, the guide players hand to an AI to write their own CSS.
Run with:  python3 -m unittest discover tests

The guide names variables, classes and ids. If one of them is renamed in style.css or index.html,
the guide would quietly send the AI to something that no longer exists. This test notices.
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


class TestCustomCssGuide(unittest.TestCase):
    def setUp(self):
        self.guide = (STATIC / "custom-css.md").read_text(encoding="utf-8")
        self.css = (STATIC / "style.css").read_text(encoding="utf-8")
        self.html = (STATIC / "index.html").read_text(encoding="utf-8")

    def named(self, pattern):
        """Every name the pattern finds in the guide: in `backticks` and in the page tree."""
        # Split at the ``` fences: even parts are prose, odd parts code blocks. The prose is searched for
        # `backticks` (the fences would confuse that), the first code block is the page tree.
        parts = self.guide.split("```")
        prose = " ".join(parts[0::2])
        text = " ".join(CODE.findall(prose)) + " " + parts[1]
        return set(pattern.findall(text))

    def test_variables_exist(self):
        for name in self.named(VARIABLE):
            self.assertIn(name + ":", self.css, f"{name} is in the guide but not defined in style.css")

    def test_classes_exist(self):
        for name in self.named(CLASS):
            self.assertRegex(self.css, rf"\.{name}\b", f".{name} is in the guide but not in style.css")

    def test_ids_exist(self):
        for name in self.named(ID) - NOT_AN_ID:
            if HEX_COLOR.fullmatch(name):
                continue
            self.assertIn(f'id="{name}"', self.html, f"#{name} is in the guide but not in index.html")

    def test_finds_something(self):
        # Guards the test itself: if the patterns broke, the tests above would pass with nothing checked.
        self.assertGreater(len(self.named(VARIABLE)), 15)
        self.assertGreater(len(self.named(CLASS)), 10)
        self.assertGreater(len(self.named(ID)), 8)


if __name__ == "__main__":
    unittest.main()
