"""What left the quest list, read only: it lies in the archive (this file) or in the trash bin (trash.py).
Which one is the player's choice, and it can be moved from one to the other. Here is also what both share:
what is gone, how an entry looks, copying one, and erasing for good.
"""
import itertools
import json
from datetime import date

import rhythm

from .knobs import ARCHIVE_SEARCH_MAX, ARCHIVE_SIZE, ID_MAX
from .core import clean_int, clean_text, day_plus, GameError, today_of
from .balance import next_battle, tonight
from .projects import active_days, crit_factor, days_until, finished_tasks
from .quests import checklist_rows
from .labels import quest_label_ids
from .sections import sections_view


# ---------------------------------------------------------------------------
# What is gone from the quest list (parameters :uid and :today), each thing only once. "gone" = the first day
# it no longer counts. A finished to-do or project leaves the list by itself that day. What the player archives or
# trashes leaves the list at once, so it is here at once too ("gone" is tomorrow). If tonight's battle is about it, it
# still counts today: until tomorrow it can be moved, but not erased (still_counting).
# - A task removed together with its project is inside the project's entry (along), one removed on its own is an
#   entry (OWN_ENTRY), also when its project goes on the same day.
# - A habit's plan and a "keep working on" daily went along with their habit or project.
# - A quest that was moved lives on as its copy (moved_to), one that went back to an idea as that idea (idea_id).
# - Erased quests (erase) are never in it again.
# `trashed` says where it lies: empty = archive, a day = in the trash bin since then.
# ---------------------------------------------------------------------------
OWN_ENTRY = "(q.kind = 'todo' AND q.deleted_from IS NOT NULL AND q.along = 0)"
GONE = f"""SELECT * FROM (SELECT q.*, p.title AS project_title,
    CASE WHEN q.project_id IS NULL THEN coalesce(date(q.done_day, '+1 day'), q.deleted_from) ELSE q.deleted_from END AS gone
    FROM quests q LEFT JOIN quests p ON p.id = q.project_id
    WHERE q.user_id = :uid AND q.purged IS NULL AND q.moved_to IS NULL AND q.idea_id IS NULL AND q.habit_id IS NULL
    AND (q.project_id IS NULL OR {OWN_ENTRY})) WHERE (gone <= :today OR deleted_from IS NOT NULL)"""
# Quests and ideas in one list (idea = 1: an idea, with ids of its own). An idea that was a to-do until today
# counts as long as that to-do does.
ENTRIES = f"""SELECT * FROM (SELECT 0 AS idea, id, kind, title, note, gone, trashed FROM ({GONE})
    UNION ALL SELECT 1, i.id, 'idea', i.title, i.note, coalesce((SELECT q.deleted_from FROM quests q
        WHERE q.idea_id = i.id AND q.deleted_from > :today), i.gone), i.trashed
    FROM ideas i WHERE i.user_id = :uid AND i.gone IS NOT NULL AND i.along = 0) WHERE """
ARCHIVED, TRASHED = ENTRIES + "trashed IS NULL", ENTRIES + "trashed IS NOT NULL"


def belongings(db, uid):
    """What goes along with a quest when it is erased, because it carries the same text: quest id, or -id for an idea ->
    list of the same. A project's tasks and "keep working on" daily, a habit's plan, the originals of a quest that was
    moved (moved_to), the ideas that went along with a project and the to-do an idea once was (idea_id).
    Not a task removed on its own: it has its own entry, which may lie in the archive while its project is erased.
    Nor one that is an idea now: it goes with the idea, which may live on."""
    belongs = {}
    for r in db.execute("SELECT id, project_id FROM ideas WHERE user_id = ? AND along = 1", (uid,)):
        belongs.setdefault(r["project_id"], []).append(-r["id"])
    for r in db.execute("SELECT id, idea_id FROM quests WHERE user_id = ? AND idea_id IS NOT NULL", (uid,)):
        belongs.setdefault(-r["idea_id"], []).append(r["id"])
    for r in db.execute("SELECT q.id, coalesce(q.moved_to, q.habit_id, q.project_id) AS parent FROM quests q"
                        " WHERE q.user_id = ? AND parent IS NOT NULL AND q.idea_id IS NULL"
                        f" AND (q.moved_to IS NOT NULL OR q.project_id IS NULL OR NOT {OWN_ENTRY})", (uid,)):
        belongs.setdefault(r["parent"], []).append(r["id"])
    return belongs


