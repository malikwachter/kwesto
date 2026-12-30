"""Overviews for the app and Home Assistant: the whole state the page draws, the week preview,
the battle view and what Home Assistant may read and do.
"""
import json
import zlib
from datetime import date

import rhythm
from items import ACHIEVEMENTS, ITEMS, achievement_step_ok

from .knobs import (BATTLE_DEADLINE_HOURS, BOSS_DAYS, DAY_CHANGE_HOURS, FEED_CARE, HINT_FIRST_QUALITY, HP_MAX, IDEA_NOTE_SHOWN,
                    LABEL_COLORS, LABEL_NAME_MAX, LABELS_MAX, LABELS_PER_QUEST, LOOK_BACK_MAX,
                    NOTE_MAX, PREVIEW_DAYS, PROJECT_MILESTONES_MAX, PROJECT_NOTE_MAX, QUICK_ADD_MAX, REMIND_BEFORE_HOURS, SECTION_NAME_MAX, SECTIONS_MAX, SEVERAL_MAX,
                    STATS_WEEKDAY_MIN_DAYS, STICKY_AHEAD_HOURS)
from .core import (day_change_hour, day_plus, difficulty_on, equipped_joker, GameError,
                   is_day_off, is_outage, is_pause, pet, pet_xp_needed, planned, player, protection_percent, read_plan, today_of, attack_value,
                   week_start_view, xp_needed)
from .projects import (check_days, crit_factor, days_until, deadline_day, deadline_factor,
                       milestone_goal, milestones_of, next_check, overdue, project_tasks, raid_hp, timeline,
                       shortfall)
from .badges import achievement_list, achievement_tier, badge_news, hatch_day
from .labels import labels_view
from .chronicle import when_counts
from .note_links import note_links
from .sections import sections_view
from .series import series_links, series_view, wants_window
from .habits import habit_taps, tapped_days, week_taps
from .wishes import friendship, hearts, wish_view
from .quests import (catch_up_of, check_quest, checklist_rows, clean_title, is_done, is_work, item_done, scheduled_on,
                     with_parent, work_ended)
from .balance import day_balance, streak_quests, streak_status, week_check_day, week_goal_missing
from .shop import goal_view, rewards_view, sell_price
from .battle import active_boss, boss_now, boss_view, fatigue, lucky_news, make_hint, max_damage, open_battle
from .pets import care_percent, feed_state, food_left, full_bite, grows_to, pet_mood, pet_today, talent_view, zone_width
from .outage import outage_news
from .day import pause_quota
from .phases import phase_status
from .mood import mood_view
from .dev import dev_view
from .encounters import encounter_view, open_encounter
from .calendar import calendar_view, years_on


# ---------------------------------------------------------------------------
# Overviews for the app and Home Assistant
# ---------------------------------------------------------------------------


