"""Archive (shown in the chronicle): what left the quest list, read only,
plus copying and erasing an archived quest.
"""
import itertools
import json
from datetime import date

import rhythm

from .knobs import ARCHIVE_SEARCH_MAX, ARCHIVE_SIZE, ID_MAX
from .core import clean_int, clean_text, day_plus, GameError, today_of
from .projects import active_days, crit_factor, days_until, finished_tasks
from .quests import checklist_rows
from .labels import quest_label_ids


# ---------------------------------------------------------------------------
# Archive (shown in the chronicle): what left the quest list, read only.
# A finished to-do or project leaves the list the day after; from then on it is final
# (nothing can be taken back), so the archive only shows what was done before today.
# ---------------------------------------------------------------------------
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
            "late": p["late"], "active_days": active_days(tasks), "tasks": len(tasks)}


def todo_summary(q):
    """One done to-do for the archive. early = days done before its due date (negative = late)."""
    return {"id": q["id"], "kind": "todo", "title": q["title"], "weight": q["weight"],
            "created_day": q["created_day"], "done_day": q["done_day"], "due": q["due"],
            "early": days_until(q["done_day"], q["due"]) if q["due"] else None}


def deleted_summary(db, q):
    """One deleted daily or habit for the trash bin. count = days a daily was done, or a habit's taps in all."""
    if q["kind"] == "daily":
        count = db.execute("SELECT count(*) FROM completions WHERE quest_id = ?", (q["id"],)).fetchone()[0]
    else:
        count = db.execute("SELECT COALESCE(SUM(taps), 0) FROM habit_taps WHERE quest_id = ?", (q["id"],)).fetchone()[0]
    return {"id": q["id"], "kind": q["kind"], "title": q["title"], "weight": q["weight"],
            "created_day": q["created_day"], "deleted_day": day_plus(q["deleted_from"], -1),
            "rhythm_parts": rhythm.describe(q["rhythm"]) if q["kind"] == "daily" else None,
            "bad": bool(q["bad"]), "weeks": bool(q["week_goal"]), "best_streak": q["best_streak"], "count": count}


# What the archive holds, by filter: what was finished. Everything deleted is in the trash bin (trash.py).
# - finished projects (deleted ones too: they were finished, the total in the statistics counts them),
# - done to-dos outside projects (a project's tasks are in its own view).
ARCHIVE_FILTERS = {
    "project": "kind = 'project' AND done_day IS NOT NULL",
    "todo": "kind = 'todo' AND project_id IS NULL AND deleted_from IS NULL AND done_day IS NOT NULL",
}
ARCHIVE_FILTERS["all"] = " OR ".join(f"({where})" for where in ARCHIVE_FILTERS.values())


def archive_query(show):
    """The archive's rows as SQL (parameters :uid and :today), each with its "gone" day (see archive).
    One place for the list, copying and erasing, so they always agree on what is in the archive.
    Erased quests (erase) are never in it again."""
    return ("SELECT * FROM (SELECT *, date(done_day, '+1 day') AS gone FROM quests"
            " WHERE user_id = :uid AND purged IS NULL AND (" + ARCHIVE_FILTERS[show] + ")) WHERE gone <= :today")


def archive(db, uid, now, show="all", before=None, words=None):
    """One page of the archive, newest first: at most ARCHIVE_SIZE entries, mixed kinds.
    show = one of ARCHIVE_FILTERS. words: only entries with these words in the title or note.
    before = "day,id" from the last page's "next": the page goes on after that entry.
    A bookmark instead of a count ("skip 15"): if something lands in the archive meanwhile,
    counting would show an entry twice, the bookmark doesn't.

    "gone" is the first day an entry was no longer in the quest list: the day after it was done.
    Something done today can still be taken back, so it lands in the archive tomorrow. A project's note and tasks come with archived_project,
    so a page stays a small answer."""
    if show not in ARCHIVE_FILTERS:
        raise GameError("error.invalid_input")
    # Upper and lower case alike, also for "Ä" (SQLite's LIKE only knows A–Z): compared here in Python.
    words = clean_text(words, ARCHIVE_SEARCH_MAX, missing=None).casefold()
    sql = archive_query(show)
    params = {"uid": uid, "today": today_of(db, uid, now).isoformat()}
    if before:
        day, _, quest_id = str(before).partition(",")
        try:
            params["day"] = date.fromisoformat(day).isoformat()
        except ValueError:
            raise GameError("error.invalid_input") from None
        params["id"] = clean_int(quest_id, 1, ID_MAX, "error.invalid_input")
        sql += " AND (gone, id) < (:day, :id)"   # everything after the bookmark in the order below
    sql += " ORDER BY gone DESC, id DESC"
    rows = db.execute(sql + ("" if words else " LIMIT :limit"), params | {"limit": ARCHIVE_SIZE + 1})
    if words:
        rows = (r for r in rows if words in r["title"].casefold() or words in (r["note"] or "").casefold())
    page = list(itertools.islice(rows, ARCHIVE_SIZE + 1))   # one more than shown: is there a next page?
    bonus = project_bonuses(db, uid) if any(r["kind"] == "project" for r in page) else {}
    entries = [project_summary(db, r, bonus) if r["kind"] == "project" else todo_summary(r) for r in page[:ARCHIVE_SIZE]]
    last = page[ARCHIVE_SIZE - 1] if len(page) > ARCHIVE_SIZE else None
    return {"entries": entries, "next": f"{last['gone']},{last['id']}" if last else None}


