"""Daily settlement: what happens when a game day ends (balance, streaks, weekly goals,
the next battle's plan).
"""
import json
import math
from datetime import date, datetime, time, timedelta

from .knobs import (CATCH_UP_PAY, HABIT_REWARDED_TAPS, LATE_CHECK_MAX_DAYS, PAUSE_MAX_DAYS_AHEAD, PAUSE_RANGE_MAX_DAYS, PAUSE_SPONTANEOUS_MAX, PAUSE_SPONTANEOUS_WINDOW,
                    STREAK_MIN_SHARE, TURNS_PERFECT_DAY, WEEK_GOAL_MAX_ATTACKS)
from .core import (add_gold, any_pet, battle_deadline_hour, counts_on, create_if_new, day_plus, difficulty_on, event,
                   GameError, give_xp, is_pause, msg, own_quest, pay, phase_on, player, read_plan, rng, running_encounter, set_player,
                   today_of, week_of, week_start)
from .projects import check_days, note_milestones, project_attacks, project_crits, settle_projects
from .badges import check_achievements
from .habits import bad_habit_attacks, habit_taps, tap_habit, tapped_days, week_goal_tap, week_taps
from .quests import (apply_pending, catch_up_of, check_quest, is_done, is_work, kept_since, note_missed, scheduled_on,
                     streak_bonus, with_parent, work_ended)
from .battle import auto_battles
from .pets import is_lonely, pet_morning, pet_mood, settle_pet, settle_pet_late
from .wishes import make_wish, wants_wish, wish_ticked
from .encounters import encounter_morning
from .calendar import calendar_morning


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


def check_late(db, uid, now, quest_id, day):
    """A check-off the Android app queued while offline. It reaches the server after the day change, but
    counts for the game day it was made on (`day`): XP, gold, streak bonus and that day's statistics, the
    daily's streak comes back as if it had been kept. The app ends the day offline too, so it only queues
    clicks made before the day change. If that day's battle was not touched yet, the boss loses the
    quest's attack and the budget grows, exactly as if the tick had come on time. A battle already
    fought stays as it was. Today (or a broken day) goes the normal way."""
    today = today_of(db, uid, now).isoformat()
    if day >= today:
        return check_quest(db, uid, now, quest_id, True, day)   # today as usual, a future day is refused there
    date.fromisoformat(day)   # a broken date is refused here
    if day < day_plus(today, -LATE_CHECK_MAX_DAYS):
        raise GameError("error.late_too_old", days=LATE_CHECK_MAX_DAYS)
    q = own_quest(db, uid, quest_id)
    # Plain dailies and to-dos only: a habit's plan, a project's task or its "keep working on" daily
    # change projects, milestones and habit weeks too, which are settled for that day already.
    if q["kind"] not in ("daily", "todo") or q["habit_id"] or q["project_id"]:
        raise GameError("error.late_kind")
    if is_pause(db, uid, day):
        raise GameError("error.day_paused")
    late_for = catch_up_of(db, q, day)   # ticked offline while it was a catch-up quest
    if not counts_on(q, day) or (q["kind"] == "daily" and not scheduled_on(q, day) and not late_for):
        raise GameError("error.late_not_due")
    if is_done(db, q, day) or (q["kind"] == "todo" and q["done_day"] is not None):
        return []   # sent twice (the app retries): nothing more
    # Done as a catch-up quest meanwhile, on another device: the same missed date never pays twice. A tick that
    # was a catch-up itself stands for the date it makes up for, not for the day it was made on.
    if caught_up_since(db, q, late_for or day):
        return []
    battle = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
    attack = next((a for a in read_plan(battle)["attacks"] if a.get("quest_id") == q["id"]), None) if battle else None
    bonus_xp = bonus_gold = old = 0
    if late_for:   # no streak in either direction, like in check_quest
        db.execute("INSERT INTO completions (quest_id, day, caught_up) VALUES (?, ?, 1)", (q["id"], day))
        db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ?", (day, q["id"]))
    elif q["kind"] == "daily":
        old = attack.get("streak", 0) if attack else 0   # the streak before that day's settlement reset it
        bonus_xp, bonus_gold = streak_bonus(db, uid, day, dict(q, streak=old))
        db.execute("INSERT INTO completions (quest_id, day, bonus_xp, bonus_gold) VALUES (?, ?, ?, ?)",
                   (q["id"], day, bonus_xp, bonus_gold))
        db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ?", (day, q["id"]))
        # Kept since then (q["streak"]) + that day + the streak it had before, if nothing was missed in between.
        # After a later miss the streak it has now started there: that day only lengthens the old run.
        if kept_since(db, uid, q, day, today):
            days = q["streak"] + 1 + old
            db.execute("UPDATE quests SET streak = ?, best_streak = MAX(best_streak, ?) WHERE id = ?", (days, days, q["id"]))
        else:
            db.execute("UPDATE quests SET best_streak = MAX(best_streak, ?) WHERE id = ?", (old + 1, q["id"]))
    else:
        db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (day, q["id"]))
        db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ? AND done_day IS NULL", (day, q["id"]))
    spared = False
    # Every settled day from then on: its statistics, and its battle if nobody touched it yet. A to-do
    # attacked every day it was overdue, so later days can change too.
    for d in range(-LATE_CHECK_MAX_DAYS, 0):
        x = day_plus(today, d)
        if x >= day and not is_pause(db, uid, x):
            spared = resettle_day(db, uid, x, q["id"]) or spared
    xp, gold = pay(db, uid, day, q["weight"], CATCH_UP_PAY if late_for else 1.0)
    late = "late_spared" if spared else "late_counted"
    messages = [msg(f"msg.{late}", day=day), msg("msg.quest_done", xp=xp, gold=gold)]
    if bonus_xp or bonus_gold:
        messages.append(msg("msg.streak_bonus", xp=bonus_xp, gold=bonus_gold, days=old))
    add_gold(db, uid, gold + bonus_gold)
    give_xp(db, uid, now, xp + bonus_xp, messages)
    messages += wish_ticked(db, uid, now, q["id"], day, True)
    event(db, uid, now, f"event.{late}", title=q["title"], day=day)
    db.commit()
    return messages


