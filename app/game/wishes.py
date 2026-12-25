"""The pet's wishes and the friendship that grows from them.

Some mornings the pet wishes for one of the quests due that day. Doing it on that day gives a heart,
not doing it costs nothing. FRIEND_HEARTS hearts are one level of friendship, then the next row begins.

Only the wish itself is stored (table wishes: quest and day). Whether it came true is read from the quest,
like everything else about a day: a tick taken back takes its heart along, and a tick made offline that
arrives a day later still brings one. Nothing has to be counted up or down.
"""
import json

from .knobs import FRIEND_HEARTS, WISH_CHANCE
from .core import day_plus, event, is_pause, msg, pet, pet_params, rng


def wants_wish(db, uid, day):
    """Is this a morning with a wish? Not on a pause day and not from a pet in its egg or a lonely one:
    lonely_since without a later return means it is still waiting for you."""
    p = pet(db, uid)
    if not p or is_pause(db, uid, day) or (p["lonely_since"] or "") > (p["back_on"] or ""):
        return False
    return rng.random() < WISH_CHANCE


def make_wish(db, uid, day, due):
    """Picks one of the quests `due` on `day` (rows, not done yet). They all existed before this morning, so nobody
    can add a tiny quest to please it. Plain dailies and to-dos only: habits, their plans and what belongs to a
    project tick themselves or in their own way."""
    ids = [q["id"] for q in due if q["kind"] in ("daily", "todo") and not q["habit_id"] and not q["project_id"]]
    if ids:
        db.execute("INSERT OR IGNORE INTO wishes (quest_id, day) VALUES (?, ?)", (rng.choice(ids), day))


def drop_odd_wishes(db, uid, today):
    """After an import: wishes for days to come go. A real game knows today's and, once the day is closed, tomorrow's;
    a file with more would promise a heart for every quest of the next weeks. And without a pet nobody wishes: all go."""
    last = day_plus(today, 1) if pet(db, uid) else ""
    db.execute("DELETE FROM wishes WHERE day > ? AND quest_id IN (SELECT id FROM quests WHERE user_id = ?)", (last, uid))


def hearts(db, uid):
    """All wishes that came true: the quest was done on the day of the wish."""
    return db.execute("SELECT count(*) FROM wishes w JOIN quests q ON q.id = w.quest_id WHERE q.user_id = ? AND (q.done_day = w.day"
                      " OR EXISTS (SELECT 1 FROM completions c WHERE c.quest_id = w.quest_id AND c.day = w.day))", (uid,)).fetchone()[0]


def friendship(count):
    """What `count` hearts are: the level, and how many hearts the row of the next one holds already."""
    return {"level": count // FRIEND_HEARTS + 1, "hearts": count % FRIEND_HEARTS, "of": FRIEND_HEARTS}


def wish_view(db, uid, day, quests, closed):
    """Today's wish for the page: the quest (one of visible_quests) and whether it is done. None without one, and when
    it can't come true any more: the quest was deleted or moved to other days, a pause day, the day is closed."""
    row = db.execute("SELECT w.quest_id FROM wishes w JOIN quests q ON q.id = w.quest_id WHERE q.user_id = ? AND w.day = ?",
                     (uid, day)).fetchone()
    q = next((q for q in quests if row and q["id"] == row["quest_id"]), None)
    if not q or not q["done"] and (closed or not q["due_today"] or is_pause(db, uid, day)):
        return None
    return {"id": q["id"], "title": q["title"], "done": q["done"]}


def wish_ticked(db, uid, now, quest_id, day, done):
    """A quest was ticked for `day`, or the tick was taken back: was it the wish? Returns the messages.
    A full row is a line in the chronicle; taking the tick back takes that line back too."""
    if not db.execute("SELECT 1 FROM wishes WHERE quest_id = ? AND day = ?", (quest_id, day)).fetchone():
        return []
    count, p = hearts(db, uid), pet(db, uid)
    if not done:
        full = db.execute("SELECT id, params FROM events WHERE user_id = ? AND key = 'event.friendship' ORDER BY id DESC LIMIT 1",
                          (uid,)).fetchone()
        if full and json.loads(full["params"])["level"] > friendship(count)["level"]:
            db.execute("DELETE FROM events WHERE id = ?", (full["id"],))
        return []
    if count % FRIEND_HEARTS:
        return [msg("msg.wish", **pet_params(p))]
    level = friendship(count)["level"]
    event(db, uid, now, "event.friendship", level=level, **pet_params(p))
    return [msg("msg.friendship", level=level, **pet_params(p))]
