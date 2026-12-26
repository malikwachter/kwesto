"""Quests: checking input, creating, editing, checking off, moving and deleting them, and checklists.
What a habit's tap does is in habits.py.
"""
import json
import unicodedata
from datetime import date, timedelta

import rhythm

from .knobs import (CATCH_UP_PAY, CHECKLIST_MAX_ITEMS, CHECKLIST_TEXT_MAX, ENC_BOUNTY, ID_MAX, NOTE_MAX, PROJECT_NOTE_MAX,
                    QUEST_STREAK_BONUS, QUEST_STREAK_BONUS_MAX, QUICK_ADD_MAX, REMIND_BEFORE_HOURS, RHYTHM_MAX,
                    TITLE_MAX, WEEK_GOAL_MAX, WEEK_LIMIT_MAX)
from .core import (add_gold, call_next_boss, clean_int, clean_text, closed_by_hand, counts_on, day_change_hour, day_plus,
                   GameError, give_xp, is_pause, msg, next_week_start, own_quest, pay, pending_changes, planned, player,
                   refuse_if_paused_today, running_encounter, today_of, visible_only)
from .projects import clean_milestones, milestones_max, open_project, set_deadline, update_project
from .sections import clean_section
from .badges import note_uncheck
from .labels import copy_labels
from .habits import habit_taps, tap_habit
from .wishes import wish_ticked


# ---------------------------------------------------------------------------
# Quests
# ---------------------------------------------------------------------------
# Small checks shared by add_quest and edit_quest, so both accept exactly the same values.
# ---------------------------------------------------------------------------
# Checking input from outside. Everything a person (or Home Assistant) types or sends
# passes one of these before it is stored. The browser checks too, but a request can be
# made without the browser, so only the server's check really counts.
# ---------------------------------------------------------------------------


def clean_title(title):
    return clean_text(title, TITLE_MAX)


def clean_note(note, max_len=NOTE_MAX):
    """A quest's note, written in Markdown (shown by static/markdown.js). Unlike clean_text it keeps
    line breaks and spaces: an indented line in a code block needs them. A tab becomes four spaces,
    spaces at a line's end go, more than one empty line in a row becomes one. Empty = None (no note).
    max_len is only raised by the import, which cuts instead (see backup.fit)."""
    if note is None:
        return None
    if not isinstance(note, str):
        raise GameError("error.invalid_input")
    lines = []
    for line in unicodedata.normalize("NFC", note).splitlines():
        line = visible_only(line.replace("\t", "    ")).rstrip()
        if line or (lines and lines[-1]):
            lines.append(line)
    text = "\n".join(lines).strip()
    if len(text) > max_len:
        raise GameError("error.text_too_long", max=max_len)
    return text or None


def note_max(kind):
    return PROJECT_NOTE_MAX if kind == "project" else NOTE_MAX


def clean_weight(weight):
    return clean_int(weight, 1, 3, "error.bad_weight")


def clean_rhythm(rhythm_expr, first):
    """`first` is the first day the rhythm counts (the start, or tomorrow for an edit).
    An interval's next date may be chosen within one step from there: moving it further would
    be a hidden pause ("every 3 days, from next summer on")."""
    rhythm_expr = clean_text(rhythm_expr, RHYTHM_MAX, missing=None) or "* * *"
    try:
        every = rhythm.check(rhythm_expr)
    except rhythm.RhythmError as e:
        raise GameError(e.key, **e.params) from None
    if every and every[1] > date.fromisoformat(first) + timedelta(days=every[0] - 1):
        raise GameError("rhythm.every_too_late", days=every[0] - 1)
    return rhythm_expr


def clean_remind_time(value):
    """A daily's reminder time, "HH:MM" on the account's clock. Empty = None."""
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":" or not (value[:2] + value[3:]).isdigit():
        raise GameError("error.bad_remind_time")
    hour, minute = int(value[:2]), int(value[3:])
    if hour > 23 or minute > 59:
        raise GameError("error.bad_remind_time")
    return value


def start_after_time(db, uid, now, start, rhythm_expr, at):
    """(start, rhythm) of a new daily whose own time `at` is already over today: it counts from tomorrow.
    Made at 18:00 for 7:00 it could only be missed today. Only for a new daily: changing the time of one
    that counts already never moves it, or a late edit would be a way out of tonight's attack."""
    today = today_of(db, uid, now).isoformat()
    if start != today or at is None:
        return start, rhythm_expr
    change = day_change_hour(db, uid)
    # Minutes since the day change: 1:00 is the night at the end of this game day, not its early morning
    def minutes(hour, minute):
        return (hour - change) % 24 * 60 + minute
    if minutes(int(at[:2]), int(at[3:])) >= minutes(now.hour, now.minute):
        return start, rhythm_expr
    tomorrow = day_plus(today, 1)
    parts = rhythm_expr.split() if isinstance(rhythm_expr, str) else []
    if parts[:1] == ["every"] and parts[-1] == today:   # "every 3 days" counts from its first day
        rhythm_expr = " ".join([*parts[:-1], tomorrow])
    return tomorrow, rhythm_expr


def first_day_later(db, qid, today):
    """The first day a new daily is due, if that isn't today, else None (the page says "Saved for …")."""
    q = db.execute("SELECT kind, rhythm, start_day FROM quests WHERE id = ?", (qid,)).fetchone()
    if q["kind"] != "daily":
        return None
    days = rhythm.upcoming(q["rhythm"], date.fromisoformat(q["start_day"]), count=1)
    return days[0].isoformat() if days and days[0].isoformat() > today else None


def clean_remind_before(value):
    """How many hours before the evening hour of its due day a to-do or project reminds: one of
    REMIND_BEFORE_HOURS. Empty = None (no reminder). One number in hours: a day is simply 24."""
    if value in (None, ""):
        return None
    if isinstance(value, bool) or value not in REMIND_BEFORE_HOURS:
        raise GameError("error.bad_remind_before")
    return value


