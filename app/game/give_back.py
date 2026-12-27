"""Outage days marked afterwards: what they cost is given back.

The server itself notices when it was off (outage.py), before anything is settled. But if it ran and only nobody could
reach it, the admin marks the days later, and until then some accounts' days are settled and their battles fought by the
server (battle.auto_battles). Such a battle keeps what it took ("took" in its state), and here the player gets it back.

Always on top of what they have now, never by turning something back: since then they went on playing. What such a
battle won (a boss, XP, a longer streak) stays. A battle fought by hand stays as it is, with its day: that player did
reach the server.
"""
import json
from datetime import datetime

from items import ITEMS
from .knobs import HP_MAX, PET_LONELY_DAYS, PROJECT_LATE_PER_DAY
from .core import add_gold, day_change_hour, day_plus, game_day, give_xp, player, read_plan, set_player, today_of, week_start
from .projects import deadline_day, overdue
from .habits import habit_taps
from .quests import missed_since
from .outage import can_mark, first_day, GAP, gaps_of, MARKED, move_deadlines, outage_days, outage_news, set_outage, tell_outage
from .day import habit_run, late_habit_streak, lengthen_old_run, resettle_day


# ---------------------------------------------------------------------------
# The admin marks days
# ---------------------------------------------------------------------------
def mark_days(db, uid, now, days):
    """Makes these days outage days for one account, as far as they are open to it (outage.can_mark). Returns the days that
    are new. All of them are marked before anything is given back, so a streak runs across all of them at once."""
    today, p = today_of(db, uid, now).isoformat(), player(db, uid)
    if not p:
        return []
    days = [day for day in sorted(set(days)) if can_mark(db, uid, day, today)]
    late = {day: late_projects(db, uid, day) for day in days if day <= p["settled_until"]}
    for day in days:
        set_outage(db, uid, day, MARKED)
    move_deadlines(db, uid)
    back = {}
    for day in late:   # the settled ones
        add_up(back, give_day(db, uid, now, day, late[day]))
    for day in days:   # the battle of the day before ended by itself on this day: nobody could fight it
        b = battle_of(db, uid, day_plus(day, -1))
        if b and b["deadline"][:10] == day:
            add_up(back, give_battle(db, uid, now, b))
    tell_outage(db, uid, now, days, back)
    return days


def give_day(db, uid, now, day, late):
    """A settled day becomes an outage day: its battle, the streaks it broke and the numbers it left."""
    b = battle_of(db, uid, day)
    db.execute("UPDATE days SET planned = 0, done = 0, pause = 1 WHERE user_id = ? AND day = ?", (uid, day))
    for project_id in late:
        db.execute("UPDATE quests SET late = max(0, late - ?) WHERE id = ?", (PROJECT_LATE_PER_DAY, project_id))
    forgive_milestones(db, uid, day)
    p = db.execute("SELECT * FROM pet WHERE user_id = ?", (uid,)).fetchone()
    if p and (p["lonely_since"] == day or 0 < p["alone"] < PET_LONELY_DAYS):   # it was not left alone
        db.execute("UPDATE pet SET alone = max(0, alone - 1), lonely_since = nullif(lonely_since, ?) WHERE user_id = ?", (day, uid))
    today = today_of(db, uid, now).isoformat()
    restore_habits(db, uid, day, today)
    if not b:
        return {}
    restore_quests(db, uid, day, today, read_plan(b))
    if b["status"] == "open":   # not one turn of it was fought (can_mark)
        back = {}
    else:
        back = give_battle(db, uid, now, b)
    # No battle that day, like on one the server noticed by itself: its attacks are no missed dates in the statistics
    db.execute("DELETE FROM battles WHERE user_id = ? AND day = ?", (uid, day))
    return back


def battle_of(db, uid, day):
    return db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()


