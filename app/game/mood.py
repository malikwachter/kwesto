"""Mood logbook: how a game day went, and suggestions of Schonzeit or Schwungzeit (game/phases.py) from it.

At "close day" the player may pick one of six levels (1 = very bad … 6 = very good, no middle, so one
has to pick a direction). When the day closed by itself (the battle at the day change), the page asks
"How was yesterday?" once, until today is closed. A level is only a level: no note, no XP, no gold, so an
honest answer never depends on a reward.

From patterns over one or two weeks, never from a single day, Kwesto suggests a phase. It never changes
anything by itself, but a phase starts only from a suggestion, so the answers do decide what can start.
Both phases are trades, not gifts: rest time lowers the damage and the pay, boost time raises both and
also needs the due stars really done. So clicking "bad" or "good" on purpose buys nothing for free.
At most one suggestion a week; each kind can be switched off and on again in the settings.

Private: off by default, never in Home Assistant, the admin's account list or the widget.
In the player's own backup, and "delete all mood data" removes every entry.
"""
from datetime import date, datetime, timedelta

from .knobs import (MOOD_BAD_MAX, MOOD_FACTS_MIN, MOOD_LEVELS, MOOD_STATS_DAYS, MOOD_STATS_WEEKS, PHASES,
                    SUGGEST_BOOST, SUGGEST_BOOST_DONE, SUGGEST_QUIET_DAYS, SUGGEST_REST)
from .core import GameError, day_change_hour, day_plus, player, set_player, today_of, week_start_day
from .phases import phase_status, start_phase

__all__ = ["answer_suggestion", "delete_moods", "mood_row_ok", "mood_settings", "mood_stats", "mood_view",
           "note_close", "set_mood", "set_mood_log", "set_suggest"]


def mood_row_ok(day, level):
    """For the import (backup.py): a row this version can use."""
    if type(level) is not int or not 0 <= level <= MOOD_LEVELS or not isinstance(day, str):
        return False
    try:
        return date.fromisoformat(day).isoformat() == day
    except ValueError:
        return False


def account(db, uid):
    """The logbook's settings. Off with every suggestion on when there is no account row (game tests)."""
    row = db.execute("SELECT mood_since, suggest_rest, suggest_boost FROM accounts WHERE id = ?", (uid,)).fetchone()
    return row or {"mood_since": None, "suggest_rest": 1, "suggest_boost": 1}


def mood_settings(db, uid):
    """For the backup: the settings as they are."""
    a = account(db, uid)
    return {"on": a["mood_since"] is not None, "rest": bool(a["suggest_rest"]), "boost": bool(a["suggest_boost"])}


def set_mood_log(db, uid, now, on):
    """Logbook on or off. Off keeps the entries (the page asks first whether to delete them)."""
    if type(on) is not bool:
        raise GameError("error.invalid_input")
    since = account(db, uid)["mood_since"]
    if on and not since:
        since = today_of(db, uid, now).isoformat()   # "How was yesterday?" never asks for a day before this
    elif not on:
        since = None
    db.execute("UPDATE accounts SET mood_since = ? WHERE id = ?", (since, uid))
    db.commit()


def set_suggest(db, uid, kind, on):
    """Suggestions of one phase kind on or off ("don't suggest again" on the card is the same switch)."""
    if kind not in PHASES or type(on) is not bool:
        raise GameError("error.invalid_input")
    db.execute(f"UPDATE accounts SET suggest_{kind} = ? WHERE id = ?", (int(on), uid))
    db.commit()


def delete_moods(db, uid):
    db.execute("DELETE FROM moods WHERE user_id = ?", (uid,))
    db.commit()