def with_belongings(belongs, ids):
    """These ids and everything that goes along with them."""
    found, waiting = set(), [*ids]
    while waiting:   # each id once, so a circle in a hand-made backup file can't run forever
        i = waiting.pop()
        if i not in found:
            found.add(i)
            waiting += belongs.get(i, [])
    return found


def still_counting(db, uid, today, rows):
    """Which of these entries (rows of ENTRIES) still count, as ref_of -> True or "next" (see when_counts): a battle that
    is still to come is about them or about something that went along with them, and it needs their names."""
    late = {r["id"] for r in db.execute("SELECT id FROM quests WHERE user_id = ? AND gone_late = 1", (uid,))}
    rows = [r for r in rows if r["gone"] > today or (r["id"] in late and not r["idea"])]
    if not rows:
        return {}
    when = when_counts(db, uid, today)
    counting = {ref_of(r): when(-r["id"] if r["idea"] else r["id"]) for r in rows}
    return {ref: counts for ref, counts in counting.items() if counts}


def when_counts(db, uid, today, balance=None):
    """A function that says of a quest (or -id for an idea) with everything that goes along with it: True = tonight's
    battle is about it, "next" = the one after it (only once today is closed), False = none."""
    names, later, belongs = tonight(db, uid, today, balance), next_battle(db, uid, today), belongings(db, uid)

    def when(ref):
        ids = with_belongings(belongs, [ref])
        return "next" if ids & later else bool(ids & names)
    return when


def project_bonuses(db, uid):
    """Project id → its finishing bonus. Read from the chronicle: it depended on that day's
    difficulty, so it can't be worked out again later."""
    bonus = {}
    for r in db.execute("SELECT params FROM events WHERE user_id = ? AND key = 'event.project_done' ORDER BY id", (uid,)):
        params = json.loads(r["params"])
        bonus[params.get("id")] = params
    return bonus


def project_summary(db, p, bonus):
    """One finished project for the archive. xp/gold None = no chronicle entry (very old game)."""
    tasks = finished_tasks(db, p)
    paid = bonus.get(p["id"], {})
    return {"id": p["id"], "kind": "project", "title": p["title"], "weight": p["weight"],
            "created_day": p["created_day"], "done_day": p["done_day"], "due": p["due"], "note": bool(p["note"]),
            "xp": paid.get("xp"), "gold": paid.get("gold"), "crit": crit_factor(db, p),
            "late": p["late"], "active_days": active_days(tasks), "tasks": len(tasks),
            "ideas": len(ideas_along(db, p))}


def open_project_summary(db, p):
    """A project that was removed unfinished."""
    return {"id": p["id"], "kind": "project", "title": p["title"], "weight": p["weight"], "created_day": p["created_day"],
            "done_day": None, "removed_day": day_plus(p["deleted_from"], -1), "due": p["due"],
            "tasks": len(tasks_of(db, p)), "ideas": len(ideas_along(db, p))}


def idea_summary(db, i):
    project = db.execute("SELECT title FROM quests WHERE id = ?", (i["project_id"],)).fetchone()
    return {"id": f"i{i['id']}", "kind": "idea", "title": i["title"], "weight": i["weight"], "created_day": i["created_day"],
            "done_day": None, "removed_day": i["gone"], "project": (project and project["title"]) or None}


def todo_summary(q):
    """One to-do or task. early = days done before its due date (negative = late)."""
    return {"id": q["id"], "kind": "todo", "title": q["title"], "weight": q["weight"],
            "created_day": q["created_day"], "done_day": q["done_day"], "due": q["due"],
            "removed_day": day_plus(q["deleted_from"], -1) if q["deleted_from"] else None,
            "early": days_until(q["done_day"], q["due"]) if q["due"] and q["done_day"] else None}


