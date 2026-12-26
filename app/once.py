"""An action whose answer got lost counts only once. The page can't know whether its request arrived or only the answer
is missing, so it sends the request again with the same id (header X-Kwesto-Once, see api() in core.js). The server
remembers each id with its answer for a day: known already = the first answer again, and nothing happens twice.
Only for the actions in api.ONCE: answers with a secret in them (a new token, recovery codes) must not be kept.
"""
import json
import re
import time

HEADER = "X-Kwesto-Once"
KEEP_SECONDS = 24 * 60 * 60
VALID = re.compile(r"[A-Za-z0-9_-]{16,64}")   # long enough that no two are the same by accident


def request_id(value):
    """The id from the header, or None: without one (an older page, a script) every request counts, as always."""
    return value if value and VALID.fullmatch(value) else None


def answer(db, uid, once):
    """The answer this id got before, or None if it is new. Per account: ids of others are never found."""
    row = db.execute("SELECT answer FROM answers WHERE user_id = ? AND once = ?", (uid, once)).fetchone()
    return json.loads(row["answer"]) if row else None


def remember(db, uid, once, result):
    """Right after the action, before the answer is sent. By the server's real clock, not the dev mode's."""
    now = int(time.time())
    db.execute("DELETE FROM answers WHERE at < ?", (now - KEEP_SECONDS,))
    db.execute("INSERT INTO answers (user_id, once, at, answer) VALUES (?, ?, ?, ?)", (uid, once, now, json.dumps(result, ensure_ascii=False)))
    db.commit()
