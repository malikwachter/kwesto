"""What the topics of the statistics page tell about the whole game: the quests and their dates, the battles, the
journey, records, gold, the pet and its facts. Only reads, never changes the game. statistics.py puts it together.

Two rules for all of it: too little to go by is None (or left out) instead of a number by chance, and nothing here
is a record of missing or dying.
"""
import json
from datetime import date, datetime, timedelta

from .knobs import (BOSS_MEDALS, FACT_MIN, HABIT_REWARDED_TAPS, LABEL_STARS_DAYS, QUEST_CALENDAR_WEEKS, QUEST_LAST_DATES,
                    QUEST_MIN_DATES, QUEST_RARE, QUEST_RATE_DAYS, RECORD_NEW_DAYS, RECORDS_FROM_DAY, RECORD_WEEK_MIN_DAYS,
                    STATS_WEEKDAY_MIN_DAYS)
from .core import game_day, GameError, msg, own_quest, pet, read_plan, today_of, week_start_day
from .quests import with_parent
from .badges import hatch_day
from .wishes import hearts


def rate(due):
    """Completion rate in percent from (planned, done) pairs, weighted like the battle.
    None when nothing was due: "no data" is not the same as 0 %."""
    planned = sum(p for p, _ in due)
    return round(sum(d for _, d in due) / planned * 100) if planned else None


def whole(value):
    """A number from stored JSON, 0 if it is none: a battle or event from a backup file may hold anything."""
    return value if type(value) is int else 0


# ---------------------------------------------------------------------------
# Stars
# ---------------------------------------------------------------------------
def star_rows(db, uid, first, last):
    """(day, quest id, stars) of everything done from `first` to `last`: dailies and to-dos with their weight,
    good habits for at most HABIT_REWARDED_TAPS taps a day (like their reward, so tapping 50 times
    gives no darker square). Bad habits never count: the page only shows what went well.
    A habit's plan counts once, as the tap it is (it has no completions row of its own).
    A "keep working on" daily ticks itself with a task, which counts as the to-do it is: not twice."""
    return db.execute("""
        SELECT c.day, q.id, q.weight FROM completions c JOIN quests q ON q.id = c.quest_id
        WHERE q.user_id = ? AND q.project_id IS NULL AND c.day BETWEEN ? AND ?
        UNION ALL
        SELECT done_day, id, weight FROM quests WHERE user_id = ? AND kind = 'todo' AND done_day BETWEEN ? AND ?
        UNION ALL
        SELECT t.day, q.id, q.weight * min(t.taps, ?) FROM habit_taps t JOIN quests q ON q.id = t.quest_id
        WHERE q.user_id = ? AND q.bad = 0 AND t.day BETWEEN ? AND ?""",
        (uid, first, last, uid, first, last, HABIT_REWARDED_TAPS, uid, first, last))


def label_stars(db, uid, today):
    """The stars of the last LABEL_STARS_DAYS days per label, most first; id None = quests without a label. A quest with
    two labels counts for both, so every number is right by itself (together they may be more than all stars).
    A task without a label of its own belongs to its project's. None without any label."""
    labels = {r["id"]: r for r in db.execute("SELECT id, name, color FROM labels WHERE user_id = ?", (uid,))}
    if not labels:
        return None
    of = {}   # quest id -> its label ids
    for r in db.execute("SELECT quest_id, label_id FROM quest_labels JOIN labels ON labels.id = label_id WHERE user_id = ?", (uid,)):
        of.setdefault(r["quest_id"], []).append(r["label_id"])
    projects = dict(tuple(r) for r in db.execute("SELECT id, project_id FROM quests WHERE user_id = ? AND project_id IS NOT NULL",
                                                 (uid,)))
    sums = {}
    first = today - timedelta(days=LABEL_STARS_DAYS - 1)
    for _, quest_id, stars in star_rows(db, uid, first.isoformat(), today.isoformat()):
        for label_id in of.get(quest_id) or of.get(projects.get(quest_id)) or [None]:
            sums[label_id] = sums.get(label_id, 0) + stars
    return [{"id": i, "name": labels[i]["name"] if i else None, "color": labels[i]["color"] if i else None, "stars": n}
            for i, n in sorted(sums.items(), key=lambda kv: -kv[1]) if n]