def caught_up_since(db, q, day):
    """Was the daily's missed date `day` already made up for on a later day (see catch_up_of)?"""
    return any(catch_up_of(db, q, r["day"]) == day for r in db.execute(
        "SELECT day FROM completions WHERE quest_id = ? AND day > ?", (q["id"], day)).fetchall())


def tap_late(db, uid, now, quest_id, day, tap):
    """A habit tap the Android app queued while offline, like check_late for a tick: it counts for the
    game day it was made on (`day`), up to LATE_CHECK_MAX_DAYS back. `tap` = the app's id for it: sent
    twice, it counts once. Undo is never queued (taking back works only today, in the app).
    Good habit: pays for that day, within HABIT_REWARDED_TAPS of that day, and counts for that week's
    goal while the week is not settled yet (week_goal_tap). Bad habit: counts in that day's taps and the
    weekly limit; its attacks go into that day's battle while nobody touched it (no turn yet), otherwise
    there is no attack. Later days' battles stay as they are: a fight is never changed under the player.
    Like every offline tick a matter of trust: the app could also just not send a bad tap."""
    if not isinstance(tap, str) or not 0 < len(tap) <= 64 or not isinstance(day, str):
        raise GameError("error.invalid_input")
    today = today_of(db, uid, now).isoformat()
    if day > today:
        raise GameError("error.invalid_input")   # the app never queues a tap for a later day
    if day < today:
        date.fromisoformat(day)   # a broken date is refused here
        if day < day_plus(today, -LATE_CHECK_MAX_DAYS):
            raise GameError("error.late_too_old", days=LATE_CHECK_MAX_DAYS)
    if db.execute("SELECT 1 FROM queued_taps WHERE user_id = ? AND tap = ?", (uid, tap)).fetchone():
        return []   # sent twice: nothing more
    q = own_quest(db, uid, quest_id, kind="habit")
    if day == today:
        messages = tap_habit(db, uid, now, q["id"])   # today as usual (also its errors)
    else:
        if is_pause(db, uid, day):
            raise GameError("error.day_paused")
        if not counts_on(q, day):
            raise GameError("error.late_not_due")
        messages = late_habit_tap(db, uid, now, q, day)
    # Forget ids that can't count any more; the new one is kept as long as it could come again.
    db.execute("DELETE FROM queued_taps WHERE user_id = ? AND day < ?", (uid, day_plus(today, -LATE_CHECK_MAX_DAYS)))
    db.execute("INSERT INTO queued_taps (user_id, tap, day) VALUES (?, ?, ?)", (uid, tap, day))
    db.commit()
    return messages