def rhythm_summary(db, q):
    """One daily or habit. count = days a daily was done, or a habit's taps in all."""
    if q["kind"] == "daily":
        count = db.execute("SELECT count(*) FROM completions WHERE quest_id = ?", (q["id"],)).fetchone()[0]
    else:
        count = db.execute("SELECT COALESCE(SUM(taps), 0) FROM habit_taps WHERE quest_id = ?", (q["id"],)).fetchone()[0]
    return {"id": q["id"], "kind": q["kind"], "title": q["title"], "weight": q["weight"],
            "created_day": q["created_day"], "removed_day": day_plus(q["deleted_from"], -1),
            "rhythm_parts": rhythm.describe(q["rhythm"]) if q["kind"] == "daily" else None,
            "bad": bool(q["bad"]), "weeks": bool(q["week_goal"]), "best_streak": q["best_streak"], "count": count}


def summaries(db, uid, rows, today):
    """The entries of one page (rows of ENTRIES), mixed kinds. counts = it still counts (still_counting)."""
    counting = still_counting(db, uid, today, rows)
    bonus = project_bonuses(db, uid) if any(r["kind"] == "project" for r in rows) else {}

    def full(sql, idea):   # id -> the whole row
        ids = json.dumps([r["id"] for r in rows if r["idea"] == idea])
        return {r["id"]: r for r in db.execute(sql + " AND id IN (SELECT value FROM json_each(:ids))",
                                               {"uid": uid, "today": today, "ids": ids})}
    quests, ideas = full(GONE, 0), full("SELECT * FROM ideas WHERE user_id = :uid", 1)

    def summary(row):
        if row["idea"]:
            return idea_summary(db, ideas[row["id"]])
        q = quests[row["id"]]
        if q["kind"] == "project":
            return project_summary(db, q, bonus) if q["done_day"] else open_project_summary(db, q)
        if q["kind"] == "todo":
            return todo_summary(q) | {"project": q["project_title"] or None}   # None: a to-do of its own
        return rhythm_summary(db, q)
    return [summary(q) | {"counts": counting.get(ref_of(q), False)} for q in rows]


def tasks_of(db, p):
    """The tasks that went along with a project removed unfinished."""
    return db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'todo' AND along = 1"
                      " AND purged IS NULL AND moved_to IS NULL AND idea_id IS NULL ORDER BY id", (p["id"],)).fetchall()


def ideas_along(db, p):
    """The ideas that went along with a project."""
    return db.execute("SELECT * FROM ideas WHERE project_id = ? AND along = 1 ORDER BY id", (p["id"],)).fetchall()


ARCHIVE_SHOWS = ("all", "project", "todo", "daily", "habit", "idea")   # the filter


def entry_ref(text):
    """(is an idea, id) of an entry: "12" is a quest, "i12" an idea. Both count their ids on their own."""
    text = str(text)
    return int(text.startswith("i")), clean_int(text.removeprefix("i"), 1, ID_MAX, "error.quest_not_found")


def ref_of(row):
    return f"i{row['id']}" if row["idea"] else str(row["id"])


def bookmark(text):
    """"day,id" of the last entry of a page (id as in entry_ref), as values for the query of the next one."""
    day, _, ref = str(text).partition(",")
    try:
        day = date.fromisoformat(day).isoformat()
    except ValueError:
        raise GameError("error.invalid_input") from None
    idea, entry_id = entry_ref(ref)
    return {"day": day, "idea": idea, "id": entry_id}


