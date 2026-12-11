"""Which version of Kwesto runs, and what changed in each version.

The texts are the release notes of the annotated git tags (v0.3.0, …). The server has no git, so
tools/changes.py writes them into app/changes.json when the image is built (.github/workflows/release.yml).
The file is not in git: it would always be one tag behind. Without it (started from the source
folder) the version is "dev" and there is no news popup.

The file sits next to server.py, not in static/: the server hands it out only after the login
(api_changes), and the phone's offline copy (sw.js) doesn't keep an old one.
"""
import json
import logging
import re
from pathlib import Path

FILE = Path(__file__).parent / "changes.json"
DEV = "dev"   # the version shown when the file is missing


def number(version):
    """"0.10.2" -> (0, 10, 2), so versions compare as numbers: as text "0.10" would come before "0.9".
    None for anything else (also "dev" or a broken value from the database)."""
    if isinstance(version, str) and re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", version):
        return tuple(int(part) for part in version.split("."))
    return None


def load(path=FILE):
    """All versions from the file, newest first: [{"version": "0.4.0", "date": "2026-12-20", "text": "…"}].
    A missing or broken file gives [] (a running server must not fail over its release notes)."""
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        entries = [e for e in entries if number(e.get("version")) and isinstance(e.get("text"), str)]
        for e in entries:   # the app reads the date piece by piece: anything else than 2026-12-20 becomes "" (no date)
            if not (isinstance(e.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["date"])):
                e["date"] = ""
    except FileNotFoundError:
        return []
    except (ValueError, AttributeError, TypeError, OSError):
        logging.getLogger("kwesto").warning("%s is broken, the version shows as %r", path.name, DEV)
        return []
    return sorted(entries, key=lambda e: number(e["version"]), reverse=True)


VERSIONS = load()
CURRENT = VERSIONS[0]["version"] if VERSIONS else DEV


def unseen(seen, versions=None):
    """The versions newer than the one the player last saw, newest first.
    Never seen any (an account from before this feature) = only the newest: the whole history
    at once would be too much. After going back to an older version nothing is newer, so nothing shows."""
    versions = VERSIONS if versions is None else versions
    last = number(seen)
    if last is None:
        return versions[:1]
    return [e for e in versions if number(e["version"]) > last]


def seen_now():
    """What to store as "seen" for the running version. None while it is "dev": then a later real
    version still counts as new."""
    return CURRENT if number(CURRENT) else None