def late_habit_tap(db, uid, now, q, day):
    """One more tap on the past game day `day` (tap_late)."""
    before = habit_taps(db, q["id"], day)
    attacks_before = bad_habit_attacks(db, q, day) if q["bad"] else 0
    db.execute("INSERT OR REPLACE INTO habit_taps (quest_id, day, taps) VALUES (?, ?, ?)", (q["id"], day, before + 1))
    messages = [msg("msg.late_tapped", day=day)]
    if q["bad"]:
        added = bad_habit_attacks(db, q, day) - attacks_before
        if added and add_late_attacks(db, uid, day, q, added):
            messages.append(msg("msg.late_attacks", attacks=added))
    elif before + 1 <= HABIT_REWARDED_TAPS:
        xp, gold = pay(db, uid, day, q["weight"])
        messages.append(msg("msg.quest_done", xp=xp, gold=gold))
        add_gold(db, uid, gold)
        give_xp(db, uid, now, xp, messages)
        if before == 0:   # only the first tap of a day counts for the weekly goal (skipped once that week is settled)
            week_goal_tap(db, uid, now, q, day, False, messages)
    else:
        messages.append(msg("msg.habit_no_reward", max=HABIT_REWARDED_TAPS))
    if before == 0:   # the day's first tap changes what that day was: tapped or not, clean or not
        late_habit_streak(db, uid, q, day, today_of(db, uid, now).isoformat())
        if not q["bad"]:
            # Like a late tick (check_late): the day's statistics follow, and its battle while nobody touched
            # it. The habit's plan for that day counts as done by the tap, so its attack leaves the battle.
            plans = [p["id"] for p in db.execute("SELECT * FROM quests WHERE habit_id = ? AND user_id = ?", (q["id"], uid))
                     if counts_on(p, day) and scheduled_on(p, day)]
            for plan_id in plans or [None]:
                resettle_day(db, uid, day, plan_id)
    event(db, uid, now, "event.late_tapped", title=q["title"], day=day)
    return messages


def late_habit_streak(db, uid, q, day, today):
    """A habit's own streak after the first late tap of `day`, as if the tap had come on time. Only streaks
    that count days: with a weekly goal or limit they count weeks (week_goal_tap, settle_week_goals).
    Good habit: the settlement of `day` set it to 0. If every day since was tapped, it is the days since
    + `day` + the run of tapped days before it, like a late tick gives a daily its streak back. Only while
    the streak is exactly the days since: the jester may have given it back already, never twice.
    The run before is counted from the stored taps (a habit's old streak is stored nowhere).
    Bad habit: `day` was no clean day, so the clean streak can only be the days after it."""
    if q["week_goal"]:
        return
    since, kept, x = 0, True, day_plus(day, 1)
    while x < today:   # the settled days after `day`; pause days leave every streak alone
        if not is_pause(db, uid, x):
            since += 1
            kept = kept and habit_taps(db, q["id"], x) > 0
        x = day_plus(x, 1)
    if q["bad"]:
        db.execute("UPDATE quests SET streak = MIN(streak, ?) WHERE id = ?", (since, q["id"]))
        return
    before, x = 0, day_plus(day, -1)
    while x >= q["created_day"] and (is_pause(db, uid, x) or habit_taps(db, q["id"], x) > 0):
        before += not is_pause(db, uid, x)
        x = day_plus(x, -1)
    if kept and q["streak"] == since:
        days = since + 1 + before
        db.execute("UPDATE quests SET streak = ?, best_streak = MAX(best_streak, ?) WHERE id = ?", (days, days, q["id"]))
    elif not kept:   # a later miss broke it anyway: `day` only lengthens the old run
        db.execute("UPDATE quests SET best_streak = MAX(best_streak, ?) WHERE id = ?", (before + 1, q["id"]))


