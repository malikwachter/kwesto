"""What the calendar feed shows: a project's milestones and deadline, to-dos with a date, pause days.
app/ical.py makes a calendar file from it.

This only reads. Every other request settles past days and starts due battles first; a calendar app
that fetches at night must never play the game.
"""
from .core import day_plus, planned, today_of
from .projects import check_days, deadline_day, milestone_goal


def feed_entries(db, uid, now, projects=True, todos=True, pauses=True):
    """The entries, soonest first: {"id", "kind" ("milestone", "deadline", "todo", "pause"), "first", "last"
    (days, the same for all but pauses)}, a quest's also with its "title", a milestone with "k" and "n",
    a project's entries with "goal" and "done" tasks as of today.
    What is done or deleted is gone. An open deadline stays on its day when it has passed, a milestone goes:
    it is settled. The id stays the same as long as the entry means the same, so a moved date moves the
    entry in the calendar app instead of making a second one."""
    today = today_of(db, uid, now).isoformat()
    result = []
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind IN ('todo', 'project')"
                        " AND deleted_from IS NULL AND done_day IS NULL ORDER BY id", (uid,)).fetchall():
        if q["kind"] == "todo" and todos:
            due = planned(q, day_plus(today, 1))["due"]   # a date changed today counts from tomorrow, but shows at once
            if due:
                day = deadline_day(db, uid, due)   # no battle on a pause day: the deadline moves on
                result.append({"id": f"todo-{q['id']}", "kind": "todo", "first": day, "last": day, "title": q["title"]})
        elif q["kind"] == "project" and projects:
            for since, day, k, n in check_days(db, q):
                if k < n and day < today:
                    continue
                goal, done = milestone_goal(db, q, since, max(day, today), k, n)
                kind = {"kind": "deadline", "id": f"project-{q['id']}"} if k == n else \
                    {"kind": "milestone", "id": f"project-{q['id']}-{k}", "k": k, "n": n}
                result.append(kind | {"first": day, "last": day, "title": q["title"],
                                      "goal": goal, "done": min(goal, done)})
    if pauses:
        result += [{"id": f"pause-{first}", "kind": "pause", "first": first, "last": last}
                   for first, last in pause_ranges(db, uid) if last >= today]
    return sorted(result, key=lambda e: (e["first"], e["id"]))


def pause_ranges(db, uid):
    """The pause days as (first, last), neighbouring days together."""
    ranges = []
    for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = 0 ORDER BY day", (uid,)):
        if ranges and day_plus(ranges[-1][1], 1) == r["day"]:
            ranges[-1] = (ranges[-1][0], r["day"])
        else:
            ranges.append((r["day"], r["day"]))
    return ranges
