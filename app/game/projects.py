"""Projects: a long-term goal made of to-dos ("tasks"), with an optional deadline,
milestones, check days and the hourglass.
"""
from datetime import date

from .knobs import (CRIT_BASE, CRIT_MAX, CRIT_MIN_ACTIVE_DAYS, CRIT_PER_DAY, CRIT_PER_WEIGHT,
                    HOURGLASS_DAYS, PROJECT_BONUS, PROJECT_DELETED_DAYS, PROJECT_EARLY_MAX, PROJECT_EARLY_PACE,
                    PROJECT_EXTEND, PROJECT_EXTEND_ATTACK_DAYS, PROJECT_LATE_PER_DAY,
                    PROJECT_MAX_ATTACKS, PROJECT_MILESTONES_MAX, REMIND_BEFORE_HOURS)
from .core import (add_gold, clean_int, counts_on, day_plus, event, GameError, give_xp, msg,
                   own_quest, pay, player, today_of)


def clean_milestones(n):
    """A project's number of checks until the deadline: 1 (only the deadline) to PROJECT_MILESTONES_MAX."""
    return 1 if n in (None, "") else clean_int(n, 1, PROJECT_MILESTONES_MAX, "error.bad_milestones")


def milestones_max(start, due):
    """At most one check a day: more milestones than days from the plan's start to the deadline
    would put two checks on one day (and its reminders hours apart). Without a deadline: the plain limit."""
    if not due:
        return PROJECT_MILESTONES_MAX
    return max(1, min(PROJECT_MILESTONES_MAX, days_until(start, due)))


def milestones_of(p):
    """The milestones a project really has: what was chosen, but never more than fit (milestones_max).
    Older projects may hold more, they count with this too (until 2026-12 checks on one day merged)."""
    return min(p["milestones"], milestones_max(plan_start(p), p["due"]))


# ---------------------------------------------------------------------------
# Projects: a long-term goal made of to-dos ("tasks"), with an optional deadline.
# The tasks pay like any to-do. Ticking the last one pays a bonus and gives a critical hit
# in the next battle. A passed deadline with open tasks attacks (see project_attacks).
# ---------------------------------------------------------------------------
def days_until(first, last):
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


def open_project(db, uid, today, project_id, finished_ok=False):
    """The project a change is about. Once it is finished and that day is settled, it is locked:
    its battle (with bonus and critical hit) is set up. Finished today it may still open again
    (finished_ok: taking a tick back or adding a task), but its done tasks cannot be deleted,
    because the bonus was counted from them."""
    p = own_quest(db, uid, project_id, kind="project", error="error.project_not_found")
    if p["done_day"] and (not finished_ok or p["done_day"] <= player(db, uid)["settled_until"]):
        raise GameError("error.project_done")
    return p


def project_tasks(db, project_id):
    return db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'todo' AND deleted_from IS NULL",
                      (project_id,)).fetchall()


def raid_hp(tasks):
    """The project's "raid boss", only a picture of its progress (no damage, no rewards): every open
    task keeps as many HP as it has stars, so the heavy tasks are the big chunks of the boss.
    A new task heals it, a deleted one is simply gone: neither changes anything in the game."""
    return {"hp": sum(t["weight"] for t in tasks if not t["done_day"]),
            "hp_max": sum(t["weight"] for t in tasks)}


def deadline_factor(db, p, day):
    """Early boost minus delay penalty: 1.2 = finished early (+20 %), 0.85 = 15 % penalty. Never below 0.
    The boost grows with the share of the time that was still left (20 % left = +20 %), measured
    against the earliest deadline (extending brings nothing). Only for a deadline set from the start:
    a far deadline added to an almost finished project would be a free boost.
    And only in full for a deadline that asked for some pace (PROJECT_EARLY_PACE stars per day): otherwise
    a deadline far out, finished quickly, always paid the most, so the loosest deadline was the best one."""
    boost = 0.0
    if p["due"] and p["first_due"]:
        total, left = days_until(p["created_day"], p["first_due"]), days_until(day, p["first_due"])
        if total > 0 and left > 0:
            tasks = finished_tasks(db, p) if p["done_day"] else project_tasks(db, p["id"])
            pace = min(1.0, sum(t["weight"] for t in tasks) / (total * PROJECT_EARLY_PACE))
            boost = min(PROJECT_EARLY_MAX, left / total) * pace
    return max(0.0, 1 + boost - p["late"] / 100)


