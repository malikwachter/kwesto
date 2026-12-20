"""Achievements (badges, no reward): counting what a player did, granting steps,
and the news of badges the player wasn't shown yet.
"""
from collections import Counter
from datetime import date

from items import ACHIEVEMENTS, BOSSES, ITEMS, achievement_step_ok

from .knobs import (BADGE_NEWS_MAX, BIG_PROJECT_MIN_ACTIVE_DAYS, BIG_PROJECT_TASKS_PER_DAY,
                    CRIT_MIN_ACTIVE_DAYS, FULL_GEAR, ON_TIME_MIN_TASKS, PERFECT_WEEK_MIN_DAYS,
                    WEEK_GOALS_MIN_GOAL)
from .core import day_plus, event, info, pet, player, set_player, today_of, week_of
from .projects import active_days, finished_tasks


# ---------------------------------------------------------------------------
# Achievements (badges, no reward)
# ---------------------------------------------------------------------------
def achievement_counts(db, uid, day):
    """What each badge in ACHIEVEMENTS counts, up to the settled game day `day`. All of it comes from
    data the game keeps anyway, so a game from before this feature gets the badges it already earned
    at its next day change. Only the on-time badges need the new column on_time: they count from then on."""
    p = player(db, uid)
    finished = finished_projects(db, uid, day)   # read once: four badges look at them
    judged = on_time_list(db, finished)
    pt = pet(db, uid)
    hatched = pt or db.execute("SELECT 1 FROM events WHERE user_id = ? AND key = 'event.pet_hatched'",
                                         (uid,)).fetchone()
    bosses = db.execute("SELECT count(*) FROM bosses WHERE user_id = ? AND status = 'defeated'", (uid,)).fetchone()[0]
    return {
        "bosses": bosses,
        "streak": p["best_streak"],
        "level": p["best_level"],
        "on_time": sum(judged),
        "first_pet": 1 if hatched else 0,
        "first_project": len(finished),
        "on_time_row": longest_run(judged),
        "keep_going": db.execute("SELECT max(best_streak) FROM quests WHERE user_id = ? AND kind = 'daily'"
                                 " AND project_id IS NOT NULL", (uid,)).fetchone()[0] or 0,
        # Good habits only: a bad habit's limit counts weeks too, and one never tapped would earn it for nothing.
        "week_goals": db.execute("SELECT max(best_streak) FROM quests WHERE user_id = ? AND kind = 'habit'"
                                 " AND bad = 0 AND week_goal >= ?", (uid, WEEK_GOALS_MIN_GOAL)).fetchone()[0] or 0,
        "unbreakable": days_without_death(db, uid, p, day),
        "companion": pt["level"] if pt else 0,   # a pet can't be lost and its level never sinks
        "collector": len(found_items(db, uid)),
        "travellers": db.execute("SELECT count(DISTINCT key) FROM encounters WHERE user_id = ? AND day <= ?",
                                 (uid, day)).fetchone()[0],
        "monsters": min(db.execute("SELECT count(*) FROM bosses WHERE user_id = ? AND key = ? AND status = 'defeated'",
                                   (uid, key)).fetchone()[0] for key in BOSSES),
        "big_project": max((big_project_tasks(db, p) for p in finished), default=0),
        "perfect_week": perfect_weeks(db, uid, day),
        "anniversary": full_years(first_day(db, uid), day),
        "first_win": bosses,
        "rewarded": count_events(db, uid, "event.reward_bought"),
        "namer": 1 if pt and pt["name"] else 0,
        "fully_equipped": 1 if set(FULL_GEAR) <= equipped_slots(db, uid) else 0,
        "saver": p["gold"],
        "comeback": p["streak"] if last_death(db, uid, p) else 0,   # death sets the streak to 0: all of it is after
        "wheel_of_year": db.execute("SELECT count(DISTINCT json_extract(params, '$.festival')) FROM events"
                                    " WHERE user_id = ? AND key = 'event.cal.festival'", (uid,)).fetchone()[0],
        "good_intentions": count_events(db, uid, "event.cal.resolution_won"),
        "identity_crisis": count_events(db, uid, "event.pet_renamed", "json_extract(params, '$.old') IS NOT NULL"),
        "regular": most_bought_reward(db, uid),
        "back_from_holiday": holiday_return(db, uid, day),
        "final_whistle": sum(1 for p in finished if p["done_day"] == p["due"] and big_enough(db, p)),
        "weekend_warrior": full_weekends(db, uid, day),
        "pet_birthday": full_years(hatch_day(db, uid), day),
        # Only quests of their own: a project's tasks would count twice (as tasks and as the project).
        "archivist": db.execute("SELECT count(*) FROM quests WHERE user_id = ? AND kind IN ('todo', 'project')"
                                " AND project_id IS NULL AND done_day <= ?", (uid, day)).fetchone()[0],
    }


