"""Several open to-dos or tasks changed in one go, chosen in the list. Each by its normal rules, so it is never more
than the same thing done one by one. Ticking is left out on purpose: every tick is a moment of its own.
"""
from .knobs import ID_MAX, SEVERAL_MAX
from .core import clean_int, GameError, own_quest, pending_changes
from .ideas import to_idea
from .labels import clean_quest_labels, own_label, quest_label_ids, set_labels_of
from .quests import clean_weight, delete_quest, edit_quest, move_quest
from .sections import clean_section


def change_several(db, uid, now, ids, do, data):
    """do = "move" {project_id, section_id}, "weight" {weight}, "label" {label_id, on}, "idea", "archive" or "trash".
    All or nothing: saved once at the end, so an error in the middle (the request's rollback) changes none of them.
    Returns the messages."""
    if not isinstance(ids, list) or not 1 <= len(ids) <= SEVERAL_MAX or any(type(i) is not int for i in ids):
        raise GameError("error.invalid_input")
    ids = sorted(set(ids))   # oldest first, so moved ones keep their order
    quests = [own_quest(db, uid, i, kind="todo") for i in ids]
    if any(q["done_day"] for q in quests):   # ticked on another device meanwhile
        raise GameError("error.several_done")
    messages = []
    if do == "move":
        project_id = clean_int(data["project_id"], 1, ID_MAX, "error.project_not_found") if data.get("project_id") else None
        section_id = clean_section(db, uid, data.get("section_id"), project_id)
        for q in quests:
            new_id, more = move_quest(db, uid, now, q["id"], project_id, commit=False)
            db.execute("UPDATE quests SET section_id = ? WHERE id = ?", (section_id, new_id))
            messages += more
    elif do == "weight":
        weight = clean_weight(data.get("weight"))
        for q in quests:   # a date planned for tomorrow stays planned
            due = pending_changes(q["pending"]).get("due", q["due"])
            edit_quest(db, uid, now, q["id"], q["title"], weight, due=due, commit=False)
    elif do == "label":
        label_id = own_label(db, uid, clean_int(data.get("label_id"), 1, ID_MAX, "error.label_not_found"))["id"]
        for q in quests:
            labels = quest_label_ids(db, q["id"])   # one it has already keeps its place
            if data.get("on") is not True:
                labels = [i for i in labels if i != label_id]
            elif label_id not in labels:
                labels.append(label_id)
            set_labels_of(db, uid, [q["id"]], clean_quest_labels(db, uid, labels), commit=False)
    elif do == "idea":
        for q in quests:
            messages += to_idea(db, uid, now, q["id"], commit=False)[1]
    elif do in ("archive", "trash"):
        for q in quests:
            messages += delete_quest(db, uid, now, q["id"], archive=do == "archive", commit=False)
    else:
        raise GameError("error.invalid_input")
    db.commit()
    return messages
