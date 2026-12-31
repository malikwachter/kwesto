"""Tests for the course import (courses.py). No network: the pages are written here.
Run with:  python3 -m unittest discover tests
"""
import json
import sys
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import courses  # noqa: E402
from game import GameError  # noqa: E402

BASE = "https://learn.example.org/courses/intro-gardening"

# Built like a typical course page: a start button, a lesson list with durations, unrelated links.
LINK_PAGE = """<html><head><title>Intro | Learning platform</title>
<meta property="og:title" content="Introduction to Gardening"></head><body>
<nav><a href="/">Home</a><a href="/courses">Courses</a><a href="/login">Login</a></nav>
<a href="/courses/intro-gardening/soil">Start course</a>
<h2>Lessons</h2><ol>
<li><a href="/courses/intro-gardening/soil"><h3>Soil basics</h3><p>Dauer: ca. 6 Min.</p></a></li>
<li><a href="https://learn.example.org/courses/intro-gardening/sowing#top">2. Sowing seeds <span>approx. 12 min</span></a></li>
<li><a href="/courses/intro-gardening/watering">Watering</a></li>
</ol>
<a href="/courses/other/lesson">Other course</a>
<a href="/courses/intro-gardening/watering/quiz">Quiz (too deep)</a>
<a href="https://other.example.com/courses/intro-gardening/x">Other site</a>
</body></html>"""

SCHEMA_PAGE = """<html><head><title>Python</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
  {"@type": "Organization", "name": "School"},
  {"@type": "Course", "name": "Python", "hasPart": [
    {"@type": "Course", "name": "Variablen", "url": "/py/1", "timeRequired": "PT1H30M"},
    {"@type": "Course", "name": "Schleifen", "url": "/py/2"}]}]}</script>
</head><body><a href="/py/1">x</a></body></html>"""

# A page built by JavaScript (Gatsby): the HTML is an empty shell, the steps are in page-data.json.
# Shaped like such a file, shortened: steps carry their address in "fields", newer courses a "module".
SHELL_PAGE = '<html><head><title></title></head><body><div id="___gatsby"></div></body></html>'
DATA_URL = "https://learn.example.org/learn/gardening-v2"


def step(block, name, module=None):
    return {"challenge": {"fields": {"slug": f"/learn/gardening-v2/{block}/{name}"},
                          "block": block, "title": name, "module": module}}


PAGE_DATA_MODULES = json.dumps({"result": {"data": {"allNodes": {"nodes": [
    step("lecture-soil-basics", "what-is-soil", "soil-and-compost"),
    step("lecture-soil-basics", "soil-types", "soil-and-compost"),
    step("workshop-compost-heap", "step-1", "soil-and-compost"),
    step("lecture-sowing", "when-to-sow", "sowing-and-html-labels"),
]}, "structure": {"nodes": [{"blocks": ["lecture-soil-basics"]}]}}, "pageContext": {}}})

PAGE_DATA_BLOCKS = json.dumps({"result": {"data": {"allNodes": {"nodes": [
    step("learn-watering-by-building-a-rain-barrel", "step-1"),
    step("learn-watering-by-building-a-rain-barrel", "step-2"),
    step("lab-tomatoes", "step-1"),
    {"challenge": {"fields": {"slug": "/learn/other-course/x/step-1"}, "block": "x"}},
]}}}})


