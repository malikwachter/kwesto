"""Series: projects that follow one another (quests.follows_id, "Website v1.2" → "Website v1.3"), what happens when
a project is finished (its ideas, a look back, a follow-up) and the look back itself. A series pays nothing, else
cutting projects into pieces would be worth it. Every part has at most one follow-up, and never a circle.
"""
import re

from .knobs import ID_MAX, LOOK_BACK_MAX, SERIES_SHOWN, TITLE_MAX
from .core import clean_int, day_plus, GameError, pending_changes, player, today_of
from .projects import days_until, milestones_of
from .quests import add_quest, clean_note
from .chronicle import project_bonuses, project_summary


# ---------------------------------------------------------------------------
# Reading a series
# ---------------------------------------------------------------------------
def counts_as_part(p):
    """Finished or still running. One that was removed unfinished is no part: the series closes over it."""
    return p["done_day"] is not None or p["deleted_from"] is None


def series_links(db, uid):
    """(projects by id, id -> the part before it, id -> the part after it) of the whole account, removed ones
    skipped. Read in one go: a series is short, but every project on the page asks for its own."""
    parts = {p["id"]: p for p in db.execute(   # not the notes: they can be long, and this runs with every state
        "SELECT id, follows_id, title, done_day, deleted_from, purged, went_well, next_time FROM quests"
        " WHERE user_id = ? AND kind = 'project' ORDER BY id", (uid,))}
    before, after = {}, {}
    for p in parts.values():
        if not counts_as_part(p):
            continue
        at, seen = p["follows_id"], {p["id"]}
        while at in parts and at not in seen and not counts_as_part(parts[at]):
            seen.add(at)
            at = parts[at]["follows_id"]
        if at in parts and at not in seen and at not in after:
            before[p["id"]], after[at] = at, p["id"]
    return parts, before, after


def chain_of(links, project_id):
    """The ids of the project's series, oldest first; just itself without one. Each id once, so a circle can't run
    forever (the import cuts them, clean_links)."""
    _, before, after = links
    chain = [project_id]
    while before.get(chain[0], project_id) not in chain:
        chain.insert(0, before[chain[0]])
    while after.get(chain[-1], project_id) not in chain:
        chain.append(after[chain[-1]])
    return chain


def series_view(links, p):
    """What a project's page shows of its series: the last parts, how many came before them, and the look back of
    the part before this one. None without a series."""
    parts, before, _ = links
    chain = chain_of(links, p["id"])
    if len(chain) < 2:
        return None
    last = parts[before[p["id"]]] if p["id"] in before else None
    return {"parts": [{"id": i, "title": parts[i]["title"], "done": parts[i]["done_day"] is not None} for i in chain[-SERIES_SHOWN:]],
            "more": max(0, len(chain) - SERIES_SHOWN), "before": last["id"] if last else None,
            "look": {k: last[k] for k in ("title", "went_well", "next_time")}
            if last and (last["went_well"] or last["next_time"]) else None}


def series(db, uid, now, project_id):
    """The series window: every part, newest first. A finished one with its archive line, so it can be opened there
    (counts = it still counts today, as in the archive's own lines)."""
    today = today_of(db, uid, now).isoformat()
    links = series_links(db, uid)
    p = own_part(db, uid, project_id)
    bonus = project_bonuses(db, uid)
    result = []
    for i in reversed(chain_of(links, p["id"])):
        q = db.execute("SELECT * FROM quests WHERE id = ?", (i,)).fetchone()
        part = project_summary(db, q, bonus) if q["done_day"] else {"id": q["id"], "kind": "project", "title": q["title"],
                                                                    "done_day": None, "due": q["due"]}
        part |= {"erased": q["purged"] is not None, "trashed": q["trashed"] is not None, "counts": q["done_day"] == today,
                 "early": days_until(q["done_day"], q["due"]) if q["done_day"] and q["due"] else None}
        if not q["done_day"]:
            done, total = db.execute("SELECT count(done_day), count(*) FROM quests WHERE project_id = ? AND kind = 'todo'"
                                     " AND deleted_from IS NULL", (i,)).fetchone()
            part |= {"tasks": total, "tasks_done": done}
        result.append(part)
    return result


