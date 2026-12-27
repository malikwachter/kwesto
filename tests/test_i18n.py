"""Tests for the translations: app/static/i18n-<code>.js, one file per language. Run with:
python3 -m unittest discover tests

A missing key would silently fall back to English, so nobody would notice.
These tests read the JavaScript files as plain text and compare every language with English.
"""
import re
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
STATIC = APP / "static"
sys.path.insert(0, str(APP))

import accounts  # noqa: E402
from items import BOSSES, ITEMS  # noqa: E402

KEY = re.compile(r'^\s*"([\w.]+)":', re.M)        # a line like   "tab.quests": "Quests",
BLANK = re.compile(r"\{(\w+)\}")                    # a blank like  {level}


def read_languages():
    """Returns {language: {key: set of blanks}}, one entry per file i18n-<code>.js."""
    languages = {}
    for path in sorted(STATIC.glob("i18n-*.js")):
        code = path.stem.removeprefix("i18n-")
        text = path.read_text(encoding="utf-8")
        # Drop comment lines first: they mention blanks like {value} that are not part of any text.
        text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))
        # The texts stand between "STRINGS.de = {" and the "};" at the start of a line.
        match = re.search(rf"^STRINGS\.{code} = \{{$(.*?)^\}};$", text, re.M | re.S)
        assert match, f"{path.name}: no block STRINGS.{code} = {{ … }};"
        body = match.group(1)
        keys = list(KEY.finditer(body))
        entries = {}
        for i, key in enumerate(keys):
            # The text of a key runs until the next key (some texts span several lines).
            end = keys[i + 1].start() if i + 1 < len(keys) else len(body)
            entries[key.group(1)] = set(BLANK.findall(body[key.end():end]))
        languages[code] = entries
    return languages


def js_languages():
    """The codes in LANGUAGES of i18n.js, e.g. const LANGUAGES = { de: "Deutsch", en: "English" };"""
    line = re.search(r"^const LANGUAGES = \{(.*)\};", (STATIC / "i18n.js").read_text(encoding="utf-8"), re.M)
    return set(re.findall(r"(\w+):", line.group(1)))


class TranslationTest(unittest.TestCase):
    def setUp(self):
        self.languages = read_languages()
        self.english = self.languages["en"]

    def test_german_exists(self):
        self.assertIn("de", self.languages)

    def test_every_language_everywhere(self):
        # A language file alone is not enough: i18n.js, the server and the page must know it too.
        self.assertEqual(js_languages(), set(self.languages), "LANGUAGES in i18n.js")
        self.assertEqual(set(accounts.LANGUAGES), set(self.languages), "LANGUAGES in accounts.py")
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        sw = (STATIC / "sw.js").read_text(encoding="utf-8")
        for code in self.languages:
            self.assertIn(f'<script src="/i18n-{code}.js"></script>', html)
            self.assertIn(f'"/i18n-{code}.js"', sw)
        # The language files fill STRINGS, so they come after i18n.js
        self.assertLess(html.index('src="/i18n.js"'), min(html.index(f'src="/i18n-{c}.js"') for c in self.languages))

    def test_every_language_has_every_key(self):
        for lang, entries in self.languages.items():
            missing = sorted(set(self.english) - set(entries))
            extra = sorted(set(entries) - set(self.english))
            self.assertEqual(missing, [], f"{lang}: keys missing")
            self.assertEqual(extra, [], f"{lang}: keys that English does not have (typo?)")

    def test_item_texts_only_use_values_the_item_has(self):
        # The wooden sword once showed "+{attack} damage": the item's value has another name.
        for key, item in ITEMS.items():
            text = f"item.{item['type']}.text" if item["type"] in ("weapon", "armor") else f"item.{key}.text"
            self.assertLessEqual(self.english[text], set(item), key)

    def test_every_boss_has_a_name_and_a_story(self):
        # A new boss without a story would show its bare key when it is tapped in the logbook.
        for key in BOSSES:
            self.assertIn(f"boss.{key}", self.english)
            self.assertIn(f"boss.{key}.story", self.english)

    def test_same_blanks_as_english(self):
        # "{level}" in English must stay "{level}" in German, otherwise the number is not filled in.
        for lang, entries in self.languages.items():
            for key, blanks in entries.items():
                self.assertEqual(blanks, self.english.get(key, blanks), f"{lang}: {key}")

    def test_every_small_picture_in_a_text_exists(self):
        # "{i:heart}" without a picture of that name shows nothing at all, so nobody would notice.
        sprites = (STATIC / "sprites.js").read_text(encoding="utf-8")
        icons = set(re.findall(r"^  (\w+): ", re.search(r"^const ICONS = \{(.*?)^\};", sprites, re.M | re.S).group(1), re.M))
        for lang in self.languages:
            used = set(re.findall(r"\{i:(\w+)\}", (STATIC / f"i18n-{lang}.js").read_text(encoding="utf-8")))
            self.assertEqual(sorted(used - icons), [], lang)

    def test_settings_search_words(self):
        # Every line of the settings page has other words for the search, in every language. A line
        # without them is only found by its name, and nobody would notice.
        page = "".join((STATIC / name).read_text(encoding="utf-8") for name in ("settings.js", "server.js"))
        lines = set(re.findall(r'\bset(?:Line|Choice|Page|Go)\("([a-z_]+)"[,)]', page))
        lines |= set(re.findall(r'"(remind_[a-z_]+)"', re.search(r"^const REMIND_GROUPS = \{(.*?)^\};", page, re.M | re.S).group(1)))
        lines |= set(re.findall(r'data-line="([a-z_]+)"', page))   # a line with a build of its own
        lines |= {"app_" + kind for kind in re.findall(r'\bperm\("([a-z]+)"', page)}
        self.assertGreater(len(lines), 45)   # the patterns above still find them
        words = {key.removeprefix("settings.words.") for key in self.english if key.startswith("settings.words.")}
        self.assertEqual(sorted(lines - words), [], "lines without words")
        self.assertEqual(sorted(words - lines), [], "words without a line")

    def test_help_search_words(self):
        # Every topic of the help has other words for its search.
        page = (STATIC / "help.js").read_text(encoding="utf-8")
        topics = set(re.findall(r'\["([a-z]+)", "', re.search(r"^const HELP_TOPICS = \[(.*?)^\];", page, re.M | re.S).group(1)))
        self.assertGreater(len(topics), 14)
        words = {key.removeprefix("help.words.") for key in self.english if key.startswith("help.words.")}
        self.assertEqual(topics, words)

    def test_help_links_into_the_settings(self):
        # "settings:<topic>:<line>" in a help text opens that line: both have to exist.
        page = (STATIC / "settings.js").read_text(encoding="utf-8")
        topics = re.search(r"^const SETTINGS_TOPICS = \{(.*?)^\};", (STATIC / "settings-page.js").read_text(encoding="utf-8"), re.M | re.S)
        for path in STATIC.glob("i18n-*.js"):
            links = re.findall(r"\]\(settings:([a-z]+)(?::([\w.]+))?\)", path.read_text(encoding="utf-8"))
            self.assertTrue(links, path.name)
            for topic, line in links:
                self.assertRegex(topics.group(1), rf"(?m)^  {topic}: ", path.name)
                if line:
                    self.assertIn(f'setPage("{line}"', page, path.name)


if __name__ == "__main__":
    unittest.main()
