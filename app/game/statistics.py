"""Statistics page: the activity graph, the look back, weekdays and weeks, lives, the logbooks, and everything put
together (stats). What the topics tell about the whole game is in history.py. Only reads, never changes the game.
"""
from datetime import date, datetime, timedelta

from items import BOSSES, ENCOUNTERS, ITEMS

from .knobs import BOSS_MEDALS, REVIEW_PERIODS, STATS_WEEKDAY_MIN_DAYS, STATS_WEEKS
from .core import day_change_hour, game_day, player, today_of, week_start_day
from .history import (all_battles, boss_ends, dailies, facts, gold_stats, habits, journey, label_stars, nemesis, pet_stats,
                      quest_dates, rarely_fits, rate, records, star_rows)
from .mood import mood_stats


# ---------------------------------------------------------------------------
# The activity graph
# ---------------------------------------------------------------------------
def heat_cuts(values):
    """Like GitHub: the shades are cut at the quarters of your own active days.
    So someone with 3 quests a day sees as much colour as someone with 20."""
    filled = sorted(v for v in values if v > 0)
    if not filled:
        return []
    # The last value of each quarter: with 1 to 8 that is 2, 4 and 6, so 1-2, 3-4, 5-6, 7-8 get one shade each.
    return [filled[max(0, len(filled) * k // 4 - 1)] for k in (1, 2, 3)]


def activity(db, uid, start, today, stars):
    """The stars of every day since the first one, for one graph per calendar year (the page sorts them into it).
    Each year has shades of its own (cuts), so a strong year doesn't make the first one pale."""
    days = [(start + timedelta(days=i)).isoformat() for i in range((today - start).days + 1)]
    outages = {r[0] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage > 0", (uid,))} & set(days)
    return {"first": days[0], "outages": sorted(outages), "stars": [stars.get(day, 0) for day in days],
            "cuts": {year: heat_cuts(n for day, n in stars.items() if day.startswith(year)) for year in sorted({d[:4] for d in days})},
            "pauses": sorted({r[0] for r in db.execute("SELECT day FROM days WHERE user_id = ? AND pause = 1 UNION SELECT day FROM pauses"
                                                       " WHERE user_id = ?", (uid, uid))} & set(days) - outages)}


# ---------------------------------------------------------------------------
# Lives and logbooks
# ---------------------------------------------------------------------------
def life_stats(db, uid, today):
    """Deaths come from the chronicle (event.died). A life runs from the start (first chronicle
    entry) or a death up to the next death or today."""
    hour = day_change_hour(db, uid)
    deaths = [game_day(datetime.fromisoformat(r[0]), hour) for r in
              db.execute("SELECT time FROM events WHERE user_id = ? AND key = 'event.died' ORDER BY time", (uid,))]
    first = db.execute("SELECT min(time) FROM events WHERE user_id = ?", (uid,)).fetchone()[0]
    start = game_day(datetime.fromisoformat(first), hour) if first else today
    marks = [start] + deaths + [today]
    lives = [(b - a).days for a, b in zip(marks, marks[1:])]
    return {"deaths": len(deaths), "started": start.isoformat(), "alive_since": marks[-2].isoformat(),
            "alive_days": lives[-1], "longest_alive_days": max(lives)}


def logbook(db, uid, kind, entries):
    """All entries of a logbook in the order of items.py; found=None means not discovered yet."""
    found = {r["key"]: r["day"] for r in
             db.execute("SELECT key, day FROM discoveries WHERE user_id = ? AND kind = ?", (uid, kind))}
    return [{"key": key, "image": info["image"], "rarity": info.get("rarity"), "type": info.get("type"),
             "found": found.get(key)} for key, info in entries.items()]


def encounter_logbook(db, uid, today):
    """The logbook page "Encounters": every encounter with the day it was first met (None = not yet) and
    how often. One that only moved on unanswered counts too: you saw it come."""
    met = {r["key"]: (r["first"], r["times"]) for r in db.execute(
        "SELECT key, MIN(day) AS first, COUNT(*) AS times FROM encounters WHERE user_id = ? AND day <= ?"
        " GROUP BY key", (uid, today))}
    return [{"key": key, "image": info["image"], "kind": info["kind"],
             "found": met.get(key, (None, 0))[0], "times": met.get(key, (None, 0))[1]}
            for key, info in ENCOUNTERS.items()]


# ---------------------------------------------------------------------------
# Look back, weekdays, weeks
# ---------------------------------------------------------------------------
def settled_days(db, uid, first="", last="9999"):
    """Settled days with something due, without pause days: {day: (planned, done)}. All of them, or only
    those from `first` to `last` (days are text, so "" comes before and "9999" after every day)."""
    return {r[0]: (r[1], r[2]) for r in db.execute(
        "SELECT day, planned, done FROM days WHERE user_id = ? AND pause = 0 AND planned > 0"
        " AND day BETWEEN ? AND ?", (uid, first, last))}


def period(first, last, settled, stars, ends):
    """The numbers of one look back, from day `first` to day `last` (both included)."""
    f, l = first.isoformat(), last.isoformat()
    done = [n for day, n in stars.items() if f <= day <= l and n > 0]
    return {"rate": rate([v for day, v in settled.items() if f <= day <= l]), "stars": sum(done), "active_days": len(done),
            "bosses": sum(1 for e in ends if e["medal"] and f <= e["day"] <= l)}


def reviews(db, uid, today, settled, stars, ends):
    """Look back over the last 7/30/182/365 days, each compared with the same number of days before, and over
    everything. They end yesterday: today is not settled yet and would make every period look worse.
    The period before is only compared when it lies completely after the start of the game,
    otherwise empty days before your first day would count as a "bad" period."""
    last = today - timedelta(days=1)
    start = db.execute("SELECT min(day) FROM days WHERE user_id = ?", (uid,)).fetchone()[0]
    result = {}
    for name, length in REVIEW_PERIODS.items():
        first = last - timedelta(days=length - 1) if length else date.fromisoformat(start) if start else last
        before = first - timedelta(days=length or 0)
        compare = bool(length and start) and before.isoformat() >= start
        result[name] = {"first": first.isoformat(), "last": last.isoformat(),
                        "now": period(first, last, settled, stars, ends),
                        "before": period(before, first - timedelta(days=1), settled, stars, ends) if compare else None}
    return result


def weekdays(settled):
    """Rate per weekday (0 = Monday). Best weekday only among weekdays with enough settled days,
    so one lucky Monday does not make Monday the best day."""
    per_day = [[] for _ in range(7)]
    for day, due in settled.items():
        per_day[date.fromisoformat(day).weekday()].append(due)
    days = [{"days": len(due), "rate": rate(due)} for due in per_day]
    enough = [i for i, d in enumerate(days) if d["days"] >= STATS_WEEKDAY_MIN_DAYS]
    return {"days": days, "best": max(enough, key=lambda i: days[i]["rate"], default=None)}


def week_bars(settled, today, start_day):
    """Rate per week, the last STATS_WEEKS weeks up to the current one, each starting on `start_day`
    (shown the way weeks start now, like the heatmap).
    A week without settled days has rate None (an empty bar, not 0 %)."""
    first_day = today - timedelta(days=(today.weekday() - start_day) % 7)
    bars = []
    for back in range(STATS_WEEKS - 1, -1, -1):
        first = first_day - timedelta(weeks=back)
        f, l = first.isoformat(), (first + timedelta(days=6)).isoformat()
        bars.append({"week": f, "rate": rate([v for day, v in settled.items() if f <= day <= l])})
    return bars


# ---------------------------------------------------------------------------
# The whole page
# ---------------------------------------------------------------------------
def stats(db, uid, now):
    today, p, hour = today_of(db, uid, now), player(db, uid), day_change_hour(db, uid)
    settled, start_day = settled_days(db, uid), week_start_day(db, uid, today.isoformat())
    battles, ends, life = all_battles(db, uid), boss_ends(db, uid, hour), life_stats(db, uid, today)
    start = min(date.fromisoformat(life["started"]), today)
    stars = {}
    for day, _, n in star_rows(db, uid, start.isoformat(), today.isoformat()):
        stars[day] = stars.get(day, 0) + n

    def count(sql):   # one number from the database, for the totals below
        return db.execute(sql, (uid,)).fetchone()[0]

    done = {
        # A "keep working on" daily ticks itself with a task, which counts as a to-do already: not twice.
        "dailies": count("SELECT count(*) FROM completions c JOIN quests q ON q.id = c.quest_id WHERE q.user_id = ?"
                         " AND q.project_id IS NULL"),
        "todos": count("SELECT count(*) FROM quests WHERE user_id = ? AND kind = 'todo' AND done_day IS NOT NULL"),
        "habit_taps": count("SELECT coalesce(sum(t.taps), 0) FROM habit_taps t JOIN quests q ON q.id = t.quest_id"
                            " WHERE q.user_id = ? AND q.bad = 0"),
    }
    owned = {r[0]: r[1] for r in db.execute("SELECT item, count(*) FROM inventory WHERE user_id = ? GROUP BY item",
                                            (uid,))}
    items = logbook(db, uid, "item", ITEMS)
    for entry in items:
        entry["owned"] = owned.get(entry["key"], 0)
    bosses = logbook(db, uid, "boss", BOSSES)
    for entry in bosses:
        entry["medals"] = {m: sum(1 for e in ends if e["key"] == entry["key"] and e["medal"] == m) for m in BOSS_MEDALS}
        entry["defeated"] = sum(entry["medals"].values())
    dates = quest_dates(db, uid, battles)
    rows = dailies(db, uid, today, dates)
    month = (today - timedelta(days=REVIEW_PERIODS["month"])).isoformat()
    page = {
        "activity": activity(db, uid, start, today, stars),
        "journey": journey(db, uid, hour),
        "totals": {"created": count("SELECT count(*) FROM quests WHERE user_id = ?"),
                   "done": sum(done.values()), **done,
                   # not part of "done": a project is finished by its tasks, which are counted already
                   "projects": count("SELECT count(*) FROM quests WHERE user_id = ? AND kind = 'project'"
                                     " AND done_day IS NOT NULL")},
        "quests": {"dailies": rows, "rare": rarely_fits(rows), "habits": habits(db, uid, today), "labels": label_stars(db, uid, today)},
        "streak": {"now": p["streak"], "best": p["best_streak"]},
        "life": life,
        "battles": {"dealt": sum(b["dealt"] for b in battles), "best_hit": max((b["best_hit"] for b in battles), default=0),
                    "nemesis": nemesis(db, uid, battles, month, today.isoformat()),
                    "ends": [[e["day"], e["medal"]] for e in ends]},
        "bosses": {"defeated": sum(1 for e in ends if e["medal"]), "fled": sum(1 for e in ends if not e["medal"]),
                   "logbook": bosses},
        "items": {"logbook": items},
        "encounters": {"logbook": encounter_logbook(db, uid, today.isoformat())},
        "reviews": reviews(db, uid, today, settled, stars, ends),
        "weekdays": weekdays(settled),
        "weeks": week_bars(settled, today, start_day),
        "records": records(today, start, settled, start_day, stars, battles, ends),
        "gold": gold_stats(db, uid, p["gold"]),
        "pet": pet_stats(db, uid, battles),
        "mood": mood_stats(db, uid, today),   # private: only here
    }
    return page | {"facts": facts(db, uid, today, page)}
