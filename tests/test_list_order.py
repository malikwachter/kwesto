"""Tests for the order of the lists on the quest page (app/static/list-order.js, smart-view.js).
Run with:  python3 -m unittest discover tests

The page's own code runs here, with a made-up page around it. That needs Node or Deno; without one of them the test
that runs code is skipped (GitHub's test machine has Node).
"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"
sys.path.insert(0, str(ROOT / "app"))
import own_data  # noqa: E402,F401  (before anything from app/, see there)
import prefs  # noqa: E402

ENGINE = next(([path, *args] for name, args in (("node", ["-"]), ("deno", ["run", "-"])) if (path := shutil.which(name))), None)

# Just enough of a browser: the cards on the quest page and what the two files touch while they load.
# t() stops at a missing key like the real one in the page.
PAGE = """
const cards = CARDS.map((name) => ({ dataset: { listCard: name } }));
const document = { querySelectorAll: () => cards, querySelector: () => null };
const $ = () => ({ addEventListener() {} });
const prefs = { smart: false, compact: false, done: "normal", order: null };
const DONE_MODES = ["normal", "end", "hide"];
const icon = () => "", esc = (text) => text, setInterval = () => {}, matchMedia = () => ({ addEventListener() {} });
const t = (key) => key.replace("", "");
const saved = [];
const savePref = (key, value) => saved.push(value);
const cardPlaces = () => null, drawQuests = () => {}, slideLists = () => {};
"""


def run(cards, code):
    """What `code` prints as JSON, on a page with these cards."""
    script = "\n".join([PAGE.replace("CARDS", json.dumps(cards)), *((STATIC / f).read_text(encoding="utf-8") for f in
                        ("list-order.js", "smart-view.js")), f"console.log(JSON.stringify({code}));"])
    done = subprocess.run(ENGINE, input=script, capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class ListOrderTest(unittest.TestCase):
    def test_page_and_server_know_the_same_lists(self):
        order = re.search(r"const LIST_ORDER = (\[.*?\]);", (STATIC / "list-order.js").read_text(encoding="utf-8")).group(1)
        self.assertEqual(tuple(json.loads(order)), prefs.ORDER)

    @unittest.skipUnless(ENGINE, "needs Node or Deno")
    def test_the_card_with_ideas_is_no_list(self):
        """It stands below the lists and has no place in their order: the view menu didn't open with it on the page,
        and moving the last list down swapped the two, which the server refused."""
        menu, moved, up, saved = run(["daily", "todo", "habit", "idea"],
                                     '[viewMenu(), moveList("habit", 1), moveList("habit", -1), saved]')
        self.assertEqual(re.findall(r'data-list="(\w+)" data-by="1"', menu), ["daily", "todo", "habit"])
        self.assertRegex(menu, r'data-list="habit" data-by="1"[^>]*disabled')   # the last one can't go further down
        self.assertEqual((moved, up), (False, True))
        self.assertEqual(saved, [["daily", "habit", "project", "todo"]])


if __name__ == "__main__":
    unittest.main()