REMIND_COLUMNS = ("remind_time", "remind_on", "remind_before")   # a quest's own reminder settings (see clean_reminder)


def clean_reminder(kind, project_id, wanted):
    """The reminder columns a quest of this kind may have, from `wanted` (keys remind_time, remind_on,
    remind_before; a missing key is off). Reminders change nothing in the game, so they need no waiting
    like the weight: only the Android app reads them. A daily rings at a time (remind_on is the switch,
    the time stays when it is off), a to-do or project before its due day. A project's task has no due
    day of its own (the project reminds for its milestones), a habit is tapped whenever: neither has one."""
    at = clean_remind_time(wanted.get("remind_time")) if kind == "daily" else None
    before = clean_remind_before(wanted.get("remind_before")) if kind in ("todo", "project") and not project_id else None
    return {"remind_time": at, "remind_on": int(bool(wanted.get("remind_on")) and at is not None),
            "remind_before": before}


def add_quest(db, uid, now, title, kind, weight=2, rhythm_expr="* * *", due=None, source="app", start=None,
              checklist=None, bad=False, habit_id=None, week_goal=None, project_id=None, milestones=None,
              work_of=None, note=None, reminder=None, commit=True, catch_up=False, from_item=None, section_id=None):
    """Creates a quest. commit=False: the caller commits (add_quests, so a failure takes back every line). Every quest can carry a `note` (see clean_note), even a habit's plan. Dailies get a rhythm (see rhythm.py) and a date from which
    they count and cause damage when missed. Habits are good or bad (`bad`) and are tapped, not checked.
    With `habit_id` the daily becomes the firm plan of that habit (see plan_parent).
    With `work_of` it becomes the "keep working on" daily of that project (see work_parent).
    A good habit can get a `week_goal`; it starts with the next week (see clean_week_goal).
    A project holds to-dos (`project_id` on the to-do) and has an optional deadline (`due`).
    `reminder` is a dict with the reminder columns (see clean_reminder), None = no reminder.
    catch_up: a daily that comes back when missed (see catch_up_of).
    section_id: a task's section in its project (see clean_section).
    from_item: the id of a checklist item that becomes this to-do; it leaves its list in the same step (open_item)."""
    today = today_of(db, uid, now).isoformat()
    work_id = None
    if from_item is not None:
        if kind != "todo":
            raise GameError("error.invalid_input")
        from_item = open_item(db, uid, from_item)["id"]
    if habit_id is not None:
        parent = plan_parent(db, uid, today, habit_id)
        kind, title, weight, checklist = "daily", parent["title"], parent["weight"], None
        habit_id = parent["id"]
    elif work_of is not None:   # stored like a task (project_id), but as a daily
        parent = work_parent(db, uid, today, work_of)
        kind, title, weight, checklist, project_id = "daily", parent["title"], parent["weight"], None, None
        work_id = parent["id"]
    title, note = clean_title(title), clean_note(note, note_max("todo" if project_id is not None else kind))
    if kind not in ("daily", "todo", "habit", "project"):
        raise GameError("error.bad_kind")
    project = None
    if project_id is not None:   # a task of a project: a plain to-do without its own due date (no double punishment)
        project = open_project(db, uid, today, project_id, finished_ok=True)
        kind, due = "todo", None
        # Finished today? Open it again before the task exists, so exactly the bonus that was paid goes back.
        update_project(db, uid, now, project["id"], [], adding=True)
    if kind == "project":
        checklist = None   # the project's tasks are its steps
        if due and due < today:
            raise GameError("error.due_in_past")
    weight = clean_weight(weight)
    section_id = clean_section(db, uid, section_id, project["id"] if project else None)
    remind = clean_reminder(kind, project_id, reminder or {})
    if kind == "daily":
        start = start or today
        date.fromisoformat(start)   # checks the format
        if start < today:
            raise GameError("error.start_in_past")
        start, rhythm_expr = start_after_time(db, uid, now, start, rhythm_expr, remind["remind_time"])
        rhythm_expr = clean_rhythm(rhythm_expr, start)
        due = None
    else:
        rhythm_expr, start = "* * *", None
        if due and kind in ("todo", "project"):
            date.fromisoformat(due)
        else:
            due = None
    if kind == "habit":
        checklist = None   # a habit is one tap, a list of steps makes no sense there
    bad = kind == "habit" and bool(bad)
    goal = clean_week_goal(week_goal, bad) if kind == "habit" else None
    # The goal waits in `pending` like an edit: a week that has already begun never gets a goal.
    # A bad habit's limit too: free taps for a week that has already begun would be a way out of attacks.
    pending = json.dumps({"week_goal": goal, "week_from": next_week_start(db, uid, today)}) if goal else None
    cur = db.execute(
        "INSERT INTO quests (user_id, title, kind, weight, rhythm, start_day, due, created_day, source, bad, habit_id,"
        " pending, project_id, first_due, milestones, note, remind_time, remind_on, remind_before, on_time, catch_up, section_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (uid, title, kind, weight, rhythm_expr, start, due or None, today, source, int(bad), habit_id, pending,
         project["id"] if project else work_id, (due or None) if kind == "project" else None,
         min(clean_milestones(milestones), milestones_max(today, due)) if kind == "project" else 1, note,
         remind["remind_time"], remind["remind_on"], remind["remind_before"], 1 if kind == "project" else None,
         int(bool(catch_up) and kind == "daily" and habit_id is None and work_id is None), section_id))
    set_checklist(db, cur.lastrowid, checklist)
    if from_item is not None:   # its old quest never ticks itself this way, even if only ticked items are left
        db.execute("DELETE FROM checklist WHERE id = ?", (from_item,))
    if commit:
        db.commit()
    return cur.lastrowid


