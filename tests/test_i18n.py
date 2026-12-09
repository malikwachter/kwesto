"""Tests for the translations in app/static/i18n.js. Run with:  python3 -m unittest discover tests

A missing key would silently fall back to English, so nobody would notice.
These tests read the JavaScript file as plain text and compare every language with English.
"""
import re
import unittest
from pathlib import Path

I18N = Path(__file__).resolve().parent.parent / "app" / "static" / "i18n.js"

KEY = re.compile(r'^\s*"([\w.]+)":', re.M)        # a line like   "tab.quests": "Quests",
BLANK = re.compile(r"\{(\w+)\}")                    # a blank like  {level}


def read_languages():
    """Returns {language: {key: set of blanks}} for every block in STRINGS."""
    text = I18N.read_text(encoding="utf-8")
    # Drop comment lines first: they mention blanks like {value} that are not part of any text.
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))
    languages = {}
    # A language block starts with "  en: {" and ends with "  },".
    for match in re.finditer(r"^  (\w+): \{$(.*?)^  \},$", text, re.M | re.S):
        body = match.group(2)
        keys = list(KEY.finditer(body))
        entries = {}
        for i, key in enumerate(keys):
            # The text of a key runs until the next key (some texts span several lines).
            end = keys[i + 1].start() if i + 1 < len(keys) else len(body)
            entries[key.group(1)] = set(BLANK.findall(body[key.end():end]))
        languages[match.group(1)] = entries
    return languages


class TranslationTest(unittest.TestCase):
    def setUp(self):
        self.languages = read_languages()
        self.english = self.languages["en"]

    def test_german_exists(self):
        self.assertIn("de", self.languages)

    def test_every_language_has_every_key(self):
        for lang, entries in self.languages.items():
            missing = sorted(set(self.english) - set(entries))
            extra = sorted(set(entries) - set(self.english))
            self.assertEqual(missing, [], f"{lang}: keys missing")
            self.assertEqual(extra, [], f"{lang}: keys that English does not have (typo?)")

    def test_same_blanks_as_english(self):
        # "{level}" in English must stay "{level}" in German, otherwise the number is not filled in.
        for lang, entries in self.languages.items():
            for key, blanks in entries.items():
                self.assertEqual(blanks, self.english.get(key, blanks), f"{lang}: {key}")


if __name__ == "__main__":
    unittest.main()
