"""Links in notes: [[#12]] stands for quest number 12, and the page shows its title instead. The number is written by
a button in the note's toolbar. Two brackets on purpose: a plain "#12" in a note is just text.
"""
import re

from .core import GameError, today_of
from .chronicle import gone_entry, summaries

NOTE_LINK = re.compile(r"\[\[#(\d{1,18})\]\]")
LINKED = "%[[#%"   # for SQL's LIKE: only notes with a link are read


def note_links(db, uid):
    """The targets of all links in the notes of the quest page (for the state)."""
    rows = db.execute("SELECT note FROM quests WHERE user_id = :uid AND deleted_from IS NULL AND note LIKE :linked"
                      " UNION ALL SELECT note FROM ideas WHERE user_id = :uid AND gone IS NULL AND note LIKE :linked",
                      {"uid": uid, "linked": LINKED})
    return link_targets(db, uid, *(r[0] for r in rows))


def link_targets(db, uid, *notes):
    """Number -> what it leads to: {"id", "title", "done"}, "id" as in the archive ("12", an idea "i12"). Numbers that
    lead nowhere (erased, another account's) are left out: the page shows them as plain text."""
    targets = {}
    for number in {int(n) for note in notes for n in NOTE_LINK.findall(note or "")}:
        q = where_now(db, uid, number)
        if q:
            targets[number] = q
    return targets


def where_now(db, uid, number):
    """The quest behind a number. A moved one got a new number, one that went back to an idea is that idea. A habit's
    plan and a project's "keep working on" daily have no title of their own: they lead to their habit or project."""
    seen = set()   # a circle in a hand-made backup file can't run forever
    while number not in seen:
        seen.add(number)
        q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ? AND purged IS NULL", (number, uid)).fetchone()
        if not q:
            return None
        if q["idea_id"]:
            i = db.execute("SELECT id, title FROM ideas WHERE id = ? AND user_id = ?", (q["idea_id"], uid)).fetchone()
            return i and {"id": f"i{i['id']}", "title": i["title"], "done": False}
        owner = q["habit_id"] or (q["kind"] == "daily" and q["project_id"])
        if not q["moved_to"] and not owner:
            return {"id": str(q["id"]), "title": q["title"], "done": q["kind"] in ("todo", "project") and bool(q["done_day"])}
        number = q["moved_to"] or owner
    return None


def linked_entry(db, uid, now, ref):
    """The archive's or trash bin's entry for a link's target that left the quest page (ref: its "id" above).
    A project's task has none of its own there, nor an idea that went along with it: then the project's."""
    try:
        row = gone_entry(db, uid, now, ref)
    except GameError:
        table = "ideas" if ref.startswith("i") else "quests"
        q = db.execute(f"SELECT project_id FROM {table} WHERE id = ? AND user_id = ?", (int(ref.removeprefix("i")), uid)).fetchone()
        if not q or not q["project_id"]:
            raise
        row = gone_entry(db, uid, now, str(q["project_id"]))
    return {"entry": summaries(db, uid, [row], today_of(db, uid, now).isoformat())[0], "trashed": row["trashed"] is not None}


def renumber_links(note, ids, longest):
    """A note from a backup: its quests got new numbers (old -> new). A link to none of them becomes plain text.
    The new numbers can be longer. A note above its limit could not be saved any more, so then the last links
    become plain text too, as many as it takes."""
    first, *rest = NOTE_LINK.split(note)   # text, number, text, number, … text
    links = [f"[[#{ids[int(n)]}]]" if int(n) in ids else f"#{n}" for n in rest[::2]]
    texts = rest[1::2]
    too_long = len(first) + sum(map(len, links + texts)) - longest
    for i in reversed(range(len(links))):
        if too_long <= 0:
            break
        plain = links[i].strip("[]")
        too_long -= len(links[i]) - len(plain)
        links[i] = plain
    return (first + "".join(link + text for link, text in zip(links, texts)))[:longest]
