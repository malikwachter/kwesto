"""The server's clock had jumped ahead and is right again: what the jump did is taken back.

app/outages.py notices it (clock_went_back): the time lies inside a gap, so that gap never happened. For the game the
jump was an outage (outage.py): days without a battle, deadlines moved, a boss that waits. If the server went on running
with the wrong clock, it also settled days like any others and fought their battles by itself. All of that lies on days
that are still to come, and none of it was the player's doing. So those days go again, with what they cost.

What the player did meanwhile is kept and counts for today (back_to_today). What it paid stays.
"""
import json

from .knobs import PROJECT_LATE_PER_DAY
from .core import counts_on, day_change_hour, day_plus, player, read_plan, set_player, today_of, week_start
from .habits import bad_habit_attacks, habit_taps, tapped_days, week_taps
from .balance import week_check_day, week_goal_missing
from .outage import first_day, GAP, gaps_of, outage_days, outage_news, reset_deadlines
from .day import add_late_attacks, habit_run, late_habit_streak, resettle_day
from .give_back import battle_of, forgive_milestones, give_battle, late_projects, pet_not_alone

PET_SAD_DAYS_MAX = 4   # the longest a death makes the pet sad (battle.py: 1 day with the best care, 4 with bad care)


def undo_jump(db, uid, now, start):
    """The gap that began at `start` (Unix time) was none (outages.clock_went_back). Its outage days go again, and
    everything that is settled already although it is still to come opens again: otherwise every day would count
    as closed until the calendar has caught up."""
    p, today, closed, until = player(db, uid), today_of(db, uid, now).isoformat(), False, None
    if not p:
        return
    from_day = first_day(db, uid, start)
    real = set(outage_days(gaps_of(db, uid), day_change_hour(db, uid), from_day))
    gone = sorted(r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = ? AND day >= ?", (uid, GAP, from_day))
                  if r["day"] not in real)
    if p["settled_until"] >= today:
        # Today stays closed if it was: by hand, or by the jump. Its battle is there to be fought.
        closed = today not in gone and db.execute("SELECT 1 FROM days WHERE user_id = ? AND day = ?", (uid, today)).fetchone()
        until = today if closed else day_plus(today, -1)
        unsettle_days(db, uid, until)   # first of all: it needs the pause days and the battles as the settlements saw them
    for day in gone:
        db.execute("DELETE FROM pauses WHERE user_id = ? AND day = ? AND spontaneous = 0", (uid, day))
        db.execute("UPDATE pauses SET outage = 0 WHERE user_id = ? AND day = ?", (uid, day))
    # Each outage day had given the boss one more day (outage.set_outage). The newest first, the way back: from the
    # oldest on, the end would meet the days half way and keep the rest.
    for day in reversed(gone):
        db.execute("UPDATE bosses SET end_day = date(end_day, '-1 day') WHERE user_id = ? AND status = 'active'"
                   " AND start_day <= ? AND end_day > ?", (uid, day, day))
    for b in db.execute("SELECT * FROM battles WHERE user_id = ? AND day > ?", (uid, today)).fetchall():
        give_battle(db, uid, now, b)
    # No battle on a day that is still to come: it gets its own when it is there. One left here would stand for a day
    # on which nothing is due later, with attacks that never were.
    db.execute("DELETE FROM battles WHERE user_id = ? AND day > ?", (uid, today))
    if until is not None:
        mine = "(SELECT id FROM quests WHERE user_id = ?)"
        db.execute("DELETE FROM days WHERE user_id = ? AND day > ?", (uid, until))
        db.execute(f"DELETE FROM catch_ups WHERE day > ? AND quest_id IN {mine}", (until, uid))
        db.execute(f"DELETE FROM project_checks WHERE day > ? AND quest_id IN {mine}", (until, uid))
        set_player(db, uid, settled_until=until)
    back_to_today(db, uid, today, bool(closed))
    # A boss that came in those days starts now, with all its days
    db.execute("UPDATE bosses SET end_day = date(?, (julianday(end_day) - julianday(start_day)) || ' days'), start_day = ?"
               " WHERE user_id = ? AND status = 'active' AND start_day > ?", (today, today, uid, today))
    reset_deadlines(db, uid, now)
    tidy_ahead(db, uid, now, today, until or day_plus(today, -1))
    news = outage_news(db, uid)
    if news:
        left = [day for day in news["days"] if day not in gone]
        set_player(db, uid, outage_news=json.dumps(news | {"days": left}) if left else None)