def add_quests(db, uid, now, lines, kind, **common):
    """"Several at once": one quest per line, [{title, weight}], all with the same `common` settings
    (rhythm, due, start, reminder, project …), each by the same rules as add_quest. Every line is checked
    before the first one is made, so a bad line creates nothing. The first add_quest checks the shared
    settings; they are the same for all, so if it passes, the others do too. Not for projects (they get
    their tasks from the course import) and not for a habit's plan or a "keep working on" daily (one each)."""
    if (not isinstance(lines, list) or not 1 <= len(lines) <= QUICK_ADD_MAX or kind == "project"
            or common.get("habit_id") is not None or common.get("work_of") is not None):
        raise GameError("error.invalid_input")
    if not all(isinstance(line, dict) for line in lines):
        raise GameError("error.invalid_input")
    checked = [(clean_title(line.get("title")), clean_weight(line.get("weight", 2))) for line in lines]
    # One commit at the end: if a later line fails after all, the request's rollback takes back every one
    ids = [add_quest(db, uid, now, title, kind, weight, commit=False, **common) for title, weight in checked]
    db.commit()
    return ids


def clean_week_goal(goal, bad=False):
    """A good habit's weekly goal: 1 to WEEK_GOAL_MAX days. A bad habit's weekly limit (same column
    `week_goal`, it was always empty for bad habits): 1 to WEEK_LIMIT_MAX taps. None for none (empty or 0)."""
    if goal in (None, "", 0, "0"):
        return None
    if bad:
        return clean_int(goal, 1, WEEK_LIMIT_MAX, "error.bad_week_limit")
    return clean_int(goal, 1, WEEK_GOAL_MAX, "error.bad_week_goal")


def plan_parent(db, uid, today, habit_id):
    """A daily can be the firm plan of a good habit ("read on Mon, Wed, Fri"). Checking it is a tap
    on the habit, so nothing is counted twice. Only one plan per habit: otherwise one tap would
    fulfil two dailies and fill the battle budget twice. A plan deleted on one of its days still counts today,
    so a new one has to wait until tomorrow (living_daily). Bad habits get no plan ("smoke on Mondays" makes no sense)."""
    p = own_quest(db, uid, habit_id, kind="habit", error="error.plan_parent")
    if p["bad"]:
        raise GameError("error.plan_parent")
    if living_daily(db, "habit_id", p["id"], today):
        raise GameError("error.plan_exists")
    return p


def living_daily(db, column, parent_id, today):
    """The habit's plan (column "habit_id") or the project's "keep working on" daily ("project_id") that counts today:
    the one in the list, or one deleted today if today was one of its days. None = there is room for a new one."""
    rows = db.execute(f"SELECT * FROM quests WHERE {column} = ? AND kind = 'daily' AND (deleted_from IS NULL OR deleted_from > ?)"
                      " ORDER BY deleted_from IS NOT NULL", (parent_id, today)).fetchall()   # the one in the list first
    return next((q for q in rows if q["deleted_from"] is None or scheduled_on(q, today)), None)


def work_parent(db, uid, today, project_id):
    """A daily "keep working on" a project ticks itself whenever a task or a checklist item of the
    project is ticked (see sync_work). Only one per project, for the same reason as a habit's plan:
    one tick would fulfil two dailies. One deleted on one of its days still counts today, so a new one waits until tomorrow."""
    p = open_project(db, uid, today, project_id)
    if living_daily(db, "project_id", p["id"], today):
        raise GameError("error.work_exists")
    return p


def is_work(q):
    """Is this the "keep working on" daily of a project? (A to-do with project_id is a task.)"""
    return q["kind"] == "daily" and q["project_id"] is not None


def with_parent(db, q):
    """A habit's plan has no title, weight or streak of its own: it shows and counts with its habit's.
    So renaming or reweighting the habit changes the plan too, and there is only one streak.
    A project's "keep working on" daily takes title and weight from its project, but keeps its own streak:
    a project has none."""
    if q["habit_id"]:
        h = db.execute("SELECT title, weight, streak, best_streak FROM quests WHERE id = ?", (q["habit_id"],))
    elif is_work(q):
        h = db.execute("SELECT title, weight FROM quests WHERE id = ?", (q["project_id"],))
    else:
        return q
    return {**dict(q), **dict(h.fetchone())}


def work_ended(db, q, day):
    """A "keep working on" daily ends with its project: from the day after the project was finished."""
    p = db.execute("SELECT done_day FROM quests WHERE id = ?", (q["project_id"],)).fetchone()
    return p["done_day"] is not None and p["done_day"] < day


def scheduled_on(quest, day):
    """Is the daily due on `day`? Only from its start date on, then according to its rhythm."""
    if (quest["start_day"] or quest["created_day"]) > day:
        return False
    return rhythm.matches(quest["rhythm"], date.fromisoformat(day))


def catch_up_of(db, q, day):
    """The missed game day this daily makes up for on `day`, or None. A daily with the option "catch up
    later if missed" comes back the day after a missed date and stays until it is done, let go or its next
    date replaces it. While it is open it counts like an overdue to-do: one attack every evening.
    Also true on the day it gets done (like an overdue to-do), so it is a hit then and can be unticked.
    Never for a habit's plan (the habit can be tapped any day) or a project's own daily (the project has dates)."""
    if q["kind"] != "daily" or q["habit_id"] or q["project_id"] or scheduled_on(q, day):
        return None
    row = db.execute("SELECT day, until FROM catch_ups WHERE quest_id = ? AND day < ? ORDER BY day DESC LIMIT 1",
                     (q["id"], day)).fetchone()
    if not row or (row["until"] and row["until"] <= day):
        return None
    # Done since then: caught up on another day, late from the offline app, or on a regular date after it
    if db.execute("SELECT 1 FROM completions WHERE quest_id = ? AND day >= ? AND day < ?",
                  (q["id"], row["day"], day)).fetchone():
        return None
    return row["day"]