def week_preview(db, uid, now):
    """What comes in the next PREVIEW_DAYS days: per day the dailies due, to-do deadlines, project checks
    (the deadline is the last one) and weekly goals settled that day. Only ids and numbers: the app has
    every active quest with its title already. No attacks are foretold: which tasks are missing changes
    every day, so a check shows its goal and the tasks done as of today.
    A day's dailies stand in the order of their time, those without one at the end. "every_day" = the ones that come
    on every single day: the page shows them once instead of seven times. They are in the days as well."""
    today = today_of(db, uid, now).isoformat()
    rows = db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL ORDER BY weight DESC, id",
                      (uid,)).fetchall()
    pauses = {r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND day > ?", (uid, today))}
    days = [day_plus(today, i) for i in range(1, PREVIEW_DAYS + 1)]
    result = {d: {"day": d, "pause": d in pauses, "dailies": [], "todos": [], "checks": [], "week_goals": []}
              for d in days}
    every_day = []
    # By time, then as before by weight. Only dailies have a time, everything else keeps its order.
    for q in sorted(rows, key=lambda q: q["remind_time"] or "99:99"):
        if q["kind"] == "todo" and not q["done_day"]:
            due = planned(q, days[0])["due"]   # a date changed today counts from tomorrow on, like all days here
            due = due and deadline_day(db, uid, due)   # no battle on a pause day: the deadline moves on
            if due in result:
                result[due]["todos"].append(q["id"])
        elif q["kind"] == "project" and not q["done_day"]:
            for since, day, k, n in check_days(db, q):
                if day in result:
                    goal, done = milestone_goal(db, q, since, day, k, n)
                    result[day]["checks"].append({"id": q["id"], "k": k, "n": n, "goal": goal, "done": done})
        due_days = [d for d in days if q["kind"] == "daily" and scheduled_on(planned(q, d), d)
                    and not (is_work(q) and work_ended(db, q, d))]
        if len(due_days) == len(days) and len(pauses.intersection(days)) < len(days):   # a pause in between changes nothing
            every_day.append(q["id"])
        for d in days:
            if d in pauses:
                continue   # nothing is due on a pause day
            p = planned(q, d)
            if d in due_days:
                result[d]["dailies"].append(q["id"])
            elif q["kind"] == "habit" and not q["bad"] and week_check_day(db, p, d):   # a limit has nothing to plan
                missing = week_goal_missing(db, p, d)
                done = tapped_days(db, q, d)
                result[d]["week_goals"].append({"id": q["id"], "done": done, "goal": done + missing})
    return {"every_day": every_day, "days": list(result.values())}


def next_date(q, today):
    """A daily's next regular date after today, with a rhythm planned from tomorrow on. None: not within 2 years."""
    tomorrow = day_plus(today, 1)
    dates = rhythm.upcoming(planned(q, tomorrow)["rhythm"], date.fromisoformat(tomorrow), 1)
    return dates[0].isoformat() if dates else None


def short_note(note, shown=NOTE_MAX):
    """A note for the state. The state is sent after every tap, so of a long note only the beginning goes along,
    with a number made from the whole text: the page asks for the rest (long_notes) when that number changes."""
    if not note or len(note) <= shown:
        return {"note": note}
    return {"note": note[:shown], "note_rev": zlib.crc32(note.encode())}


def long_notes(db, uid):
    """Every note the state cuts, whole: quests and ideas, each id -> its text and number."""
    rows = db.execute("SELECT id, note FROM quests WHERE user_id = ? AND deleted_from IS NULL AND length(note) > ?", (uid, NOTE_MAX))
    ideas = db.execute("SELECT id, note FROM ideas WHERE user_id = ? AND gone IS NULL AND length(note) > ?", (uid, IDEA_NOTE_SHOWN))
    return {"quests": {r["id"]: {"rev": short_note(r["note"])["note_rev"], "note": r["note"]} for r in rows},
            "ideas": {r["id"]: {"rev": short_note(r["note"], IDEA_NOTE_SHOWN)["note_rev"], "note": r["note"]} for r in ideas}}


def ideas_view(db, uid, quests):
    """The ideas in the lists, oldest first. One whose project is finished and gone from the page
    shows without a project. It still belongs to it: a follow-up can take it along (series.follow_offer)."""
    projects = {q["id"] for q in quests if q["kind"] == "project"}
    labels = {}
    for r in db.execute("SELECT il.idea_id, il.label_id FROM idea_labels il JOIN ideas i ON i.id = il.idea_id"
                        " WHERE i.user_id = ? ORDER BY il.position", (uid,)):
        labels.setdefault(r[0], []).append(r[1])
    return [{k: i[k] for k in ("id", "title", "weight", "created_day")} | short_note(i["note"], IDEA_NOTE_SHOWN) | {
                "project_id": i["project_id"] if i["project_id"] in projects else None, "labels": labels.get(i["id"], [])}
            for i in db.execute("SELECT * FROM ideas WHERE user_id = ? AND gone IS NULL ORDER BY id", (uid,))]


def visible_quests(db, uid, today):
    result = []
    rows = db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL"
                      " ORDER BY kind, weight DESC, id", (uid,)).fetchall()
    # A finished project disappears the next day like a to-do. Until then its done tasks stay in its view.
    shown_projects = {q["id"] for q in rows if q["kind"] == "project" and not (q["done_day"] and q["done_day"] < today)}
    labels = {}   # quest id -> its label ids in their order, one query for all
    for r in db.execute("SELECT ql.quest_id, ql.label_id FROM quest_labels ql JOIN quests q ON q.id = ql.quest_id"
                        " WHERE q.user_id = ? ORDER BY ql.position", (uid,)):
        labels.setdefault(r[0], []).append(r[1])
    sections, links = sections_view(db, uid), series_links(db, uid)
    for q in rows:
        if q["kind"] in ("todo", "project") and q["done_day"] and q["done_day"] < today \
                and q["project_id"] not in shown_projects:
            continue   # hide old completed to-dos and projects
        if is_work(q) and q["project_id"] not in shown_projects:
            continue   # a "keep working on" daily goes with its finished project
        d = dict(with_parent(db, q))
        d["done"] = is_done(db, q, today)
        if q["kind"] == "project":
            tasks = project_tasks(db, q["id"])
            d["tasks"] = {"done": sum(1 for t in tasks if t["done_day"]), "total": len(tasks)}
            d["raid"] = raid_hp(tasks)
            d["sections"] = sections.get(q["id"], [])
            d["series"] = series_view(links, q)
            d["finish_ask"] = wants_window(db, q, d["series"], today)
            d["has_work"] = any(is_work(r) for r in rows if r["project_id"] == q["id"])
            d["deadline"] = deadline_day(db, uid, q["due"]) if q["due"] else None   # moved past pause days
            d["milestones"] = milestones_of(q)   # an older project may hold more than fit
            d["factor"] = round(deadline_factor(db, q, today), 2)   # early boost and delay penalty, as of today
            d["crit"] = crit_factor(db, q) if q["done_day"] else None
            d["timeline"] = timeline(db, q, today)
            check = next_check(db, q, today) if not q["done_day"] else None
            # The next milestone (not the deadline itself, that one is shown anyway) with its goal as of today.
            d["milestone"] = None if not check or check[2] == check[3] else {
                "day": check[1], "k": check[2], "n": check[3],
                "missing": shortfall(db, q, check[0], today, check[2], check[3])}
        if q["kind"] == "habit":
            d["taps"] = habit_taps(db, q["id"], today)
            d["done"] = not q["bad"] and d["taps"] > 0
            # for the weekly goal "2/3 this week" (days), for a bad habit's limit "2/3 this week" (taps)
            d["week_days"] = week_taps(db, q, today) if q["bad"] else tapped_days(db, q, today)
            d["has_plan"] = db.execute("SELECT 1 FROM quests WHERE habit_id = ? AND deleted_from IS NULL",
                                       (q["id"],)).fetchone() is not None
        # A missed daily that came back: since = the missed day, next = its next regular date (it replaces this one)
        since = catch_up_of(db, q, today)
        d["catch_up_open"] = {"since": since, "next": next_date(q, today)} if since else None
        d["due_today"] = q["kind"] == "todo" or bool(since) or scheduled_on(q, today)
        d["rhythm_parts"] = rhythm.describe(q["rhythm"]) if q["kind"] == "daily" else None
        d["starts_later"] = q["kind"] == "daily" and (q["start_day"] or "") > today
        d["overdue"] = q["kind"] in ("todo", "project") and not d["done"] and bool(q["due"]) \
            and q["due"] < today and (q["kind"] == "todo" or d["deadline"] < today)
        if since:   # attacks every evening like an overdue to-do, and looks like one
            d["overdue"] = not d["done"]
        # Due today: last chance before it counts as overdue (a project's deadline skips pause days)
        d["due_is_today"] = q["kind"] in ("todo", "project") and not d["done"] and bool(q["due"]) \
            and (q["due"] if q["kind"] == "todo" else d["deadline"]) == today
        d["checklist"] = [{"id": r["id"], "text": r["text"], "done": item_done(q, r["done_day"], today)}
                          for r in checklist_rows(db, q["id"])]
        d["labels"] = labels.get(q["id"], [])
        d.update(short_note(q["note"]))
        d["pending"] = json.loads(q["pending"]) if q["pending"] else None   # changes from tomorrow on
        if d["pending"] and "rhythm" in d["pending"]:
            d["pending"]["rhythm_parts"] = rhythm.describe(d["pending"]["rhythm"])
        result.append(d)
    return result


