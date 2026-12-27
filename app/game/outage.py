"""Outage days: game days on which nobody could play, because the server was off for OUTAGE_HOURS or more of them.
app/outages.py finds the gaps, here each account works out which of its own game days they hit.

An outage day is stored like a pause day (table `pauses`, column `outage`): no battle, streaks stay, deadlines move on.
That is what every rule already does on a pause day (core.is_pause). What is different: ticks and taps pay and may come
late (core.is_day_off), done quests lengthen their streak, and it uses no spontaneous pause day.
"""
import json
import zoneinfo
from datetime import date, datetime, time, timedelta

from .knobs import LATE_CHECK_MAX_DAYS, LATE_OUTAGE_MAX_DAYS, OUTAGE_HOURS, OUTAGE_MARK_DAYS
from .core import day_change_hour, day_plus, event, game_day, GameError, is_outage, is_pause, player, set_player, today_of

GAP, MARKED = 1, 2   # pauses.outage: the server noticed a gap / the admin marked the day


# ---------------------------------------------------------------------------
# From the server's gaps to game days
# ---------------------------------------------------------------------------
def local_time(account, seconds):
    """A moment in Unix time on the account's own game clock (like accounts.now)."""
    zone = account["timezone"]
    at = datetime.fromtimestamp(seconds, zoneinfo.ZoneInfo(zone)).replace(tzinfo=None) if zone else datetime.fromtimestamp(seconds)
    return at + timedelta(minutes=account["time_offset"])


def gaps_of(db, uid):
    """The gaps as (start, end) on the account's own game clock, the oldest first."""
    gaps = db.execute("SELECT start, end FROM outages ORDER BY start").fetchall()
    account = db.execute("SELECT timezone, time_offset FROM accounts WHERE id = ?", (uid,)).fetchone() if gaps else None
    return [(local_time(account, g["start"]), local_time(account, g["end"])) for g in gaps] if account else []


def first_day(db, uid, seconds):
    """The account's game day at a moment in Unix time."""
    account = db.execute("SELECT * FROM accounts WHERE id = ?", (uid,)).fetchone()
    return game_day(local_time(account, seconds), account["day_change_hour"]).isoformat()


def outage_days(gaps, change, first):
    """The game days from `first` on (a text) of which OUTAGE_HOURS or more lie in the gaps, added up."""
    hours = {}
    for start, end in gaps:
        day = max(game_day(start, change), date.fromisoformat(first))
        while (begin := datetime.combine(day, time(change))) < end:
            off = min(end, begin + timedelta(days=1)) - max(start, begin)
            hours[day] = hours.get(day, timedelta()) + max(off, timedelta())
            day += timedelta(days=1)
    return sorted(day.isoformat() for day, off in hours.items() if off >= timedelta(hours=OUTAGE_HOURS))