def note_missed(db, uid, day):
    """At the day change: dailies with the option that were due on `day` and not done can be caught up from
    the next day on. On a pause day too: nothing was missed there, but the laundry still lies around.
    Not when the next day is a regular date (as planned for that day): that date takes its place anyway, and an
    every-day daily would collect a useless row for each missed day."""
    tomorrow = day_plus(day, 1)
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'daily' AND catch_up = 1", (uid,)).fetchall():
        if not q["habit_id"] and not q["project_id"] and counts_on(q, day) and scheduled_on(q, day) \
                and not scheduled_on(planned(q, tomorrow), tomorrow) and not is_done(db, q, day):
            db.execute("INSERT OR IGNORE INTO catch_ups (quest_id, day) VALUES (?, ?)", (q["id"], day))


def end_catch_up(db, uid, q, today):
    """The open catch-up quest goes at once, without an attack tonight. After "close day" tonight's battle is
    set up already, so there it goes from tomorrow on. False if there is none (or it is done)."""
    day = catch_up_of(db, q, today)
    if not day or is_done(db, q, today):
        return False
    until = day_plus(today, 1) if player(db, uid)["settled_until"] >= today else today
    db.execute("UPDATE catch_ups SET until = ? WHERE quest_id = ? AND day = ?", (until, q["id"], day))
    return True


def let_go(db, uid, now, quest_id):
    """The player gives up one catch-up quest: no pay, no attack tonight. The daily itself goes on.
    Unlike deleting it counts at once, on purpose: the missed day itself was paid for already."""
    q = own_quest(db, uid, quest_id)
    today = today_of(db, uid, now).isoformat()
    if player(db, uid)["settled_until"] >= today:   # locked like a tick: tonight's battle has its attack already
        raise GameError("error.day_closed", hour=day_change_hour(db, uid))
    if not end_catch_up(db, uid, q, today):
        raise GameError("error.no_catch_up")
    db.commit()


def set_working(db, uid, now, quest_id, on):
    """Marks an open to-do or task as "in progress", or takes the mark off. Only a note to yourself: it counts
    nowhere. If it were work, it would tick the project's "keep working on" daily for free (sync_work).
    Ticking the quest off or taking it out of the list ends it. Several at once are fine."""
    q = own_quest(db, uid, quest_id, kind="todo")
    if q["done_day"]:
        raise GameError("error.working_done")
    since = q["working"] or today_of(db, uid, now).isoformat()   # sent twice: the first day stays
    db.execute("UPDATE quests SET working = ? WHERE id = ?", (since if on else None, q["id"]))
    db.commit()


def is_done(db, quest, day):
    if quest["kind"] in ("todo", "project"):
        return quest["done_day"] is not None
    if quest["habit_id"]:   # a habit's plan is done as soon as the habit was tapped that day, either way
        return habit_taps(db, quest["habit_id"], day) > 0
    return db.execute("SELECT 1 FROM completions WHERE quest_id = ? AND day = ?",
                      (quest["id"], day)).fetchone() is not None


def missed_since(db, uid, quest, day, today):
    """The first due day after `day` on which the daily was missed, up to yesterday (pause days left out).
    None: done on all of them. Only then does a streak from before `day` still connect to the one it has now."""
    x = day_plus(day, 1)
    while x < today:
        if scheduled_on(quest, x) and not is_pause(db, uid, x) and not is_done(db, quest, x):
            return x
        x = day_plus(x, 1)
    return None


def check_quest(db, uid, now, quest_id, done=None, day=None):
    """Checks a quest off or takes the check mark back. done=True/False forces a state
    (for Home Assistant and the app's notification button, so calling it twice does no harm).
    day = the game day the caller means (a notification's day): refused once that day is over,
    so an old notification can't check off today's daily."""
    today = today_of(db, uid, now).isoformat()
    if day is not None and day != today:
        raise GameError("error.day_over")
    refuse_if_paused_today(db, uid, today)
    q = own_quest(db, uid, quest_id)
    if q["kind"] == "habit":
        raise GameError("error.habit_tap")   # habits are tapped (tap_habit), not checked off
    if q["kind"] == "project":
        raise GameError("error.project_check")   # a project is done when all its tasks are
    if is_work(q):
        raise GameError("error.work_auto")   # it ticks itself with the project's tasks (sync_work)
    if q["project_id"]:
        open_project(db, uid, today, q["project_id"], finished_ok=True)   # a settled project is locked
    was = is_done(db, q, today)
    target = (not was) if done is None else bool(done)
    messages = []
    if target == was:
        return messages
    if not target and q["kind"] != "daily" and q["done_day"] < today:
        # Final from the next day on, like the archive shows it. Unticking later took back that day's pay
        # (less on a pause day) and let an overdue to-do dodge every battle: ticked at night, unticked at dawn.
        raise GameError("error.day_over")
    bonus_xp = bonus_gold = 0
    late = catch_up_of(db, q, today)
    if q["kind"] == "daily":
        if player(db, uid)["settled_until"] >= today:
            raise GameError("error.day_closed", hour=day_change_hour(db, uid))
        if not scheduled_on(q, today) and not late:
            raise GameError("error.not_due_today")
        if q["habit_id"]:   # checking a habit's plan is one tap on the habit (its reward, its streak)
            return tap_habit(db, uid, now, q["habit_id"], undo=not target)
        if target:
            bonus_xp, bonus_gold = (0, 0) if late else streak_bonus(db, uid, today, q)
            db.execute("INSERT INTO completions (quest_id, day, bonus_xp, bonus_gold, caught_up) VALUES (?, ?, ?, ?, ?)",
                       (q["id"], today, bonus_xp, bonus_gold, int(bool(late))))
        else:
            # Take back exactly the bonus that was given, even if the streak changed since.
            row = db.execute("SELECT * FROM completions WHERE quest_id = ? AND day = ?", (q["id"], today)).fetchone()
            bonus_xp, bonus_gold = row["bonus_xp"], row["bonus_gold"]
            db.execute("DELETE FROM completions WHERE quest_id = ? AND day = ?", (q["id"], today))
    else:
        db.execute("UPDATE quests SET done_day = ?, working = NULL WHERE id = ?", (today if target else None, q["id"]))
    if target:   # done means the whole checklist is done. Taking it back leaves the items as they are.
        if q["kind"] == "daily":
            db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ?", (today, q["id"]))
        else:
            db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ? AND done_day IS NULL", (today, q["id"]))
    note_uncheck(db, uid, now, today, q["id"], target)
    if target:
        call_next_boss(db, uid, today)

    sign = 1 if target else -1
    xp, gold = pay(db, uid, today, q["weight"], CATCH_UP_PAY if late else 1.0)
    if target:   # base and streak bonus as two messages, so you see what the streak brings
        messages.append(msg("msg.quest_done", xp=xp, gold=gold))
        if bonus_xp or bonus_gold:
            messages.append(msg("msg.streak_bonus", xp=bonus_xp, gold=bonus_gold, days=q["streak"]))
    if q["kind"] == "todo":
        bounty_xp, bounty_gold = bounty(db, uid, today, q, target, messages)
        bonus_xp, bonus_gold = bonus_xp + bounty_xp, bonus_gold + bounty_gold
    add_gold(db, uid, sign * (gold + bonus_gold))
    give_xp(db, uid, now, sign * (xp + bonus_xp), messages)
    messages += wish_ticked(db, uid, now, q["id"], today, target)
    if q["project_id"]:
        sync_work(db, uid, now, q["project_id"], messages)
        update_project(db, uid, now, q["project_id"], messages)
    db.commit()
    return messages