def inventory_view(rows):
    """One line per piece, without the item's details: those come once in the state's "items",
    else a long inventory repeats them hundreds of times."""
    return [{k: r[k] for k in ("id", "item", "durability", "equipped")} for r in rows]


def items_view():
    """What every item is (type, rarity, effect …) plus what one piece sells for."""
    return {k: v | {"sell": sell_price(k)} for k, v in ITEMS.items()}


def event_view(e):
    """A chronicle entry for the app. A badge also gets its seal color: only for showing it, so it is
    worked out here and not stored (older entries get it too)."""
    params = json.loads(e["params"])
    if e["key"] == "event.achievement" and achievement_step_ok(params.get("badge"), params.get("step")):
        params["tier"] = achievement_tier(params["badge"], params["step"])
    return {"time": e["time"], "key": e["key"], "params": params}


def limits_view():
    """The numbers of knobs.py the page needs to draw its choices (hours, milestones, …). Sent with the
    state, so the page never keeps a copy that can go stale: change a knob, and the page follows."""
    return {
        "remind_before": list(REMIND_BEFORE_HOURS),       # hours a to-do's reminder may come before its day
        "milestones_max": PROJECT_MILESTONES_MAX,         # a project's deadline in 1 to this many parts
        "weekday_min_days": STATS_WEEKDAY_MIN_DAYS,       # best weekday: settled days each weekday needs
        "day_change_hours": list(DAY_CHANGE_HOURS),       # hours the day may end at
        "deadline_hours": list(BATTLE_DEADLINE_HOURS),    # hours the battle deadline may be at
        "note_max": NOTE_MAX,                             # characters of a note …
        "project_note_max": PROJECT_NOTE_MAX,             # … and of a project's note
        "quick_max": QUICK_ADD_MAX,                       # "several at once": quests in one go
        "label_colors": LABEL_COLORS,                     # labels: colors to choose from, …
        "labels_max": LABELS_MAX,                         # … labels per account, …
        "labels_per_quest": LABELS_PER_QUEST,             # … labels on one quest, …
        "sections_max": SECTIONS_MAX,                     # sections of one project, …
        "section_name_max": SECTION_NAME_MAX,             # … and characters of a section's name
        "several_max": SEVERAL_MAX,                       # tasks changed in one go
        "look_back_max": LOOK_BACK_MAX,                   # characters per answer of a look back
        "label_name_max": LABEL_NAME_MAX,                 # … and characters of a label's name
        "boss_days": BOSS_DAYS,                           # days a boss stays (the tour, if none is there)
        "feed_care": FEED_CARE,                           # the pet eats from this much care (percent) on
        "up_next_hours": STICKY_AHEAD_HOURS,              # smart view: a daily this close to its time is "up next"
    }