# ---------------------------------------------------------------------------
# Battles
# ---------------------------------------------------------------------------
def fight_numbers(st):
    """The damage of one battle. Its sums are kept since v0.13 ("dealt") and v0.14 (the others). Before that the log
    has to do, and it keeps only a battle's last lines: old numbers are "at least this much"."""
    def told(key, value):
        lines = [m for m in st.get("log", []) if m.get("key") == key]
        return [whole(m.get("params", {}).get(value)) for m in lines]
    mine, bites = told("battle.you_hit", "damage"), told("battle.pet_bites", "damage")
    return {"dealt": whole(st["dealt"]) if "dealt" in st else sum(mine + bites + told("battle.crit", "damage")),
            "bitten": whole(st["bitten"]) if "bitten" in st else sum(bites),
            "caught": whole(st["caught"]) if "caught" in st else sum(told("battle.pet_catches", "caught") + told("battle.pet_blocks", "caught")),
            "best_hit": whole(st["best_hit"]) if "best_hit" in st else max(mine, default=0)}


def all_battles(db, uid):
    """Every battle, oldest first: its day, the boss's attacks (= the missed quests) and its damage. Read once for
    the whole page: a year of battles is a lot of JSON."""
    return [{"day": b["day"], "attacks": read_plan(b)["attacks"], **fight_numbers(json.loads(b["state"]))}
            for b in db.execute("SELECT day, plan, state FROM battles WHERE user_id = ? ORDER BY day", (uid,))]


def nemesis(db, uid, battles, first, last):
    """The quest that attacked most often in the battles of these days. Counted by quest_id, so a
    renamed quest stays one quest (with today's title). Battles from before quest_id was stored
    count by their title. Newest battles first, so a tie goes to the more recent troublemaker."""
    counts, titles = {}, {}
    for battle in reversed(battles):
        if first <= battle["day"] <= last:
            for attack in battle["attacks"]:
                key = attack.get("quest_id") or attack["title"]
                counts[key] = counts.get(key, 0) + 1
                titles.setdefault(key, attack["title"])
    if not counts:
        return None
    key = max(counts, key=counts.get)
    row = db.execute("SELECT title FROM quests WHERE id = ? AND user_id = ?", (key, uid)).fetchone() \
        if isinstance(key, int) else None
    return {"title": row[0] if row else titles[key], "attacks": counts[key]}


def event_days(db, uid, key, hour):
    """(game day, params) of every chronicle entry of one kind, oldest first."""
    return [(game_day(datetime.fromisoformat(r["time"]), hour).isoformat(), json.loads(r["params"]))
            for r in db.execute("SELECT time, params FROM events WHERE user_id = ? AND key = ? ORDER BY id", (uid, key))]


def boss_ends(db, uid, hour):
    """How every boss ended, oldest first; medal None = it fled. The row of a beaten one only knows its last possible
    day, the chronicle knows the day it was beaten."""
    beaten = {}
    for day, params in event_days(db, uid, "event.boss_defeated", hour):
        beaten.setdefault(params.get("boss"), []).append(day)
    ends = []
    for b in db.execute("SELECT * FROM bosses WHERE user_id = ? AND status != 'active' ORDER BY id", (uid,)):
        won = b["status"] == "defeated"
        day = next((d for d in beaten.get(b["key"], []) if d >= b["start_day"]), b["quiet_until"]) if won else None
        # Beaten before there were medals (or a made-up one in an imported file): bronze, which every win brings
        ends.append({"key": b["key"], "start": b["start_day"], "day": day or b["end_day"],
                     "medal": (b["medal"] if b["medal"] in BOSS_MEDALS else "bronze") if won else None})
    return ends


# ---------------------------------------------------------------------------
# The journey
# ---------------------------------------------------------------------------
def journey(db, uid, hour):
    """The way through the whole game: for every day since the first settled one the rate of the last 7 days (counted
    like the pet's care: pause days are left out and change nothing), and where the hero's level changed.
    A death takes one level, the chronicle only says that it happened."""
    rows = db.execute("SELECT day, planned, done, pause FROM days WHERE user_id = ? ORDER BY day", (uid,)).fetchall()
    if not rows:
        return None
    rates, window, last, day = [], [], None, date.fromisoformat(rows[0]["day"])
    for r in rows:
        while day.isoformat() < r["day"]:   # a day that was never settled
            rates.append(last)
            day += timedelta(days=1)
        if not r["pause"]:
            window = (window + [(r["planned"], r["done"])])[-7:]
            now = rate(window)
            last = last if now is None else min(100, now)
        rates.append(last)
        day += timedelta(days=1)
    level, levels = 1, []
    # Both kinds in the order they happened: after a death and a new level on one day the hero has the new level
    for r in db.execute("SELECT time, key, params FROM events WHERE user_id = ? AND key IN ('event.level_up', 'event.died')"
                        " ORDER BY time, id", (uid,)):
        died = int(r["key"] == "event.died")
        level = max(1, level - 1) if died else whole(json.loads(r["params"]).get("level")) or level
        levels.append([game_day(datetime.fromisoformat(r["time"]), hour).isoformat(), level, died])
    return {"first": rows[0]["day"], "rates": rates, "levels": levels}


