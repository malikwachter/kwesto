"""What was due on a game day and what got done: the balance the boss battle, the streak and the pet all start from.
Only reading: what follows from it at the day change is in day.py.
"""
import math
from datetime import date

from .knobs import STREAK_MIN_SHARE, WEEK_GOAL_MAX_ATTACKS
from .core import closed_by_hand, counts_on, day_plus, is_pause, planned as planned_on, player, week_of, week_start
from .projects import deadline_day, project_attacks
from .habits import bad_habit_attacks, habit_taps, tapped_days
from .quests import catch_up_of, is_done, is_work, scheduled_on, with_parent, work_ended


def day_balance(db, uid, day):
    """What was due on `day` and what got done. Used for the settlement and for the
    streak status in the app (then for today, while it is still running).
    attacks = due but not done, hits = done; planned/done = sum of weights.
    For a day to come (tomorrow's wish) the changes that wait for it count already."""
    attacks, hits, planned, done = [], [], 0, 0
    rows = [with_parent(db, planned_on(q, day) if q["pending"] else q) for q in db.execute("SELECT * FROM quests WHERE user_id = ?", (uid,)).fetchall()]
    # Habits with a plan for this day: the plan counts for them, so a tap fills the budget only once.
    planned_habits = {q["habit_id"] for q in rows if q["habit_id"] and counts_on(q, day) and scheduled_on(q, day)}
    # The same for projects: their "keep working on" daily is the hit of the first task done that day.
    worked = {q["project_id"] for q in rows if is_work(q) and counts_on(q, day) and scheduled_on(q, day)
              and is_done(db, q, day)}
    for q in rows:
        for _ in range(late_attacks(db, q, day)):
            attacks.append(q)
            planned += q["weight"]
        if not counts_on(q, day) or (is_work(q) and work_ended(db, q, day)):
            continue
        w = q["weight"]
        if q["kind"] == "habit":
            for _ in range(week_goal_attacks(db, q, day)):
                attacks.append(q)   # a missed weekly goal: one attack per missing day, like a missed quest
                planned += w
            taps = habit_taps(db, q["id"], day)
            if not taps:
                continue   # a habit is never due: not tapping costs nothing (apart from its weekly goal)
            if q["bad"]:
                for _ in range(bad_habit_attacks(db, q, day)):
                    attacks.append(q)   # every tap (above the weekly limit) one attack, like a missed quest of this weight
                    planned += w
            elif q["id"] not in planned_habits:
                hits.append(q)   # once a day, however often tapped. Like a to-do without a date:
                # it fills the budget but is not "planned", so it cannot water down tonight's attacks.
        elif q["kind"] == "daily":
            if not scheduled_on(q, day):
                if not catch_up_of(db, q, day):
                    continue
                # Caught up later: counts like an overdue to-do. Its own streak only knows its regular dates,
                # so none goes along (the jester has nothing to give back) and "caught_up" keeps
                # settle_quest_streaks and the statistics' dates away from it.
                q = {**dict(q), "streak": 0, "caught_up": True}
            if is_done(db, q, day):
                hits.append(q)
                planned, done = planned + w, done + w
            else:
                attacks.append(q)
                planned += w
        elif q["kind"] == "project":   # never a hit itself: its tasks are the hits
            for _ in range(project_attacks(db, q, day)):
                attacks.append(q)
                planned += w
        else:
            due = q["due"] is not None and q["due"] <= day
            if q["done_day"] == day:
                if q["project_id"] in worked:
                    worked.discard(q["project_id"])   # counted as the daily already
                else:
                    hits.append(q)
                if due:
                    planned, done = planned + w, done + w
            elif due and (q["done_day"] is None or q["done_day"] > day):
                attacks.append(q)   # overdue to-dos attack again every day
                planned += w
    return attacks, hits, planned, done


def leaving_attacks(db, q, day):
    """How many attacks deleting this quest on `day` brings, on top of those it makes that day anyway: a project with a
    deadline is settled pro rata, a habit's weekly goal counts its missing days."""
    if q["kind"] not in ("project", "habit"):
        return 0
    count = project_attacks if q["kind"] == "project" else week_goal_attacks
    stays, leaves = (dict(q) | {"deleted_from": gone} for gone in (None, day_plus(day, 1)))
    return max(0, count(db, leaves, day) - count(db, stays, day))


def late_attacks(db, q, day):
    """Deleted after the day was closed (gone_late): that battle was settled without these attacks, so they come in the
    next one, exactly as many as before closing. On a pause day there is none, so they wait for the day after it."""
    if not q["gone_late"] or day < q["deleted_from"] or day != deadline_day(db, q["user_id"], q["deleted_from"]):
        return 0
    return leaving_attacks(db, q, day_plus(q["deleted_from"], -1))