def own_part(db, uid, project_id, finished=False):
    """A project of this account that can be part of a series, also from the archive or trash bin, else GameError."""
    project_id = clean_int(project_id, 1, ID_MAX, "error.project_not_found")
    p = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ? AND kind = 'project' AND purged IS NULL",
                   (project_id, uid)).fetchone()
    if not p or not counts_as_part(p) or (finished and not p["done_day"]):
        raise GameError("error.project_not_found")
    return p


# ---------------------------------------------------------------------------
# "Continues …": linking projects later
# ---------------------------------------------------------------------------
def earlier_parts(db, uid, project_id=None):
    """What a project can continue: finished ones without another follow-up, newest first. project_id None: a new
    project. Its own later parts are left out, that would be a circle."""
    links = series_links(db, uid)
    parts, before, after = links
    chain = chain_of(links, own_part(db, uid, project_id)["id"]) if project_id else []
    later = chain[chain.index(int(project_id)):] if project_id else []
    free = [p for p in parts.values() if p["done_day"] and not p["purged"] and p["id"] not in later
            and (p["id"] not in after or before.get(project_id) == p["id"])]
    return [{"id": p["id"], "title": p["title"]} for p in sorted(free, key=lambda p: (p["done_day"], p["id"]), reverse=True)]


def check_follows(db, uid, follows, project_id=None):
    """The id of a project that can be continued, else GameError."""
    follows = own_part(db, uid, follows, finished=True)["id"]
    if follows not in {x["id"] for x in earlier_parts(db, uid, project_id)}:
        raise GameError("error.series_taken")
    return follows


def set_follows(db, uid, project_id, follows, commit=True):
    """Links a project (open or finished) to the one it continues, None = to none."""
    p = own_part(db, uid, project_id)
    before = series_links(db, uid)[1].get(p["id"])
    if follows in (None, "", 0):
        follows = None
    elif follows != before:   # the part it has already may be erased meanwhile: it stays
        follows = check_follows(db, uid, follows, p["id"])
    if follows != before:
        db.execute("UPDATE quests SET follows_id = ? WHERE id = ?", (follows, p["id"]))
    if commit:
        db.commit()


def clean_links(db, uid):
    """After an import: a hand-made file could link projects in a circle or give one two follow-ups. Those links go."""
    links = {r["id"]: r["follows_id"] for r in db.execute(
        "SELECT id, follows_id FROM quests WHERE user_id = ? AND follows_id IS NOT NULL ORDER BY id", (uid,))}
    projects = {r[0] for r in db.execute("SELECT id FROM quests WHERE user_id = ? AND kind = 'project'", (uid,))}
    for project_id in list(links):
        at, seen = project_id, set()
        while at in links and at not in seen:
            seen.add(at)
            at = links[at]
        if at == project_id or project_id not in projects or links[project_id] not in projects:
            del links[project_id]
            db.execute("UPDATE quests SET follows_id = NULL WHERE id = ?", (project_id,))
    before = series_links(db, uid)[1]
    for project_id in links:
        p = db.execute("SELECT * FROM quests WHERE id = ?", (project_id,)).fetchone()
        if counts_as_part(p) and project_id not in before:
            db.execute("UPDATE quests SET follows_id = NULL WHERE id = ?", (project_id,))


# ---------------------------------------------------------------------------
# A project is finished
# ---------------------------------------------------------------------------
def next_title(title):
    """A number at the end counts up: "v1.2" → "v1.3", "Part 9" → "Part 10", "Trip (2)" → "Trip (3)". Else "… (2)"."""
    found = re.search(r"([0-9]{1,9})(\)?)$", title)
    if found:
        end = str(int(found[1]) + 1).zfill(len(found[1])) + found[2]
        title = title[:found.start()]
    else:
        end = " (2)"
    return title[:TITLE_MAX - len(end)] + end


def work_of_project(db, project_id):
    """Its "keep working on" daily, if it wasn't removed before."""
    return db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'daily' AND deleted_from IS NULL"
                      " ORDER BY id DESC LIMIT 1", (project_id,)).fetchone()