# ---------------------------------------------------------------------------
# Quests
# ---------------------------------------------------------------------------
def quest_dates(db, uid, battles):
    """The dates of every daily: {quest id: {day: 1 done, 0 missed}}. A missed one is an attack of that day's boss,
    so days without a battle (pauses, the first day) don't count. While a missed one waits to be caught up it attacks
    every evening, and it gets done on a day it wasn't due: both belong to the date that was missed, else one missed
    Monday would be up to seven misses. (Battles and ticks from before v0.14 don't know that about themselves.)"""
    dates = {}
    for battle in battles:
        for attack in battle["attacks"]:
            if not attack.get("caught_up"):
                dates.setdefault(attack.get("quest_id"), {})[battle["day"]] = 0
    for r in db.execute("SELECT c.quest_id, c.day FROM completions c JOIN quests q ON q.id = c.quest_id"
                        " WHERE q.user_id = ? AND NOT c.caught_up", (uid,)):
        dates.setdefault(r["quest_id"], {})[r["day"]] = 1   # after the attacks: made up for offline counts as done
    return dates


def date_rate(dates):
    """How many of these dates were done, in percent. None without any."""
    return round(sum(dates.values()) / len(dates) * 100) if dates else None


def recent(dates, today, days):
    """The dates of the last `days` days. Without today: it isn't over, a quest still open is no miss."""
    first = (today - timedelta(days=days)).isoformat()
    return {day: done for day, done in dates.items() if first <= day < today.isoformat()}


def dailies(db, uid, today, dates):
    """How each daily goes, best first: the rate of the last QUEST_RATE_DAYS days and the last few dates one by one.
    A habit's plan is left out (it is on the habit's line). A project's "keep working on" ends with the project."""
    rows = []
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL AND kind = 'daily' AND habit_id IS NULL"
                        " AND NOT EXISTS (SELECT 1 FROM quests p WHERE p.id = quests.project_id AND p.done_day < ?)",
                        (uid, today.isoformat())).fetchall():
        mine = dates.get(q["id"], {})
        span, days = recent(mine, today, QUEST_RATE_DAYS), sorted(d for d in mine if d < today.isoformat() or mine[d])
        q = with_parent(db, q)
        rows.append({"id": q["id"], "kind": "daily", "project_id": q["project_id"], "title": q["title"], "rate": date_rate(span),
                     "dates": len(span), "last": [mine[d] for d in days[-QUEST_LAST_DATES:]],
                     "streak": q["streak"], "best_streak": q["best_streak"]})
    return sorted(rows, key=lambda r: -1 if r["rate"] is None else r["rate"], reverse=True)


def rarely_fits(rows):
    """The one daily that hardly ever works out, for the question "fewer days?": below QUEST_RARE percent of at least
    QUEST_MIN_DATES dates. None = there is none."""
    rare = [r for r in rows if r["dates"] >= QUEST_MIN_DATES and r["rate"] < QUEST_RARE and not r["project_id"]]
    return min(rare, key=lambda r: r["rate"])["id"] if rare else None


def habits(db, uid, today):
    """The habits, longest streak first. A good one with its last days (tapped or not), a bad one only with its clean
    streak."""
    good, bad = [], []
    first = (today - timedelta(days=QUEST_LAST_DATES - 1)).isoformat()
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL AND kind = 'habit'"
                        " ORDER BY streak DESC, best_streak DESC, id", (uid,)).fetchall():
        row = {k: q[k] for k in ("id", "kind", "project_id", "title", "streak", "best_streak", "week_goal")}
        if q["bad"]:
            bad.append(row)
            continue
        tapped = {r["day"] for r in db.execute("SELECT day FROM habit_taps WHERE quest_id = ? AND taps > 0 AND day >= ?", (q["id"], first))}
        days = [(today - timedelta(days=n)).isoformat() for n in range(QUEST_LAST_DATES - 1, -1, -1)]
        good.append(row | {"last": [int(d in tapped) for d in days if d >= q["created_day"] or d in tapped]})
    return {"good": good, "bad": bad}