def bounty(db, uid, today, q, target, messages):
    """The bounty notice (an encounter) on an overdue to-do: done on the day it was taken, it pays once
    more. Returns the extra (xp, gold) to give or, when the tick is taken back, to take back. What was
    paid is noted on the encounter, so taking back takes exactly that, on any later day too."""
    if target:
        row = running_encounter(db, uid, "bounty", today)
        data = json.loads(row["data"]) if row else {}
        if data.get("quest_id") != q["id"] or data.get("paid"):
            return 0, 0
        data["paid"] = pay(db, uid, today, q["weight"], ENC_BOUNTY)
        messages.append(msg("msg.bounty", xp=data["paid"][0], gold=data["paid"][1]))
    else:
        rows = db.execute("SELECT * FROM encounters WHERE user_id = ? AND key = 'bounty' AND status = 'done'",
                          (uid,)).fetchall()
        row = next((r for r in rows if json.loads(r["data"]).get("quest_id") == q["id"]
                    and json.loads(r["data"]).get("paid")), None)
        if not row:
            return 0, 0
        data = json.loads(row["data"])
        data["paid"], paid = None, data["paid"]
    db.execute("UPDATE encounters SET data = ? WHERE id = ?", (json.dumps(data), row["id"]))
    return tuple(data["paid"]) if target else tuple(paid)


def sync_work(db, uid, now, project_id, messages):
    """The "keep working on" daily of a project is done on a day with any ticked task or checklist item
    of the project. The task pays its reward, the daily only its streak bonus (no double pay).
    It gets a real completion like any daily, so taking back a tick from an earlier day never changes
    a past day. Only while today is open: after "close day" the battle is set up already."""
    today = today_of(db, uid, now).isoformat()
    w = living_daily(db, "project_id", project_id, today)
    if not w or player(db, uid)["settled_until"] >= today or not scheduled_on(w, today):
        return
    worked = db.execute("SELECT 1 FROM quests t WHERE t.project_id = ? AND t.kind = 'todo' AND (t.done_day = ?"
                        " OR EXISTS (SELECT 1 FROM checklist c WHERE c.quest_id = t.id AND c.done_day = ?))",
                        (project_id, today, today)).fetchone() is not None
    if worked == is_done(db, w, today):
        return
    w = with_parent(db, w)
    if worked:
        bonus_xp, bonus_gold = streak_bonus(db, uid, today, w)
        db.execute("INSERT INTO completions (quest_id, day, bonus_xp, bonus_gold) VALUES (?, ?, ?, ?)",
                   (w["id"], today, bonus_xp, bonus_gold))
        messages.append(msg("msg.work_done", title=w["title"], xp=bonus_xp, gold=bonus_gold))
    else:   # nothing left today: exactly the bonus that was given goes back
        row = db.execute("SELECT * FROM completions WHERE quest_id = ? AND day = ?", (w["id"], today)).fetchone()
        bonus_xp, bonus_gold = row["bonus_xp"], row["bonus_gold"]
        db.execute("DELETE FROM completions WHERE quest_id = ? AND day = ?", (w["id"], today))
    sign = 1 if worked else -1
    add_gold(db, uid, sign * bonus_gold)
    give_xp(db, uid, now, sign * bonus_xp, messages)


def streak_bonus(db, uid, day, q):
    """Extra XP and gold for a daily with a streak: +5 % per day, at most +50 %."""
    return pay(db, uid, day, q["weight"], min(q["streak"] * QUEST_STREAK_BONUS, QUEST_STREAK_BONUS_MAX))


