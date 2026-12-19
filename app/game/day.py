"""Daily settlement: what happens when a game day ends (balance, streaks, weekly goals,
the next battle's plan).
"""
import json
import math
from datetime import date, datetime, time, timedelta

from .knobs import STREAK_MIN_SHARE, TURNS_PERFECT_DAY, WEEK_GOAL_MAX_ATTACKS
from .core import (battle_deadline_hour, counts_on, create_if_new, day_plus, difficulty_on,
                   GameError, player, rng, set_player, today_of, week_of, week_start)
from .projects import note_milestones, project_attacks, project_crits, settle_projects
from .badges import check_achievements
from .quests import (apply_pending, bad_habit_attacks, habit_taps, is_done, is_work, scheduled_on,
                     tapped_days, week_taps, with_parent, work_ended)
from .battle import auto_battles


# ---------------------------------------------------------------------------
# Daily settlement
# ---------------------------------------------------------------------------
def settle(db, uid, now):
    """Prepares the battle for every past game day and starts expired auto battles.
    Runs on every request to the app. No scheduler is needed, so it does not matter
    if the server was off for a while (restart, update): missed days are caught up
    on the next request."""
    create_if_new(db, uid, now)
    today = today_of(db, uid, now)
    day = date.fromisoformat(player(db, uid)["settled_until"]) + timedelta(days=1)
    while day < today:
        apply_pending(db, uid, day.isoformat())   # changes planned for this day, before its battle is set up
        prepare_day(db, uid, day.isoformat(), now)
        set_player(db, uid, settled_until=day.isoformat())
        day += timedelta(days=1)
    apply_pending(db, uid, today.isoformat())
    db.commit()
    auto_battles(db, uid, now)


def close_day(db, uid, now):
    """Fight earlier in the evening: today is settled right away."""
    today = today_of(db, uid, now).isoformat()
    if player(db, uid)["settled_until"] >= today:
        raise GameError("error.already_closed")
    prepare_day(db, uid, today, now)
    set_player(db, uid, settled_until=today)
    db.commit()


def day_balance(db, uid, day):
    """What was due on `day` and what got done. Used for the settlement and for the
    streak status in the app (then for today, while it is still running).
    attacks = due but not done, hits = done; planned/done = sum of weights."""
    attacks, hits, planned, done = [], [], 0, 0
    rows = [with_parent(db, q) for q in db.execute("SELECT * FROM quests WHERE user_id = ?", (uid,)).fetchall()]
    # Habits with a plan for this day: the plan counts for them, so a tap fills the budget only once.
    planned_habits = {q["habit_id"] for q in rows if q["habit_id"] and counts_on(q, day) and scheduled_on(q, day)}
    # The same for projects: their "keep working on" daily is the hit of the first task done that day.
    worked = {q["project_id"] for q in rows if is_work(q) and counts_on(q, day) and scheduled_on(q, day)
              and is_done(db, q, day)}
    for q in rows:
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
                continue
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


def week_check_day(db, q, day):
    """Is `day` the day the habit's week is settled? Normally its last day. If the days up to it
    are pause days (no battle there), the last day before them, so a paused week end is no escape.
    And the day the habit is deleted: deleting it counts the missing days, it is no escape either.
    For a bad habit with a weekly limit it is the day its week streak is settled."""
    if not q["week_goal"] or q["goal_week"] == week_start(db, q["user_id"], day):
        return False
    if q["deleted_from"] == day_plus(day, 1):
        return True
    last = week_of(db, q["user_id"], day)[1]
    later = date.fromisoformat(last) - date.fromisoformat(day)
    paused = db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND day > ? AND day <= ?",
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