def project_bonus(db, uid, p, day):
    """The bonus for finishing: PROJECT_BONUS of what all tasks paid, times the deadline factor."""
    weight = sum(t["weight"] for t in project_tasks(db, p["id"]))
    return pay(db, uid, day, weight, PROJECT_BONUS * deadline_factor(db, p, day))


def finished_tasks(db, p):
    """The done tasks a finished project had on its last day (tasks deleted later still count)."""
    return db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'todo'"
                      " AND done_day IS NOT NULL AND (deleted_from IS NULL OR deleted_from > ?)"
                      " ORDER BY done_day, id", (p["id"], p["done_day"])).fetchall()


def active_days(tasks):
    """Days with at least one done task: the project's real working time."""
    return len({t["done_day"] for t in tasks})


def crit_factor(db, p):
    """The critical hit of a finished project, e.g. 1.65 = 165 % of the highest damage of a turn.
    Size counts (done tasks by weight) and so does time, but as active days (days with a done task),
    not calendar days: waiting is no work. 0 below CRIT_MIN_ACTIVE_DAYS, so tiny projects can't be farmed."""
    done = finished_tasks(db, p)
    active = active_days(done)
    if active < CRIT_MIN_ACTIVE_DAYS:
        return 0
    size = CRIT_BASE + CRIT_PER_WEIGHT * sum(t["weight"] for t in done) + CRIT_PER_DAY * active
    return round(min(CRIT_MAX, size * deadline_factor(db, p, p["done_day"])), 2)


def update_project(db, uid, now, project_id, messages, adding=False):
    """After a task was ticked, taken back or deleted, or before one is added: is the project finished now?
    Finished = at least one task and all tasks done. Then the bonus is paid. Taken back on the same
    day (tick taken back, new task), the bonus goes back too: same day, same tasks, same amount."""
    today = today_of(db, uid, now).isoformat()
    p = db.execute("SELECT * FROM quests WHERE id = ?", (project_id,)).fetchone()
    tasks = project_tasks(db, project_id)
    finished = bool(tasks) and all(t["done_day"] for t in tasks) and not adding
    if finished == bool(p["done_day"]) or (p["done_day"] and p["done_day"] != today):
        return
    db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (today if finished else None, project_id))
    p = db.execute("SELECT * FROM quests WHERE id = ?", (project_id,)).fetchone()
    xp, gold = project_bonus(db, uid, p, today)
    sign = 1 if finished else -1
    if finished:
        messages.append(msg("msg.project_done", title=p["title"], xp=xp, gold=gold))
        event(db, uid, now, "event.project_done", id=p["id"], title=p["title"], xp=xp, gold=gold)
        if crit_factor(db, p) and not p["crit_used"]:
            messages.append(msg("msg.project_crit", factor=crit_factor(db, p)))
    else:
        # Its window opens anew with the next finish, and ideas that went along are back
        db.execute("UPDATE quests SET finish_seen = 0 WHERE id = ?", (project_id,))
        db.execute("UPDATE ideas SET gone = NULL, along = 0 WHERE project_id = ? AND along = 1", (project_id,))
        # Opened again on the same day: the chronicle must not keep a finish that isn't one any more
        db.execute("DELETE FROM events WHERE id = (SELECT max(id) FROM events WHERE user_id = ?"
                   " AND key = 'event.project_done' AND json_extract(params, '$.id') = ?)", (uid, project_id))
    add_gold(db, uid, sign * gold)
    give_xp(db, uid, now, sign * xp, messages)


def deadline_day(db, uid, due):
    """A deadline on a pause day moves to the next day without a pause: there is no battle on pause days."""
    while db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ?", (uid, due)).fetchone():
        due = day_plus(due, 1)
    return due


def open_tasks_on(db, p, day):
    return sum(1 for t in db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'todo'", (p["id"],))
               if counts_on(t, day) and (t["done_day"] is None or t["done_day"] > day))


def overdue(db, p, day):
    """How many tasks of the project are open past its deadline on `day` (0 = not overdue)."""
    if not p["due"] or (p["done_day"] and p["done_day"] <= day) or day < deadline_day(db, p["user_id"], p["due"]):
        return 0
    return open_tasks_on(db, p, day)


def plan_start(p):
    """The day the deadline's time counts from. A deadline set later counts from that day on,
    otherwise all milestones of an old project would already lie in the past."""
    return p["plan_start"] or p["created_day"]