def add_late_attacks(db, uid, day, q, count):
    """A late bad tap's attacks into the battle of `day`, only while nobody touched it (no turn yet).
    No battle that day (nothing was due and nothing done) or a fight already begun: no attack.
    The day's statistics follow anyway. Returns True if the attacks went in."""
    attacks, hits, planned, done = day_balance(db, uid, day)
    db.execute("UPDATE days SET planned = ?, done = ? WHERE user_id = ? AND day = ?", (planned, done, uid, day))
    b = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ? AND status = 'open'", (uid, day)).fetchone()
    if not b:
        return False
    plan, st = read_plan(b), json.loads(b["state"])
    if st["turn_i"] or st["attack_i"]:
        return False
    # At the end, so the boss's opening stays the one picked at the settlement. Shares follow the new planned weight.
    plan["attacks"] += [{"title": q["title"], "weight": q["weight"], "quest_id": q["id"], "streak": q["streak"]}] * count
    plan["attacks"] = [dict(a, share=a["weight"] / planned) for a in plan["attacks"]]
    plan.update(planned=planned, turns=len(plan["attacks"]))
    st["hint"] = None   # the pet's prediction is about the attacks as they were
    db.execute("UPDATE battles SET plan = ?, state = ? WHERE user_id = ? AND day = ?",
               (json.dumps(plan), json.dumps(st), uid, day))
    return True


def resettle_day(db, uid, day, quest_id=None):
    """After a late check-off or habit tap: that day's balance again. The statistics always follow; the
    battle only while untouched (no turn yet), so a fight never changes under the player's hands. There
    the quest's attack leaves, and what was done late fills the budget like done on time (also a hit that
    never attacked: a to-do without a date, a habit's tap). Returns True if the quest's attack left the battle."""
    attacks, hits, planned, done = day_balance(db, uid, day)
    db.execute("UPDATE days SET planned = ?, done = ? WHERE user_id = ? AND day = ?", (planned, done, uid, day))
    if hits:
        settle_pet_late(db, uid, day, streak_status(streak_quests(attacks), streak_quests(hits))["met"])
    b = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ? AND status = 'open'", (uid, day)).fetchone()
    if not b:
        return False
    plan, st = read_plan(b), json.loads(b["state"])
    if st["turn_i"] or st["attack_i"]:
        return False
    spared = quest_id is not None and any(a.get("quest_id") == quest_id for a in plan["attacks"])
    if not attacks and not hits:
        if spared:   # nothing left to fight about: as if the day had had no battle
            db.execute("DELETE FROM battles WHERE user_id = ? AND day = ?", (uid, day))
        return spared
    # The stored attacks keep their order and the streaks from before the reset (for the jester),
    # minus the quest's. Their shares follow the new planned weight.
    left = [a for a in plan["attacks"] if not spared or a.get("quest_id") != quest_id]
    plan["attacks"] = [dict(a, share=a["weight"] / planned) for a in left]
    plan.update(planned=planned, budget=sum(q["weight"] for q in hits), done=[q["title"] for q in hits],
                turns=len(plan["attacks"]) or math.ceil(len(hits) * TURNS_PERFECT_DAY),
                # The stored crits stay: project_crits hands each out once (crit_used), asking again gave none
                crits=plan.get("crits") or (project_crits(db, uid, day) if hits else []),
                streak=streak_status(streak_quests(attacks), streak_quests(hits)))
    if spared:
        st["hint"] = None   # the pet's prediction may have named the attack that is gone now
    db.execute("UPDATE battles SET plan = ?, state = ? WHERE user_id = ? AND day = ?",
               (json.dumps(plan), json.dumps(st), uid, day))
    return spared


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


def pet_today(db, uid, today):
    """The pet as it is right now, also in its egg (None before the first boss), with its mood (pets.pet_mood). As soon as
    today counts for the streak, a lonely pet notices you: it shows that at once, not only after the day
    change (unticked again, it is as lonely as before; settle_pet decides for good)."""
    p = any_pet(db, uid)
    if not p:
        return None
    p = dict(p)
    if is_lonely(p, today) and not is_pause(db, uid, today):
        attacks, hits = day_balance(db, uid, today)[:2]
        if streak_status(streak_quests(attacks), streak_quests(hits))["met"]:
            p.update(back_on=today, sad_until=None)
    return p | pet_mood(p, today)


def settle_quest_streaks(db, attacks, hits):
    """At the day change: every daily's own streak, +1 if done, 0 if missed.
    Days a quest is not scheduled are not in attacks/hits, so they change nothing."""
    hits, attacks = ([q for q in qs if "caught_up" not in q.keys()] for qs in (hits, attacks))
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


def next_morning(db, uid, day, now):
    """What the morning after `day` brings."""
    encounter_morning(db, uid, day, now)   # the treasure map counts this day; maybe someone comes tomorrow
    calendar_morning(db, uid, day, now)    # hot water bottle, New Year's resolution, anniversary
    pet_morning(db, uid, day, now)         # maybe the pet finds food
    new = day_plus(day, 1)
    if wants_wish(db, uid, new):           # and maybe it has a wish
        make_wish(db, uid, new, day_balance(db, uid, new)[0])


