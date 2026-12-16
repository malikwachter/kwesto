"""Turns an online course into a project: one task per lesson. Python standard library only.

Two steps, like the backup import:
  1. preview(url)  fetches the course page and finds its lessons. Changes nothing.
  2. The player edits the list in the app (deselect, rename), then the server creates the
     project and its tasks from what the app sends back (see server.api_course_create).

How lessons are found, first match wins:
  a) schema.org data in the page (JSON-LD): a Course with hasPart / syllabusSections, or an ItemList
  b) links one level below the course address, in page order:
     /courses/intro-gardening  ->  /courses/intro-gardening/sowing-seeds
  A duration in the link text ("ca. 6 Min.", "12 minutes") is read and removed from the title.

The server fetches the page itself, so an address must never reach the home network
(Home Assistant, the router ...): see fetch().
"""
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from game import GameError, TITLE_MAX

FETCH_TIMEOUT = 10            # seconds per request
FETCH_MAX_BYTES = 2_000_000   # a course page larger than this is not a course page
FETCH_MAX_REDIRECTS = 3
LESSONS_MAX = 100             # more than this is most likely a menu, not a course
WEIGHT_MINUTES = (10, 30)     # up to 10 minutes ★, up to 30 ★★, longer ★★★ (only a suggestion)
USER_AGENT = "Kwesto course import (+https://github.com/malikwachter/kwesto)"

# "Dauer: ca. 6 Min.", "Dauer 8 Minuten", "approx. 12 min", "45 minutes"
DURATION = re.compile(
    r"(?:gesch[äa]tzte\s+)?(?:dauer|duration|length)?\s*:?\s*(?:ca\.?|approx\.?|~)?\s*"
    r"(\d{1,3})\s*(?:min(?:uten|utes|ute)?\.?)", re.IGNORECASE)