def keeps_streak(p, today):
    """The daily's streak goes on only without a gap: the follow-up is made on the day of the finish or the next."""
    return today <= day_plus(p["done_day"], 1)


def streak_taken(db, work_id):
    """Has a follow-up's daily taken over this one's streak (streak_from), or one that took it over from that one?
    Only one of them may live, else unlinking a follow-up and making another would multiply the streak. A removed
    one gives it back: a follow-up made by mistake must not cost it. Not once it was done: something removed today
    still counts today, so making and removing follow-ups would pay the streak bonus again and again."""
    return db.execute("WITH RECURSIVE heirs (id) AS (SELECT id FROM quests WHERE streak_from = ? UNION"
                      " SELECT q.id FROM quests q JOIN heirs h ON q.streak_from = h.id)"
                      " SELECT 1 FROM quests WHERE id IN heirs AND (deleted_from IS NULL"
                      " OR EXISTS (SELECT 1 FROM completions WHERE quest_id = quests.id))", (work_id,)).fetchone() is not None


def open_ideas(db, project_id):
    """How many ideas still belong to it. On the quest page they show without a project once it is over, but it keeps
    them, so a follow-up can take them along at any time."""
    return db.execute("SELECT count(*) FROM ideas WHERE project_id = ? AND gone IS NULL", (project_id,)).fetchone()[0]


def follow_offer(db, uid, now, project_id):
    """What the window "project finished" and the button "Follow-up" show, before anything is made.
    follow None: it has one already."""
    p = own_part(db, uid, project_id, finished=True)
    links = series_links(db, uid)
    work = work_of_project(db, p["id"])
    today = today_of(db, uid, now).isoformat()
    paid = project_summary(db, p, project_bonuses(db, uid))
    return {"id": p["id"], "title": p["title"], "xp": paid["xp"], "gold": paid["gold"], "crit": paid["crit"],
            "ideas": open_ideas(db, p["id"]), "went_well": p["went_well"], "next_time": p["next_time"],
            "follow": None if p["id"] in links[2] else {
                "title": next_title(p["title"]), "note": bool(p["note"]),
                # The tick of today only joins the streak at the day change, so it isn't in this number yet
                "work": None if not work else {"streak": work["streak"] if keeps_streak(p, today) and not streak_taken(db, work["id"]) else None}}}


def wants_window(db, p, view, today):
    """Should the page open the window by itself? Finished today, not answered yet, and there is something to
    decide: ideas are left or it is part of a series."""
    return p["done_day"] == today and not p["finish_seen"] and (view is not None or open_ideas(db, p["id"]) > 0)


def finish_project(db, uid, now, project_id, data):
    """The answers of that window, and later the look back from the archive. Only the keys that are sent change:
    went_well, next_time: the look back ("" removes it).
    ideas "along": the ideas left go with the project. Else they stay on the quest page.
    follow {title, due, ideas, shape, note, work}: makes the follow-up.
    All or nothing. Returns the follow-up's id or None."""
    p = own_part(db, uid, project_id, finished=True)
    today = today_of(db, uid, now).isoformat()
    for column in ("went_well", "next_time"):
        if column in data:
            db.execute(f"UPDATE quests SET {column} = ? WHERE id = ?", (clean_note(data[column], LOOK_BACK_MAX), p["id"]))
    new_id = None
    if data.get("follow") is not None:
        if not isinstance(data["follow"], dict):
            raise GameError("error.invalid_input")
        new_id = add_follow_up(db, uid, now, p, data["follow"], today)
    if data.get("ideas") == "along":
        db.execute("UPDATE ideas SET gone = ?, along = 1 WHERE project_id = ? AND gone IS NULL", (day_plus(p["done_day"], 1), p["id"]))
    db.execute("UPDATE quests SET finish_seen = 1 WHERE id = ?", (p["id"],))
    db.commit()
    return new_id


