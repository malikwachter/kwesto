"""Habits: taps and what they pay, weekly goals of good habits, weekly limits of bad ones.
Creating and editing a habit is in quests.py, like every other quest.
"""
from .knobs import HABIT_BAD_MAX_ATTACKS, HABIT_REWARDED_TAPS, WEEK_GOAL_BONUS
from .core import (add_gold, call_next_boss, day_change_hour, GameError, give_xp, is_pause, msg, own_quest, pay, player,
                   refuse_if_paused_today, today_of, week_of, week_start)


def habit_taps(db, quest_id, day):
    row = db.execute("SELECT taps FROM habit_taps WHERE quest_id = ? AND day = ?", (quest_id, day)).fetchone()
    return row["taps"] if row else 0


def tap_habit(db, uid, now, quest_id, undo=False):
    """Taps a habit once (+1 for today) or takes one tap back (undo).
    Good habit: XP and gold like checking off, but only for the first HABIT_REWARDED_TAPS taps a day.
    Bad habit: no reward; every tap is a boss attack tonight (day_balance), at most HABIT_BAD_MAX_ATTACKS.
    Like dailies, today's taps are locked once the day is closed, so you cannot undo them before the battle."""
    today = today_of(db, uid, now).isoformat()
    q = own_quest(db, uid, quest_id, kind="habit")
    refuse_if_paused_today(db, uid, today)
    if player(db, uid)["settled_until"] >= today:
        raise GameError("error.day_closed", hour=day_change_hour(db, uid))
    before = habit_taps(db, q["id"], today)
    if undo and before == 0:
        return []
    after = before - 1 if undo else before + 1
    db.execute("INSERT OR REPLACE INTO habit_taps (quest_id, day, taps) VALUES (?, ?, ?)", (q["id"], today, after))
    messages = []
    if q["bad"]:
        week = week_taps(db, q, today) if q["week_goal"] else 0   # counted once, used twice
        attacks = 0 if undo else bad_habit_attacks(db, q, today, week)
        if not undo and q["week_goal"] and not attacks:   # still within the weekly limit: a free tap
            messages.append(msg("msg.habit_free", left=q["week_goal"] - week, limit=q["week_goal"]))
        elif not undo:
            messages.append(msg("msg.habit_bad", attacks=attacks, max=HABIT_BAD_MAX_ATTACKS))
    else:
        if not undo:
            call_next_boss(db, uid, today)
        tap = before if undo else after   # the tap that is added or taken back: was it a paid one?
        if tap <= HABIT_REWARDED_TAPS:
            xp, gold = pay(db, uid, today, q["weight"])
            sign = -1 if undo else 1
            if not undo:
                messages.append(msg("msg.quest_done", xp=xp, gold=gold))
            add_gold(db, uid, sign * gold)
            give_xp(db, uid, now, sign * xp, messages)
        elif not undo:
            messages.append(msg("msg.habit_no_reward", max=HABIT_REWARDED_TAPS))
        if before == 0 or after == 0:   # only the first tap of a day counts for the weekly goal
            week_goal_tap(db, uid, now, q, today, undo, messages)
    db.commit()
    return messages


def tapped_days(db, q, day):
    """On how many days of the week of `day` the habit `q` was tapped."""
    return db.execute("SELECT count(*) FROM habit_taps WHERE quest_id = ? AND day BETWEEN ? AND ? AND taps > 0",
                      (q["id"], *week_of(db, q["user_id"], day))).fetchone()[0]


def week_taps(db, q, day):
    """How often the habit `q` was tapped in the week of `day`, up to and including `day`.
    Taps on pause days do not count: there is no battle there, so they must not use up the free taps either."""
    return db.execute("SELECT coalesce(sum(taps), 0) FROM habit_taps WHERE quest_id = ? AND day BETWEEN ? AND ?"
                      " AND day NOT IN (SELECT day FROM pauses WHERE user_id = ?)",
                      (q["id"], week_start(db, q["user_id"], day), day, q["user_id"])).fetchone()[0]


def habit_item(db, q, day):
    """A habit as the Android app's habit widget shows it on `day` (also the answer to a tap).
    week = days tapped this week for a good habit (its weekly goal counts days), taps this week for a
    bad one (its weekly limit counts taps), like the page's quest list. goal = the weekly goal or limit."""
    return {"id": q["id"], "title": q["title"], "bad": bool(q["bad"]), "taps": habit_taps(db, q["id"], day),
            "week": week_taps(db, q, day) if q["bad"] else tapped_days(db, q, day), "goal": q["week_goal"]}


def tapped_habit(db, uid, now, quest_id):
    """habit_item of one own habit today: the answer to a tap."""
    return habit_item(db, own_quest(db, uid, quest_id, kind="habit"), today_of(db, uid, now).isoformat())


def habit_items(db, uid, day):
    """All habits in the game's order (by weight, then age), good ones first."""
    return [habit_item(db, q, day) for q in db.execute(
        "SELECT * FROM quests WHERE user_id = ? AND kind = 'habit' AND deleted_from IS NULL"
        " ORDER BY bad, weight DESC, id", (uid,))]


def bad_habit_attacks(db, q, day, week=None):
    """A bad habit's attacks in the battle of `day`: one per tap, at most HABIT_BAD_MAX_ATTACKS.
    With a weekly limit (`week_goal` of a bad habit) the first taps of the week are free and only
    the taps of `day` above the limit attack: limit 3, taps 2 on Monday and 2 on Tuesday = 1 attack on Tuesday.
    `week` = week_taps(), if the caller has counted it already. None on a pause day: it has no battle."""
    if is_pause(db, q["user_id"], day):
        return 0
    taps = habit_taps(db, q["id"], day)
    if q["week_goal"] and taps:
        week = week_taps(db, q, day) if week is None else week
        free_left = max(0, q["week_goal"] - (week - taps))   # what earlier days left over
        taps = max(0, taps - free_left)
    return min(taps, HABIT_BAD_MAX_ATTACKS)


def week_goal_tap(db, uid, now, q, today, undo, messages):
    """The weekly goal is reached the moment the goal-th day gets its first tap: bonus and +1 week
    for the habit's streak right away. Taking that tap back takes both back. The best streak is only
    raised when the week is settled (settle_week_goals), so taking a tap back never has to guess it."""
    goal = q["week_goal"]
    if not goal or q["goal_week"] == week_start(db, uid, today):   # no goal, or this week is settled already
        return
    days = tapped_days(db, q, today)
    if days != (goal if not undo else goal - 1):
        return   # not the tap that reaches (or leaves) the goal
    xp, gold = pay(db, uid, today, q["weight"], goal * WEEK_GOAL_BONUS)
    sign = -1 if undo else 1
    db.execute("UPDATE quests SET streak = MAX(0, streak + ?) WHERE id = ?", (sign, q["id"]))
    if not undo:
        messages.append(msg("msg.week_goal_reached", xp=xp, gold=gold, weeks=q["streak"] + 1))
    add_gold(db, uid, sign * gold)
    give_xp(db, uid, now, sign * xp, messages)