def archive(db, uid, now, show="all", before=None, words=None):
    """One page of the archive, newest first: at most ARCHIVE_SIZE entries, mixed kinds.
    show = one of ARCHIVE_SHOWS. words: only entries with these words in the title or note.
    before = "day,id" from the last page's "next": the page goes on after that entry.
    A bookmark instead of a count ("skip 15"): if something lands in the archive meanwhile,
    counting would show an entry twice, the bookmark doesn't.
    A project's note and tasks come with opened(), so a page stays a small answer."""
    if show not in ARCHIVE_SHOWS:
        raise GameError("error.invalid_input")
    # Upper and lower case alike, also for "Ä" (SQLite's LIKE only knows A–Z): compared here in Python.
    words = clean_text(words, ARCHIVE_SEARCH_MAX, missing=None).casefold()
    sql, params = ARCHIVED, {"uid": uid, "today": today_of(db, uid, now).isoformat()}
    if show != "all":
        sql, params = sql + " AND kind = :kind", params | {"kind": show}
    if before:
        params |= bookmark(before)
        sql += " AND (gone, idea, id) < (:day, :idea, :id)"   # everything after the bookmark in the order below
    sql += " ORDER BY gone DESC, idea DESC, id DESC"
    rows = db.execute(sql + ("" if words else " LIMIT :limit"), params | {"limit": ARCHIVE_SIZE + 1})
    if words:
        rows = (r for r in rows if words in r["title"].casefold() or words in (r["note"] or "").casefold())
    page = list(itertools.islice(rows, ARCHIVE_SIZE + 1))   # one more than shown: is there a next page?
    last = page[ARCHIVE_SIZE - 1] if len(page) > ARCHIVE_SIZE else None
    return {"entries": summaries(db, uid, page[:ARCHIVE_SIZE], params["today"]), "next": f"{last['gone']},{ref_of(last)}" if last else None}


def gone_entry(db, uid, now, ref, place=ENTRIES + "1"):
    """One entry (a row of ENTRIES) of the archive (place=ARCHIVED), the trash bin (TRASHED) or either, else GameError."""
    idea, entry_id = entry_ref(ref)
    q = db.execute(place + " AND idea = :idea AND id = :id",
                   {"uid": uid, "today": today_of(db, uid, now).isoformat(), "idea": idea, "id": entry_id}).fetchone()
    if not q:
        raise GameError("error.quest_not_found")
    return q


def opened(db, uid, now, ref):
    """One entry opened, from the archive or the trash bin. A project: its note, tasks and ideas, read only; it can't be
    copied, that would need its tasks and deadline copied too (like "duplicate" in the quest list).
    Anything else: the values for "make a copy" (copy_values)."""
    entry = gone_entry(db, uid, now, ref)
    if entry["idea"]:
        i = db.execute("SELECT * FROM ideas WHERE id = ?", (entry["id"],)).fetchone()
        labels = db.execute("SELECT label_id FROM idea_labels WHERE idea_id = ? ORDER BY position", (i["id"],))
        return {k: i[k] for k in ("title", "weight", "note")} | {
            "id": ref_of(entry), "kind": "idea", "checklist": [{"text": c["text"]} for c in json.loads(i["checklist"] or "[]")],
            "labels": [r[0] for r in labels]}
    q = db.execute("SELECT * FROM quests WHERE id = ?", (entry["id"],)).fetchone()
    if q["kind"] != "project":
        return copy_values(db, q)
    tasks = finished_tasks(db, q) if q["done_day"] else tasks_of(db, q)
    return {"id": q["id"], "note": q["note"] or "", "went_well": q["went_well"], "next_time": q["next_time"],
            "sections": sections_view(db, uid).get(q["id"], []),
            "task_list": [todo_summary(t) | {"section_id": t["section_id"], "labels": quest_label_ids(db, t["id"])} for t in tasks],
            "idea_list": [{k: i[k] for k in ("title", "weight", "note")} for i in ideas_along(db, q)]}


def copy_values(db, q):
    """What the app's edit form needs to make a copy of a quest that is gone ("duplicate", startCopy in
    quest-form.js). The copy itself is a new quest (add_quest with all its rules): new streak, no done
    days, so copying gains nothing."""
    return {k: q[k] for k in ("id", "kind", "title", "weight", "rhythm", "due", "week_goal", "note")} | {
        "bad": bool(q["bad"]), "checklist": [{"text": c["text"]} for c in checklist_rows(db, q["id"])],
        "labels": quest_label_ids(db, q["id"])}   # like "duplicate" in the quest list; deleted labels are gone from it