# ---------------------------------------------------------------------------
# The quests' own streaks
# ---------------------------------------------------------------------------
def unsettle_days(db, uid, until):
    """The days after `until` will be lived once more, or never were. What their settlement did to the quests' own streaks
    is turned back, the newest day first, so each day finds the streaks as it left them. What was done on such a day loses
    the streak day it got: it counts for today now, and a daily done today would get today's twice. What broke is as
    long again as it was. An outage day broke nothing (day.settle_outage_day); a day the server lived through with the
    wrong clock was settled like any other (day.prepare_day), with a pet left alone and projects running late."""
    for r in db.execute("SELECT * FROM days WHERE user_id = ? AND day > ? ORDER BY day DESC", (uid, until)).fetchall():
        day, normal = r["day"], not r["pause"]
        b = battle_of(db, uid, day) if normal else None
        # How long a streak was before this day set it to 0 stands in the battle's attacks
        broken = {a.get("quest_id"): a.get("streak", 0) for a in read_plan(b)["attacks"] if not a.get("caught_up")} if b else {}
        unsettle_weeks(db, uid, day, normal, broken)
        unsettle_habits(db, uid, day, normal)
        db.execute("UPDATE quests SET streak = max(0, streak - 1) WHERE user_id = ? AND kind = 'daily' AND habit_id IS NULL"
                   " AND id IN (SELECT quest_id FROM completions WHERE day = ? AND caught_up = 0)", (uid, day))
        if not normal:
            continue
        for quest_id, old in broken.items():   # only while it is still 0: the jester may have brought it back already
            db.execute("UPDATE quests SET streak = ? WHERE id = ? AND user_id = ? AND kind = 'daily' AND habit_id IS NULL AND streak = 0",
                       (old, quest_id, uid))
        for project_id in late_projects(db, uid, day):
            db.execute("UPDATE quests SET late = max(0, late - ?) WHERE id = ?", (PROJECT_LATE_PER_DAY, project_id))
        forgive_milestones(db, uid, day)
        if r["planned"] and not r["done"]:
            pet_not_alone(db, uid, day)


def unsettle_weeks(db, uid, day, normal, broken):
    """A habit's week that was settled on `day` (day.settle_week_goals) goes on: its goal can still be reached, and a bad
    habit's week isn't kept yet. The last week settled is the one before it again, so a late tap for that one can't
    reach a goal that was settled long ago. normal: no outage day, so a missed goal had set the streak to 0 (`broken`)."""
    week = week_start(db, uid, day)
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit' AND week_goal IS NOT NULL AND goal_week = ?",
                        (uid, week)).fetchall():
        # week_check_day says no once the week is settled, so it is asked as before that
        if not counts_on(q, day) or not week_check_day(db, dict(q) | {"goal_week": None}, day):
            continue
        streak = q["streak"]
        if q["bad"]:
            if week_taps(db, q, day) <= q["week_goal"]:   # it stayed within the limit: that week was counted
                streak = max(0, streak - 1)
        elif normal and not streak and tapped_days(db, q, day) < q["week_goal"] and week_goal_missing(db, q, day):
            streak = broken.get(q["id"], 0)
        before = week_start(db, uid, day_plus(week, -1)) if q["created_day"] < week else None
        db.execute("UPDATE quests SET streak = ?, goal_week = ? WHERE id = ?", (streak, before, q["id"]))