def count_events(db, uid, key, where="1", *values):
    """How many chronicle entries of this kind there are. `where`: an extra condition, fixed SQL from
    this file only, with ? for `values` (never a value written into the SQL text)."""
    return db.execute(f"SELECT count(*) FROM events WHERE user_id = ? AND key = ? AND {where}",
                      (uid, key, *values)).fetchone()[0]


def most_bought_reward(db, uid):
    """How often the most bought own reward was bought. "The same" = the same title (the chronicle
    keeps titles, not ids)."""
    row = db.execute("SELECT count(*) FROM events WHERE user_id = ? AND key = 'event.reward_bought'"
                     " GROUP BY json_extract(params, '$.title') ORDER BY 1 DESC LIMIT 1", (uid,)).fetchone()
    return row[0] if row else 0


def equipped_slots(db, uid):
    """The slots something is worn in right now, e.g. {"weapon", "body"}."""
    rows = db.execute("SELECT item FROM inventory WHERE user_id = ? AND equipped = 1", (uid,)).fetchall()
    return {ITEMS[r["item"]].get("slot") for r in rows if r["item"] in ITEMS}


def hatch_day(db, uid):
    """The day the pet hatched (from the chronicle), or None."""
    row = db.execute("SELECT min(time) FROM events WHERE user_id = ? AND key = 'event.pet_hatched'", (uid,)).fetchone()
    return row[0][:10] if row[0] else None


def fulfilled(d):
    """A settled day (row of `days`) with something due, all of it done."""
    return not d["pause"] and 0 < d["planned"] <= d["done"]


def holiday_return(db, uid, day):
    """"Back from holiday": the longest run of pause days after which the first day with something due
    was fully done. Days with nothing due in between are neutral; a day not fully done ends the run."""
    best = run = 0
    for d in db.execute("SELECT * FROM days WHERE user_id = ? AND day <= ? ORDER BY day", (uid, day)).fetchall():
        if d["pause"]:
            run += 1
        elif d["planned"] > 0:
            if fulfilled(d):
                best = max(best, run)
            run = 0
    return best


def full_weekends(db, uid, day):
    """Weekends with Saturday and Sunday both fully done."""
    good = {d["day"] for d in db.execute("SELECT * FROM days WHERE user_id = ? AND day <= ?", (uid, day)) if fulfilled(d)}
    return sum(1 for d in good if date.fromisoformat(d).weekday() == 5 and day_plus(d, 1) in good)


def first_day(db, uid):
    """The first settled game day: the start of the game. It is in every backup, so it survives a move."""
    return db.execute("SELECT min(day) FROM days WHERE user_id = ?", (uid,)).fetchone()[0]


def full_years(start, day):
    """Whole years from `start` to `day` (texts YYYY-MM-DD); 0 without a start. A 29 February start
    has its anniversary on 1 March in other years: the tuple comparison handles that."""
    if not start:
        return 0
    a, b = date.fromisoformat(start), date.fromisoformat(day)
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def days_without_death(db, uid, p, day):
    """Settled game days since the last death, pause days left out (a pause protects you, so it must
    not count). Never died: every day counts."""
    since = last_death(db, uid, p) or ""
    return db.execute("SELECT count(*) FROM days WHERE user_id = ? AND pause = 0 AND day > ? AND day <= ?",
                      (uid, since, day)).fetchone()[0]


def last_death(db, uid, p):
    """The day of the last death, or None: died_on, for old games the last "died" chronicle entry."""
    if p["died_on"]:
        return p["died_on"]
    row = db.execute("SELECT max(time) FROM events WHERE user_id = ? AND key = 'event.died'", (uid,)).fetchone()
    return row[0][:10] if row[0] else None   # the real date of the entry: close enough for old games


def found_items(db, uid):
    """Items found as loot (drops), each kind once. The logbook doesn't tell finds from purchases, the
    chronicle does: "found" is written only by drop(). Start kit, shop and the dev tools don't count."""
    rows = db.execute("SELECT DISTINCT json_extract(params, '$.item') FROM events"
                      " WHERE user_id = ? AND key = 'event.found'", (uid,)).fetchall()
    return {r[0] for r in rows if r[0] in ITEMS}