def settle_week_goals(db, uid, day):
    """At the settlement of a habit's week (see week_check_day): goal reached = the week stays in
    the streak (added when it was reached) and may raise the best streak. Only short because of pause
    days = the streak stays as it is, like pause days leave every streak alone. Missed = back to 0.
    A bad habit's limit: the week counts (+1) if it stayed within the limit, else the streak is back to 0.
    No bonus for that: a bad habit you never tap would pay every week for nothing."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit'", (uid,)).fetchall():
        if not counts_on(q, day) or not week_check_day(db, q, day):
            continue
        if q["bad"]:
            kept = week_taps(db, q, day) <= q["week_goal"]
            db.execute("UPDATE quests SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1)"
                       " WHERE id = ?" if kept else "UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))
        elif tapped_days(db, q, day) >= q["week_goal"]:
            db.execute("UPDATE quests SET best_streak = MAX(best_streak, streak) WHERE id = ?", (q["id"],))
        elif week_goal_missing(db, q, day):
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))
        db.execute("UPDATE quests SET goal_week = ? WHERE id = ?", (week_start(db, uid, day), q["id"]))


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


def settle_quest_streaks(db, attacks, hits):
    """At the day change: every daily's own streak, +1 if done, 0 if missed.
    Days a quest is not scheduled are not in attacks/hits, so they change nothing."""
    for q in hits:
        if q["kind"] == "daily" and not q["habit_id"]:   # a habit's plan has no streak, the habit has it
            db.execute("UPDATE quests SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1)"
                       " WHERE id = ?", (q["id"],))
    for q in attacks:
        if q["kind"] == "daily" and not q["habit_id"]:
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))


def settle_habit_streaks(db, uid, day):
    """At the day change: a habit's own streak. Good habit: +1 for a day it was tapped.
    Bad habit: +1 for a clean day without a tap. Otherwise back to 0.
    Every day counts (habits have no rhythm), except pause days: prepare_day stops before."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit'", (uid,)).fetchall():
        if not counts_on(q, day) or q["week_goal"]:   # with a weekly goal the streak counts weeks
            continue
        kept = (habit_taps(db, q["id"], day) > 0) != bool(q["bad"])
        if kept:
            db.execute("UPDATE quests SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1)"
                       " WHERE id = ?", (q["id"],))
        else:
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))


def prepare_day(db, uid, day, now):
    """Looks at what was done and missed on `day` and sets up the battle from it."""
    if db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ?", (uid, day)).fetchone():
        db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause) VALUES (?, ?, 0, 0, 1)", (uid, day))
        return

    attacks, hits, planned, done = day_balance(db, uid, day)
    db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause) VALUES (?, ?, ?, ?, 0)",
               (uid, day, planned, done))
    settle_habit_streaks(db, uid, day)   # before the early return: a clean day without a battle counts too
    settle_week_goals(db, uid, day)
    settle_projects(db, uid, day)
    note_milestones(db, uid, day, now)
    check_achievements(db, uid, now, day)   # the day is fixed now: a tick taken back can't earn a badge any more
    if not attacks and not hits:
        return

    rng.shuffle(attacks)
    # The boss opens with the least important quest: lowest streak (0 first), then the lightest.
    # The pet's first prediction comes for free, so a heavy opening would make the jester too easy.
    if attacks:
        attacks.insert(0, attacks.pop(attacks.index(min(attacks, key=lambda q: (q["streak"], q["weight"])))))
    settle_quest_streaks(db, attacks, hits)
    # Turns: one before every boss attack. Without a miss, 10 % of the quests (rounded up).
    turns = len(attacks) or math.ceil((len(attacks) + len(hits)) * TURNS_PERFECT_DAY)
    plan = {
        "difficulty": difficulty_on(db, uid, day),   # the battle keeps the difficulty of its own day
        "planned": planned,
        "turns": turns,
        # Daily budget: sum of the weights of all completed quests. It is spread over the turns
        # so a bad day with many turns does not deal more damage to the boss than a good one.
        "budget": sum(q["weight"] for q in hits),
        # share: how much of a "fully missed day" this attack is worth.
        # That way a missed day always hurts the same, no matter how many quests you have.
        # quest_id and streak (before it was reset): so a later item can give a quest its streak back.
        "attacks": [{"title": q["title"], "weight": q["weight"], "share": q["weight"] / planned,
                     "quest_id": q["id"], "streak": q["streak"]} for q in attacks],
        "done": [q["title"] for q in hits],
        # Critical hits of finished projects: only on a day with hits, else the highest damage would be 0.
        "crits": project_crits(db, uid, day) if hits else [],
        "streak": streak_status(streak_quests(attacks), streak_quests(hits)),   # share reached? The profile streak is decided after the battle
    }
    state = {"attack_i": 0, "turn_i": 0, "shield": None, "blocked": 0,
             "was_hit": False, "log": [], "result": None}
    deadline = datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(battle_deadline_hour(db, uid)))
    db.execute("INSERT OR REPLACE INTO battles (user_id, day, status, deadline, plan, state) VALUES (?, ?, 'open', ?, ?, ?)",
               (uid, day, deadline.isoformat(), json.dumps(plan), json.dumps(state)))
