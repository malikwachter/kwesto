"""Tests for the course import (courses.py). No network: the pages are written here.
Run with:  python3 -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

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

    def test_weight_by_length(self):
        self.assertEqual([courses.weight_for(m) for m in (None, 6, 25, 90)], [None, 1, 2, 3])


if __name__ == "__main__":
    unittest.main()