def late_projects(db, uid, day):
    """The projects whose delay penalty grew on `day` (projects.settle_projects)."""
    return [p["id"] for p in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project' AND late > 0", (uid,)).fetchall()
            if overdue(db, p, day) and day > deadline_day(db, uid, p["due"])]


def forgive_milestones(db, uid, day):
    """A milestone or deadline missed on `day` was none. on_time only comes back if no other one was missed."""
    for r in db.execute("SELECT c.quest_id FROM project_checks c JOIN quests q ON q.id = c.quest_id"
                        " WHERE q.user_id = ? AND c.day = ? AND c.missing > 0", (uid, day)).fetchall():
        db.execute("DELETE FROM project_checks WHERE quest_id = ? AND day = ?", (r["quest_id"], day))
        db.execute("UPDATE quests SET on_time = 1 WHERE id = ? AND on_time = 0 AND NOT EXISTS"
                   " (SELECT 1 FROM project_checks WHERE quest_id = quests.id AND missing > 0)", (r["quest_id"],))


def restore_quests(db, uid, day, today, plan):
    """The streaks this day's settlement set to 0. How long they were stands in the battle's attacks."""
    for quest_id, old in {a.get("quest_id"): a.get("streak", 0) for a in plan["attacks"] if not a.get("caught_up")}.items():
        q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ?", (quest_id, uid)).fetchone()
        if not q or not old:
            continue
        if q["kind"] == "daily" and not q["habit_id"]:
            if db.execute("SELECT 1 FROM completions WHERE quest_id = ? AND day = ? AND caught_up = 0", (q["id"], day)).fetchone():
                continue   # the app's waiting tick for this day came in first and brought the streak back (day.check_late)
            missed = missed_since(db, uid, q, day, today)
            if missed is not None:   # it broke later anyway: only the run that ended there gets longer
                days = lengthen_old_run(db, uid, missed, q["id"], old)
                db.execute("UPDATE quests SET best_streak = MAX(best_streak, ?) WHERE id = ?", (days, q["id"]))
                continue
        elif q["kind"] != "habit" or q["bad"] or not q["week_goal"] or attacked_since(db, uid, q["id"], day):
            continue   # a weekly goal's weeks: gone if a later week was missed too
        days = q["streak"] + old
        db.execute("UPDATE quests SET streak = ?, best_streak = MAX(best_streak, ?) WHERE id = ?", (days, days, q["id"]))


def attacked_since(db, uid, quest_id, day):
    return any(a.get("quest_id") == quest_id for b in db.execute("SELECT * FROM battles WHERE user_id = ? AND day > ?", (uid, day))
               for a in read_plan(b)["attacks"])