def prepare_day(db, uid, day, now):
    """Looks at what was done and missed on `day` and sets up the battle from it."""
    note_missed(db, uid, day)
    if is_pause(db, uid, day):
        # The gold counts on pause days too: they are real days of waiting for a reward (savings_rate)
        db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, 0, 0, 1, ?)",
                   (uid, day, player(db, uid)["gold"]))
        next_morning(db, uid, day, now)
        return

    attacks, hits, planned, done = day_balance(db, uid, day)
    db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause, gold) VALUES (?, ?, ?, ?, 0, ?)",
               (uid, day, planned, done, player(db, uid)["gold"]))
    settle_pet(db, uid, day, planned, hits, streak_status(streak_quests(attacks), streak_quests(hits))["met"])
    settle_habit_streaks(db, uid, day)   # before the early return: a clean day without a battle counts too
    settle_week_goals(db, uid, day)
    settle_projects(db, uid, day)
    note_milestones(db, uid, day, now)
    check_achievements(db, uid, now, day)   # the day is fixed now: a tick taken back can't earn a badge any more
    next_morning(db, uid, day, now)
    if not attacks and not hits:
        return
    if day == player(db, uid)["trial_day"]:
        # The first day of a new game: no battle, so nothing attacks. Done quests paid when ticked;
        # the streaks still count. Only a new game has one, which costs all progress: nothing to gain.
        settle_quest_streaks(db, attacks, hits)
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
        "phase": phase_on(db, uid, day),             # … and its Schonzeit/Schwungzeit (None without)
        "planned": planned,
        "turns": turns,
        # Daily budget: sum of the weights of all completed quests. It is spread over the turns
        # so a bad day with many turns does not deal more damage to the boss than a good one.
        "budget": sum(q["weight"] for q in hits),
        # share: how much of a "fully missed day" this attack is worth.
        # That way a missed day always hurts the same, no matter how many quests you have.
        # quest_id and streak (before it was reset): so a later item can give a quest its streak back.
        # caught_up only where it is true: this day was no date of the quest (see history.quest_dates).
        "attacks": [{"title": q["title"], "weight": q["weight"], "share": q["weight"] / planned,
                     "quest_id": q["id"], "streak": q["streak"]} | ({"caught_up": True} if "caught_up" in q.keys() else {})
                    for q in attacks],
        "done": [q["title"] for q in hits],
        # Critical hits of finished projects: only on a day with hits, else the highest damage would be 0.
        "crits": project_crits(db, uid, day) if hits else [],
        "streak": streak_status(streak_quests(attacks), streak_quests(hits)),   # share reached? The profile streak is decided after the battle
    }
    if running_encounter(db, uid, "cauldron", day):
        plan["boss_factor"] = 2   # the cursed cauldron: double gold that day, double boss damage now
    state = {"attack_i": 0, "turn_i": 0, "shield": None, "blocked": 0,
             "was_hit": False, "log": [], "result": None}
    deadline = datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(battle_deadline_hour(db, uid)))
    db.execute("INSERT OR REPLACE INTO battles (user_id, day, status, deadline, plan, state) VALUES (?, ?, 'open', ?, ?, ?)",
               (uid, day, deadline.isoformat(), json.dumps(plan), json.dumps(state)))


# ---------------------------------------------------------------------------
# Pause (sick, holiday)
# ---------------------------------------------------------------------------
# Relief in advance is free, relief right away is limited: a pause planned from tomorrow on costs
# nothing, a pause for today (sick in the morning) uses a small quota and is refused on check days.
# Pause days are stored one row per day, so a range is simply several rows.
def set_pause(db, uid, now, day, on=True):
    """One day: a shorthand for set_pauses, used by the tests."""
    set_pauses(db, uid, now, day, day, on)