def moved_deadline(db, uid, deadline):
    """A battle's deadline that passed while the server was off: nobody could fight it. It moves to the same hour of
    the day after the server came back. The same for days the admin marked: to the day after the first one without."""
    for start, end in gaps_of(db, uid):
        if start <= deadline <= end:
            deadline = datetime.combine(end.date() + timedelta(days=1), deadline.time())
    marked = {r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = ?", (uid, MARKED))}
    if deadline.date().isoformat() in marked:
        while deadline.date().isoformat() in marked:
            deadline += timedelta(days=1)
        deadline += timedelta(days=1)
    return deadline


def move_deadlines(db, uid):
    """The same for the battles that wait already."""
    for b in db.execute("SELECT day, deadline FROM battles WHERE user_id = ? AND status = 'open'", (uid,)).fetchall():
        deadline = moved_deadline(db, uid, datetime.fromisoformat(b["deadline"]))
        db.execute("UPDATE battles SET deadline = ? WHERE user_id = ? AND day = ?", (deadline.isoformat(), uid, b["day"]))


def reset_deadlines(db, uid, now):
    """The other way round, after a gap that was none (clock.undo_jump): move_deadlines had moved the waiting battles along
    with it, and nothing moves them back by itself. Each one gets the deadline of its own day again, at the time of day it
    has now, and only the gaps and marked days that are left move it. Without this no battle would run by itself until
    that deadline has come (battle.auto_battles stops at the oldest one that waits).
    Also a battle that was fought meanwhile, if its deadline is still to come: the day it would have ended by itself
    decides whether a day marked later gives back what it took (give_back.mark_days)."""
    for b in db.execute("SELECT day, deadline FROM battles WHERE user_id = ? AND (status = 'open' OR deadline > ?)",
                        (uid, now.isoformat())).fetchall():
        own = datetime.combine(date.fromisoformat(b["day"]) + timedelta(days=1), datetime.fromisoformat(b["deadline"]).time())
        db.execute("UPDATE battles SET deadline = ? WHERE user_id = ? AND day = ?",
                   (moved_deadline(db, uid, own).isoformat(), uid, b["day"]))


# ---------------------------------------------------------------------------
# Marking
# ---------------------------------------------------------------------------
def set_outage(db, uid, day, kind):
    """Makes `day` an outage day. False if it is one already or a planned pause day: that one was free anyway.
    A pause for today set that morning stays, but its day of the quota comes back (day.spontaneous_used).
    The boss waits as well: it stays a day longer."""
    new = db.execute("INSERT INTO pauses (user_id, day, outage) VALUES (?, ?, ?) ON CONFLICT(user_id, day)"
                      " DO UPDATE SET outage = excluded.outage WHERE spontaneous = 1 AND outage = 0", (uid, day, kind)).rowcount > 0
    if new:
        db.execute("UPDATE bosses SET end_day = date(end_day, '+1 day') WHERE user_id = ? AND status = 'active'"
                   " AND start_day <= ? AND end_day >= ?", (uid, day, day))
    return new


def mark_outages(db, uid, now):
    """After a new gap: marks the days it makes outage days. Only days that are not settled yet: a day the player closed
    by hand before the server went off was played."""
    p = player(db, uid)
    if not p:
        return   # an account that never played
    move_deadlines(db, uid)
    today = today_of(db, uid, now).isoformat()
    days = [day for day in outage_days(gaps_of(db, uid), day_change_hour(db, uid), p["settled_until"])
            if day <= today and (day > p["settled_until"] or is_pause(db, uid, day)) and set_outage(db, uid, day, GAP)]
    tell_outage(db, uid, now, days)


def tell_outage(db, uid, now, days, back=None):
    """Notes new outage days in the chronicle, and for the window the page shows once. back = what a fought battle had
    taken and the player has again now (give_back.py)."""
    if not days:
        return
    if len(days) == 1:
        event(db, uid, now, "event.outage", day=days[0])
    else:
        event(db, uid, now, "event.outage_days", days=len(days), day=days[0], last_day=days[-1])
    news = outage_news(db, uid) or {"days": []}
    news["days"] = sorted({*news["days"], *days})
    if back is not None:
        news["marked"] = True   # by the admin: the server did run then, the window's title says so
    if back and any(back.values()):
        if back.get("xp") or back.get("gold"):
            event(db, uid, now, "event.outage_back", xp=back.get("xp", 0), gold=back.get("gold", 0))
        if back.get("hp"):
            event(db, uid, now, "event.outage_hp", hp=back["hp"])
        if back.get("streak"):
            event(db, uid, now, "event.outage_streak", days=back["streak"])
        for item in back.get("items", []):
            event(db, uid, now, "event.outage_item", item=item)
        news["back"] = {k: news.get("back", {}).get(k, [] if k == "items" else 0) + v for k, v in back.items()}
    set_player(db, uid, outage_news=json.dumps(news))


def outage_news(db, uid):
    """What the window tells: {"days": [...], "marked": by the admin, "back": {"xp", "levels", "gold", "hp", "streak", "items"}},
    None once it was seen."""
    news = player(db, uid)["outage_news"]
    return json.loads(news) if news else None


def outage_seen(db, uid):
    set_player(db, uid, outage_news=None)
    db.commit()


# ---------------------------------------------------------------------------
# Ticks and taps that come late
# ---------------------------------------------------------------------------
def refuse_too_late(db, uid, day, today):
    """How far back a tick from the app's queue still counts: LATE_CHECK_MAX_DAYS, for an outage day more. Days without a
    server don't count, the app couldn't send anything on them. While the admin could still mark `day`, the refusal
    says "again": the app keeps the tick and sends it once more later."""
    limit = LATE_OUTAGE_MAX_DAYS if is_outage(db, uid, day) else LATE_CHECK_MAX_DAYS
    off = db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND outage > 0 AND day > ? AND day <= ?",
                     (uid, day, today)).fetchone()[0]
    if (date.fromisoformat(today) - date.fromisoformat(day)).days - off > limit:
        raise GameError("error.late_too_old", days=limit, **({"again": True} if can_mark(db, uid, day, today) else {}))


def can_mark(db, uid, day, today):
    """Could the admin still make `day` an outage day for this account? Not a pause day, and not a day whose battle the
    player fought: they did reach the server."""
    if day > today or day < day_plus(today, -OUTAGE_MARK_DAYS) or is_pause(db, uid, day):
        return False
    if day <= player(db, uid)["settled_until"] and not db.execute("SELECT 1 FROM days WHERE user_id = ? AND day = ?", (uid, day)).fetchone():
        return False   # before this game began
    b = db.execute("SELECT status, state FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
    if not b:
        return True
    st = json.loads(b["state"])
    # Only an auto battle notes what it took (battle.auto_battles). One from before v0.16 has no note: nothing to give back.
    return not (st["turn_i"] or st["attack_i"]) if b["status"] == "open" else "took" in st
