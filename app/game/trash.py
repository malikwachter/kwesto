"""The trash bin: what the player threw away, read only, until it is erased for good (by hand, or by itself after
a while). It shares everything about "gone from the quest list" with the archive (chronicle.py): `trashed` on a
quest says which of the two it is in. Moving between them only changes where the entry lies, never the game.
"""
import json
from datetime import date

from .knobs import ARCHIVE_SIZE, TRASH_DAYS
from .core import day_plus, today_of
from .chronicle import ARCHIVED, bookmark, erase, gone_entry, OVER, summaries, TRASHED


def trash_days(db, uid):
    """After how many days an entry is erased by itself (the account's setting), 0 = never."""
    row = db.execute("SELECT prefs FROM accounts WHERE id = ?", (uid,)).fetchone()
    days = json.loads(row["prefs"]).get("trash_days") if row and row["prefs"] else None
    return days if type(days) is int and days in TRASH_DAYS else TRASH_DAYS[0]


def days_left(q, keep, today):
    """Days until this entry is erased by itself, None = never. At least 1: the day change does the cleaning,
    so an entry that is over since the setting was made shorter goes tomorrow."""
    if not keep:
        return None
    since = min(q["trashed"], today)   # thrown away today: its days start tomorrow
    return max(1, keep - (date.fromisoformat(today) - date.fromisoformat(since)).days)


def trash_count(db, uid, today, only=""):
    return db.execute(f"SELECT count(*) FROM ({TRASHED}{only})", {"uid": uid, "today": today}).fetchone()[0]


def trash(db, uid, now, after=None):
    """One page of the bin, the oldest first: what goes next is on top. after = "day,id" from the last
    page's "next", a bookmark like in the archive."""
    today = today_of(db, uid, now).isoformat()
    sql, params = TRASHED, {"uid": uid, "today": today, "limit": ARCHIVE_SIZE + 1}
    if after:
        params |= bookmark(after)
        sql += " AND (trashed, id) > (:day, :id)"
    rows = db.execute(sql + " ORDER BY trashed, id LIMIT :limit", params).fetchall()
    page, keep = rows[:ARCHIVE_SIZE], trash_days(db, uid)
    return {"entries": [entry | {"left": days_left(q, keep, today)} for q, entry in zip(page, summaries(db, uid, page, today))],
            "over": trash_count(db, uid, today, OVER), "days": keep,   # over: how many "empty" would erase
            "next": f"{page[-1]['trashed']},{page[-1]['id']}" if len(rows) > ARCHIVE_SIZE else None}


def to_trash(db, uid, now, quest_id):
    """From the archive into the trash bin. Its days start today."""
    q = gone_entry(db, uid, now, quest_id, ARCHIVED)
    db.execute("UPDATE quests SET trashed = ? WHERE id = ?", (today_of(db, uid, now).isoformat(), q["id"]))
    db.commit()


def to_archive(db, uid, now, quest_id):
    """From the trash bin into the archive, where nothing is erased by itself. Not back into the quest list:
    a day without the quest would cost nothing. The way back is a copy with a new streak."""
    q = gone_entry(db, uid, now, quest_id, TRASHED)
    db.execute("UPDATE quests SET trashed = NULL WHERE id = ?", (q["id"],))
    db.commit()


def purge_quest(db, uid, now, quest_id):
    """Erases one entry of the bin for good. Not one that still counts today: tonight's battle needs its name."""
    erase(db, uid, today_of(db, uid, now).isoformat(), [gone_entry(db, uid, now, quest_id, TRASHED + OVER)["id"]])
    db.commit()


def empty_trash(db, uid, now):
    """Erases everything in the bin for good, except what still counts today."""
    today = today_of(db, uid, now).isoformat()
    erase(db, uid, today, [q["id"] for q in db.execute(TRASHED + OVER, {"uid": uid, "today": today}).fetchall()])
    db.commit()


def clean_trash(db, uid, day):
    """The morning of `day`: erases what has been in the bin for the chosen number of days."""
    keep = trash_days(db, uid)
    if keep:
        rows = db.execute(TRASHED + OVER + " AND trashed <= :last", {"uid": uid, "today": day, "last": day_plus(day, -keep)})
        erase(db, uid, day, [q["id"] for q in rows.fetchall()])
