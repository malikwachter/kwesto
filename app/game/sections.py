"""Sections: a project's tasks in named groups ("Interface", "Data"). Pure order for the project's page: no
milestones, bonus or boss of their own. A task is in one section of its project or in none (quests.section_id).
"""
from .knobs import ID_MAX, SECTION_NAME_MAX, SECTIONS_MAX
from .core import clean_int, clean_text, GameError, own_quest


def sections_view(db, uid):
    """Project id -> its sections in their order. folded: True or False = as the player left it, None = the page
    decides (open until all its tasks are done)."""
    result = {}
    for r in db.execute("SELECT * FROM sections WHERE user_id = ? ORDER BY position, id", (uid,)):
        result.setdefault(r["project_id"], []).append(
            {"id": r["id"], "name": r["name"], "folded": None if r["folded"] is None else bool(r["folded"])})
    return result


def own_section(db, uid, section_id):
    """A section of this account whose project is still there, else GameError."""
    section_id = clean_int(section_id, 1, ID_MAX, "error.section_not_found")
    row = db.execute("SELECT * FROM sections WHERE id = ? AND user_id = ?", (section_id, uid)).fetchone()
    if not row:
        raise GameError("error.section_not_found")
    own_quest(db, uid, row["project_id"], kind="project", error="error.section_not_found")
    return row


def clean_section(db, uid, section_id, project_id):
    """The section a task is put into (None = none): it must be one of the task's own project."""
    if section_id in (None, "", 0):
        return None
    row = own_section(db, uid, section_id)
    if row["project_id"] != project_id:
        raise GameError("error.section_not_found")
    return row["id"]


def clean_section_name(db, project_id, name, section_id=None):
    """1-40 characters, unique in the project, case ignored (in Python: SQLite's lower() knows no umlauts)."""
    name = clean_text(name, SECTION_NAME_MAX, "error.section_name_missing")
    for r in db.execute("SELECT id, name FROM sections WHERE project_id = ?", (project_id,)):
        if r["id"] != section_id and r["name"].lower() == name.lower():
            raise GameError("error.section_exists", name=r["name"])
    return name


def add_section(db, uid, project_id, name):
    """At the end of the project's sections. Returns its id."""
    project_id = own_quest(db, uid, project_id, kind="project", error="error.project_not_found")["id"]
    name = clean_section_name(db, project_id, name)
    count, last = db.execute("SELECT count(*), coalesce(max(position), 0) FROM sections WHERE project_id = ?", (project_id,)).fetchone()
    if count >= SECTIONS_MAX:
        raise GameError("error.sections_full", max=SECTIONS_MAX)
    section_id = db.execute("INSERT INTO sections (user_id, project_id, name, position) VALUES (?, ?, ?, ?)",
                            (uid, project_id, name, last + 1)).lastrowid
    db.commit()
    return section_id


def rename_section(db, uid, section_id, name):
    row = own_section(db, uid, section_id)
    db.execute("UPDATE sections SET name = ? WHERE id = ?", (clean_section_name(db, row["project_id"], name, row["id"]), row["id"]))
    db.commit()


def move_section(db, uid, section_id, up):
    """One place up or down among its project's sections. At the end already: nothing happens."""
    row = own_section(db, uid, section_id)
    ids = [r[0] for r in db.execute("SELECT id FROM sections WHERE project_id = ? ORDER BY position, id", (row["project_id"],))]
    at = ids.index(row["id"])
    to = min(max(at + (-1 if up else 1), 0), len(ids) - 1)
    ids[at], ids[to] = ids[to], ids[at]
    db.executemany("UPDATE sections SET position = ? WHERE id = ?", [(i + 1, section) for i, section in enumerate(ids)])
    db.commit()


def fold_section(db, uid, section_id, folded):
    """Folded, open or None (see sections_view). In the account, so phone and desktop show the same."""
    if folded not in (True, False, None):
        raise GameError("error.invalid_input")
    db.execute("UPDATE sections SET folded = ? WHERE id = ?", (folded if folded is None else int(folded), own_section(db, uid, section_id)["id"]))
    db.commit()


def delete_section(db, uid, section_id):
    """Its tasks stay, without a section."""
    row = own_section(db, uid, section_id)
    db.execute("UPDATE quests SET section_id = NULL WHERE section_id = ?", (row["id"],))
    db.execute("DELETE FROM sections WHERE id = ?", (row["id"],))
    db.commit()