def level_of(db, uid, day):
    row = db.execute("SELECT level FROM moods WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
    return row["level"] if row else None


def write(db, uid, day, level):
    db.execute("INSERT INTO moods (user_id, day, level) VALUES (?, ?, ?)"
               " ON CONFLICT (user_id, day) DO UPDATE SET level = excluded.level", (uid, day, level))


def changeable(db, uid, today, day):
    """A day's mood can be set or changed until the next day is closed: today always, yesterday only
    while today is still open. Later answers would be guesses, and guesses spoil the statistics."""
    return day == today or (day == day_plus(today, -1) and player(db, uid)["settled_until"] < today)


def set_mood(db, uid, now, day, level):
    """Level 1-6, or 0 = leave the day out ("skip yesterday")."""
    if not account(db, uid)["mood_since"]:
        raise GameError("error.mood_off")
    if type(level) is not int or not 0 <= level <= MOOD_LEVELS:
        raise GameError("error.invalid_input")
    if not changeable(db, uid, today_of(db, uid, now).isoformat(), str(day)):
        raise GameError("error.mood_too_late")
    write(db, uid, str(day), level)
    db.commit()


def note_close(db, uid, now, level):
    """Right after "close day": the level picked in its dialog, or 0 when none was picked (the player
    saw the question and chose not to answer, so it isn't asked again tomorrow). No pick keeps a level
    set earlier that day (the dialog shows it picked; unpicking it means "no change")."""
    if not account(db, uid)["mood_since"]:
        return
    today = today_of(db, uid, now).isoformat()
    if type(level) is not int or not 1 <= level <= MOOD_LEVELS:
        level = level_of(db, uid, today) or 0
    write(db, uid, today, level)
    db.commit()


# ---------------------------------------------------------------------------
# Suggestions
# ---------------------------------------------------------------------------
def levels_between(db, uid, first, last):
    """{day: level} of the answered days in this range (0 = left out does not count)."""
    return {r["day"]: r["level"] for r in db.execute(
        "SELECT day, level FROM moods WHERE user_id = ? AND day BETWEEN ? AND ? AND level > 0", (uid, first, last))}


def done_rate(db, uid, first, last):
    """Share of the due stars that got done in these settled days (pause days count for nothing)."""
    row = db.execute("SELECT sum(planned) AS planned, sum(done) AS done FROM days"
                     " WHERE user_id = ? AND day BETWEEN ? AND ? AND pause = 0", (uid, first, last)).fetchone()
    return row["done"] / row["planned"] if row["planned"] else None


def pattern(db, uid, today, kind):
    """The reason for a suggestion of this kind, or None. Looks at the days up to yesterday: today's
    mood is not given yet (and a single day never decides)."""
    yesterday = day_plus(today, -1)
    if kind == "rest":
        need, span = SUGGEST_REST
        bad = sum(1 for v in levels_between(db, uid, day_plus(today, -span), yesterday).values() if v <= MOOD_BAD_MAX)
        return {"kind": "rest", "count": bad, "of": span} if bad >= need else None
    need, span = SUGGEST_BOOST
    first = day_plus(today, -span)
    good = sum(1 for v in levels_between(db, uid, first, yesterday).values() if v > MOOD_BAD_MAX)
    rate = done_rate(db, uid, first, yesterday)
    if good >= need and rate is not None and rate >= SUGGEST_BOOST_DONE:
        return {"kind": "boost", "count": good, "of": span, "done": int(rate * 100)}
    return None


def suggestion(db, uid, today, phases):
    """The suggestion to show now, or None. Not while a phase runs, not for a kind that may not start
    yet, not for a switched-off kind, and not within SUGGEST_QUIET_DAYS of the last answer."""
    a = account(db, uid)
    after = player(db, uid)["suggest_after"]
    if not a["mood_since"] or phases["running"] or (after and today < after):
        return None
    for kind in ("rest", "boost"):   # rest first: if both patterns hold somehow, the safer offer wins
        if a[f"suggest_{kind}"] and not phases["free"][kind]:
            found = pattern(db, uid, today, kind)
            if found:
                return found
    return None


def answer_suggestion(db, uid, now, kind, action):
    """"start" starts the phase, "later" waits, "never" switches this kind off. Each one means: no
    suggestion for the next SUGGEST_QUIET_DAYS days (at most one a week)."""
    if kind not in PHASES or action not in ("start", "later", "never"):
        raise GameError("error.invalid_input")
    if action == "start":
        # Only what is suggested right now: a phase starts from a suggestion, never at will (decided
        # 2026-12-20), so without the logbook there is none. A page from before the suggestion went away
        # (a phase started elsewhere, the pattern no longer holds) gets an error instead of a free start.
        today = today_of(db, uid, now).isoformat()
        offer = suggestion(db, uid, today, phase_status(db, uid, today))
        if not offer or offer["kind"] != kind:
            raise GameError("error.phase_not_suggested")
        start_phase(db, uid, now, kind)   # its own checks and errors; commits
    elif action == "never":
        set_suggest(db, uid, kind, False)
    set_player(db, uid, suggest_after=day_plus(today_of(db, uid, now).isoformat(), SUGGEST_QUIET_DAYS))
    db.commit()


# ---------------------------------------------------------------------------
# For the page
# ---------------------------------------------------------------------------
def mood_view(db, uid, now, phases=None):
    """In the state: is the logbook on, today's level, the open "How was yesterday?" (with the minutes
    until today closes by itself), the settings and the suggestion. Nothing but "on" while it is off.
    phases: phase_status of today if the caller has it already (state() does), so it runs once."""
    a = account(db, uid)
    if not a["mood_since"]:
        return {"on": False, "suggest": {"rest": bool(a["suggest_rest"]), "boost": bool(a["suggest_boost"])}}
    today = today_of(db, uid, now).isoformat()
    yesterday = day_plus(today, -1)
    ask = None
    # A start day in the future is left over from a test game whose clock was put back (game/dev.py): it counts as on.
    if ((yesterday >= a["mood_since"] or a["mood_since"] > today) and level_of(db, uid, yesterday) is None
            and yesterday <= player(db, uid)["settled_until"] < today):
        ends = datetime.fromisoformat(day_plus(today, 1)) + timedelta(hours=day_change_hour(db, uid))
        ask = {"day": yesterday, "minutes": max(0, int((ends - now).total_seconds() // 60))}
    return {"on": True, "today": level_of(db, uid, today), "yesterday": ask,
            "suggest": {"rest": bool(a["suggest_rest"]), "boost": bool(a["suggest_boost"])},
            "suggestion": suggestion(db, uid, today, phases or phase_status(db, uid, today))}


def mood_stats(db, uid, today):
    """The statistics card: the calendar of the last weeks, the done rate per mood and, from
    MOOD_FACTS_MIN entries on, two careful facts (together, not because). None without any entry."""
    today_text = today.isoformat()
    if not db.execute("SELECT 1 FROM moods WHERE user_id = ? AND level > 0 LIMIT 1", (uid,)).fetchone():
        return None
    start_day = week_start_day(db, uid, today_text)
    first = today - timedelta(days=(today.weekday() - start_day) % 7, weeks=MOOD_STATS_WEEKS - 1)
    levels = levels_between(db, uid, first.isoformat(), today_text)
    calendar = [{"day": (first + timedelta(days=i)).isoformat(), "level": levels.get((first + timedelta(days=i)).isoformat())}
                for i in range((today - first).days + 1)]
    since = (today - timedelta(days=MOOD_STATS_DAYS)).isoformat()
    rows = db.execute("SELECT m.day, m.level, d.planned, d.done FROM moods m JOIN days d"
                      " ON d.user_id = m.user_id AND d.day = m.day"
                      " WHERE m.user_id = ? AND m.level > 0 AND m.day >= ? AND d.pause = 0", (uid, since)).fetchall()
    rates = []
    for level in range(MOOD_LEVELS, 0, -1):
        same = [r for r in rows if r["level"] == level and r["planned"]]
        if same:
            rates.append({"level": level, "days": len(same),
                          "rate": int(100 * sum(r["done"] for r in same) / sum(r["planned"] for r in same))})
    facts = {}
    answered = db.execute("SELECT day, level FROM moods WHERE user_id = ? AND level > 0 AND day >= ?",
                          (uid, since)).fetchall()
    if len(answered) >= MOOD_FACTS_MIN:
        loads = sorted(r["planned"] for r in rows if r["planned"])
        if loads:
            middle = loads[len(loads) // 2]
            heavy = [r for r in rows if r["planned"] > middle]
            if len(heavy) >= 5:
                facts["load"] = {"stars": int(middle), "bad": sum(1 for r in heavy if r["level"] <= MOOD_BAD_MAX),
                                 "of": len(heavy)}
        by_weekday = {}
        for r in answered:
            by_weekday.setdefault(date.fromisoformat(r["day"]).weekday(), []).append(r["level"])
        means = {wd: sum(v) / len(v) for wd, v in by_weekday.items() if len(v) >= 2}
        if len(means) >= 2 and max(means.values()) > min(means.values()):
            facts["weekdays"] = {"worst": min(means, key=lambda wd: means[wd]), "best": max(means, key=lambda wd: means[wd])}
    return {"first": first.isoformat(), "calendar": calendar, "rates": rates, "facts": facts,
            "entries": len(answered), "facts_min": MOOD_FACTS_MIN}
