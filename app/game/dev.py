"""Dev mode: tools for testers and admins (who may use it is checked in server.py).
"""
import math
from datetime import datetime, time, timedelta

from db import delete_game
from items import ENCOUNTERS, ITEMS

from .knobs import DEV_GOLD, DEV_JUMP_MAX_DAYS, HP_MAX
from .core import (add_item, create_if_new, day_change_hour, event, GameError, give_xp, msg, player,
                   set_player, today_of, xp_needed)
from .encounters import summon


# ---------------------------------------------------------------------------
# Dev mode: tools for testers and admins (who may use it is checked in server.py)
# ---------------------------------------------------------------------------
# The tools bend the rules (gold from nowhere, time travel). So switching the dev mode
# on turns the account into a test account for good: its game never counts as a real
# one, the app shows a TEST badge, and every use of a tool lands in the chronicle.
DEV_TIME_STEPS = {"hour": 60, "day": 24 * 60}   # minutes; "day_change" is computed


def is_test_account(db, uid):
    row = db.execute("SELECT test_account FROM accounts WHERE id = ?", (uid,)).fetchone()
    return bool(row and row["test_account"])


def time_offset(db, uid):
    """How many minutes this account's clock runs ahead of the real time."""
    row = db.execute("SELECT time_offset FROM accounts WHERE id = ?", (uid,)).fetchone()
    return row["time_offset"] if row else 0


def dev_enable(db, uid, now):
    """There is no way back: once a test account, always a test account."""
    if is_test_account(db, uid):
        return
    db.execute("UPDATE accounts SET test_account = 1 WHERE id = ?", (uid,))
    event(db, uid, now, "event.dev_enabled")
    db.commit()


def dev_note(db, uid, now, messages, key, **params):
    """Same key for the chronicle and the message, so one text in i18n-<language>.js does both."""
    event(db, uid, now, key, **params)
    messages.append(msg(key, **params))


def dev_minutes(db, uid, now, step):
    """How far a time travel step goes. Only forward: going back would settle days twice.
    "at:YYYY-MM-DDTHH:MM" jumps to that moment of the account's clock (to the minute, so a test can start
    just before a reminder or the day change); the days in between are settled like after a server pause."""
    if isinstance(step, str) and step.startswith("at:"):
        try:
            target = datetime.fromisoformat(step[3:])
        except ValueError:
            raise GameError("error.bad_dev_tool") from None
        minutes = math.ceil((target.replace(second=0, microsecond=0, tzinfo=None) - now).total_seconds() / 60)
        if minutes <= 0:
            raise GameError("error.dev_jump_past")
        if minutes > DEV_JUMP_MAX_DAYS * 24 * 60:
            raise GameError("error.dev_jump_far", days=DEV_JUMP_MAX_DAYS)
        return minutes
    if step == "day_change":
        next_change = datetime.combine(today_of(db, uid, now) + timedelta(days=1), time(day_change_hour(db, uid)))
        return math.ceil((next_change - now).total_seconds() / 60)
    if step not in DEV_TIME_STEPS:
        raise GameError("error.bad_dev_tool")
    return DEV_TIME_STEPS[step]


def dev_tool(db, uid, now, tool, item=None, step=None):
    """One click in the dev card. Returns the messages for the app."""
    if not is_test_account(db, uid):
        raise GameError("error.dev_off")
    messages = []
    p = player(db, uid)
    if tool == "level":
        # Through give_xp, like a real level up: full HP and a drop for a new highest level.
        dev_note(db, uid, now, messages, "event.dev_level", level=p["level"] + 1)
        give_xp(db, uid, now, xp_needed(p["level"]) - p["xp"], messages)
    elif tool == "gold":
        set_player(db, uid, gold=p["gold"] + DEV_GOLD)
        dev_note(db, uid, now, messages, "event.dev_gold", gold=DEV_GOLD)
    elif tool == "heal":
        set_player(db, uid, hp=HP_MAX)
        dev_note(db, uid, now, messages, "event.dev_heal")
    elif tool == "item":
        if item not in ITEMS:
            raise GameError("error.item_not_found")
        add_item(db, uid, now, item)
        dev_note(db, uid, now, messages, "event.dev_item", item=item)
    elif tool == "encounter":   # someone turns up right away, whatever the conditions say
        summon(db, uid, now, item)
        dev_note(db, uid, now, messages, "event.dev_encounter", encounter=item)
    elif tool == "time":
        minutes = dev_minutes(db, uid, now, step)
        db.execute("UPDATE accounts SET time_offset = time_offset + ? WHERE id = ?", (minutes, uid))
        dev_note(db, uid, now, messages, "event.dev_time", minutes=minutes)
        # The days in between are settled by the next request (settle), as after a server pause.
    elif tool == "reset":
        # Everything of this game goes, the account (name, password, language, TEST) stays.
        # The clock goes back to the real time: with no settled days left, nothing can break.
        real_now = now - timedelta(minutes=time_offset(db, uid))
        delete_game(db, uid)
        # The mood logbook counts from the new game's first day: its old start day may lie in the future now,
        # and until then it would never ask "How was yesterday?".
        db.execute("UPDATE accounts SET time_offset = 0, mood_since = CASE WHEN mood_since IS NULL THEN NULL ELSE ? END"
                   " WHERE id = ?", (today_of(db, uid, real_now).isoformat(), uid))
        create_if_new(db, uid, real_now)
        dev_note(db, uid, real_now, messages, "event.dev_reset")
    else:
        raise GameError("error.bad_dev_tool")
    db.commit()
    return messages


def dev_view(db, uid, now):
    """What the dev card needs. None for normal accounts, so the app shows no card."""
    if not is_test_account(db, uid):
        return None
    return {"now": now.isoformat(timespec="minutes"), "time_offset": time_offset(db, uid), "items": list(ITEMS),
            "encounters": list(ENCOUNTERS)}