def big_project_tasks(db, p):
    """Done tasks of a finished project for the "big project" badge: at least BIG_PROJECT_MIN_ACTIVE_DAYS
    active days, and per day at most BIG_PROJECT_TASKS_PER_DAY count (300 tasks need 60 working days)."""
    tasks = finished_tasks(db, p)
    if active_days(tasks) < BIG_PROJECT_MIN_ACTIVE_DAYS:
        return 0
    per_day = Counter(t["done_day"] for t in tasks)
    return sum(min(n, BIG_PROJECT_TASKS_PER_DAY) for n in per_day.values())


def perfect_weeks(db, uid, day):
    """Finished game weeks (the player's own week start) in which every day with something due was fully
    done. Pause days and days with nothing due are neutral, but at least PERFECT_WEEK_MIN_DAYS days must
    have had something due: an empty week is no achievement."""
    weeks = {}   # week start -> [days with something due, all of them done?]
    start = end = ""
    for d in db.execute("SELECT * FROM days WHERE user_id = ? AND day <= ? ORDER BY day", (uid, day)).fetchall():
        if d["pause"] or d["planned"] <= 0:
            continue
        if d["day"] > end:   # a new week: look it up only then (sorted days, years of them)
            start, end = week_of(db, uid, d["day"])
        if end > day:   # the week isn't over yet
            continue
        w = weeks.setdefault(start, [0, True])
        w[0] += 1
        w[1] = w[1] and d["done"] >= d["planned"]
    return sum(1 for n, perfect in weeks.values() if perfect and n >= PERFECT_WEEK_MIN_DAYS)


def finished_projects(db, uid, day):
    """Projects finished up to `day`, oldest first. One deleted later still counts: it was finished."""
    return db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project' AND done_day <= ?"
                      " AND (deleted_from IS NULL OR deleted_from > done_day) ORDER BY done_day, id",
                      (uid, day)).fetchall()


def on_time_list(db, finished):
    """For every finished project (finished_projects) that counts for the on-time badges, oldest first: was it on time?
    Counts = has a deadline, was made after this feature (on_time not empty) and is big enough
    (ON_TIME_MIN_TASKS, CRIT_MIN_ACTIVE_DAYS). On time = no milestone missed, no delay penalty
    (overdue day or late extension), finished by the deadline. An hourglass move stays on time: it is a find."""
    judged = []
    for p in finished:
        if p["on_time"] is None or not p["due"] or not big_enough(db, p):
            continue
        judged.append(bool(p["on_time"]) and not p["late"] and p["done_day"] <= p["due"])
    return judged


def big_enough(db, p):
    """A finished project big enough for a deadline badge: ON_TIME_MIN_TASKS done tasks on at least
    CRIT_MIN_ACTIVE_DAYS days. Otherwise a one-task project due today would earn it in a minute."""
    tasks = finished_tasks(db, p)
    return len(tasks) >= ON_TIME_MIN_TASKS and active_days(tasks) >= CRIT_MIN_ACTIVE_DAYS


def longest_run(values):
    """The most True in a row: [True, True, False, True] -> 2."""
    best = run = 0
    for v in values:
        run = run + 1 if v else 0
        best = max(best, run)
    return best


def check_achievements(db, uid, now, day, messages=None):
    """Gives every badge whose count is reached and that the player doesn't have yet. Called at the
    day change and at the end of a battle, so it only sees settled days. A badge is never taken back."""
    have = {(r["key"], r["step"]) for r in db.execute("SELECT key, step FROM achievements WHERE user_id = ?", (uid,))}
    counts = achievement_counts(db, uid, day)
    for key, steps in ACHIEVEMENTS.items():
        n = counts.get(key, 0)   # missing: a badge given the moment it happens (give_badge), not counted here
        for step in steps or range(1, n + 1):   # None: every whole number up to the count (anniversary)
            if n >= step and (key, step) not in have:
                grant(db, uid, now, key, step, day, messages)


def grant(db, uid, now, key, step, day, messages=None):
    """Stores one badge and writes it into the chronicle (and the battle, if `messages` is given)."""
    db.execute("INSERT INTO achievements (user_id, key, step, day) VALUES (?, ?, ?, ?)", (uid, key, step, day))
    event(db, uid, now, "event.achievement", badge=key, step=step)   # not key=: event() has its own
    if messages is not None:
        messages.append(info("battle.achievement", badge=key, step=step))