def state(db, uid, now):
    """Everything the app needs for its screens."""
    today = today_of(db, uid, now).isoformat()
    p = dict(player(db, uid))
    p.update(hp_max=HP_MAX, xp_needed=xp_needed(p["level"]),
             attack=round(attack_value(db, uid, p["level"])), protection=protection_percent(db, uid))
    pt = pet_today(db, uid, today)
    if pt:
        pt.update(care=care_percent(db, uid, today), food=food_left(db, uid), feed=feed_state(db, uid, pt, today),
                  bite=max(1, round(full_bite(db, uid, pt, today))) if pt["mood"] != "lonely" else 0, xp_needed=pet_xp_needed(pt["level"]),
                  birthday=years_on(hatch_day(db, uid), today) > 0, grows=grows_to(pt),
                  talent=talent_view(pt),
                  # a friendly animal ended its sadness today (no effect that runs on: that is the cheering-up)
                  cheered=db.execute("SELECT 1 FROM encounters WHERE user_id = ? AND key = 'playmate' AND status = 'done'"
                                     " AND answered = ? AND until IS NULL", (uid, today)).fetchone() is not None)
    boss = boss_now(db, uid, today, now)
    db.commit()
    b = open_battle(db, uid)
    balance = day_balance(db, uid, today)
    closed = p["settled_until"] >= today
    quests = visible_quests(db, uid, today)
    when = when_counts(db, uid, today, balance)
    for q in quests:   # would it still count today if it left the list now? For the question before that
        q["counts"] = when(q["id"])
    if pt:
        pt.update(friendship=friendship(hearts(db, uid)), wish=wish_view(db, uid, today, quests, closed))
    phases = phase_status(db, uid, today)   # for "phase" and the mood's suggestion: about six queries, once
    return {
        "today": today,
        "now": now.isoformat(timespec="minutes"),   # the account's clock: the smart view compares dailies' times with it
        "day_change_hour": day_change_hour(db, uid),
        "difficulty": difficulty_on(db, uid, today),
        "difficulty_tomorrow": difficulty_on(db, uid, day_plus(today, 1)),   # differs = a change is planned
        **week_start_view(db, uid, today),
        "streak_today": streak_status(*map(streak_quests, balance[:2])) | {"joker": equipped_joker(db, uid) is not None},
        "closed": closed,
        # Who attacks tonight, for the pet's "all done" on the quest page and the app's boss widget:
        # open = quests that would attack, due = everything due today (done or not). Nothing on a closed or pause day.
        "boss_threat": ({"open": 0, "due": 0} if closed or is_pause(db, uid, today) or p["trial_day"] == today
                        else {"open": len(balance[0]), "due": len(balance[0]) + len(balance[1])}),
        "player": p,
        "pet": pt,
        "boss": boss_view(boss) if boss else None,   # None: just beaten, the next one isn't there yet
        "battle_open": b is not None,
        "battle_deadline": b["deadline"] if b else None,
        "quests": quests,
        "labels": labels_view(db, uid),
        "inventory": inventory_view(db.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY item, id", (uid,))),
        "items": items_view(),
        "shop": [{"key": k, **v} for k, v in ITEMS.items() if "price" in v],
        **dict(zip(("rewards", "savings"), rewards_view(db, uid, today))),
        "pauses": [r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = 0 AND day > ? ORDER BY day",
                                                 (uid, today))],
        "pause_quota": pause_quota(db, uid, today),
        "pause_today": is_day_off(db, uid, today),
        "outage_today": is_outage(db, uid, today),   # no battle tonight, but everything can be ticked and pays
        "outage_news": outage_news(db, uid),
        "trial_today": p["trial_day"] == today,   # first day of a new game: no battle tonight
        "quick_max": QUICK_ADD_MAX,   # until v0.13 for a page still cached from v0.11: it is in limits now
        "ideas": ideas_view(db, uid, quests),
        "note_links": note_links(db, uid),
        "limits": limits_view(),
        "phase": phases,
        "mood": mood_view(db, uid, now, phases),
        **encounter_view(db, uid, today),
        "calendar": calendar_view(db, uid, today),
        "events": [event_view(e) for e in db.execute("SELECT * FROM events WHERE user_id = ? ORDER BY id DESC LIMIT 30", (uid,))],
        "achievements": achievement_list(db, uid),
        "badge_news": badge_news(db, uid),
        "lucky": lucky_news(db, uid),
        "dev": dev_view(db, uid, now),
    }


