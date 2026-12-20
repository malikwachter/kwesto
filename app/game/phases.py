"""Schonzeit ("rest") and Schwungzeit ("boost"): a phase the player starts from a suggestion of the
mood logbook (game/mood.py, answer_suggestion). There is no free start: the logbook decides when one fits.

Rest: the boss hits 25 % softer, quests pay 15 % less: for bad phases. Boost: 15 % more pay, 15 % harder
hits: for good ones. Each is a trade, so neither is simply the smart choice (numbers in knobs.PHASES).

Unlike the difficulty (from tomorrow on) a phase acts at once, also on tonight's battle: that is what makes it
a safety net for a bad week that already started. It stays fair because it is short (PHASE_DAYS), rare (the
same kind once per PHASE_SPACING days), one at a time and can't be ended early: otherwise you would end a
boost right before a bad day and keep its extra pay without its risk.

The clock runs on through pause days, and a phase uses no spontaneous pause day.
core.phase_on says which phase runs on a day; pay() and the battle plan (day.prepare_day) ask it.
"""
from datetime import date

from .knobs import PHASE_DAYS, PHASE_SPACING, PHASES
from .core import GameError, day_plus, event, phase_on, player, today_of

__all__ = ["drop_odd_phases", "phase_row_ok", "phase_status", "start_phase"]


def phase_row_ok(kind, start):
    """For the import (backup.py): a row this version can use."""
    if kind not in PHASES or not isinstance(start, str):
        return False
    try:
        return date.fromisoformat(start).isoformat() == start
    except ValueError:
        return False


def drop_odd_phases(db, uid, today):
    """After an import (backup.py): only rows start_phase could have made stay. A file could hold a phase
    far ahead, the same kind twice within PHASE_SPACING, or two phases at once, and so skip the spacing
    rule. Walked by start, the first of each clash wins. Rows must pass phase_row_ok first."""
    latest = first_day(db, uid, today)
    kept, last_of = [], {}
    for row in db.execute("SELECT id, kind, start FROM phases WHERE user_id = ? ORDER BY start, id", (uid,)).fetchall():
        start = row["start"]
        if start > latest or (kept and start <= day_plus(kept[-1], PHASE_DAYS - 1)) \
                or (row["kind"] in last_of and start < day_plus(last_of[row["kind"]], PHASE_SPACING)):
            db.execute("DELETE FROM phases WHERE id = ?", (row["id"],))
            continue
        kept.append(start)
        last_of[row["kind"]] = start


def last_start(db, uid, kind):
    row = db.execute("SELECT max(start) AS start FROM phases WHERE user_id = ? AND kind = ?", (uid, kind)).fetchone()
    return row["start"]


def running_row(db, uid, day):
    """The phase row running on `day` (same choice as core.phase_on), or None."""
    return db.execute("SELECT kind, start FROM phases WHERE user_id = ? AND start <= ? AND start > ?"
                      " ORDER BY start DESC LIMIT 1", (uid, day, day_plus(day, -PHASE_DAYS))).fetchone()


def first_day(db, uid, today):
    """The day a phase started now begins on: today, or tomorrow once today is closed ("close day",
    spontaneous pause). A closed day has its battle planned already, a phase would only lose a day there."""
    return today if player(db, uid)["settled_until"] < today else day_plus(today, 1)


def phase_status(db, uid, today):
    """For the page: the running phase {kind, start, until} (or None) and, per kind, the first day it may
    start again (None = now). While a phase runs, neither kind can start."""
    running = None
    first = first_day(db, uid, today)
    for day in (today, first):
        row = running_row(db, uid, day)
        if row:   # the running row itself: a newer row of the same kind (from an old import) is not this one
            running = {"kind": row["kind"], "start": row["start"], "until": day_plus(row["start"], PHASE_DAYS - 1)}
            break
    free = {}
    for kind in PHASES:
        last = last_start(db, uid, kind)
        again = day_plus(last, PHASE_SPACING) if last else None
        free[kind] = again if again and again > first else None
    return {"running": running, "free": free, "days": PHASE_DAYS, "spacing": PHASE_SPACING,
            "effect": PHASES}   # the page names the percentages


def start_phase(db, uid, now, kind):
    if kind not in PHASES:
        raise GameError("error.invalid_input")
    today = today_of(db, uid, now).isoformat()
    start = first_day(db, uid, today)
    if phase_on(db, uid, start):   # (one ending today on a closed day doesn't block one from tomorrow)
        raise GameError("error.phase_running")
    again = phase_status(db, uid, today)["free"][kind]
    if again:
        raise GameError("error.phase_spacing", days=PHASE_SPACING, day=again)
    db.execute("INSERT INTO phases (user_id, kind, start) VALUES (?, ?, ?)", (uid, kind, start))
    event(db, uid, now, f"event.phase_{kind}", day=day_plus(start, PHASE_DAYS - 1))
    db.commit()