def next_battle(db, uid, day):
    """Ids of the quests that attack in the battle after `day`'s although they are gone by then (late_attacks), or
    would if they left the list now."""
    ids = {q["id"] for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND gone_late = 1", (uid,)).fetchall()
           if late_attacks(db, q, max(deadline_day(db, uid, q["deleted_from"]), day_plus(day, 1)))}
    if closed_by_hand(db, uid, day):
        ids |= {q["id"] for q in can_leave(db, uid) if leaving_attacks(db, q, day)}
    return ids


def can_leave(db, uid):
    """The quests in the list that leaving_attacks can be about."""
    return db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL"
                      " AND (kind = 'project' OR week_goal IS NOT NULL)", (uid,)).fetchall()


def tonight(db, uid, day, balance=None):
    """Ids of the quests that `day`'s battle is about: those that attack and those done that day. What is not in here
    may leave the list without a trace. A quest still in the list is looked at as if it left today, for the question
    before removing it: only then a project is settled pro rata and a habit's weekly goal at once.
    Nothing on a pause day and on the first day of a new game: no battle follows. balance = day_balance(), if it is there."""
    p = player(db, uid)
    if is_pause(db, uid, day) or p["trial_day"] == day:
        return set()
    attacks, hits = (balance or day_balance(db, uid, day))[:2]
    ids = {q["id"] for q in attacks + hits}
    # Done today, but no hit of its own: the first task done is the hit of its project's daily
    ids |= {r["id"] for r in db.execute("SELECT id FROM quests WHERE user_id = ? AND done_day = ?", (uid, day))}
    if p["settled_until"] < day:
        ids |= {q["id"] for q in can_leave(db, uid) if leaving_attacks(db, q, day)}
    return ids


def week_check_day(db, q, day):
    """Is `day` the day the habit's week is settled? Normally its last day. If the days up to it
    are pause days (no battle there), the last day before them, so a paused week end is no escape.
    Outage days are not skipped: nobody knew the day before that the week would end early (day.settle_outage_day).
    And the day the habit is deleted: deleting it counts the missing days, it is no escape either.
    For a bad habit with a weekly limit it is the day its week streak is settled."""
    if not q["week_goal"] or q["goal_week"] == week_start(db, q["user_id"], day):
        return False
    if q["deleted_from"] == day_plus(day, 1):
        return True
    last = week_of(db, q["user_id"], day)[1]
    later = date.fromisoformat(last) - date.fromisoformat(day)
    paused = db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND outage = 0 AND day > ? AND day <= ?",
                        (q["user_id"], day, last)).fetchone()[0]
    return paused == later.days


def week_goal_missing(db, q, day):
    """How many days the weekly goal still lacks. Pause days lower the goal: with 4 days of holiday
    only 3 days are left in the week, so a goal of 5 needs just 3. The same for the 6-day bridge week
    after a change of the week start (see week_of): a goal of 6 needs all 6 days there, not 7."""
    first, last = week_of(db, q["user_id"], day)
    paused = db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND day BETWEEN ? AND ?",
                        (q["user_id"], first, last)).fetchone()[0]
    length = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
    return max(0, min(q["week_goal"], length - paused) - tapped_days(db, q, day))


def week_goal_attacks(db, q, day):
    if q["bad"] or not week_check_day(db, q, day):   # a bad habit's limit attacks tap by tap, not at the week's end
        return 0
    return min(week_goal_missing(db, q, day), WEEK_GOAL_MAX_ATTACKS)


def streak_quests(quests):
    """What counts for the profile streak. Habits don't: one quick tap on "drank water" must not save it
    (and a missed weekly goal must not sink it). Nor do a project's attacks (missed check day, passed
    deadline): the boss punishes them already, and up to 3 at once, then one every day after the
    deadline, would make every following day's streak harder. A project's done tasks still count."""
    return [q for q in quests if q["kind"] not in ("habit", "project")]


def streak_status(attacks, hits):
    """Profile streak: how many quests are needed for the day to count, and how many are done.
    needed = 0 means nothing was due and nothing done: the day does not count either way.
    Callers pass only what counts for it (see streak_quests)."""
    due = len(attacks) + len(hits)
    # round(…, 6) first: 30 * 0.1 is 3.0000000000000004 in floating point and would round up to 4
    needed = max(1, math.ceil(round(due * STREAK_MIN_SHARE, 6))) if due else 0
    return {"done": len(hits), "needed": needed, "met": needed > 0 and len(hits) >= needed,
            "percent": round(STREAK_MIN_SHARE * 100)}   # for the app's hint, so the number lives only here