def archived_project(db, uid, now, project_id):
    """One finished project of the archive with its note and its done tasks, read only.
    Only what the archive lists (finished before today), anything else is "not found"."""
    p = archive_entry(db, uid, now, project_id, "project", "error.project_not_found")
    return project_summary(db, p, project_bonuses(db, uid)) | {
        "note": p["note"] or "", "task_list": [todo_summary(t) for t in finished_tasks(db, p)]}


def archive_entry(db, uid, now, quest_id, show="all", error="error.quest_not_found"):
    """One quest the archive lists (with this filter), else GameError(error)."""
    quest_id = clean_int(quest_id, 1, ID_MAX, error)
    q = db.execute(archive_query(show) + " AND id = :id",
                   {"uid": uid, "today": today_of(db, uid, now).isoformat(), "id": quest_id}).fetchone()
    if not q:
        raise GameError(error)
    return q


def archived_copy(db, uid, now, quest_id):
    """A done to-do of the archive as values for a copy (copy_values). Not a project: it would need its
    tasks and deadline copied too (like "duplicate" in the quest list)."""
    q = archive_entry(db, uid, now, quest_id)
    if q["kind"] == "project":
        raise GameError("error.quest_not_found")
    return copy_values(db, q)


def copy_values(db, q):
    """What the app's edit form needs to make a copy of a quest that is gone ("duplicate", startCopy in
    quest-form.js). The copy itself is a new quest (add_quest with all its rules): new streak, no done
    days, so copying gains nothing."""
    return {k: q[k] for k in ("id", "kind", "title", "weight", "rhythm", "due", "week_goal", "note")} | {
        "bad": bool(q["bad"]), "checklist": [{"text": c["text"]} for c in checklist_rows(db, q["id"])],
        "labels": quest_label_ids(db, q["id"])}   # like "duplicate" in the quest list; deleted labels are gone from it


def purge_quest(db, uid, now, quest_id):
    """Erases an archived quest for good. Only what the archive lists, so only what is final (done before
    today): nothing in today's battle can change."""
    erase(db, uid, today_of(db, uid, now).isoformat(), [archive_entry(db, uid, now, quest_id)["id"]])
    db.commit()


def erase(db, uid, day, quest_ids):
    """Erases quests for good: title, note, checklist and labels. The caller checks that they are final
    and commits. The rows stay with their days, streaks and weight, so statistics, boss HP and
    old battles count exactly as before: erasing can never make a game look better.
    What belongs to them goes along, because it carries the same text: a project's tasks and "keep working
    on" daily, a habit's plan, and the originals of a quest that was moved (moved_to).
    Their titles also go from old battles and the chronicle, all in one pass (erase_titles).
    `purged` (the day) marks them: never in the archive or trash bin again, never editable (own_quest)."""
    if not quest_ids:
        return
    belongs = {}   # quest id -> what goes along with it
    for r in db.execute("SELECT id, habit_id, project_id, moved_to FROM quests WHERE user_id = ?"
                        " AND (habit_id IS NOT NULL OR project_id IS NOT NULL OR moved_to IS NOT NULL)", (uid,)):
        for parent in {r["habit_id"], r["project_id"], r["moved_to"]} - {None}:
            belongs.setdefault(parent, []).append(r["id"])
    ids, waiting = set(), list(quest_ids)
    while waiting:   # each id once, so a circle in a hand-made backup file can't run forever
        quest_id = waiting.pop()
        if quest_id not in ids:
            ids.add(quest_id)
            waiting += belongs.get(quest_id, [])
    rows = [(i,) for i in sorted(ids)]
    titles = {db.execute("SELECT title FROM quests WHERE id = ?", row).fetchone()[0] for row in rows}
    db.executemany("UPDATE quests SET title = '', note = NULL, purged = ? WHERE id = ?", [(day, *row) for row in rows])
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