def battle_view(db, uid, now):
    b = open_battle(db, uid)
    if not b:
        return None
    plan, st = read_plan(b), json.loads(b["state"])
    if st["turn_i"] == 0 and st["attack_i"] == 0 and not st.get("hint"):
        # Prediction before the first attack: made when you open the battle (so glasses put on
        # after 4:00 still count) and then stored, so reloading cannot roll a better one.
        st["hint"] = make_hint(db, uid, b["day"], plan, st, HINT_FIRST_QUALITY)
        db.execute("UPDATE battles SET state = ? WHERE user_id = ? AND day = ?", (json.dumps(st), uid, b["day"]))
    p = player(db, uid)
    boss = active_boss(db, uid, b["day"], now)
    db.commit()
    pt = pet(db, uid)
    return {
        "day": b["day"],
        "deadline": b["deadline"],
        # How often and how hard the boss strikes stays secret.
        "turns_left": plan["turns"] - st["turn_i"],
        "turns": plan["turns"],
        "perfect": not plan["attacks"],
        "budget": plan["budget"],
        "zone": zone_width(pt, b["day"]),
        "max_damage": round(max_damage(db, uid, p["level"], plan)),
        "shield": st["shield"],
        "hint": st.get("hint"),   # battles from before hints have none
        "log": st["log"],
        "player": {"hp": p["hp"], "hp_max": HP_MAX, "level": p["level"], "fatigue": round(fatigue(p["hp"]), 2)},
        "boss": {k: v for k, v in boss_view(boss).items() if k in ("key", "image", "hp", "hp_max")},
        "pet": ({"name": pt["name"], "species": pt["species"], "age": pt["age"]} | pet_mood(pt, b["day"]) if pt else None),
        "items": inventory_view(r for r in db.execute("SELECT * FROM inventory WHERE user_id = ?", (uid,))
                                if ITEMS[r["item"]]["type"] == "consumable"
                                and ITEMS[r["item"]]["effect"] not in ("joker", "deadline", "gold", "warmth", "feed")),
    }


