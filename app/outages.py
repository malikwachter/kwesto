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
from datetime import datetime
from pathlib import Path

import accounts
import game
import snapshots

log = logging.getLogger("kwesto")

BEAT_SECONDS = 300      # how often the time is written down
GAP_SECONDS = 900       # from this long on it is a gap: a restart for an update takes less
UNDO_SECONDS = 3 * 86400   # a jump of the clock is only taken back if the server ran no longer than this with the wrong time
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


def beat(db, now=None, again=False):
    """Looks how much time has passed since the last note. Called before every request and every few minutes; the
    caller holds the lock. Cheap as long as nothing happened: one small read. Returns whether it wrote something.
    again = write in any case: the last try failed."""
    now = int(time.time() if now is None else now)
    last = value(db, "heartbeat")
    if last is not None and now < last - GAP_SECONDS:
        clock_went_back(db, now, last)
    elif last is not None and now - last < BEAT_SECONDS and not again:
        return False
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
    return True


def note_gap(db, start, end):
    log.warning("no heartbeat for %.1f hours: the server was off, asleep or its clock jumped", (end - start) / 3600)
    db.execute("DELETE FROM outages WHERE end < ?", (end - KEEP_SECONDS,))
    db.execute("INSERT INTO outages (start, end) VALUES (?, ?)", (start, end))
    for_every_account(db, game.mark_outages)


def clock_went_back(db, now, last):
    """If the time is inside a gap now, that gap never happened: the clock had jumped ahead and is right again. What the
    jump did to the accounts is taken back. Otherwise the clock is wrong now (a small computer without a clock of its
    own starts in the past): the last note is remembered, so the way back to the right time is no outage.
    The server may also have been off for real in that gap. If it ran for days since then, that is far more likely than a
    clock nobody put right, and taking the gap back would erase all of these days for every player."""
    gap = db.execute("SELECT min(start) AS start, min(end) AS end FROM outages WHERE end > ? AND start <= ?", (now, now + GAP_SECONDS)).fetchone()
    jump = gap["start"] if gap["end"] is not None and last - gap["end"] <= UNDO_SECONDS else None
    log.warning("the clock went back by %.1f hours%s", (last - now) / 3600, "" if jump is None else ": the jump before is taken back")
    if jump is None:
        put(db, "clock_high", max(last, value(db, "clock_high") or 0))
        return
    db.execute("UPDATE outages SET end = ? WHERE end > ?", (now, now))
    db.execute("DELETE FROM outages WHERE end - start <= ?", (GAP_SECONDS,))
    for_every_account(db, lambda db, uid, now: game.undo_jump(db, uid, now, jump))
    path = db.execute("PRAGMA database_list").fetchone()["file"]
    if path:   # not a database in memory (tests)
        try:
            snapshots.set_aside(Path(path), datetime.fromtimestamp(now))
        except OSError:   # the players' days matter more
            log.exception("could not rename the copies from the days to come")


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


# ---------------------------------------------------------------------------
# The admin's part
# ---------------------------------------------------------------------------
def overview(db, uid, now):
    """The switch, and the days the admin can mark: today and the OUTAGE_MARK_DAYS before it, the newest first, on the
    admin's own calendar. outage = for how many accounts it is an outage day, open = for how many it could become one."""
    today = game.today_of(db, uid, now).isoformat()
    days = [game.day_plus(today, -n) for n in range(game.OUTAGE_MARK_DAYS + 1)]
    result = {day: {"day": day, "outage": 0, "open": 0} for day in days}
    for account in accounts.all_ids(db):
        own_today = game.today_of(db, account, accounts.now(accounts.get(db, account))).isoformat()
        for day in days:
            result[day]["outage"] += game.is_outage(db, account, day)
            result[day]["open"] += game.can_mark(db, account, day, own_today)
    return {"protect": protected(db), "days": list(result.values())}


def mark(db, uid, now, days):
    """The server ran, but nobody could reach it: the admin makes these days outage days for all accounts. Returns for how
    many accounts something changed. An account that can't have a day (fought by hand, paused) is left out for it."""
    if not isinstance(days, list) or not days or len(days) > game.OUTAGE_MARK_DAYS + 1 or not all(isinstance(d, str) for d in days):
        raise game.GameError("error.invalid_input")
    allowed = {d["day"] for d in overview(db, uid, now)["days"]}
    if not set(days) <= allowed:
        raise game.GameError("error.invalid_input")
    changed = []

    def one(db, account, its_now):
        if game.mark_days(db, account, its_now, days):
            changed.append(account)
    for_every_account(db, one)
    db.commit()
    return len(changed)


def start_heartbeat(beat, turn):
    """Background thread. beat, turn = the server's heartbeat() and database_turn(): one at a time on the database.
    daemon=True: it never keeps the server from stopping."""
    def loop():
        while True:
            time.sleep(BEAT_SECONDS)
            try:
                with turn():
                    beat()
            except Exception:   # a full disk must not end the thread: it tries again
                log.exception("the heartbeat failed")
    threading.Thread(target=loop, name="heartbeat", daemon=True).start()