def add_follow_up(db, uid, now, p, wanted, today):
    """The next part: a new project by all the rules of add_quest, with a deadline of its own. It takes along what
    is ticked: ideas, shape (stars, milestones, labels, empty sections), note, work (the daily). No tasks, they are done."""
    if p["id"] in series_links(db, uid)[2]:
        raise GameError("error.series_taken")
    shape = wanted.get("shape") is True
    new_id = add_quest(db, uid, now, wanted.get("title"), "project",
                       pending_changes(p["pending"]).get("weight", p["weight"]) if shape and p["pending"] else p["weight"] if shape else 2,
                       due=wanted.get("due"), milestones=milestones_of(p) if shape else None,
                       note=p["note"] if wanted.get("note") is True else None, commit=False)
    db.execute("UPDATE quests SET follows_id = ? WHERE id = ?", (p["id"], new_id))
    if shape:
        db.execute("INSERT INTO quest_labels (quest_id, label_id, position) SELECT ?, label_id, position"
                   " FROM quest_labels WHERE quest_id = ?", (new_id, p["id"]))
        db.execute("INSERT INTO sections (user_id, project_id, name, position) SELECT user_id, ?, name, position"
                   " FROM sections WHERE project_id = ?", (new_id, p["id"]))
    if wanted.get("ideas") is True:
        db.execute("UPDATE ideas SET project_id = ? WHERE project_id = ? AND gone IS NULL", (new_id, p["id"]))
    work = work_of_project(db, p["id"])
    if wanted.get("work") is True and work:
        take_work_along(db, uid, now, p, work, new_id, today)
    return new_id


def take_work_along(db, uid, now, p, work, new_id, today):
    """The follow-up gets a "keep working on" daily with the same rhythm and reminder. Its streak goes on:
    - Made on the day of the finish, it starts tomorrow (the old one still counts today) and gets the streak at the
      day change, only if the old project is still finished then (hand_over). Else a tick taken back would leave two
      dailies with the same streak. Once the day is closed the finish is final: then it gets it at once.
    - Made the day after, it starts today, or a missed day would be skipped.
    - Made later, or while another follow-up's daily has the streak (streak_taken), it is a new daily with streak 0.
    streak_from stays for good: it says where the streak went."""
    same_day = p["done_day"] == today
    start = day_plus(today, 1) if same_day else today
    rhythm_expr = pending_changes(work["pending"]).get("rhythm", work["rhythm"]) if work["pending"] else work["rhythm"]
    daily = add_quest(db, uid, now, "", "daily", rhythm_expr=rhythm_expr, start=start, work_of=new_id, commit=False,
                      reminder={"remind_time": work["remind_time"], "remind_on": bool(work["remind_on"])})
    if not keeps_streak(p, today) or streak_taken(db, work["id"]):
        return
    # add_quest moves the start to tomorrow when the reminder's time is over: not here, the streak is at stake today
    db.execute("UPDATE quests SET start_day = ?, streak_from = ? WHERE id = ?", (start, work["id"], daily))
    if not same_day or player(db, uid)["settled_until"] >= today:
        db.execute("UPDATE quests SET streak = ?, best_streak = ? WHERE id = ?", (work["streak"], work["best_streak"], daily))


def hand_over(db, uid, day):
    """Right after `day` was settled: a daily made that day for the follow-up of a project finished that day takes over
    the streak (see take_work_along). If the old project was opened again, its own daily goes on and the new one goes.
    One made the day after has the streak already, its old project was finished earlier."""
    for q in db.execute("SELECT q.id, w.streak, w.best_streak, p.done_day FROM quests q JOIN quests w ON w.id = q.streak_from"
                        " JOIN quests p ON p.id = w.project_id WHERE q.user_id = :uid AND q.created_day = :day"
                        " AND q.deleted_from IS NULL AND (p.done_day IS NULL OR p.done_day = :day)", {"uid": uid, "day": day}).fetchall():
        if q["done_day"]:
            db.execute("UPDATE quests SET streak = ?, best_streak = ? WHERE id = ?", (q["streak"], q["best_streak"], q["id"]))
        else:
            db.execute("UPDATE quests SET deleted_from = ?, streak_from = NULL WHERE id = ?", (day_plus(day, 1), q["id"]))