def ha_project(db, q, today):
    """One project for Home Assistant: only id, title, numbers and days, never the note.
    The days left come from the game day (day change hour, pause days), so HA need not count itself.
    `next_check` includes the deadline as the last check (`is_deadline`), so a single automation
    can warn before every check. Its `missing` is the goal of that check minus the tasks done today."""
    check = next_check(db, q, today) if not q["done_day"] else None
    return {
        "id": q["id"], "title": q["title"], "hp": q["raid"]["hp"], "hp_max": q["raid"]["hp_max"],
        "deadline": q["deadline"],
        "deadline_days": days_until(today, q["deadline"]) if q["deadline"] else None,
        "next_check": None if not check else {
            "day": check[1], "days_left": days_until(today, check[1]), "k": check[2], "n": check[3],
            "missing": shortfall(db, q, check[0], today, check[2], check[3]), "is_deadline": check[2] == check[3]},
        # Past the deadline: one attack a day while tasks are open (see project_attacks).
        "overdue_tasks": overdue(db, q, today) if q["overdue"] else 0,
    }


def due_of(q):
    """A quest's deadline as the app shows it: for a project moved past pause days ("deadline", not "due")."""
    return q.get("deadline") or q["due"]


def open_today(quests, today):
    """The quests from visible_quests that still need doing today: dailies due today, and to-dos and
    projects whose deadline is today or already past. Open to-dos without a deadline don't press."""
    return [q for q in quests if q["due_today"] and not q["done"]
            and (q["kind"] == "daily" or (due_of(q) and due_of(q) <= today))]


