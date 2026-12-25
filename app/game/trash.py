"""The trash bin: everything deleted, read only, until it is erased for good (by hand, or by itself after a while).

What was finished is not here but in the archive (chronicle.py). Erasing takes only texts: days, streaks and
stars stay, so no number in the game changes (see erase).
"""
import json
from datetime import date

from .knobs import ARCHIVE_SIZE, ID_MAX, TRASH_DAYS
from .core import clean_int, day_plus, GameError, player, today_of
from .chronicle import copy_values, deleted_summary, erase

# What is in the bin (parameters :uid and :today). Each thing only once:
# - something deleted today still counts today, so it lands here tomorrow, like in the archive,
# - a project finished before it was deleted stays in the archive, with its done tasks,
# - a project's tasks deleted together with it are inside its entry; one deleted on its own is an entry,
# - a habit's plan and a "keep working on" daily went along with their habit or project,
# - a quest that was moved lives on as its copy (moved_to), so the original is no trash.
TRASH = """SELECT q.*, p.title AS project_title FROM quests q LEFT JOIN quests p ON p.id = q.project_id
    WHERE q.user_id = :uid AND q.deleted_from <= :today AND q.purged IS NULL AND q.moved_to IS NULL AND q.habit_id IS NULL
    AND NOT (q.kind = 'project' AND q.done_day IS NOT NULL)
    AND (q.project_id IS NULL OR (q.kind = 'todo' AND NOT (
        p.deleted_from IS q.deleted_from AND (p.done_day IS NULL OR q.done_day IS NOT NULL))))"""


def trash_days(db, uid):
    """After how many days an entry is erased by itself (the account's setting), 0 = never."""
    row = db.execute("SELECT prefs FROM accounts WHERE id = ?", (uid,)).fetchone()
    days = json.loads(row["prefs"]).get("trash_days") if row and row["prefs"] else None
    return days if type(days) is int and days in TRASH_DAYS else TRASH_DAYS[0]


def days_left(q, start, keep, today):
    """Days until this entry is erased by itself, None = never. Counted from the day it was deleted, but
    never from before `start` (player.trash_from): the first cleaning after an update or an import must
    not erase what was deleted long ago without a warning. At least 1: the day change does the cleaning,
    so an entry that is over since the setting was made shorter goes tomorrow."""
    if not keep:
        return None
    since = max(q["deleted_from"], start or "")
    return max(1, keep - (date.fromisoformat(today) - date.fromisoformat(since)).days)


def trash_count(db, uid, today):
    return db.execute(f"SELECT count(*) FROM ({TRASH})", {"uid": uid, "today": today}).fetchone()[0]


def trash(db, uid, now, after=None):
    """One page of the bin, the oldest first: what goes next is on top. after = "day,id" from the last
    page's "next", a bookmark like in the archive."""
    today = today_of(db, uid, now).isoformat()
    params, more = {"uid": uid, "today": today, "limit": ARCHIVE_SIZE + 1}, ""
    if after:
        day, _, quest_id = str(after).partition(",")
        try:
            params["day"] = date.fromisoformat(day).isoformat()
        except ValueError:
            raise GameError("error.invalid_input") from None
        params["id"] = clean_int(quest_id, 1, ID_MAX, "error.invalid_input")
        more = " WHERE (deleted_from, id) > (:day, :id)"
    page = db.execute(f"SELECT * FROM ({TRASH}){more} ORDER BY deleted_from, id LIMIT :limit", params).fetchall()
    start, keep = player(db, uid)["trash_from"], trash_days(db, uid)
    last = page[ARCHIVE_SIZE - 1] if len(page) > ARCHIVE_SIZE else None
    return {"entries": [trash_summary(db, q) | {"left": days_left(q, start, keep, today)} for q in page[:ARCHIVE_SIZE]],
            "count": trash_count(db, uid, today), "days": keep,
            "next": f"{last['deleted_from']},{last['id']}" if last else None}


def trash_summary(db, q):
    if q["kind"] in ("daily", "habit"):
        return deleted_summary(db, q)
    entry = {"id": q["id"], "kind": q["kind"], "title": q["title"], "weight": q["weight"], "created_day": q["created_day"],
             "deleted_day": day_plus(q["deleted_from"], -1), "due": q["due"]}
    if q["kind"] == "project":
        return entry | {"tasks": len(tasks_of(db, q))}
    return entry | {"done_day": q["done_day"], "project": q["project_title"]}   # project: None = a to-do of its own


def tasks_of(db, p):
    """The tasks that went along with a deleted project (the ones deleted earlier are entries of their own)."""
    return db.execute("SELECT id, title, weight, done_day FROM quests WHERE project_id = ? AND kind = 'todo'"
                      " AND deleted_from = ? AND purged IS NULL AND moved_to IS NULL ORDER BY id",
                      (p["id"], p["deleted_from"])).fetchall()


def trash_entry(db, uid, now, quest_id):
    """One quest that is in the bin, else GameError."""
    quest_id = clean_int(quest_id, 1, ID_MAX, "error.quest_not_found")
    q = db.execute(f"SELECT * FROM ({TRASH}) WHERE id = :id",
                   {"uid": uid, "today": today_of(db, uid, now).isoformat(), "id": quest_id}).fetchone()
    if not q:
        raise GameError("error.quest_not_found")
    return q


def trashed(db, uid, now, quest_id):
    """One entry opened. A project: its note and tasks, read only. Anything else: the values for "make a
    copy" (copy_values), the only way back: a new quest with a new streak, so deleting can't be undone
    after a day without it."""
    q = trash_entry(db, uid, now, quest_id)
    if q["kind"] != "project":
        return copy_values(db, q)
    return {"id": q["id"], "note": q["note"] or "",
            "task_list": [{"title": t["title"], "weight": t["weight"], "done": bool(t["done_day"])} for t in tasks_of(db, q)]}


def purge_trashed(db, uid, now, quest_id):
    """Erases one entry for good."""
    erase(db, uid, today_of(db, uid, now).isoformat(), [trash_entry(db, uid, now, quest_id)["id"]])
    db.commit()


def empty_trash(db, uid, now):
    """Erases everything in the bin for good."""
    today = today_of(db, uid, now).isoformat()
    erase(db, uid, today, [q["id"] for q in db.execute(TRASH, {"uid": uid, "today": today}).fetchall()])
    db.commit()


def clean_trash(db, uid, day):
    """The morning of `day`: erases what has been in the bin for the chosen number of days."""
    keep = trash_days(db, uid)
    last = day_plus(day, -keep)   # deleted on this day or before: over
    if keep and (player(db, uid)["trash_from"] or "") <= last:
        erase(db, uid, day, [q["id"] for q in db.execute(TRASH, {"uid": uid, "today": last}).fetchall()])
