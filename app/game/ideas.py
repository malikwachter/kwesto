"""Ideas: noted, but not promised yet. No XP, no attacks, no part in milestones, the raid boss or a project's end.
An idea belongs to a project or to none. "Plan" (plan_idea) makes it a real quest, and an open to-do can go
back to being an idea (to_idea). Gone ideas lie in the archive or trash bin like quests (chronicle.py).
Columns of an idea: gone = the day it left the lists (empty = it is there), trashed as on quests,
along = 1: it went along with its project and shows inside the project's entry instead of on its own.
"""
import json
from datetime import date, timedelta

from .knobs import CHECKLIST_MAX_ITEMS, CHECKLIST_TEXT_MAX, ID_MAX, IDEAS_MAX, PROJECT_NOTE_MAX, QUICK_ADD_MAX
from .core import clean_int, clean_text, GameError, own_quest, today_of
from .labels import clean_quest_labels
from .projects import open_project
from .quests import add_quest, checklist_rows, clean_note, clean_title, clean_weight, delete_quest


def own_idea(db, uid, idea_id):
    """An idea of this account that is still in a list, else GameError."""
    idea_id = clean_int(idea_id, 1, ID_MAX, "error.idea_not_found")
    row = db.execute("SELECT * FROM ideas WHERE id = ? AND user_id = ? AND gone IS NULL", (idea_id, uid)).fetchone()
    if not row:
        raise GameError("error.idea_not_found")
    return row


def set_idea_labels(db, idea_id, ids):
    """`ids` are checked already (clean_quest_labels)."""
    db.execute("DELETE FROM idea_labels WHERE idea_id = ?", (idea_id,))
    db.executemany("INSERT INTO idea_labels (idea_id, label_id, position) VALUES (?, ?, ?)",
                   [(idea_id, label_id, i) for i, label_id in enumerate(ids)])


def room_for(db, uid, n=1):
    """Raises when `n` more ideas would be too many."""
    if db.execute("SELECT count(*) FROM ideas WHERE user_id = ? AND gone IS NULL", (uid,)).fetchone()[0] + n > IDEAS_MAX:
        raise GameError("error.ideas_full", max=IDEAS_MAX)


def idea_project(db, uid, today, project_id):
    """The project an idea is put into (None = none): an open one, or one finished today."""
    if project_id in (None, "", 0):
        return None
    return open_project(db, uid, today, project_id, finished_ok=True)["id"]