def erase(db, uid, day, quest_ids, idea_ids=()):
    """Erases quests and ideas for good: title, note, checklist and labels. The caller checks that they are final
    and commits. The rows stay with their days, streaks and weight, so statistics, boss HP and
    old battles count exactly as before: erasing can never make a game look better.
    An idea has no days to keep: its row goes. What belongs to them goes along (belongings).
    Their titles also go from old battles and the chronicle, all in one pass (erase_titles).
    `purged` (the day) marks them: never in the archive or trash bin again, never editable (own_quest)."""
    if not quest_ids and not idea_ids:
        return
    ids = with_belongings(belongings(db, uid), [*quest_ids, *(-i for i in idea_ids)])
    ideas = [(-i,) for i in ids if i < 0]
    db.executemany("UPDATE quests SET idea_id = NULL WHERE idea_id = ?", ideas)
    db.executemany("DELETE FROM idea_labels WHERE idea_id = ?", ideas)
    db.executemany("DELETE FROM ideas WHERE id = ?", ideas)
    rows = [(i,) for i in sorted(ids) if i > 0]
    db.executemany("UPDATE quests SET section_id = NULL WHERE section_id IN (SELECT id FROM sections WHERE project_id = ?)", rows)
    db.executemany("DELETE FROM sections WHERE project_id = ?", rows)   # their names are texts too
    db.executemany("UPDATE ideas SET project_id = NULL WHERE project_id = ?", rows)   # those that stayed live on without it
    titles = {db.execute("SELECT title FROM quests WHERE id = ?", row).fetchone()[0] for row in rows}
    db.executemany("UPDATE quests SET title = '', note = NULL, went_well = NULL, next_time = NULL, purged = ? WHERE id = ?", [(day, *row) for row in rows])
    db.executemany("DELETE FROM checklist WHERE quest_id = ?", rows)
    db.executemany("DELETE FROM quest_labels WHERE quest_id = ?", rows)   # a label says what it was about
    erase_titles(db, uid, titles)


# Where stored battles, chronicle entries and encounters keep a quest's title: a plan's attacks (title) and
# done quests (done), the messages in a battle log or an entry's params (title, quest, project), the pet's
# guesses (candidates), the bounty's to-do (title in an encounter's data).
TITLE_KEYS = {"title", "done", "quest", "project", "candidates"}


def erase_titles(db, uid, titles):
    """Blanks these titles in the account's battles (plan and log), chronicle entries and encounters: the
    page shows "(erased)" for an empty title. Old entries hold only the text, not which quest it was, so it
    goes by text: a title that another quest still carries stays, it is on show anyway. The same for a
    reward of that name: its "bought" entries use the same key (title) and would be blanked with it."""
    titles -= {r[0] for r in db.execute("SELECT title FROM quests WHERE user_id = ? AND purged IS NULL", (uid,))}
    titles -= {r[0] for r in db.execute("SELECT title FROM rewards WHERE user_id = ?", (uid,))}
    titles.discard("")
    if not titles:
        return

    def scrub(value, key=None):
        """The same JSON with the titles blanked: only under TITLE_KEYS, so a boss or item key that happens
        to read like a title stays."""
        if isinstance(value, dict):
            return {k: scrub(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [scrub(v, key) for v in value]
        return "" if key in TITLE_KEYS and value in titles else value

    needles = {json.dumps(t)[1:-1] for t in titles} | titles   # stored text writes "ä" as \u00e4
    for table, columns in (("battles", ("plan", "state")), ("events", ("params",)), ("encounters", ("data",))):
        for row in db.execute(f"SELECT rowid AS rid, {', '.join(columns)} FROM {table} WHERE user_id = ?", (uid,)).fetchall():
            changed = {}
            for c in columns:
                # Cheap check first: most rows hold none. With many titles (emptying the trash bin) just reading is cheaper.
                if row[c] and (len(titles) > 50 or any(t in row[c] for t in needles)):
                    stored = json.loads(row[c])
                    new = scrub(stored)
                    if new != stored:
                        changed[c] = json.dumps(new)
            if changed:
                sets = ", ".join(f"{c} = ?" for c in changed)   # column names from the tuple above, never typed text
                db.execute(f"UPDATE {table} SET {sets} WHERE rowid = ?", (*changed.values(), row["rid"]))
