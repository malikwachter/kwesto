"""Logins ("sessions"): one row per device that is logged in.

The login cookie carries a random key (see server.py). The database only keeps its hash, like the
Home Assistant token: a copy of the database (a backup, say) is not enough to log in as someone.
Each session has its own key, so one device can be logged out without touching the others.

The player sees their sessions in ⚙ Account: a rough device name ("Firefox · Linux") guessed from
the browser, which they may rename, and when it was last used. The full browser string
(User-Agent) is not stored: the rough name is all the list needs.
"""
import hashlib
import re
import secrets
import time
import zoneinfo
from datetime import datetime

from game import GameError, clean_text

# ---------------------------------------------------------------------------
# Tuning knobs
# ---------------------------------------------------------------------------
LIFETIME_DAYS = 90       # a login lasts this long, then the device has to log in again
SEEN_MINUTES = 10        # "last active" is written at most this often (not on every click)
NAME_MAX = 40            # characters of an own name for a device
PER_ACCOUNT_MAX = 30     # more logins than this: the longest unused ones end (keeps the table small)
AGENT_READ_MAX = 500     # only this much of the browser string is looked at

# What to look for in the browser string, in this order. The order matters: the Android app
# (its WebView's string plus "KwestoAndroid/<version>") also says "Chrome", Edge also says
# "Chrome" and "Safari", Chrome also says "Safari", Android also says "Linux", an iPhone "Mac OS X".
BROWSERS = [("KwestoAndroid/", "Kwesto App"), ("Edg", "Edge"), ("OPR/", "Opera"), ("Vivaldi", "Vivaldi"), ("SamsungBrowser", "Samsung Internet"),
            ("FxiOS", "Firefox"), ("Firefox/", "Firefox"), ("CriOS", "Chrome"), ("Chromium/", "Chromium"),
            ("Chrome/", "Chrome"), ("Safari/", "Safari")]
SYSTEMS = [("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Windows", "Windows"),
           ("CrOS", "ChromeOS"), ("Mac OS X", "macOS"), ("Linux", "Linux")]
# The Android app (from v0.3.0) adds the phone's model: "KwestoAndroid/0.3.0 (Pixel 8)". Only plain
# letters, digits and a few signs are taken: the string comes from outside, and a model name never needs more.
# Anything else, or an older app without it, gives the system name ("Kwesto App · Android") as before.
# The version has a fixed longest length and no "(": with an open-ended \S+ a string full of
# "KwestoAndroid/" made the search start over and over again.
APP_MODEL = re.compile(r"KwestoAndroid/[^\s(]{1,40} \(([A-Za-z0-9 ._+-]{1,30})\)")


def lifetime():
    return LIFETIME_DAYS * 24 * 3600


def key_hash(key):
    """sha256 is enough (passwords need the slow scrypt): the key is long and random, nothing to guess."""
    return hashlib.sha256(key.encode()).hexdigest()


def device_name(agent):
    """A rough name from the browser string: "Firefox · Linux". "" if nothing is recognised."""
    agent = (agent or "")[:AGENT_READ_MAX]
    model = APP_MODEL.search(agent)
    if model and model.group(1).strip():
        return "Kwesto App · " + model.group(1).strip()
    found = [next((name for mark, name in table if mark in agent), None) for table in (BROWSERS, SYSTEMS)]
    return " · ".join(name for name in found if name)


def create(db, uid, agent):
    """A new login for this device. Returns (key, expires): both go into the cookie.
    Logins that ran out are cleared away here, for every account: a login is a good moment,
    it doesn't happen often."""
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
    key = secrets.token_hex(16)
    expires = now + lifetime()
    db.execute("INSERT INTO sessions (user_id, key_hash, device, created, last_seen, expires) VALUES (?, ?, ?, ?, ?, ?)",
               (uid, key_hash(key), device_name(agent), now, now, expires))
    # Too many logins (someone logs in again and again, e.g. a script): the longest unused ones go.
    db.execute("""DELETE FROM sessions WHERE user_id = ? AND id NOT IN
                  (SELECT id FROM sessions WHERE user_id = ? ORDER BY last_seen DESC, id DESC LIMIT ?)""",
               (uid, uid, PER_ACCOUNT_MAX))
    seen(db, uid, now)
    db.commit()
    return key, expires


def find(db, uid, key, agent=""):
    """The session that this cookie key belongs to, or None. Also notes "last active", at most
    every SEEN_MINUTES. A session taken over from before this list existed has no device name yet:
    it gets one from the browser that uses it."""
    now = int(time.time())
    session = db.execute("SELECT * FROM sessions WHERE user_id = ? AND key_hash = ? AND expires > ?",
                         (uid, key_hash(key), now)).fetchone()
    if session and (session["last_seen"] or 0) < now - SEEN_MINUTES * 60:
        db.execute("UPDATE sessions SET last_seen = ?, device = ? WHERE id = ?",
                   (now, session["device"] or device_name(agent), session["id"]))
        seen(db, uid, now)
        db.commit()
    return session


def seen(db, uid, now):
    """Also on the account, for the admin's list: unlike a session, it stays after logging out."""
    db.execute("UPDATE accounts SET last_active = ? WHERE id = ?", (now, uid))


def shown(ts, zone):
    """A unix time as text in a time zone ("2026-12-11T16:30"), like every other time the app shows.
    No zone = the server's."""
    if not ts:
        return None
    return datetime.fromtimestamp(ts, zoneinfo.ZoneInfo(zone) if zone else None).strftime("%Y-%m-%dT%H:%M")


def overview(db, uid, current, zone):
    """The account's logins for ⚙, newest use first, this device on top. Times as text in the
    account's time zone."""
    rows = db.execute("SELECT * FROM sessions WHERE user_id = ? AND expires > ? ORDER BY last_seen DESC, id DESC",
                      (uid, int(time.time()))).fetchall()
    rows.sort(key=lambda s: s["id"] != current)   # sort keeps the order otherwise: this device first
    return [{"id": s["id"], "name": s["name"], "device": s["device"], "current": s["id"] == current,
             "created": shown(s["created"], zone), "last_seen": shown(s["last_seen"], zone)} for s in rows]


def get_or_fail(db, uid, sid):
    """Only the account's own sessions: someone else's id looks like one that doesn't exist."""
    session = db.execute("SELECT * FROM sessions WHERE id = ? AND user_id = ?", (sid, uid)).fetchone()
    if not session:
        raise GameError("error.session_missing")
    return session


def rename(db, uid, sid, name):
    """An own name for a device. Empty or the guessed name again = no own name (the guessed one shows)."""
    session = get_or_fail(db, uid, sid)
    name = clean_text(name, NAME_MAX, missing=None)
    db.execute("UPDATE sessions SET name = ? WHERE id = ?", (None if name in ("", session["device"]) else name, sid))
    db.commit()


def end(db, uid, sid):
    """Log out one device. Its cookie still exists, but finds no session any more."""
    get_or_fail(db, uid, sid)
    db.execute("DELETE FROM sessions WHERE id = ?", (sid,))
    db.commit()


def end_all(db, uid, keep=None):
    """Log out every device of the account, except `keep` (this device's session id, if given).
    Returns how many were logged out. Doesn't commit: it is always part of something bigger
    (new password, deleting the account), and that should be saved all at once or not at all."""
    return db.execute("DELETE FROM sessions WHERE user_id = ? AND id IS NOT ?", (uid, keep)).rowcount