def add_ideas(db, uid, now, lines, note=None, project_id=None, labels=None, checklist=None):
    """One idea per line, [{title, weight}], usually just one. Checked first, so a bad line makes none. Returns the ids.
    checklist [{text}]: only a copy from the archive has one, its steps start open."""
    if not isinstance(lines, list) or not 1 <= len(lines) <= QUICK_ADD_MAX or not all(isinstance(x, dict) for x in lines):
        raise GameError("error.invalid_input")
    today = today_of(db, uid, now).isoformat()
    checked = [(clean_title(x.get("title")), clean_weight(x.get("weight", 2))) for x in lines]
    note, project_id = clean_note(note), idea_project(db, uid, today, project_id)
    labels = clean_quest_labels(db, uid, labels or [])
    items = [i | {"done_day": None} for i in idea_items(json.dumps(checklist))]
    room_for(db, uid, len(checked))
    ids = []
    for title, weight in checked:
        ids.append(db.execute("INSERT INTO ideas (user_id, project_id, title, weight, note, checklist, created_day) VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (uid, project_id, title, weight, note, json.dumps(items) if items else None, today)).lastrowid)
        set_idea_labels(db, ids[-1], labels)
    db.commit()
    return ids


def edit_idea(db, uid, now, idea_id, title, weight, note=None, project_id=None, labels=None):
    """Everything counts at once: an idea does nothing in the game. note=None and labels=None keep them."""
    idea = own_idea(db, uid, idea_id)
    title, weight = clean_title(title), clean_weight(weight)
    note = idea["note"] if note is None else clean_note(note)
    today = today_of(db, uid, now).isoformat()
    over = db.execute("SELECT 1 FROM quests WHERE id = ? AND done_day < ?", (idea["project_id"], today)).fetchone()
    if over and project_id in (None, "", 0):   # the page shows it without its finished project (ideas_view): it keeps it
        project_id = idea["project_id"]
    elif project_id != idea["project_id"]:   # its own project may be finished meanwhile: then it can still be edited
        project_id = idea_project(db, uid, today, project_id)
    labels = None if labels is None else clean_quest_labels(db, uid, labels)
    db.execute("UPDATE ideas SET title = ?, weight = ?, note = ?, project_id = ? WHERE id = ?",
               (title, weight, note, project_id, idea["id"]))
    if labels is not None:
        set_idea_labels(db, idea["id"], labels)
    db.commit()


def remove_idea(db, uid, now, idea_id, archive=False):
    """Into the trash bin or the archive, at once: there is no day it would still count for."""
    idea = own_idea(db, uid, idea_id)
    today = today_of(db, uid, now).isoformat()
    db.execute("UPDATE ideas SET gone = ?, trashed = ? WHERE id = ?", (today, None if archive else today, idea["id"]))
    db.commit()


def to_idea(db, uid, now, quest_id, commit=True):
    """An open to-do or task goes back to being an idea (of the same project). For the game it is deleted, with every
    rule of that: it still counts today, and in its project's section for up to PROJECT_DELETED_DAYS. So this is no
    way out of tonight's attack. The idea keeps stars (also planned ones), note, labels and checklist; the
    date goes. The quest left behind remembers its idea (idea_id): it is no entry of the trash bin, and its
    texts are erased together with the idea. Returns (the idea's id, messages)."""
    q = own_quest(db, uid, quest_id, kind="todo")
    if q["done_day"]:
        raise GameError("error.idea_done")
    room_for(db, uid)
    today = today_of(db, uid, now).isoformat()
    # Ticks from today stay behind, like in move_quest: one tick must not count as work twice
    items = [{"text": c["text"], "done_day": c["done_day"] if c["done_day"] and c["done_day"] < today else None}
             for c in checklist_rows(db, q["id"])]
    weight = json.loads(q["pending"] or "{}").get("weight", q["weight"])
    idea_id = db.execute("INSERT INTO ideas (user_id, project_id, title, weight, note, checklist, created_day)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?)", (uid, q["project_id"], q["title"], weight, q["note"],
                                                           json.dumps(items) if items else None, today)).lastrowid
    db.execute("INSERT INTO idea_labels (idea_id, label_id, position) SELECT ?, label_id, position"
               " FROM quest_labels WHERE quest_id = ?", (idea_id, q["id"]))
    db.execute("UPDATE quests SET idea_id = ? WHERE id = ?", (idea_id, q["id"]))
    return idea_id, delete_quest(db, uid, now, q["id"], commit=commit)


def plan_idea(db, uid, now, idea_id, kind="todo", project_id=None):
    """The idea becomes a real quest: a to-do, a task (project_id) or a project of its own. It is a new quest by
    all the rules of add_quest. A project has no checklist, its steps are its tasks: the items go below its note.
    Was it a to-do with fewer stars until today? Then the new to-do has those today and the idea's from tomorrow on, as
    if they had been changed in its form: the way over an idea must not make them count earlier.
    Returns the new quest's id."""
    idea = own_idea(db, uid, idea_id)
    if kind not in ("todo", "project") or (kind == "project" and project_id is not None):
        raise GameError("error.invalid_input")
    note, items = idea["note"], idea_items(idea["checklist"])
    if kind == "project" and items:
        lines = "\n".join(f"- [{'x' if i['done_day'] else ' '}] {i['text']}" for i in items)
        note = f"{note or ''}\n\n{lines}".strip()[:PROJECT_NOTE_MAX]
    today = today_of(db, uid, now)
    was = db.execute("SELECT weight FROM quests WHERE idea_id = ? AND deleted_from > ?", (idea["id"], today.isoformat())).fetchone()
    later = kind == "todo" and was is not None and was["weight"] < idea["weight"]
    new_id = add_quest(db, uid, now, idea["title"], kind, was["weight"] if later else idea["weight"], project_id=project_id,
                       note=note, commit=False)
    if later:
        db.execute("UPDATE quests SET pending = ? WHERE id = ?",
                   (json.dumps({"weight": idea["weight"], "from": (today + timedelta(days=1)).isoformat()}), new_id))
    if kind == "todo":
        db.executemany("INSERT INTO checklist (quest_id, text, position, done_day) VALUES (?, ?, ?, ?)",
                       [(new_id, i["text"], n, i["done_day"]) for n, i in enumerate(items)])
    db.execute("INSERT INTO quest_labels (quest_id, label_id, position) SELECT ?, label_id, position"
               " FROM idea_labels WHERE idea_id = ?", (new_id, idea["id"]))
    # The to-do it once was belongs to the new quest from now on, like the original of a moved one
    db.execute("UPDATE quests SET moved_to = ?, idea_id = NULL WHERE idea_id = ?", (new_id, idea["id"]))
    db.execute("DELETE FROM idea_labels WHERE idea_id = ?", (idea["id"],))
    db.execute("DELETE FROM ideas WHERE id = ?", (idea["id"],))
    db.commit()
    return new_id


def idea_items(text):
    """An idea's kept checklist, [{text, done_day}]. Also reads one from a backup file, so it trusts nothing."""
    try:
        items = json.loads(text or "[]")
    except ValueError:
        items = []
    result = []
    for item in items[:CHECKLIST_MAX_ITEMS] if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            continue
        words = clean_text(item["text"][:CHECKLIST_TEXT_MAX], CHECKLIST_TEXT_MAX, missing=None)
        try:
            day = date.fromisoformat(item.get("done_day")).isoformat()
        except (TypeError, ValueError):
            day = None
        if words:
            result.append({"text": words, "done_day": day})
    return result