def ha_status(db, uid, now):
    """Compact values for Home Assistant sensors."""
    today = today_of(db, uid, now).isoformat()
    p = player(db, uid)
    quests = visible_quests(db, uid, today)
    open_quests = open_today(quests, today)
    pt = pet_today(db, uid, today)
    boss = boss_now(db, uid, today, now)
    db.commit()
    return {
        "level": p["level"], "xp": p["xp"], "xp_needed": xp_needed(p["level"]),
        "gold": p["gold"], "hp": p["hp"], "hp_max": HP_MAX,
        "streak": p["streak"], "best_streak": p["best_streak"],
        "open_today": len(open_quests),
        "open_titles": [q["title"] for q in open_quests],
        "overdue": sum(1 for q in quests if q["overdue"]),
        "day_closed": p["settled_until"] >= today,
        "battle_open": open_battle(db, uid) is not None,
        "died_today": p["died_on"] == today,
        "pause_today": is_day_off(db, uid, today),
        "outage_today": is_outage(db, uid, today),
        **{name: boss[column] if boss else None   # None: just beaten, the next one isn't there yet
           for name, column in (("boss", "key"), ("boss_hp", "hp"), ("boss_hp_max", "hp_max"))},
        "pet": (pt["name"] or pt["species"]) if pt and pt["met"] else None,   # None: also while its egg is still closed
        "pet_sad": bool(pt and pt["sad"]),
        "care": care_percent(db, uid, today),
        # A bad habit's weekly limit: how many free taps are left this week (week_days counts its taps).
        "limits": [{"title": q["title"], "taps": q["week_days"], "limit": q["week_goal"],
                    "free_left": max(0, q["week_goal"] - q["week_days"])}
                   for q in quests if q["kind"] == "habit" and q["bad"] and q["week_goal"]],
        # A project's raid boss (the stars of its open tasks), next check and deadline, as in the app.
        # visible_quests has no deleted (and so no purged) projects: they are only in the archive.
        "projects": [ha_project(db, q, today) for q in quests if q["kind"] == "project"],
        "badges": ha_badges(db, uid),
        # v0.10: the traveller waiting for an answer (its key; the text is in the page's language files), what the
        # calendar says about today (as the app's widget gets it) and the reward the player saves for.
        "encounter": (lambda e: e["key"] if e else None)(open_encounter(db, uid, today)),
        "calendar": {k: v for k, v in calendar_view(db, uid, today).items() if k in ("moon", "events", "season")},
        "goal": goal_view(db, uid, today),
    }


def ha_badges(db, uid):
    """Badges for Home Assistant, like the profile: only what was earned, nothing about the rest.
    "steps" counts every badge and step, so it grows with each new seal (a trigger for automations);
    "found" counts badges like the profile's "12/35". The key is no text: HA has no translations."""
    rows = [r for r in db.execute("SELECT key, step, day FROM achievements WHERE user_id = ? ORDER BY day, rowid",
                                  (uid,)) if achievement_step_ok(r["key"], r["step"])]
    last = rows[-1] if rows else None
    return {"found": len({r["key"] for r in rows}), "total": len(ACHIEVEMENTS), "steps": len(rows),
            "last": {"key": last["key"], "step": last["step"], "day": last["day"]} if last else None}


def ha_complete(db, uid, now, quest_id=None, title=None):
    """For Home Assistant: check off by id or title. By id, doing it twice does no harm.
    By title, the first open quest of that name is checked off: if two are open with the same
    title (a copy, say), a second call checks off the other one too. Hence the id in the app."""
    if quest_id is None:
        today = today_of(db, uid, now).isoformat()
        found = [q for q in visible_quests(db, uid, today)
                 if q["title"].casefold() == clean_title(title).casefold() and not q["done"]
                 and q["kind"] not in ("habit", "project") and not is_work(q)]   # none of them can be checked off
        if not found:
            raise GameError("error.no_open_quest", title=title)
        quest_id = found[0]["id"]
    return check_quest(db, uid, now, quest_id, done=True)


def ha_project_id(db, uid, now, title):
    """For Home Assistant, which knows no ids: the project with this title, for a new task in it.
    A finished project is found only on the day it was finished, like in the app (adding the task
    opens it again); an open one with the same title goes first."""
    today = today_of(db, uid, now).isoformat()
    wanted = clean_title(title).casefold()
    found = [q for q in visible_quests(db, uid, today) if q["kind"] == "project" and q["title"].casefold() == wanted]
    if not found:
        raise GameError("error.no_project", title=title)
    return min(found, key=lambda q: q["done_day"] is not None)["id"]   # False (open) sorts before True