def delete_quest(db, uid, now, quest_id, archive=False, ideas_too=False, commit=True):
    """Takes a quest out of the list: into the trash bin, or with archive=True into the archive. In the game both
    are the same, so archiving is no milder way out.
    A project's ideas stay as ideas without a project, or go along with it (ideas_too).
    commit=False (here and below): the caller commits, see several.py."""
    # A quest deleted today still counts today. Otherwise you could quickly delete
    # everything unfinished in the evening and escape the boss.
    today = today_of(db, uid, now)
    tomorrow = (today + timedelta(days=1)).isoformat()
    q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ?", (quest_id, uid)).fetchone()
    task = q and q["kind"] == "todo" and q["project_id"]   # not the "keep working on" daily: it may always go
    if task and q["deleted_from"] is None:
        # A finished project's bonus was counted from its tasks: they stay until it is open again.
        open_project(db, uid, today.isoformat(), q["project_id"])
    # Closing the day first is no way around that for what is only settled on deleting: see late_attacks in balance.py.
    db.execute("UPDATE quests SET deleted_from = ?, trashed = ?, gone_late = ?, working = NULL WHERE id = ? AND user_id = ? AND deleted_from IS NULL",
               (tomorrow, None if archive else tomorrow, closed_by_hand(db, uid, today.isoformat()), quest_id, uid))
    if q and q["kind"] == "project" and q["deleted_from"] is None:
        if ideas_too:
            db.execute("UPDATE ideas SET gone = ?, along = 1 WHERE project_id = ? AND gone IS NULL", (tomorrow, quest_id))
        else:
            db.execute("UPDATE ideas SET project_id = NULL WHERE project_id = ? AND gone IS NULL", (quest_id,))
    # A habit takes its plan along: a plan without its habit could never be done.
    # A project takes its tasks and its "keep working on" daily.
    # along: these tasks lie in the project's entry. One removed on its own keeps its own, also on the same day.
    db.execute("UPDATE quests SET deleted_from = ?, along = kind = 'todo' WHERE (habit_id = ? OR project_id = ?) AND user_id = ?"
               " AND deleted_from IS NULL", (tomorrow, quest_id, quest_id, uid))
    messages = []
    if task:   # deleting the last open task: everything that is left is done
        update_project(db, uid, now, q["project_id"], messages)
    if commit:
        db.commit()
    return messages


def edit_quest(db, uid, now, quest_id, title, weight, rhythm_expr=None, due=None, checklist=None, week_goal=None,
               milestones=None, note=None, hourglass=False, reminder=None, catch_up=None, commit=True):
    """Changes a quest. The title changes right away (harmless: tonight's battle reads it anyway),
    and so does the note (it does nothing in the game). note=None keeps it, "" removes it.
    Weight, rhythm and due date only count from tomorrow on. The battle is set up from the
    quest's values at the day change, so changing them today could take the sting out of it:
    a lighter weight, a rhythm that skips today, an overdue to-do pushed into next week.
    They wait in `pending` until settle() reaches tomorrow. The kind (daily/to-do) stays,
    and so does a daily's streak. A habit's weekly goal (or a bad habit's limit) waits even longer, until
    the next week starts: lowering a goal or raising a limit on Saturday would take the sting out of the running week.
    week_goal=None keeps the goal, 0 removes it from the next week on.
    Reminders change right away (they do nothing in the game): `reminder` holds only the keys to change,
    a key left out keeps its value (an older app that knows nothing of them changes nothing).
    catch_up (None keeps it) counts at once too: switching it off lets an open catch-up quest go (let_go)."""
    q = own_quest(db, uid, quest_id)
    if q["habit_id"] or is_work(q):   # title and weight come from the habit or project, only the rhythm is its own
        title, weight, checklist = q["title"], q["weight"], None
    wanted = {"weight": clean_weight(weight)}
    tomorrow = (today_of(db, uid, now) + timedelta(days=1)).isoformat()
    if q["kind"] == "daily":
        # A daily that starts later counts from its start: its next date may lie that far ahead
        wanted["rhythm"] = clean_rhythm(rhythm_expr, max(tomorrow, q["start_day"] or tomorrow))
        if rhythm.same_days(q["rhythm"], wanted["rhythm"]):   # the form sends an interval's next date as its anchor
            wanted["rhythm"] = q["rhythm"]
    elif q["kind"] == "todo" and not q["project_id"]:   # a habit has only its weight (good/bad stays, like the kind)
        if due:
            date.fromisoformat(due)   # checks the format
        wanted["due"] = due or None
    # Only what really differs is planned. Setting a value back cancels its plan.
    changes = {k: v for k, v in wanted.items() if q[k] != v}
    if changes:
        changes["from"] = tomorrow
    old = json.loads(q["pending"]) if q["pending"] else {}
    goal = old.get("week_goal", q["week_goal"]) if week_goal is None else clean_week_goal(week_goal, q["bad"])
    if q["kind"] == "habit" and goal != q["week_goal"]:   # a goal (good) or a limit (bad), both from next week on
        changes |= {"week_goal": goal, "week_from": next_week_start(db, uid, today_of(db, uid, now).isoformat())}
    note = q["note"] if note is None else clean_note(note, note_max(q["kind"]))
    remind = clean_reminder(q["kind"], q["project_id"] if q["kind"] == "todo" else None,
                            {k: q[k] for k in REMIND_COLUMNS} | (reminder or {}))
    db.execute("UPDATE quests SET title = ?, pending = ?, note = ?, remind_time = ?, remind_on = ?, remind_before = ?"
               " WHERE id = ?", (clean_title(title), json.dumps(changes) if changes else None, note,
                                 remind["remind_time"], remind["remind_on"], remind["remind_before"], q["id"]))
    if catch_up is not None and q["kind"] == "daily" and not q["habit_id"] and not q["project_id"]:
        db.execute("UPDATE quests SET catch_up = ? WHERE id = ?", (int(bool(catch_up)), q["id"]))
        if not catch_up:
            end_catch_up(db, uid, q, today_of(db, uid, now).isoformat())
    if q["kind"] == "project":
        set_deadline(db, uid, now, q, due or None, milestones, hourglass)
    else:   # The checklist changes right away: it is only a help, the battle only looks at the quest itself.
        set_checklist(db, q["id"], checklist)
    if commit:
        db.commit()