class TestCourses(unittest.TestCase):
    def test_lessons_from_links(self):
        course = courses.read_course(LINK_PAGE, BASE)
        self.assertEqual(course["method"], "links")
        self.assertEqual(course["title"], "Introduction to Gardening")
        self.assertEqual([(l["title"], l["minutes"]) for l in course["lessons"]],
                         [("Soil basics", 6), ("Sowing seeds", 12), ("Watering", None)])
        self.assertEqual(course["lessons"][1]["url"], BASE + "/sowing")   # the #anchor is gone

    def test_schema_org_wins(self):
        course = courses.read_course(SCHEMA_PAGE, "https://school.example.org/py")
        self.assertEqual(course["method"], "schema")
        self.assertEqual([(l["title"], l["url"], l["minutes"]) for l in course["lessons"]],
                         [("Variablen", "https://school.example.org/py/1", 90),
                          ("Schleifen", "https://school.example.org/py/2", None)])

    def test_page_data_by_module(self):
        """Every step names a module: one lesson per module, linked to its first step."""
        course = courses.read_page_data(PAGE_DATA_MODULES, DATA_URL + "/")
        self.assertEqual(course["method"], "page-data")
        self.assertEqual(course["title"], "Gardening v2")
        self.assertEqual([(l["title"], l["url"]) for l in course["lessons"]],
                         [("Soil and Compost", DATA_URL + "/lecture-soil-basics/what-is-soil"),
                          ("Sowing and HTML Labels", DATA_URL + "/lecture-sowing/when-to-sow")])

    def test_page_data_by_folder(self):
        """Older courses without modules: one lesson per folder below the course; other courses are left out."""
        course = courses.read_page_data(PAGE_DATA_BLOCKS, DATA_URL)
        self.assertEqual([l["title"] for l in course["lessons"]],
                         ["Learn Watering by Building a Rain Barrel", "Lab Tomatoes"])

    def test_page_data_url_and_shell(self):
        self.assertEqual(courses.page_data_url(DATA_URL + "/"),
                         "https://learn.example.org/page-data/learn/gardening-v2/page-data.json")
        self.assertIn(courses.GATSBY_SHELL, SHELL_PAGE)
        for bad in ("not json", "{}", '{"result": {"data": {"nodes": []}}}'):
            with self.assertRaises(GameError, msg=bad) as e:
                courses.read_page_data(bad, DATA_URL)
            self.assertEqual(e.exception.key, "error.course_no_lessons")

    def test_shell_page_loads_its_data_file(self):
        """preview(): an empty Gatsby page makes a second request for page-data.json (network faked)."""
        pages = {DATA_URL: SHELL_PAGE, courses.page_data_url(DATA_URL): PAGE_DATA_MODULES}
        with mock.patch.object(courses, "fetch", lambda url: (pages[url], url)):
            self.assertEqual(len(courses.preview(DATA_URL)["lessons"]), 2)
        pages = {BASE: LINK_PAGE}   # a normal page never asks for a data file (KeyError otherwise)
        with mock.patch.object(courses, "fetch", lambda url: (pages[url], url)):
            self.assertEqual(courses.preview(BASE)["method"], "links")

    def test_only_web_links(self):
        """A lesson link from someone else's page is shown as a link: never "javascript:" (network faked)."""
        page = SCHEMA_PAGE.replace('"/py/2"', '"javascript:alert(1)"')
        with mock.patch.object(courses, "fetch", lambda url: (page, url)):
            lessons = courses.preview("https://school.example.org/py")["lessons"]
        self.assertEqual([l["url"] for l in lessons], ["https://school.example.org/py/1", None])

    def test_no_lessons(self):
        with self.assertRaises(GameError) as e:
            courses.read_course("<html><a href='/x'>x</a></html>", BASE)
        self.assertEqual(e.exception.key, "error.course_no_lessons")

    def test_home_network_is_refused(self):
        """The server fetches the page itself: it must never reach Home Assistant or the router."""
        for url in ("http://127.0.0.1:8123/", "http://localhost/", "http://192.168.1.1/", "http://10.0.0.5/",
                    "http://[::1]/", "http://169.254.169.254/latest/", "file:///etc/passwd", "ftp://example.org/"):
            with self.assertRaises(GameError, msg=url) as e:
                courses.preview(url)
            self.assertEqual(e.exception.key, "error.course_bad_url", url)

    def test_a_lesson_name_full_of_spaces_blocks_nobody(self):
        """Python's re lets no other request run meanwhile, so one forged page would stop the server for everyone.
        The short run comes first: with the old pattern it took seconds, the long one would never have ended."""
        for spaces in (300, 500_000):
            part = {"@type": "Course", "name": "Soil" + " " * spaces + "basics", "url": "/1"}
            page = f'<script type="application/ld+json">{json.dumps({"@type": "Course", "hasPart": [part]})}</script>'
            start = time.monotonic()
            lessons = courses.read_course(page, BASE)["lessons"]
            self.assertLess(time.monotonic() - start, 1, f"{spaces} spaces")
            self.assertEqual([l["title"] for l in lessons], ["Soil basics"])

    def test_a_long_name_is_cut_but_keeps_its_length(self):
        """The duration often stands at the very end, after a sentence or two about the lesson."""
        self.assertEqual(courses.split_duration("Soil \n\t basics " + "x" * 300 + "  Duration:  approx.  12  min"),
                         (("Soil basics " + "x" * 300)[:courses.TITLE_MAX], 12))

    def test_links_that_are_never_closed_eat_no_memory(self):
        """Each text once went into every link still open: 180,000 of them fit into a page and would need over 100 GB."""
        page = "".join(f'<a href="/courses/intro-gardening/{i}">Plant {i}' for i in range(3000)) + "</a>"
        tracemalloc.start()
        try:
            found = courses.read_course(page, BASE)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8_000_000)
        # Like in a browser: the next link ends the one before it
        self.assertEqual([l["title"] for l in found["lessons"]], [f"Plant {i}" for i in range(courses.LESSONS_MAX)])

    def test_weight_by_length(self):
        self.assertEqual([courses.weight_for(m) for m in (None, 6, 25, 90)], [None, 1, 2, 3])


if __name__ == "__main__":
    unittest.main()
