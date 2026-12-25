"""Writes the calendar feed as a calendar file (iCalendar, RFC 5545), for any calendar app that can
subscribe to an address. Which entries there are: game/feed.py.

The one place where the server sends finished words: a calendar app has no language files of ours.
"""
import hashlib
from datetime import datetime, timedelta, timezone

REFRESH = "PT6H"      # how often an app should fetch again (a wish, many apps have their own setting)
COLOR = "#FFC53D"     # Kwesto's gold, for the apps that take the calendar's color from the file

WORDS = {
    "en": {"milestone": "{title}: milestone {k}/{n}", "deadline": "{title}: deadline", "todo": "{title}",
           "pause": "Kwesto: pause",
           "neutral.milestone": "Kwesto: milestone", "neutral.deadline": "Kwesto: deadline",
           "neutral.todo": "Kwesto: to-do", "neutral.pause": "Kwesto: pause",
           "tasks": "{done} of {goal} tasks done", "missing": "{done} of {goal} tasks done, {missing} to go",
           "as_of": "As of {now:%m/%d}, {now:%H:%M}"},
    "de": {"milestone": "{title}: Zwischenziel {k}/{n}", "deadline": "{title}: Frist", "todo": "{title}",
           "pause": "Kwesto: Pause",
           "neutral.milestone": "Kwesto: Zwischenziel", "neutral.deadline": "Kwesto: Frist",
           "neutral.todo": "Kwesto: To-do", "neutral.pause": "Kwesto: Pause",
           "tasks": "{done} von {goal} Aufgaben erledigt", "missing": "{done} von {goal} Aufgaben erledigt, noch {missing}",
           "as_of": "Stand {now:%d.%m.}, {now:%H:%M}"},
}


def text(value):
    """A text as the format wants it. Line breaks become \\n: a title can never start a line of its own
    and so never smuggle in an entry. Other control characters are not allowed at all."""
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    return "".join(c for c in value if c >= " " and c != "\x7f")


def folded(line):
    """No line may be longer than 75 bytes: the rest goes on the next one, after a space.
    Cut between characters, never inside one ("ä" has two bytes)."""
    parts, size = [""], 0
    for char in line:
        length = len(char.encode())
        if size + length > 75:
            parts.append(" ")
            size = 1
        parts[-1] += char
        size += length
    return "\r\n".join(parts)


def description(entry, words, now):
    """How far the project is, and when that was true: the app shows what it fetched last, maybe hours ago."""
    if not entry.get("goal"):   # a to-do, a pause, or a project without tasks
        return ""
    missing = entry["goal"] - entry["done"]
    status = words["missing" if missing else "tasks"].format(done=entry["done"], goal=entry["goal"], missing=missing)
    return status + "\n" + words["as_of"].format(now=now)


def calendar_file(entries, now, game, language="en", names=True, address=None):
    """The whole file. now: the player's own time, for "as of". names: with the quests' titles, otherwise
    only what kind of day it is: then nothing private goes out, no progress and no address either.
    game: the game's id. A calendar app takes two entries with the same UID for one, and "todo-1" is in every game:
    two accounts in one calendar would overwrite each other. The UID is a hash of both: the game's id is the app's
    business, and the quest's number would tell which entries belong together, also without names."""
    words = WORDS.get(language, WORDS["en"])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Kwesto//Calendar feed//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "NAME:Kwesto", "X-WR-CALNAME:Kwesto", f"X-APPLE-CALENDAR-COLOR:{COLOR}",
             f"REFRESH-INTERVAL;VALUE=DURATION:{REFRESH}", f"X-PUBLISHED-TTL:{REFRESH}"]
    for e in entries:
        title = words[e["kind"]].format(**e) if names else words["neutral." + e["kind"]]
        end = datetime.strptime(e["last"], "%Y-%m-%d") + timedelta(days=1)   # the end is the first day after it
        uid = hashlib.sha256(f"{game} {e['id']}".encode()).hexdigest()[:24]
        lines += ["BEGIN:VEVENT", f"UID:{uid}@kwesto", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{e['first'].replace('-', '')}", f"DTEND;VALUE=DATE:{end:%Y%m%d}",
                  "SUMMARY:" + text(title), "TRANSP:TRANSPARENT"]   # transparent: the day stays free, not "busy"
        about = description(e, words, now) if names else ""
        if about:
            lines.append("DESCRIPTION:" + text(about))
        if names and address:
            lines.append("URL:" + address)
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(folded(line) for line in lines) + "\r\n"