def check_move(db, uid, now, quest_id, project_id):
    """Everything that can stop move_quest, checked before anything is saved. The edit form saves its
    changes and moves in one go: a move that fails afterwards would leave the edit half done.
    Returns (quest, target project id or None)."""
    q = own_quest(db, uid, quest_id, kind="todo")
    target = None if project_id in (None, "", 0) else clean_int(project_id, 1, ID_MAX, "error.project_not_found")
    if target != q["project_id"]:
        if q["done_day"]:
            raise GameError("error.move_done")
        if target is not None:   # the same check add_quest makes for a new task
            open_project(db, uid, today_of(db, uid, now).isoformat(), target, finished_ok=True)
    return q, target


def move_quest(db, uid, now, quest_id, project_id, commit=True):
    """Moves an open to-do into a project, a task into another project, or out of it (project_id=None).
    It is a copy plus deleting the original, so every rule of deleting holds on its own: the original
    still counts today (an overdue to-do still attacks tonight) and in its old project's section for up
    to PROJECT_DELETED_DAYS (moving a task out never escapes a milestone). Only open ones: a project's
    bonus and critical hit are counted from its done tasks. A task has no deadline of its own (the project
    sets the pace), so a due date is dropped. Planned changes (`pending`) come along and keep their date:
    moving must not make a heavier weight count earlier. Returns (new id, messages)."""
    q, target = check_move(db, uid, now, quest_id, project_id)
    if target == q["project_id"]:
        return q["id"], []
    pending = json.loads(q["pending"]) if q["pending"] else {}
    pending.pop("due", None)
    new_id = add_quest(db, uid, now, q["title"], "todo", q["weight"], project_id=target, source=q["source"],
                       note=q["note"], commit=False)
    db.execute("UPDATE quests SET pending = ?, working = ? WHERE id = ?",
               (json.dumps(pending) if set(pending) - {"from"} else None, q["working"], new_id))
    # Ticks from today stay behind: in sync_work one tick must not keep two projects' dailies going.
    today = today_of(db, uid, now).isoformat()
    db.execute("INSERT INTO checklist (quest_id, text, position, done_day) SELECT ?, text, position,"
               " CASE WHEN done_day < ? THEN done_day END FROM checklist WHERE quest_id = ?", (new_id, today, q["id"]))
    copy_labels(db, q["id"], new_id)
    db.execute("UPDATE quests SET moved_to = ? WHERE id = ?", (new_id, q["id"]))   # so it is no trash (trash.py)
    messages = delete_quest(db, uid, now, q["id"], commit=commit)
    return new_id, messages


def set_section(db, uid, quest_id, section_id):
    """Puts a task into a section of its project or out of it (None). At once: order only."""
    q = own_quest(db, uid, quest_id, kind="todo")
    db.execute("UPDATE quests SET section_id = ? WHERE id = ?", (clean_section(db, uid, section_id, q["project_id"]), q["id"]))
    db.commit()


def check_split(db, uid, now, quest_id):
    """Everything that can stop split_quest, so the window can ask before anything is typed. Returns the quest.
    Not with a bounty or the pet's wish on it: the small half would earn the whole reward. Not while other stars
    wait for tomorrow: a split counts at once, so it would bring them forward."""
    q = own_quest(db, uid, quest_id, kind="todo")
    if q["done_day"]:
        raise GameError("error.split_done")
    if "weight" in pending_changes(q["pending"]):
        raise GameError("error.split_pending")
    today = today_of(db, uid, now).isoformat()
    hunt = running_encounter(db, uid, "bounty", today)
    if hunt and json.loads(hunt["data"]).get("quest_id") == q["id"]:
        raise GameError("error.split_bounty")
    if db.execute("SELECT 1 FROM wishes WHERE quest_id = ? AND day >= ?", (q["id"], today)).fetchone():
        raise GameError("error.split_wish")
    return q


def split_quest(db, uid, now, quest_id, titles, big=0, items=()):
    """Splits an open to-do or task in two: ★★★ into ★★ + ★, ★★ into ★ + ★, ★ into ★ + ★. `big` = which half (0 or 1)
    gets the second star of three, `items` = the ids of the checklist items that go to the second half (with their
    ticks). Both stay in its section. The old quest stays as the first half and only one is added: "delete one, make two" would raise a
    milestone's goal, because a deleted task still counts there. The stars count at once, otherwise the first half
    would still pay all of them today. Date and labels are the same for both, the note stays with the first.
    Returns the second half's id."""
    q = check_split(db, uid, now, quest_id)
    if not isinstance(titles, list) or len(titles) != 2 or type(big) is not int or big not in (0, 1) or not isinstance(items, (list, tuple)):
        raise GameError("error.invalid_input")
    first, second = (clean_title(title) for title in titles)
    rows = checklist_rows(db, q["id"])
    if any(item not in [r["id"] for r in rows] for item in items):
        raise GameError("error.invalid_input")   # e.g. taken out on another device meanwhile
    weights = [1, 1]
    if q["weight"] == 3:
        weights[big] = 2
    new_id = add_quest(db, uid, now, second, "todo", weights[1], project_id=q["project_id"], due=q["due"],
                       source=q["source"], reminder={k: q[k] for k in REMIND_COLUMNS}, commit=False, section_id=q["section_id"])
    db.execute("UPDATE quests SET pending = ? WHERE id = ?", (q["pending"], new_id))   # a planned date is for both
    db.execute("UPDATE quests SET title = ?, weight = ? WHERE id = ?", (first, weights[0], q["id"]))
    db.executemany("UPDATE checklist SET quest_id = ? WHERE id = ?", [(new_id, item) for item in items])
    copy_labels(db, q["id"], new_id)
    db.commit()
    return new_id


