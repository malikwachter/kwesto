"""An action whose answer got lost counts only once. The page can't know whether its request arrived or only the answer
is missing, so it sends the request again with the same id (header X-Kwesto-Once, see api() in core.js). The server
remembers each id with its answer for a day: known already = the first answer again, and nothing happens twice.
Only for the actions in api.ONCE: answers with a secret in them (a new token, recovery codes) must not be kept.

The id is written down before the action and saved together with it. If the server dies right after that, before the
answer is noted, it still knows that this one counted.
"""
import json
import logging
import re
import sqlite3
import time

import game

log = logging.getLogger("kwesto")

HEADER = "X-Kwesto-Once"
KEEP_SECONDS = 24 * 60 * 60
VALID = re.compile(r"[A-Za-z0-9_-]{16,64}")   # long enough that no two are the same by accident


def request_id(value):
    """The id from the header, or None: without one (an older page, a script) every request counts, as always."""
    return value if value and VALID.fullmatch(value) else None


def answer(db, uid, once):
    """What this id got before as JSON text ("" = it counted, its answer is not known), or None if it is new.
    Per account: ids of others are never found."""
    row = db.execute("SELECT answer FROM answers WHERE user_id = ? AND once = ?", (uid, once)).fetchone()
    return row["answer"] if row else None


def run(db, uid, once, action):
    """Runs the action and returns its answer, or the first answer if this id has counted already."""
    known = answer(db, uid, once)
    if known is not None:
        if not known:
            raise game.GameError("error.counted_already")   # the page shows it and loads what really happened
        return json.loads(known)
    now = int(time.time())   # the server's real clock, not the dev mode's
    db.execute("DELETE FROM answers WHERE at < ?", (now - KEEP_SECONDS,))
    db.execute("INSERT INTO answers (user_id, once, at, answer) VALUES (?, ?, ?, '')", (uid, once, now))
    try:
        result = action() or {}
    except BaseException:
        db.rollback()
        db.execute("DELETE FROM answers WHERE user_id = ? AND once = ?", (uid, once))   # refused: the next try has to count
        db.commit()
        raise
    try:
        db.execute("UPDATE answers SET answer = ? WHERE user_id = ? AND once = ?", (json.dumps(result, ensure_ascii=False), uid, once))
        db.commit()
    except sqlite3.Error as e:   # e.g. the disk is full since a moment ago: the action is saved, so it has to be answered
        db.rollback()
        log.error("an answer could not be noted: %s", e)
    return result