NUMBERING = re.compile(r"^\s*(?:\d{1,3}[.):]|lektion\s+\d+:?|lesson\s+\d+:?)\s*", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Fetching (safe against requests into the home network)

def public_host(host):
    """True if every address of the host is public. Blocks localhost, 192.168.x.x, 10.x, fe80:: and the like."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError):
        return False
    return bool(infos) and all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in infos)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None   # redirects are followed by hand in fetch(), so every hop is checked


def fetch(url):
    """The page as text. Only http(s) to public addresses, limited in time and size.
    (A DNS answer that changes between the check and the request could still slip through;
    for a self-hosted app that is accepted, the check stops the obvious cases.)"""
    opener = urllib.request.build_opener(NoRedirect)
    for _ in range(FETCH_MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise GameError("error.course_bad_url")
        if not public_host(parts.hostname):
            raise GameError("error.course_bad_url")
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
        try:
            with opener.open(request, timeout=FETCH_TIMEOUT) as response:
                body = response.read(FETCH_MAX_BYTES + 1)
                charset = response.headers.get_content_charset() or "utf-8"
                final_url = response.geturl()
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urljoin(url, e.headers["Location"])
                continue
            raise GameError("error.course_fetch", status=e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise GameError("error.course_fetch", status=0) from None
        if len(body) > FETCH_MAX_BYTES:
            raise GameError("error.course_too_big")
        return body.decode(charset, errors="replace"), final_url
    raise GameError("error.course_fetch", status=0)


# ---------------------------------------------------------------------------
# Reading the page

class PageReader(HTMLParser):
    """Collects the title, JSON-LD blocks and all links (address + visible text)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.og_title = "", ""
        self.json_ld, self.links = [], []
        self._in_title = self._in_json = False
        self._json_buf, self._link_stack = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and a.get("property") == "og:title":
            self.og_title = a.get("content") or ""
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_json, self._json_buf = True, []
        elif tag == "a" and a.get("href"):
            self._link_stack.append([a["href"], []])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_json:
            self._in_json = False
            self.json_ld.append("".join(self._json_buf))
        elif tag == "a" and self._link_stack:
            href, text = self._link_stack.pop()
            self.links.append((href, " ".join(" ".join(text).split())))

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_json:
            self._json_buf.append(data)
        for link in self._link_stack:   # nested tags inside <a> count to its text
            link[1].append(data)


def split_duration(text):
    """'Sowing seeds Duration: approx. 6 min' -> ('Sowing seeds', 6)"""
    match = DURATION.search(text)
    minutes = int(match.group(1)) if match else None
    if match:
        text = text[:match.start()] + text[match.end():]
    text = NUMBERING.sub("", text)
    return " ".join(text.split()).strip(" -–·|:")[:TITLE_MAX], minutes


def lessons_from_json_ld(blocks, base):
    """schema.org: Course.hasPart / Course.syllabusSections / ItemList.itemListElement."""
    def walk(node):
        if isinstance(node, list):
            for n in node:
                yield from walk(n)
        elif isinstance(node, dict):
            yield node
            for key in ("@graph", "hasPart", "syllabusSections", "itemListElement", "item"):
                if key in node:
                    yield from walk(node[key])

    for block in blocks:
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for node in walk(data):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if not {"Course", "ItemList"} & set(kinds):
                continue
            parts = node.get("hasPart") or node.get("syllabusSections") or node.get("itemListElement") or []
            lessons = []
            for part in parts if isinstance(parts, list) else [parts]:
                if not isinstance(part, dict):
                    continue
                part = part.get("item") if isinstance(part.get("item"), dict) else part
                name = part.get("name")
                if isinstance(name, str) and name.strip():
                    title, minutes = split_duration(name)
                    lessons.append({"title": title, "url": urljoin(base, part.get("url") or "") or None,
                                    "minutes": minutes or iso_minutes(part.get("timeRequired"))})
            if lessons:
                return lessons
    return []


def iso_minutes(value):
    """schema.org durations are ISO 8601: 'PT6M', 'PT1H30M'."""
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", value or "")
    return int(match.group(1) or 0) * 60 + int(match.group(2) or 0) if match and any(match.groups()) else None


def lessons_from_links(links, base):
    """Links exactly one level below the course address, in page order. A lesson that is linked
    twice ("Start course" button + list entry) keeps the longest text (the list entry, usually)."""
    course = urlsplit(base)
    prefix = course.path.rstrip("/") + "/"
    found = {}   # url -> [texts]; dicts keep insertion order
    for href, text in links:
        url = urljoin(base, href).split("#")[0]
        parts = urlsplit(url)
        rest = parts.path[len(prefix):].strip("/") if parts.path.startswith(prefix) else ""
        if parts.netloc != course.netloc or not rest or "/" in rest or not text:
            continue
        found.setdefault(url, []).append(text)
    lessons = []
    for url, texts in found.items():
        title, minutes = split_duration(max(texts, key=len))
        if title:
            lessons.append({"title": title, "url": url, "minutes": minutes})
    return lessons


def read_course(html, url):
    """Finds title and lessons in a page. Used by preview() and by the tests (no network there)."""
    page = PageReader()
    page.feed(html)
    lessons, method = lessons_from_json_ld(page.json_ld, url), "schema"
    if not lessons:
        lessons, method = lessons_from_links(page.links, url), "links"
    if not lessons:
        raise GameError("error.course_no_lessons")
    title = (page.og_title or page.title).split("|")[0].strip()[:TITLE_MAX] or urlsplit(url).path
    return {"title": title, "url": url, "method": method, "lessons": lessons[:LESSONS_MAX]}


def preview(url):
    if not isinstance(url, str) or len(url) > 2000:
        raise GameError("error.course_bad_url")
    html, final_url = fetch(url.strip())
    return read_course(html, final_url)


def weight_for(minutes):
    """Suggested stars for a lesson by its length; the player can change them in the preview.
    None without a length: the app takes the stars chosen for the project then."""
    if not minutes:
        return None
    return 1 if minutes <= WEIGHT_MINUTES[0] else 2 if minutes <= WEIGHT_MINUTES[1] else 3
