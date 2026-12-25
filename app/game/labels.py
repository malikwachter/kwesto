"""Labels: the player's own colored categories ("Bug", "Paperwork") for quests of every kind.
Pure order for the lists' filter: no game effect anywhere (battle, pay, statistics, Home Assistant).
"""
from .knobs import ID_MAX, LABEL_COLORS, LABEL_NAME_MAX, LABELS_MAX, LABELS_PER_QUEST
from .core import clean_int, clean_text, GameError, own_quest


def labels_view(db, uid):
    """The account's labels in their order (for the page's state)."""
    return [dict(r) for r in db.execute("SELECT id, name, color FROM labels WHERE user_id = ? ORDER BY position, id", (uid,))]


def own_label(db, uid, label_id):
    row = db.execute("SELECT * FROM labels WHERE id = ? AND user_id = ?", (label_id, uid)).fetchone()
    if not row:
        raise GameError("error.label_not_found")
    return row


def clean_label(db, uid, name, color, label_id=None):
    """Name (1-20 characters, unique per account, case ignored) and color (1-8)."""
    name = clean_text(name, LABEL_NAME_MAX, "error.label_name_missing")
    color = clean_int(color, 1, LABEL_COLORS, "error.invalid_input")
    same = db.execute("SELECT id FROM labels WHERE user_id = ? AND lower(name) = lower(?) AND id IS NOT ?",
                      (uid, name, label_id)).fetchone()
    if same:
        raise GameError("error.label_exists", name=name)
    return name, color


def add_label(db, uid, name, color):
    name, color = clean_label(db, uid, name, color)
    if db.execute("SELECT count(*) FROM labels WHERE user_id = ?", (uid,)).fetchone()[0] >= LABELS_MAX:
        raise GameError("error.labels_full", max=LABELS_MAX)
    position = db.execute("SELECT coalesce(max(position), 0) + 1 FROM labels WHERE user_id = ?", (uid,)).fetchone()[0]
    label_id = db.execute("INSERT INTO labels (user_id, name, color, position) VALUES (?, ?, ?, ?)",
                          (uid, name, color, position)).lastrowid
    db.commit()
    return label_id


def edit_label(db, uid, label_id, name, color):
    own_label(db, uid, label_id)
    name, color = clean_label(db, uid, name, color, label_id)
    db.execute("UPDATE labels SET name = ?, color = ? WHERE id = ?", (name, color, label_id))
    db.commit()


def delete_label(db, uid, label_id):
    """Takes the label off every quest and idea; they stay."""
    own_label(db, uid, label_id)
    db.execute("DELETE FROM quest_labels WHERE label_id = ?", (label_id,))
    db.execute("DELETE FROM idea_labels WHERE label_id = ?", (label_id,))
    db.execute("DELETE FROM labels WHERE id = ?", (label_id,))
    db.commit()


def clean_quest_labels(db, uid, label_ids):
    """A quest's labels as the form sends them: a list of own label ids, at most LABELS_PER_QUEST.
    Checked before a quest is made, so a wrong list makes no quest at all."""
    # ID_MAX: a bigger number is no id, and SQLite could not even look it up (OverflowError)
    if not isinstance(label_ids, list) or any(type(i) is not int or not 0 < i <= ID_MAX for i in label_ids):
        raise GameError("error.invalid_input")
    ids = list(dict.fromkeys(label_ids))   # the same one twice counts once, the order stays
    if len(ids) > LABELS_PER_QUEST:
        raise GameError("error.labels_per_quest", max=LABELS_PER_QUEST)
    for label_id in ids:
        own_label(db, uid, label_id)
    return ids


def set_quest_labels(db, uid, quest_id, label_ids):
    """Replaces a quest's labels. Right away, also for today: labels change nothing in the game."""
    set_labels_of(db, uid, [quest_id], clean_quest_labels(db, uid, label_ids))


def set_labels_of(db, uid, quest_ids, ids, commit=True):
    """The same labels (checked already: clean_quest_labels) on several own quests, saved once."""
    for quest_id in quest_ids:
        own_quest(db, uid, quest_id)
        db.execute("DELETE FROM quest_labels WHERE quest_id = ?", (quest_id,))
        db.executemany("INSERT INTO quest_labels (quest_id, label_id, position) VALUES (?, ?, ?)",
                       [(quest_id, label_id, i) for i, label_id in enumerate(ids)])
    if commit:
        db.commit()


def quest_label_ids(db, quest_id):
    return [r[0] for r in db.execute("SELECT label_id FROM quest_labels WHERE quest_id = ? ORDER BY position", (quest_id,))]


def copy_labels(db, from_id, to_id):
    """A moved quest (a copy plus deleting the original) keeps its labels."""
    db.execute("INSERT INTO quest_labels (quest_id, label_id, position) SELECT ?, label_id, position"
               " FROM quest_labels WHERE quest_id = ?", (to_id, from_id))