def set_pauses(db, uid, now, first, last=None, on=True):
    """Pauses (or takes back) the days from `first` to `last`. If `first` is today, today is a
    spontaneous pause (see pause_today) and the rest is planned. Taking back only works from tomorrow
    on: never in hindsight, and a pause for today has closed the day already."""
    last = last or first
    date.fromisoformat(first), date.fromisoformat(last)   # a broken date is refused here
    today = today_of(db, uid, now).isoformat()
    if last < first:
        raise GameError("error.pause_order")
    if days_between(first, last) >= PAUSE_RANGE_MAX_DAYS:
        raise GameError("error.pause_too_long", days=PAUSE_RANGE_MAX_DAYS)
    if first < today:
        raise GameError("error.pause_past")
    if first == today and not on:
        raise GameError("error.pause_today_final")
    if first > day_plus(today, PAUSE_MAX_DAYS_AHEAD):
        raise GameError("error.pause_too_far", days=PAUSE_MAX_DAYS_AHEAD)
    if first == today:
        pause_today(db, uid, now)   # checks first, so a refused today adds no planned days either
        if first == last:
            return
        first = day_plus(today, 1)
    days = [(uid, day_plus(first, i)) for i in range(days_between(first, last) + 1)]
    if on:
        db.executemany("INSERT OR IGNORE INTO pauses (user_id, day) VALUES (?, ?)", days)
    else:
        db.executemany("DELETE FROM pauses WHERE user_id = ? AND day = ?", days)
    db.commit()


def days_between(first, last):
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def spontaneous_used(db, uid, today):
    """The spontaneous pause days in the last PAUSE_SPONTANEOUS_WINDOW days (today included), oldest first.
    A rolling window: unused days lapse, so there is nothing to save up."""
    since = day_plus(today, 1 - PAUSE_SPONTANEOUS_WINDOW)
    return [r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND spontaneous = 1"
                                         " AND day BETWEEN ? AND ? ORDER BY day", (uid, since, today))]


def pause_quota(db, uid, today):
    """For the settings: how many spontaneous days are left, and when the next used one frees up."""
    used = spontaneous_used(db, uid, today)
    return {"left": max(0, PAUSE_SPONTANEOUS_MAX - len(used)), "max": PAUSE_SPONTANEOUS_MAX,
            "window": PAUSE_SPONTANEOUS_WINDOW,
            "next": day_plus(used[0], PAUSE_SPONTANEOUS_WINDOW) if used else None}


def is_check_day(db, uid, day):
    """A day on which something is settled that a spontaneous pause must not dodge: a project's
    milestone or deadline (also a late extension and deleting a project, which is settled pro rata)
    and the end of a habit's weekly goal. A bad habit's limit is not one: it attacks tap by tap."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind IN ('project', 'habit')", (uid,)):
        if not counts_on(q, day):
            continue
        if q["kind"] == "project":
            if q["due"] and not (q["done_day"] and q["done_day"] <= day) and (
                    q["extended_day"] == day or q["deleted_from"] == day_plus(day, 1)
                    or any(check == day for _, check, _, _ in check_days(db, q))):
                return True
        elif q["week_goal"] and not q["bad"] and week_check_day(db, q, day):
            return True
    return False


def pause_today(db, uid, now):
    """Sick in the morning: today becomes a pause day, using one day of the quota. It closes the day
    like "close day": what is ticked keeps its pay, nothing more can be ticked or taken back (otherwise
    tick, pause, take back would keep the pay), and the pause itself can't be taken back."""
    today = today_of(db, uid, now).isoformat()
    if is_pause(db, uid, today):
        return   # planned already: free, nothing to do
    if player(db, uid)["settled_until"] >= today:
        raise GameError("error.already_closed")
    quota = pause_quota(db, uid, today)
    if not quota["left"]:
        raise GameError("error.pause_quota", max=quota["max"], days=quota["window"], day=quota["next"])
    if is_check_day(db, uid, today):
        raise GameError("error.pause_check_day")
    db.execute("INSERT INTO pauses (user_id, day, spontaneous) VALUES (?, ?, 1)", (uid, today))
    event(db, uid, now, "event.pause_today", left=quota["left"] - 1, max=quota["max"])
    close_day(db, uid, now)


def drop_from_import_day(db, uid, today):
    """After importing a file this server can't check (from another server, or changed by hand): days and
    bosses dated from the import day on go. A real game has none (today isn't settled yet), so they can only
    be made up, e.g. a beaten boss or perfect days in the future. A boss of the file that started today is
    lost too: a new one comes on the next request. (Up to v0.11 this was part of the leaderboard's move mark.)"""
    day = today.isoformat()
    db.execute("DELETE FROM days WHERE user_id = ? AND day >= ?", (uid, day))
    db.execute("DELETE FROM bosses WHERE user_id = ? AND start_day >= ?", (uid, day))