def restore_habits(db, uid, day, today):
    """A good habit that wasn't tapped on `day`: the run before it goes on. It is stored nowhere, so it is counted."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit' AND bad = 0 AND week_goal IS NULL"
                        " AND created_day < ? AND deleted_from IS NULL", (uid, day)).fetchall():
        since, kept, before = habit_run(db, uid, q, day, today)
        if kept and before and q["streak"] == since and not habit_taps(db, q["id"], day):
            db.execute("UPDATE quests SET streak = ?, best_streak = MAX(best_streak, ?) WHERE id = ?",
                       (since + before, since + before, q["id"]))


# ---------------------------------------------------------------------------
# What a battle took
# ---------------------------------------------------------------------------
def give_battle(db, uid, now, b):
    """Gives back what an auto battle took, once. Returns the numbers for the window."""
    st = json.loads(b["state"])
    took = st.get("took")
    if b["status"] != "done" or not took or st.get("given"):
        return {}
    db.execute("UPDATE battles SET state = ? WHERE user_id = ? AND day = ?", (json.dumps(st | {"given": True}), uid, b["day"]))
    if st.get("result") == "death":
        forget_death(db, uid, b["day"])
    p = player(db, uid)
    values = {"hp": min(HP_MAX, p["hp"] + took.get("hp", 0))}
    if took.get("streak"):   # what was built up since then counts on top
        values["streak"] = p["streak"] + took["streak"]
        values["best_streak"] = max(p["best_streak"], values["streak"])
    set_player(db, uid, **values)
    if took.get("gold"):
        add_gold(db, uid, took["gold"])
    if took.get("xp"):   # no find for a level the hero had before (give_xp), and the pet lost none
        give_xp(db, uid, now, took["xp"], [], pet_too=False)
    for item in took.get("items", []):
        db.execute("INSERT INTO inventory (user_id, item, durability, equipped) VALUES (?, ?, ?, ?)",
                   (uid, item["item"], item["durability"], int(bool(item.get("worn")) and place_is_free(db, uid, item["item"]))))
    for piece, wear in took.get("wear", {}).items():
        db.execute("UPDATE inventory SET durability = durability + ? WHERE id = ? AND user_id = ?", (wear, int(piece), uid))
    if took.get("sad"):   # its sadness about this death, not about a later one
        db.execute("UPDATE pet SET sad_until = NULL WHERE user_id = ? AND sad_until = ?", (uid, took["sad"]))
    # A New Year's resolution this battle broke goes on, while it is still open
    db.execute("UPDATE calendar SET data = json_remove(data, '$.broken') WHERE user_id = ? AND key = 'resolution'"
               " AND json_extract(data, '$.broken') = ? AND json_extract(data, '$.result') IS NULL", (uid, b["day"]))
    # HP and levels as they really came back: never more than full HP (a level that is back heals, too), and lost XP may
    # end inside the same level
    hero = player(db, uid)
    real = {"hp": hero["hp"] - p["hp"], "levels": hero["level"] - p["level"]}
    return {k: n for k, n in (took | real).items() if k in ("xp", "levels", "gold", "hp", "streak") and n} | {
        "items": [i["item"] for i in took.get("items", [])]}


def place_is_free(db, uid, key):
    """Nothing else is worn where this item was: then it goes back on, otherwise into the bag. (One joker, one piece per
    slot, see core.equip.)"""
    place = lambda key: ITEMS[key].get("slot") or ITEMS[key].get("effect")
    return place(key) not in {place(r["item"]) for r in db.execute("SELECT item FROM inventory WHERE user_id = ? AND equipped = 1", (uid,))}


def forget_death(db, uid, battle_day):
    """The chronicle keeps this death as one that doesn't count: no grave, no new life in the statistics, and the old
    veteran doesn't bring its gold a second time."""
    db.execute("UPDATE events SET key = 'event.died_back' WHERE user_id = ? AND key = 'event.died'"
               " AND json_extract(params, '$.day') = ?", (uid, battle_day))
    last = db.execute("SELECT max(time) FROM events WHERE user_id = ? AND key = 'event.died'", (uid,)).fetchone()[0]
    set_player(db, uid, died_on=last and game_day(datetime.fromisoformat(last), day_change_hour(db, uid)).isoformat())


def add_up(total, more):
    for key, n in more.items():
        total[key] = total.get(key, [] if key == "items" else 0) + n


