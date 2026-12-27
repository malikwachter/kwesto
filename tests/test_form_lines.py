"""Tests for the quest form's lines: app/static/index.html and app/static/form-lines.js name the same things.
Run with:  python3 -m unittest discover tests

A line in the page without an entry in FORM_LINES would stop the whole form from being drawn.
"""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


class FormLinesTest(unittest.TestCase):
    def setUp(self):
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.form = html[html.index('<form id="quest-form"'):]
        self.form = self.form[:self.form.index("</form>")]
        js = (STATIC / "form-lines.js").read_text(encoding="utf-8")
        self.lines = js[js.index("const FORM_LINES = {"):js.index("\n};")]

    def test_every_line_has_a_name_and_a_value(self):
        in_page = re.findall(r'data-line="(\w+)"', self.form)
        self.assertEqual(sorted(in_page), sorted(re.findall(r"^  (\w+): \{", self.lines, re.M)))
        self.assertEqual(len(in_page), len(set(in_page)))

    def test_a_button_never_sends_the_form_by_accident(self):
        # A button without a type is a submit button: a tap on "+" would save the quest
        for button in re.findall(r"<button[^>]*>", self.form):
            if 'value="' not in button:   # "Cancel" and "Create" are meant to
                self.assertIn('type="button"', button)

    def test_minus_and_plus_know_their_limits(self):
        for name in set(re.findall(r'data-action="form-step" data-id="(\w+)"', self.form)):
            field = re.search(rf'<input[^>]*name="{name}"[^>]*>', self.form).group()
            self.assertRegex(field, r'min="\d+" max="\d+" value="\d+"')


if __name__ == "__main__":
    unittest.main()