def quest_history(db, uid, now, quest_id):
    """One daily or good habit with all its dates, for the popup: a calendar of the last weeks (one sign a day: "1" done,
    "0" missed, "." nothing), and how it goes per weekday: a daily in percent, a habit in days it was tapped."""
    q, today = own_quest(db, uid, quest_id), today_of(db, uid, now)
    if q["kind"] not in ("daily", "habit") or q["bad"] or q["habit_id"]:
        raise GameError("error.quest_not_found")
    if q["kind"] == "habit":
        taps = {r["day"]: r["taps"] for r in db.execute("SELECT day, taps FROM habit_taps WHERE quest_id = ? AND taps > 0", (q["id"],))}
        dates, times = dict.fromkeys(taps, 1), sum(taps.values())
        marks = dates
    else:
        # Only the plans, not all_battles: more than half of a battle is its log, and nobody asks for that here
        battles = [{"day": b["day"], "attacks": read_plan(b)["attacks"]}
                   for b in db.execute("SELECT day, plan FROM battles WHERE user_id = ?", (uid,))]
        dates = quest_dates(db, uid, battles).get(q["id"], {})
        if not dates.get(today.isoformat()):
            dates.pop(today.isoformat(), None)
        # The calendar and the count show every day it was done, also one it was caught up on
        ticked = [r["day"] for r in db.execute("SELECT day FROM completions WHERE quest_id = ?", (q["id"],))]
        marks, times = dates | dict.fromkeys(ticked, 1), len(ticked)
    start_day = week_start_day(db, uid, today.isoformat())
    first = today - timedelta(days=(today.weekday() - start_day) % 7, weeks=QUEST_CALENDAR_WEEKS - 1)
    days = [(first + timedelta(days=i)).isoformat() for i in range((today - first).days + 1)]
    per_day = [[] for _ in range(7)]
    for day, done in dates.items():
        per_day[date.fromisoformat(day).weekday()].append(done)
    q = with_parent(db, q)
    return {**{k: q[k] for k in ("id", "kind", "project_id", "title", "streak", "best_streak", "week_goal")},
            "since": min([*marks, q["created_day"]]), "times": times,
            "rate": date_rate(recent(dates, today, QUEST_RATE_DAYS)) if q["kind"] == "daily" else None,
            "first": first.isoformat(), "marks": "".join(str(marks.get(d, ".")) for d in days),
            "weekdays": [sum(d) if q["kind"] == "habit" else
                         round(sum(d) / len(d) * 100) if len(d) >= STATS_WEEKDAY_MIN_DAYS else None for d in per_day]}


# ---------------------------------------------------------------------------
# Records, gold, the pet
# ---------------------------------------------------------------------------
def best_week(settled, today, start_day):
    """The full week with the best rate. A week with only a few days that counted would win by chance."""
    weeks = {}
    for day, due in settled.items():
        d = date.fromisoformat(day)
        weeks.setdefault(d - timedelta(days=(d.weekday() - start_day) % 7), []).append(due)
    full = [(rate(due), first) for first, due in weeks.items()
            if len(due) >= RECORD_WEEK_MIN_DAYS and first + timedelta(days=7) <= today]
    if not full:
        return None
    value, first = max(full)   # equally good: the latest one
    return {"day": first.isoformat(), "value": value}


def records(today, start, settled, start_day, stars, battles, ends):
    """The best of everything, None for what there isn't yet. fresh = set in the last days; not for a game so young that
    every day is a record. No list at all before RECORDS_FROM_DAY."""
    if (today - start).days < RECORDS_FROM_DAY:
        return None
    def best(pairs):   # (value, day), the first day that reached it
        value, day = min(pairs, key=lambda p: (-p[0], p[1]), default=(0, None))
        return {"value": value, "day": day} if value > 0 else None
    wins = [(max(1, (date.fromisoformat(e["day"]) - date.fromisoformat(e["start"])).days), e["day"], e["key"]) for e in ends if e["medal"]]
    quickest = min(wins, default=None)
    found = {"day": best([(n, day) for day, n in stars.items()]), "week": best_week(settled, today, start_day),
             "hit": best([(b["best_hit"], b["day"]) for b in battles]),
             "boss": {"value": quickest[0], "day": quickest[1], "boss": quickest[2]} if quickest else None}
    since = (today - timedelta(days=RECORD_NEW_DAYS)).isoformat()
    for name, record in found.items():
        if record:
            ends_on = (date.fromisoformat(record["day"]) + timedelta(days=6)).isoformat() if name == "week" else record["day"]
            record["fresh"] = ends_on >= since and (today - start).days >= 2 * RECORDS_FROM_DAY
    return found


