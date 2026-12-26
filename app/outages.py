"""When was the server off? It writes down the time every few minutes (the heartbeat). If much more time than that
has passed since the last note, nobody could play in between: the server was off, its computer slept, or the clock
jumped. Such a gap is stored, and every account gets its outage days from it (game/outage.py).

Why every request looks here first (beat): the game catches up on past days at an account's next request. A gap has
to be known before that, or every quest of the time without a server would count as missed. A clock that jumps while
the server runs looks the same, so it is caught the same way.

Times are Unix time (seconds): real time, without time zones and without the dev mode's time travel.
"""
import logging
import threading
import time

import accounts
import game

log = logging.getLogger("kwesto")

BEAT_SECONDS = 300      # how often the time is written down
GAP_SECONDS = 900       # from this long on it is a gap: a restart for an update takes less
KEEP_SECONDS = 60 * 86400   # older gaps are forgotten: their days are marked and their battles long over


def protected(db):
    """The admin's switch "Protect outage days", on by default. Off for a server that only runs a few hours a day:
    there every day would be an outage day and nothing would ever attack."""
    return value(db, "outage_protect") != 0


def set_protected(db, on):
    put(db, "outage_protect", None if on else 0)
    put(db, "clock_high", None)
    db.commit()


# The notes lie in the table "site" like the imprint: they belong to the server, no player's backup holds them.
# In a restored copy of the database they are old, so the days since that copy become outage days. They are lost anyway.
def value(db, key):
    row = db.execute("SELECT value FROM site WHERE key = ?", (key,)).fetchone()
    return int(row["value"]) if row else None


def put(db, key, number):
    if number is None:
        db.execute("DELETE FROM site WHERE key = ?", (key,))
    else:
        db.execute("INSERT INTO site (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                   (key, str(number)))


def beat(db, now=None):
    """Looks how much time has passed since the last note. Called before every request and every few minutes; the
    caller holds the lock. Cheap as long as nothing happened: one small read."""
    now = int(time.time() if now is None else now)
    last = value(db, "heartbeat")
    if last is not None and now < last - GAP_SECONDS:
        clock_went_back(db, now, last)
    elif last is not None and now - last < BEAT_SECONDS:
        return
    else:
        start, high = last, value(db, "clock_high")
        if high is not None and high <= now:
            # The clock was wrong after a start and has just been put right: the server was off only until then
            start = max(last, high)
            put(db, "clock_high", None)
        if start is not None and now - start > GAP_SECONDS and protected(db):
            note_gap(db, start, now)
    put(db, "heartbeat", now)
    db.commit()


def note_gap(db, start, end):
    log.warning("no heartbeat for %.1f hours: the server was off, asleep or its clock jumped", (end - start) / 3600)
    db.execute("DELETE FROM outages WHERE end < ?", (end - KEEP_SECONDS,))
    db.execute("INSERT INTO outages (start, end) VALUES (?, ?)", (start, end))
    for_every_account(db, game.mark_outages)


def clock_went_back(db, now, last):
    """If the time is inside a gap now, that gap never happened: the clock had jumped ahead and is right again. What the
    jump did to the accounts is taken back. Otherwise the clock is wrong now (a small computer without a clock of its
    own starts in the past): the last note is remembered, so the way back to the right time is no outage."""
    jump = db.execute("SELECT min(start) AS start FROM outages WHERE end > ? AND start <= ?", (now, now + GAP_SECONDS)).fetchone()["start"]
    log.warning("the clock went back by %.1f hours%s", (last - now) / 3600, "" if jump is None else ": the jump before is taken back")
    if jump is None:
        put(db, "clock_high", max(last, value(db, "clock_high") or 0))
        return
    db.execute("UPDATE outages SET end = ? WHERE end > ?", (now, now))
    db.execute("DELETE FROM outages WHERE end - start <= ?", (GAP_SECONDS,))
    for_every_account(db, lambda db, uid, now: game.undo_jump(db, uid, now, jump))


def for_every_account(db, function):
    """One broken game must not keep the others from their outage days."""
    for uid in accounts.all_ids(db):
        db.execute("SAVEPOINT outage")
        try:
            function(db, uid, accounts.now(accounts.get(db, uid)))
        except Exception:
            db.execute("ROLLBACK TO outage")
            log.exception("could not work out the outage days of account id=%s", uid)
        db.execute("RELEASE outage")


def start_heartbeat(db, turn):
    """Background thread. turn = the server's database_turn(): one at a time on the database.
    daemon=True: it never keeps the server from stopping."""
    def loop():
        while True:
            time.sleep(BEAT_SECONDS)
            try:
                with turn():
                    beat(db)
            except Exception:   # a full disk must not end the thread: it tries again
                log.exception("the heartbeat failed")
    threading.Thread(target=loop, name="heartbeat", daemon=True).start()