def unsettle_habits(db, uid, day, normal):
    """The habits whose streak counts days (day.settle_habit_streaks). On an outage day only a tapped good habit got a day.
    On a day settled like any other, a good habit that wasn't tapped broke: the run before it goes on. It is stored
    nowhere, so it is counted from the taps, as give_back.restore_habits does."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit' AND week_goal IS NULL", (uid,)).fetchall():
        if not counts_on(q, day):
            continue
        tapped = habit_taps(db, q["id"], day) > 0
        if tapped != bool(q["bad"]) and (normal or tapped):   # tapped, or a bad habit's clean day: it got this day
            streak = max(0, q["streak"] - 1)
        elif normal and not q["bad"] and not q["streak"]:
            streak = habit_run(db, uid, q, day, day)[2]
        else:
            continue   # a bad habit that was tapped: its taps count for today, which is no clean day then either
        db.execute("UPDATE quests SET streak = ? WHERE id = ?", (streak, q["id"]))


# ---------------------------------------------------------------------------
# What the player did with the wrong clock
# ---------------------------------------------------------------------------
def back_to_today(db, uid, today, closed):
    """What the player did while the clock was wrong lies on days that are still to come: a daily would be done already
    when they arrive, a deleted to-do would attack until then. It all counts for today. What it paid stays.
    closed: today is settled already, so its battle and its statistics follow, as after a late tick (day.check_late)."""
    tomorrow, mine = day_plus(today, 1), "(SELECT id FROM quests WHERE user_id = ?)"
    ticked = set()
    for c in db.execute(f"SELECT * FROM completions WHERE day > ? AND quest_id IN {mine} ORDER BY day", (today, uid)).fetchall():
        db.execute("DELETE FROM completions WHERE quest_id = ? AND day = ?", (c["quest_id"], c["day"]))
        if db.execute("INSERT OR IGNORE INTO completions (quest_id, day, bonus_xp, bonus_gold, caught_up) VALUES (?, ?, ?, ?, ?)",
                      (c["quest_id"], today, c["bonus_xp"], c["bonus_gold"], c["caught_up"])).rowcount:
            ticked.add(c["quest_id"])
    tapped, attacks = set(), {}
    for r in db.execute(f"SELECT * FROM habit_taps WHERE day > ? AND quest_id IN {mine}", (today, uid)).fetchall():
        q = db.execute("SELECT * FROM quests WHERE id = ?", (r["quest_id"],)).fetchone()
        before = bad_habit_attacks(db, q, today) if closed and q["bad"] else 0
        if r["taps"] and not habit_taps(db, r["quest_id"], today):
            tapped.add(r["quest_id"])
        db.execute("DELETE FROM habit_taps WHERE quest_id = ? AND day = ?", (r["quest_id"], r["day"]))
        db.execute("INSERT INTO habit_taps (quest_id, day, taps) VALUES (?, ?, ?)"
                   " ON CONFLICT(quest_id, day) DO UPDATE SET taps = taps + excluded.taps", (r["quest_id"], today, r["taps"]))
        if closed and q["bad"]:
            attacks[q["id"]] = attacks.get(q["id"], 0) + bad_habit_attacks(db, q, today) - before
        if r["taps"]:   # a habit's plan is done by the tap
            ticked |= {q["id"] for q in db.execute("SELECT id FROM quests WHERE habit_id = ?", (r["quest_id"],))}
    ticked |= {q["id"] for q in db.execute("SELECT id FROM quests WHERE user_id = ? AND done_day > ?", (uid, today))}
    db.execute(f"UPDATE checklist SET done_day = ? WHERE done_day > ? AND quest_id IN {mine}", (today, today, uid))
    # A start day of its own that the player chose stays: only the one that came from the wrong day goes along
    db.execute("UPDATE quests SET start_day = ? WHERE user_id = ? AND created_day > ? AND start_day = created_day", (today, uid, today))
    for table, column, latest in (("quests", "created_day", today), ("quests", "done_day", today), ("quests", "working", today),
                                  ("quests", "deleted_from", tomorrow), ("quests", "trashed", tomorrow),
                                  ("ideas", "created_day", today), ("ideas", "gone", tomorrow), ("ideas", "trashed", tomorrow)):
        db.execute(f"UPDATE {table} SET {column} = ? WHERE user_id = ? AND {column} > ?", (latest, uid, latest))
    if not closed:
        return
    b = battle_of(db, uid, today)
    streaks = {a.get("quest_id"): a.get("streak", 0) for a in read_plan(b)["attacks"]} if b else {}
    for quest_id in sorted(ticked):
        q = db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()
        if q["kind"] == "daily" and not q["habit_id"] and quest_id in streaks:   # the settlement of today had broken its streak
            days = q["streak"] + 1 + streaks[quest_id]
            db.execute("UPDATE quests SET streak = ?, best_streak = max(best_streak, ?) WHERE id = ?", (days, days, quest_id))
        resettle_day(db, uid, today, quest_id)
    for quest_id in sorted(tapped):
        late_habit_streak(db, uid, db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone(), today, tomorrow)
        resettle_day(db, uid, today)
    for quest_id, more in sorted(attacks.items()):   # a bad habit's taps attack tonight, like a late tap (day.late_habit_tap)
        if more > 0:
            add_late_attacks(db, uid, today, db.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone(), more)


# ---------------------------------------------------------------------------
# What else bears a date
# ---------------------------------------------------------------------------
def tidy_ahead(db, uid, now, today, until):
    """Nothing may lie on a day that is still to come. What only the mornings of those days brought (day.next_morning)
    goes and comes again on its real day. What the player did with the wrong clock counts for today, like the ticks."""
    time = now.isoformat(timespec="minutes")
    late = {r["key"] for r in db.execute("SELECT key FROM events WHERE user_id = ? AND time > ?", (uid, time))}
    # The pet's wish: a real game knows today's and, once the day is closed, tomorrow's (wishes.drop_odd_wishes)
    db.execute("DELETE FROM wishes WHERE day > ? AND quest_id IN (SELECT id FROM quests WHERE user_id = ?)", (day_plus(until, 1), uid))
    # A New Year's resolution that began on one of those mornings begins on its real day. One that was decided there goes
    # on: broken by a battle that never was, or over before its last day came. A won one stays won: its find is paid.
    resolution = "calendar SET data = json_remove(data, '$.result', '$.broken') WHERE user_id = ? AND key = 'resolution'"
    db.execute("DELETE FROM calendar WHERE user_id = ? AND key = 'resolution' AND day > ?", (uid, today))
    db.execute(f"UPDATE {resolution} AND json_extract(data, '$.broken') > ?", (uid, today))
    if "event.cal.resolution_paused" in late:
        db.execute(f"UPDATE {resolution} AND json_extract(data, '$.result') = 'lost' AND json_extract(data, '$.broken') IS NULL"
                   " AND until >= ?", (uid, today))   # this year's: an older one that ran out was decided for real
    # Who turned up on one of those mornings never came: the next one comes on a real morning. An answer given with the
    # wrong clock counts for today, and its effect runs as long as it would have.
    db.execute("DELETE FROM encounters WHERE user_id = ? AND day > ? AND answered IS NULL", (uid, today))
    db.execute("UPDATE encounters SET until = CASE WHEN until > '' THEN date(until, (julianday(?) - julianday(answered)) || ' days')"
               " ELSE until END, day = min(day, ?), answered = ? WHERE user_id = ? AND answered > ?", (today, today, today, uid, today))
    for table, column in (("achievements", "day"), ("phases", "start"), ("player", "died_on"),
                          ("pet", "fed_on"), ("pet", "back_on"), ("pet", "lonely_since")):
        db.execute(f"UPDATE {table} SET {column} = ? WHERE user_id = ? AND {column} > ?", (today, uid, today))
    last = day_plus(today, PET_SAD_DAYS_MAX)   # sad about a death in a battle of one of those days, fought by hand
    db.execute("UPDATE pet SET sad_until = ? WHERE user_id = ? AND sad_until > ?", (last, uid, last))
    # The mood logbook has one entry a day: the newest of those days is today's, unless today has its own
    db.execute("INSERT OR IGNORE INTO moods (user_id, day, level) SELECT user_id, ?, level FROM moods WHERE user_id = ? AND day > ?"
               " ORDER BY day DESC LIMIT 1", (today, uid, today))
    db.execute("DELETE FROM moods WHERE user_id = ? AND day > ?", (uid, today))
    # The chronicle: what is taken back was never told, everything else happened now
    db.execute("DELETE FROM events WHERE user_id = ? AND time > ? AND key IN ('event.outage', 'event.outage_days',"
               " 'event.cal.resolution_start', 'event.cal.resolution_broken', 'event.cal.resolution_paused')", (uid, time))
    # … on today, also where an entry names its day (a battle fought by hand with the wrong clock: event.battle_over)
    db.execute("UPDATE events SET params = json_set(params, '$.day', ?) WHERE user_id = ? AND time > ?"
               " AND json_extract(params, '$.day') > ?", (today, uid, time, today))
    db.execute("UPDATE events SET time = ? WHERE user_id = ? AND time > ?", (time, uid, time))