def gold_stats(db, uid, now_gold):
    """The gold at the end of every day since the first one it is known for (v0.10), and what it was spent on."""
    rows = db.execute("SELECT day, gold FROM days WHERE user_id = ? AND gold IS NOT NULL ORDER BY day", (uid,)).fetchall()
    days = []
    for r in rows:   # a day that was never settled: as much as the day before, so every day has its place
        while days and len(days) < (date.fromisoformat(r["day"]) - date.fromisoformat(rows[0]["day"])).days:
            days.append(days[-1])
        days.append(r["gold"])
    bought = [json.loads(r[0]) for r in db.execute("SELECT params FROM events WHERE user_id = ? AND key = 'event.reward_bought'", (uid,))]
    counts = {}
    for b in bought:
        counts[b.get("title")] = counts.get(b.get("title"), 0) + 1
    favorite = max(counts, key=counts.get, default=None)
    return {"now": now_gold, "days": days, "first": rows[0]["day"] if rows else None,
            "spent": sum(whole(b.get("price")) for b in bought), "rewards": len(bought),
            "favorite": {"title": favorite, "n": counts[favorite]} if favorite else None}


def pet_stats(db, uid, battles):
    """What you and your pet did together. None without one (or while its egg is still closed)."""
    if not pet(db, uid):
        return None
    dealt, bitten = sum(b["dealt"] for b in battles), sum(b["bitten"] for b in battles)
    meals = db.execute("SELECT count(*) FROM events WHERE user_id = ? AND key IN ('event.pet_fed', 'event.enc.friend',"
                       " 'event.enc.friend_cheered')", (uid,)).fetchone()[0]   # your food and the animal friend's
    return {"since": hatch_day(db, uid), "bitten": bitten, "you": max(0, dealt - bitten),
            "caught": sum(b["caught"] for b in battles), "meals": meals, "hearts": hearts(db, uid)}


# ---------------------------------------------------------------------------
# The pet's facts
# ---------------------------------------------------------------------------
def facts(db, uid, today, page):
    """Friendly facts the pet tells, as messages. `page` = what statistics.stats has worked out already. Each waits for
    enough of it (FACT_MIN). Never about a miss or a death."""
    if not page["pet"]:
        return []
    found = []
    def tell(name, n, **params):
        if n >= FACT_MIN[name]:
            found.append(msg("fact." + name, n=n, **params))
    ticks = dict(tuple(r) for r in db.execute("SELECT c.quest_id, count(*) FROM completions c JOIN quests q ON q.id = c.quest_id"
                                              " WHERE q.user_id = ? GROUP BY c.quest_id", (uid,)))
    rows = [(ticks.get(q["id"], 0), q["title"]) for q in page["quests"]["dailies"]]
    times, title = max(rows, default=(0, ""))
    tell("quest", times, title=title)
    row = db.execute("SELECT q.title, sum(t.taps) AS n FROM habit_taps t JOIN quests q ON q.id = t.quest_id WHERE q.user_id = ?"
                     " AND q.bad = 0 AND q.deleted_from IS NULL GROUP BY q.id ORDER BY n DESC LIMIT 1", (uid,)).fetchone()
    if row:
        tell("habit", row["n"], title=row["title"])
    best = page["weekdays"]["best"]
    if best is not None:
        tell("weekday", page["weekdays"]["days"][best]["rate"], weekday=best)
    tell("bosses", page["bosses"]["defeated"])
    tell("bites", page["pet"]["bitten"])
    tell("streak", page["streak"]["now"])
    tell("stars", sum(page["activity"]["stars"]))
    tell("meals", page["pet"]["meals"])
    tell("hearts", page["pet"]["hearts"])
    if page["pet"]["since"]:
        tell("together", (today - date.fromisoformat(page["pet"]["since"])).days)
    if page["records"] and page["records"]["day"]:
        tell("best_day", page["records"]["day"]["value"], day=page["records"]["day"]["day"])
    week = page["reviews"]["week"]
    if week["before"] and None not in (week["now"]["rate"], week["before"]["rate"]) \
            and week["now"]["rate"] - week["before"]["rate"] >= FACT_MIN["week"]:
        found.append(msg("fact.week", n=week["now"]["rate"], before=week["before"]["rate"]))
    favorite = page["gold"]["favorite"]
    if favorite:
        tell("reward", favorite["n"], title=favorite["title"])
    return found