# ---------------------------------------------------------------------------
# Checklists: small steps inside a quest. No XP of their own (otherwise many tiny
# items would pay), but ticking the last one completes the quest.
# ---------------------------------------------------------------------------
def item_done(quest, done_day, today):
    """Dailies start every day with a fresh list, to-dos keep their ticks."""
    return done_day == today if quest["kind"] == "daily" else done_day is not None


def checklist_rows(db, quest_id):
    return db.execute("SELECT * FROM checklist WHERE quest_id = ? ORDER BY position, id", (quest_id,)).fetchall()


def open_item(db, uid, item_id):
    """An open item of an open to-do or task. A daily's items come back every day, so none of them can leave."""
    item_id = clean_int(item_id, 1, ID_MAX, "error.item_gone")
    row = db.execute("SELECT c.id FROM checklist c JOIN quests q ON q.id = c.quest_id WHERE c.id = ? AND q.user_id = ?"
                     " AND q.kind = 'todo' AND q.deleted_from IS NULL AND q.done_day IS NULL AND c.done_day IS NULL",
                     (item_id, uid)).fetchone()
    if not row:
        raise GameError("error.item_gone")
    return row


def set_checklist(db, quest_id, items):
    """Saves the list from the form: [{"id": 4, "text": "…"}, {"text": "new item"}, …].
    Items with a known id keep their tick, new ones are added, missing ones deleted.
    items=None leaves the list alone (e.g. Home Assistant sends none)."""
    if items is None:
        return
    if not isinstance(items, list) or len(items) > CHECKLIST_MAX_ITEMS:
        raise GameError("error.checklist_too_long", max=CHECKLIST_MAX_ITEMS)
    existing = {r["id"] for r in checklist_rows(db, quest_id)}
    keep = set()
    for position, item in enumerate(items):
        text = clean_text(item.get("text"), CHECKLIST_TEXT_MAX, missing=None) if isinstance(item, dict) else ""
        if not text:
            continue   # empty lines in the form are simply skipped
        if item.get("id") in existing:   # only ids of this quest: nobody can change someone else's items
            db.execute("UPDATE checklist SET text = ?, position = ? WHERE id = ?", (text, position, item["id"]))
            keep.add(item["id"])
        else:
            db.execute("INSERT INTO checklist (quest_id, text, position) VALUES (?, ?, ?)", (quest_id, text, position))
    for item_id in existing - keep:
        db.execute("DELETE FROM checklist WHERE id = ?", (item_id,))


def check_item(db, uid, now, item_id, done=None):
    """Ticks an item or takes the tick back; done = the state it should have afterwards. The quest follows the list:
    last item ticked -> quest done, an item of a done quest taken back -> quest open again."""
    today = today_of(db, uid, now).isoformat()
    row = db.execute("SELECT c.id, c.done_day, c.quest_id FROM checklist c JOIN quests q ON q.id = c.quest_id"
                     " WHERE c.id = ? AND q.user_id = ? AND q.deleted_from IS NULL", (item_id, uid)).fetchone()
    if not row:
        raise GameError("error.quest_not_found")
    refuse_if_paused_today(db, uid, today)
    q = db.execute("SELECT * FROM quests WHERE id = ?", (row["quest_id"],)).fetchone()
    if q["kind"] == "daily":   # same locks as for ticking the daily itself
        if player(db, uid)["settled_until"] >= today:
            raise GameError("error.day_closed", hour=day_change_hour(db, uid))
        if not scheduled_on(q, today) and not catch_up_of(db, q, today):
            raise GameError("error.not_due_today")
    was = item_done(q, row["done_day"], today)
    if done == was:
        return []
    db.execute("UPDATE checklist SET done_day = ? WHERE id = ?", (None if was else today, row["id"]))
    all_done = all(item_done(q, r["done_day"], today) for r in checklist_rows(db, q["id"]))
    messages = []
    if all_done and not is_done(db, q, today):
        messages = check_quest(db, uid, now, q["id"], done=True)
    elif was and is_done(db, q, today):
        messages = check_quest(db, uid, now, q["id"], done=False)
    if q["project_id"]:   # one item of a project's task is work on the project too
        sync_work(db, uid, now, q["project_id"], messages)
    db.commit()
    return messages


def apply_pending(db, uid, day):
    """Takes over planned changes (see edit_quest) that count from `day` on."""
    for q in db.execute("SELECT id, pending, week_goal FROM quests WHERE user_id = ? AND pending IS NOT NULL",
                        (uid,)).fetchall():
        changes = pending_changes(q["pending"])
        # Two dates: "from" for weight, rhythm and due date, "week_from" (a week start) for the weekly goal.
        start = {"week_goal": changes.pop("week_from", None)}
        general = changes.pop("from", None)
        ready = {k: v for k, v in changes.items() if start.get(k, general) <= day}
        if not ready:
            continue
        if "week_goal" in ready and (ready["week_goal"] is None) != (q["week_goal"] is None):
            # Days in a row and weeks in a row are different things: switching between them starts at 0.
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))
        for column, value in ready.items():   # only PENDING_COLUMNS (pending_changes), never a name from outside
            db.execute(f"UPDATE quests SET {column} = ? WHERE id = ?", (value, q["id"]))
        rest = {k: v for k, v in changes.items() if k not in ready}
        if rest:   # what still waits keeps its own date
            rest |= {"week_from": start["week_goal"]} if "week_goal" in rest else {}
            rest |= {"from": general} if set(rest) - {"week_goal", "week_from"} else {}
        db.execute("UPDATE quests SET pending = ? WHERE id = ?", (json.dumps(rest) if rest else None, q["id"]))
