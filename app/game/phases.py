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

__all__ = ["phase_row_ok", "phase_status", "start_phase"]


def phase_row_ok(kind, start):
    """For the import (backup.py): a row this version can use."""
    if kind not in PHASES or not isinstance(start, str):
        return False
    try:
        return date.fromisoformat(start).isoformat() == start
    except ValueError:
        return False


def last_start(db, uid, kind):
    row = db.execute("SELECT max(start) AS start FROM phases WHERE user_id = ? AND kind = ?", (uid, kind)).fetchone()
    return row["start"]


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
        kind = phase_on(db, uid, day)
        if kind:
            start = last_start(db, uid, kind)
            running = {"kind": kind, "start": start, "until": day_plus(start, PHASE_DAYS - 1)}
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