def check_days(db, p):
    """The project's checks as (first day of the section, check day, k, N): the time from plan_start to
    the deadline in N equal parts, at part k k/N of the tasks must be done. The last check is the
    deadline itself. N is never more than the days (milestones_of), so each check has a day of its own;
    only a check on a pause day, moved to the next game day, may meet the next one: they merge, the
    higher share counts."""
    if not p["due"]:
        return []
    start, n = plan_start(p), milestones_of(p)
    total = max(0, days_until(start, p["due"]))
    checks = {}
    for k in range(1, n + 1):
        day = day_plus(start, total * k // n)
        if day > start or k == n:   # no check on the very first day
            checks[deadline_day(db, p["user_id"], day)] = k
    result, since = [], start
    for day in sorted(checks):
        result.append((since, day, checks[day], n))
        since = day_plus(day, 1)
    return result


def remind_before_max(db, p):
    """The longest REMIND_BEFORE_HOURS a project may remind before each check: shorter than the shortest
    section, so a milestone's reminder never comes before the check before it (they would overlap).
    Counted from the plan's start, a week at most. Worked out each time, so fewer days or more milestones
    later simply shorten it; a to-do has no sections and keeps the whole list. A deadline on the plan's
    first day counts as one day: earlier than its morning there is nothing to remind of."""
    if p["kind"] != "project" or not p["due"]:
        return REMIND_BEFORE_HOURS[-1]
    days = [plan_start(p)] + [day for _, day, _, _ in check_days(db, p)]
    shortest = max(1, min((days_until(a, b) for a, b in zip(days, days[1:])), default=1))
    return max(h for h in REMIND_BEFORE_HOURS if h < shortest * 24)


def milestone_goal(db, p, since, day, part, whole):
    """(goal, done) on `day` for the share part/whole of the project: goal = tasks that must be done
    (rounded down), done = tasks done by then. The goal counts every task the section had: deleting one
    lowers it only in the next section (at the latest after PROJECT_DELETED_DAYS), a new one raises it at once."""
    gone_after = max(since, day_plus(day, -PROJECT_DELETED_DAYS))
    tasks = [t for t in db.execute("SELECT created_day, deleted_from, done_day FROM quests WHERE project_id = ?"
                                   " AND kind = 'todo'", (p["id"],))
             if t["created_day"] <= day and (t["deleted_from"] is None or t["deleted_from"] > gone_after)]
    done = sum(1 for t in tasks if t["done_day"] and t["done_day"] <= day)
    return len(tasks) * min(part, whole) // whole, done


def shortfall(db, p, since, day, part, whole):
    """How many tasks are missing on `day` for the share part/whole of the project. Nothing open any more = met."""
    if not open_tasks_on(db, p, day):
        return 0
    goal, done = milestone_goal(db, p, since, day, part, whole)
    return max(0, goal - done)


def project_attacks(db, p, day):
    """On a check day one attack per missing task, at most PROJECT_MAX_ATTACKS; after the deadline one
    a day, until the project is done or deleted. All as strong as the project's weight: "little left =
    harder" would punish progress. Plus one attack on the day of a late extension (see set_deadline)."""
    extension = 1 if p["extended_day"] == day else 0
    if not p["due"] or (p["done_day"] and p["done_day"] <= day):
        return extension
    checks = check_days(db, p)
    if day > checks[-1][1]:
        return extension + (1 if open_tasks_on(db, p, day) else 0)
    missing = next((shortfall(db, p, since, d, k, n) for since, d, k, n in checks if d == day), 0)
    if p["deleted_from"] == day_plus(day, 1):
        # Deleted today: settled pro rata, otherwise deleting would escape the next milestone.
        since = next(s for s, d, _, _ in checks if d >= day)
        start = plan_start(p)
        missing = max(missing, shortfall(db, p, since, day, days_until(start, day),
                                         max(1, days_until(start, p["due"]))))
    return extension + min(missing, PROJECT_MAX_ATTACKS)


def next_check(db, p, day):
    """The project's next check on or after `day`, or None (no deadline, or past it)."""
    return next((c for c in check_days(db, p) if c[1] >= day), None)


def settle_projects(db, uid, day):
    """At the day change: every overdue day adds to the delay penalty."""
    for p in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project'", (uid,)).fetchall():
        if counts_on(p, day) and overdue(db, p, day) and day > deadline_day(db, uid, p["due"]):
            db.execute("UPDATE quests SET late = MIN(100, late + ?) WHERE id = ?", (PROJECT_LATE_PER_DAY, p["id"]))


def check_result(db, p, check):
    """(goal, missing) of one of the project's checks (see check_days), as of its day."""
    since, day, k, n = check
    return milestone_goal(db, p, since, day, k, n)[0], shortfall(db, p, since, day, k, n)


def keep_checks(db, p, until):
    """Writes down how the project's checks before the day `until` ended, once: for a project from before
    v0.15, or before its deadline moves. From then on note_milestones adds every new one."""
    if p["checks_kept"]:
        return
    for check in check_days(db, p):
        if check[1] < until:
            db.execute("INSERT OR IGNORE INTO project_checks (quest_id, day, goal, missing) VALUES (?, ?, ?, ?)",
                       (p["id"], check[1], *check_result(db, p, check)))
    db.execute("UPDATE quests SET checks_kept = 1 WHERE id = ?", (p["id"],))


def past_checks(db, p, today):
    """The project's checks that are over, day -> (goal, missing): as they were written down, else worked out.
    Also today's once the day is closed. Those of an earlier deadline, taken off meanwhile, are left out."""
    past = {r["day"]: (r["goal"], r["missing"]) for r in db.execute(
        "SELECT * FROM project_checks WHERE quest_id = ? AND day >= ? AND day <= ?", (p["id"], plan_start(p), today))}
    if not p["checks_kept"]:
        past = {c[1]: check_result(db, p, c) for c in check_days(db, p) if c[1] < today} | past
    return past


def timeline(db, p, today):
    """The project's way to its deadline, for the page and the app's widget (None without a deadline):
    start, checks = [{day, result ("met", "missed", "open"), need = tasks due by then, missing (past ones)}],
    asked = how many tasks the time so far asks for, plan = "ahead", "ok" or "behind" (None once finished)
    and behind_days. The time asks like a check does, evenly over the days and rounded down, so "behind" never
    contradicts a check that was met. A task is asked for by the evening of its day: today can still be won."""
    if not p["due"]:
        return None
    past, start = past_checks(db, p, today), plan_start(p)
    plan = check_days(db, p)
    since = next((c[0] for c in plan if c[1] >= today), plan[-1][0])
    total, done = milestone_goal(db, p, since, today, 1, 1)   # with tasks just deleted, like the checks count them
    checks = [{"day": day, "result": "missed" if missing else "met", "need": goal, "missing": missing}
              for day, (goal, missing) in sorted(past.items())]
    checks += [{"day": day, "result": "open", "need": total * k // n} for _, day, k, n in plan
               if day >= today and day not in past]
    # From which day on the time asks for `tasks` of them: their share of the days, or the first check that needs them
    days = max(1, days_until(start, p["due"]))

    def asked_from(tasks):
        share = -(-tasks * days // total)   # rounded up
        by_time = [day_plus(start, share)] if share < days else []   # the deadline itself may lie after a pause day
        return min(by_time + [day for _, day, k, n in plan if total * k // n >= tasks])

    asked = sum(1 for tasks in range(1, total + 1) if asked_from(tasks) < today)
    behind = max(0, days_until(asked_from(done + 1), today)) if done < total else 0
    state = "behind" if behind else "ahead" if done and asked_from(done) > today else "ok"
    return {"start": start, "checks": checks, "asked": asked, "plan": None if p["done_day"] else state,
            "behind_days": 0 if p["done_day"] else behind}


def note_milestones(db, uid, day, now):
    """At the day change: a check day of an open project goes into the chronicle. Met only when at
    least one task was due (a goal of 0 is no achievement), missed with the number of missing tasks.
    Every one is also written down for the timeline (project_checks), whatever its goal.
    The deadline itself can only be missed (finished = no check any more); the days after it are
    not noted, one entry a day would flood the chronicle. A project deleted today is settled
    pro rata (see project_attacks), that is no milestone: no entry."""
    for p in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project' AND due IS NOT NULL"
                        " AND deleted_from IS NULL AND created_day <= ? AND (done_day IS NULL OR done_day > ?)",
                        (uid, day, day)).fetchall():
        keep_checks(db, p, day)
        check = next((c for c in check_days(db, p) if c[1] == day), None)
        if check:
            db.execute("INSERT OR REPLACE INTO project_checks (quest_id, day, goal, missing) VALUES (?, ?, ?, ?)",
                       (p["id"], day, *check_result(db, p, check)))
        if not check or not open_tasks_on(db, p, day):
            continue
        since, _, k, n = check
        goal, done = milestone_goal(db, p, since, day, k, n)
        if k == n or done < goal:   # no longer on time (stays empty for projects from before achievements)
            db.execute("UPDATE quests SET on_time = 0 WHERE id = ? AND on_time IS NOT NULL", (p["id"],))
        if k == n:
            event(db, uid, now, "event.deadline_missed", title=p["title"], missing=max(1, goal - done))
        elif done < goal:
            event(db, uid, now, "event.milestone_missed", title=p["title"], k=k, n=n, missing=goal - done)
        elif goal:
            event(db, uid, now, "event.milestone_met", title=p["title"], k=k, n=n)


def project_crits(db, uid, day):
    """Critical hits of projects finished up to `day` that no battle has had yet (pause day or no battle
    on the day itself: the next one). Each only once, even if the project is opened again later."""
    crits = []
    for p in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project' AND done_day <= ?"
                        " AND crit_used = 0", (uid, day)).fetchall():
        db.execute("UPDATE quests SET crit_used = 1 WHERE id = ?", (p["id"],))
        factor = crit_factor(db, p)
        if factor:
            crits.append({"title": p["title"], "factor": factor})
    return crits


def extension_penalty(days_left):
    for limit, percent in PROJECT_EXTEND:
        if limit is None or days_left > limit:
            return percent


def use_hourglass(db, uid, now, p, due, milestones, today):
    """Uses up one hourglass to move the deadline later for free. Only a plain move by up to
    HOURGLASS_DAYS: not with fewer milestones or without a deadline (that would be a cheaper way to
    extend), not on a check day (it would make tonight's attacks vanish) and not after the
    deadline (it would stop the daily attacks)."""
    if not (p["due"] and due and due > p["due"] and milestones >= milestones_of(p)):
        raise GameError("error.hourglass_later")
    if days_until(p["due"], due) > HOURGLASS_DAYS:
        raise GameError("error.hourglass_too_far", days=HOURGLASS_DAYS)
    check = next_check(db, p, today)
    if not check or check[1] == today:
        raise GameError("error.hourglass_check_day")
    glass = db.execute("SELECT id FROM inventory WHERE user_id = ? AND item = 'hourglass' LIMIT 1", (uid,)).fetchone()
    if not glass:
        raise GameError("error.hourglass_missing")
    db.execute("DELETE FROM inventory WHERE id = ?", (glass["id"],))
    event(db, uid, now, "event.hourglass_used", title=p["title"], days=days_until(p["due"], due))


def set_deadline(db, uid, now, p, due, milestones=None, hourglass=False):
    """A project's deadline and milestones change right away. Earlier or more milestones is free.
    Later, none or fewer milestones costs a delay penalty, the more the closer the next check was
    (a milestone or the deadline: pushing the deadline far away moves the milestones too);
    in its last days also one attack tonight (otherwise extending would be free once the bonus is gone).
    With an hourglass a short move later is free (see use_hourglass).
    More milestones than days don't fit (milestones_max): they are lowered without a fuss. Lowered because
    the deadline came closer is free, it is no choice; only choosing fewer than would fit costs."""
    today = today_of(db, uid, now).isoformat()
    old = milestones_of(p)
    wanted = old if milestones is None else clean_milestones(milestones)
    fit = milestones_max(today if due and not p["due"] else plan_start(p), due)
    milestones = min(wanted, fit)
    if due == p["due"] and milestones == old:
        return
    if p["done_day"]:
        raise GameError("error.project_done")
    if due:
        date.fromisoformat(due)   # checks the format
        if due < today:
            raise GameError("error.due_in_past")
    late, extended, first, start = p["late"], p["extended_day"], p["first_due"], p["plan_start"]
    if hourglass:
        use_hourglass(db, uid, now, p, due, milestones, today)
    elif p["due"] and (not due or due > p["due"] or milestones < min(old, fit)):
        check = next_check(db, p, today)
        left = days_until(today, check[1] if check else p["due"])
        late = min(100, late + extension_penalty(left))
        event(db, uid, now, "event.project_extended", title=p["title"], percent=extension_penalty(left))
        if left <= PROJECT_EXTEND_ATTACK_DAYS:
            extended = today
    elif first and due:
        first = min(first, due)
    if p["due"]:
        keep_checks(db, p, today)   # before the check days move
    if due and not p["due"]:
        start = today   # a new deadline: its milestones count from today
    db.execute("UPDATE quests SET due = ?, late = ?, extended_day = ?, first_due = ?, milestones = ?, plan_start = ?"
               " WHERE id = ?", (due, late, extended, first, milestones, start, p["id"]))