# ---------------------------------------------------------------------------
# The clock had jumped ahead and is right again
# ---------------------------------------------------------------------------
def undo_jump(db, uid, now, start):
    """The gap that began at `start` (Unix time) was none (outages.clock_went_back). Its outage days go again, and
    everything that is settled already although it is still to come opens again: otherwise every day would count
    as closed until the calendar has caught up."""
    p, today, closed = player(db, uid), today_of(db, uid, now).isoformat(), False
    if not p:
        return
    from_day = first_day(db, uid, start)
    real = set(outage_days(gaps_of(db, uid), day_change_hour(db, uid), from_day))
    gone = [r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = ? AND day >= ?", (uid, GAP, from_day))
            if r["day"] not in real]
    for day in gone:
        db.execute("DELETE FROM pauses WHERE user_id = ? AND day = ? AND spontaneous = 0", (uid, day))
        db.execute("UPDATE pauses SET outage = 0 WHERE user_id = ? AND day = ?", (uid, day))
        db.execute("UPDATE bosses SET end_day = date(end_day, '-1 day') WHERE user_id = ? AND status = 'active' AND end_day > ?", (uid, day))
    for b in db.execute("SELECT * FROM battles WHERE user_id = ? AND day > ?", (uid, today)).fetchall():
        give_battle(db, uid, now, b)
        if b["status"] == "open":
            db.execute("DELETE FROM battles WHERE user_id = ? AND day = ?", (uid, b["day"]))
    if p["settled_until"] >= today:
        # Today stays closed if it was: by hand, or by the jump. Its battle is there to be fought.
        closed = today not in gone and db.execute("SELECT 1 FROM days WHERE user_id = ? AND day = ?", (uid, today)).fetchone()
        until = today if closed else day_plus(today, -1)
        unsettle_streaks(db, uid, until)
        db.execute("DELETE FROM days WHERE user_id = ? AND day > ?", (uid, until))
        db.execute("DELETE FROM catch_ups WHERE day > ? AND quest_id IN (SELECT id FROM quests WHERE user_id = ?)", (until, uid))
        set_player(db, uid, settled_until=until)
    back_to_today(db, uid, today, bool(closed))
    # A boss that came in those days starts now, with all its days
    db.execute("UPDATE bosses SET end_day = date(?, (julianday(end_day) - julianday(start_day)) || ' days'), start_day = ?"
               " WHERE user_id = ? AND status = 'active' AND start_day > ?", (today, today, uid, today))
    db.execute("DELETE FROM events WHERE user_id = ? AND key IN ('event.outage', 'event.outage_days') AND time > ?", (uid, now.isoformat()))
    news = outage_news(db, uid)
    if news:
        left = [day for day in news["days"] if day not in gone]
        set_player(db, uid, outage_news=json.dumps(news | {"days": left}) if left else None)


def unsettle_streaks(db, uid, until):
    """The days after `until` that the jump settled as outage days (day.settle_outage_day) will be settled once more:
    without this, a daily done today would get today's streak day twice."""
    for r in db.execute("SELECT day FROM days WHERE user_id = ? AND day > ? AND pause = 1", (uid, until)).fetchall():
        db.execute("UPDATE quests SET streak = max(0, streak - 1) WHERE user_id = ? AND kind = 'daily' AND habit_id IS NULL"
                   " AND id IN (SELECT quest_id FROM completions WHERE day = ? AND caught_up = 0)", (uid, r["day"]))
        db.execute("UPDATE quests SET streak = max(0, streak - 1) WHERE user_id = ? AND kind = 'habit' AND bad = 0 AND week_goal IS NULL"
                   " AND id IN (SELECT quest_id FROM habit_taps WHERE day = ? AND taps > 0)", (uid, r["day"]))
    # A week the jump ended goes on: its goal can still be reached, and a bad habit's week isn't kept yet
    db.execute("UPDATE quests SET goal_week = NULL, streak = max(0, streak - bad) WHERE user_id = ? AND kind = 'habit' AND goal_week >= ?",
               (uid, week_start(db, uid, day_plus(until, 1))))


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
    tapped = set()
    for r in db.execute(f"SELECT * FROM habit_taps WHERE day > ? AND quest_id IN {mine}", (today, uid)).fetchall():
        if r["taps"] and not habit_taps(db, r["quest_id"], today):
            tapped.add(r["quest_id"])
        db.execute("DELETE FROM habit_taps WHERE quest_id = ? AND day = ?", (r["quest_id"], r["day"]))
        db.execute("INSERT INTO habit_taps (quest_id, day, taps) VALUES (?, ?, ?)"
                   " ON CONFLICT(quest_id, day) DO UPDATE SET taps = taps + excluded.taps", (r["quest_id"], today, r["taps"]))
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