def give_badge(db, uid, now, key, messages=None):
    """A single badge right when it happens (in battle, when saving a setting), if not had yet.
    For things no table remembers, so the day change could not find them later."""
    step = ACHIEVEMENTS[key][0]
    if not db.execute("SELECT 1 FROM achievements WHERE user_id = ? AND key = ? AND step = ?", (uid, key, step)).fetchone():
        grant(db, uid, now, key, step, today_of(db, uid, now).isoformat(), messages)


def achievement_tier(key, step):
    """The seal color of a badge: 0-5 = bronze, silver, gold, ruby, sapphire, amethyst, 6 = emerald
    (a single badge). Counted, not looked up: an older "all items" step from a backup is not in the
    list any more, but still lies above the steps before it."""
    steps = ACHIEVEMENTS[key]
    if steps is None:
        return min(step, 6) - 1   # anniversary: year n has color n, from year 6 on amethyst
    if len(steps) == 1:
        return 6
    return max(0, sum(s <= step for s in steps) - 1)


def achievement_list(db, uid):
    """The player's badges for the profile: one entry per badge with its highest step, and how many
    badges there are in all. Nothing about badges not earned yet, not even their names: finding
    them is the fun, so the profile only shows "12/35"."""
    best = {}
    for r in db.execute("SELECT key, step, day FROM achievements WHERE user_id = ? ORDER BY step", (uid,)):
        if achievement_step_ok(r["key"], r["step"]):
            best[r["key"]] = r   # ordered by step: the highest comes last
    earned = []
    for key, steps in ACHIEVEMENTS.items():   # always in the same order, like a collection book
        if key in best:
            step = best[key]["step"]
            following = [s for s in steps if s > step] if steps else [step + 1]
            earned.append({"key": key, "step": step, "day": best[key]["day"],
                           "tier": achievement_tier(key, step), "next": following[0] if following else None})
    return {"earned": earned, "total": len(ACHIEVEMENTS)}


def badge_news(db, uid):
    """Badges the player has not been shown yet, or None. The page shows them as toasts, the Android
    app as a notification (whoever comes first), then they say so (badges_seen). Needed because many
    badges come at the day change: in no battle, often while nobody looks.
    The marker player.badges_seen is a count of rows, oldest first: rows are never taken back (dev
    mode's reset deletes the player with them, so the marker starts at 0 again). Capped all the same."""
    rows = db.execute("SELECT key, step, day FROM achievements WHERE user_id = ? ORDER BY rowid", (uid,)).fetchall()
    seen = min(player(db, uid)["badges_seen"], len(rows))
    new = [r for r in rows[seen:] if achievement_step_ok(r["key"], r["step"])]
    if not new:
        return None
    return {"steps": len(rows), "count": len(new),   # steps: send it back to badges_seen
            "new": [{"key": r["key"], "step": r["step"], "day": r["day"], "tier": achievement_tier(r["key"], r["step"])}
                    for r in reversed(new[-BADGE_NEWS_MAX:])]}   # newest first


def badges_seen(db, uid, steps=None):
    """The player was shown the badges up to `steps` (badge_news' "steps"; None = all there are).
    Never more than there are: a badge earned meanwhile stays news."""
    have = db.execute("SELECT count(*) FROM achievements WHERE user_id = ?", (uid,)).fetchone()[0]
    seen = min(player(db, uid)["badges_seen"], have)
    if steps is None or type(steps) is not int:
        steps = have
    set_player(db, uid, badges_seen=max(seen, min(steps, have)))


def check_style(db, uid, now, own_css_on):
    """"Stylish": own CSS saved and switched on. Checked when the settings are saved, because a
    setting is no game day: waiting for the day change would feel broken."""
    if own_css_on:
        give_badge(db, uid, now, "stylish")
        db.commit()


# "Undecided" (secret) counts in memory only: uid -> (game day, quest id, unchecks so far). The badge
# brings nothing, so a restart that forgets the count does no harm, and the database needs nothing.
UNCHECKS = {}


def note_uncheck(db, uid, now, today, quest_id, done):
    """Counts how often one quest is unchecked on one day; checking it again after the 5th earns the badge."""
    day, qid, n = UNCHECKS.get(uid, (None, None, 0))
    if (day, qid) != (today, quest_id):
        n = 0
    if not done:
        UNCHECKS[uid] = (today, quest_id, n + 1)
    elif n >= ACHIEVEMENTS["undecided"][0]:
        give_badge(db, uid, now, "undecided")
