"""Statistics page and leaderboard. Only reads, never changes the game.
"""
from datetime import date, datetime, timedelta

from items import BOSSES, ENCOUNTERS, ITEMS

from .knobs import (HABIT_REWARDED_TAPS, HEATMAP_WEEKS, LEADERBOARD_RATE_DAYS, REVIEW_PERIODS,
                    STATS_TOP_STREAKS, STATS_WEEKDAY_MIN_DAYS, STATS_WEEKS)
from .core import day_change_hour, game_day, player, read_plan, today_of, week_start_day
from .quests import with_parent
from .mood import mood_stats


# ---------------------------------------------------------------------------
# Statistics page and leaderboard. Only reads, never changes the game.
# ---------------------------------------------------------------------------
def stars_by_day(db, uid, first, last):
    """Stars earned per game day, for the activity map: dailies and to-dos with their weight,
    good habits for at most HABIT_REWARDED_TAPS taps a day (like their reward, so tapping 50 times
    gives no darker square). Bad habits never count: the map only shows what went well.
    A habit's plan counts once, as the tap it is (it has no completions row of its own).
    A "keep working on" daily ticks itself with a task, which counts as the to-do it is: not twice."""
    rows = db.execute("""
        SELECT c.day, q.weight FROM completions c JOIN quests q ON q.id = c.quest_id
        WHERE q.user_id = ? AND q.project_id IS NULL AND c.day BETWEEN ? AND ?
        UNION ALL
        SELECT done_day, weight FROM quests WHERE user_id = ? AND kind = 'todo' AND done_day BETWEEN ? AND ?
        UNION ALL
        SELECT t.day, q.weight * min(t.taps, ?) FROM habit_taps t JOIN quests q ON q.id = t.quest_id
        WHERE q.user_id = ? AND q.bad = 0 AND t.day BETWEEN ? AND ?""",
        (uid, first, last, uid, first, last, HABIT_REWARDED_TAPS, uid, first, last))
    stars = {}
    for day, value in rows:
        stars[day] = stars.get(day, 0) + value
    return stars


def heat_level(value, cuts):
    """0 = nothing done, 1 to 4 = shades of green."""
    return 0 if value <= 0 else 1 + sum(value > c for c in cuts)


def heat_cuts(values):
    """Like GitHub: the shades are cut at the quarters of your own active days.
    So someone with 3 quests a day sees as much colour as someone with 20."""
    filled = sorted(v for v in values if v > 0)
    if not filled:
        return []
    # The last value of each quarter: with 1 to 8 that is 2, 4 and 6, so 1-2, 3-4, 5-6, 7-8 get one shade each.
    return [filled[max(0, len(filled) * k // 4 - 1)] for k in (1, 2, 3)]


def heatmap(db, uid, today):
    """The last HEATMAP_WEEKS weeks up to today, each starting on the account's start weekday.
    Only a picture: older weeks are simply shown the way weeks start now."""
    start_day = week_start_day(db, uid, today.isoformat())
    first = today - timedelta(days=(today.weekday() - start_day) % 7, weeks=HEATMAP_WEEKS - 1)
    stars = stars_by_day(db, uid, first.isoformat(), today.isoformat())
    paused = {r[0] for r in db.execute("SELECT day FROM days WHERE user_id = ? AND pause = 1 UNION "
                                       "SELECT day FROM pauses WHERE user_id = ?", (uid, uid))}
    cuts = heat_cuts(stars.values())
    days = []
    for i in range((today - first).days + 1):
        day = (first + timedelta(days=i)).isoformat()
        value = stars.get(day, 0)
        days.append({"day": day, "stars": value, "level": heat_level(value, cuts), "pause": day in paused})
    return {"first": first.isoformat(), "days": days, "active_days": sum(1 for d in days if d["stars"]),
            "stars": sum(stars.values())}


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


def rate(due):
    """Completion rate in percent from (planned, done) pairs, weighted like the battle.
    None when nothing was due: "no data" is not the same as 0 %."""
    planned = sum(p for p, _ in due)
    return round(sum(d for _, d in due) / planned * 100) if planned else None


def settled_days(db, uid):
    """Settled days with something due, without pause days: {day: (planned, done)}."""
    return {r[0]: (r[1], r[2]) for r in db.execute(
        "SELECT day, planned, done FROM days WHERE user_id = ? AND pause = 0 AND planned > 0", (uid,))}


def nemesis(db, uid, first, last):
    """The quest that attacked most often in the battles of these days. Counted by quest_id, so a
    renamed quest stays one quest (with today's title). Battles from before quest_id was stored
    count by their title. Newest battles first, so a tie goes to the more recent troublemaker."""
    counts, titles = {}, {}
    for battle in db.execute("SELECT plan FROM battles WHERE user_id = ? AND day BETWEEN ? AND ? ORDER BY day DESC",
                             (uid, first, last)):
        for attack in read_plan(battle)["attacks"]:
            key = attack.get("quest_id") or attack["title"]
            counts[key] = counts.get(key, 0) + 1
            titles.setdefault(key, attack["title"])
    if not counts:
        return None
    key = max(counts, key=counts.get)
    row = db.execute("SELECT title FROM quests WHERE id = ? AND user_id = ?", (key, uid)).fetchone() \
        if isinstance(key, int) else None
    return {"title": row[0] if row else titles[key], "attacks": counts[key]}


def period(db, uid, first, last, settled, events):
    """The numbers of one look-back, from day `first` to day `last` (both included)."""
    f, l = first.isoformat(), last.isoformat()
    stars = stars_by_day(db, uid, f, l)
    best = max(stars.items(), key=lambda kv: kv[1], default=None)
    return {
        "rate": rate([v for day, v in settled.items() if f <= day <= l]),
        "stars": sum(stars.values()),
        "active_days": sum(1 for v in stars.values() if v > 0),
        "best_day": {"day": best[0], "stars": best[1]} if best and best[1] > 0 else None,
        "bosses": sum(1 for day, key in events if key == "event.boss_defeated" and f <= day <= l),
        "deaths": sum(1 for day, key in events if key == "event.died" and f <= day <= l),
        "items": db.execute("SELECT count(*) FROM discoveries WHERE user_id = ? AND kind = 'item'"
                            " AND day BETWEEN ? AND ?", (uid, f, l)).fetchone()[0],
        "nemesis": nemesis(db, uid, f, l),
    }


def reviews(db, uid, today, settled):
    """Look-backs over the last 7/30/182/365 days, each compared with the same number of days before.
    They end yesterday: today is not settled yet and would make every period look worse.
    The period before is only compared when it lies completely after the start of the game,
    otherwise empty days before your first day would count as a "bad" period."""
    last = today - timedelta(days=1)
    start = db.execute("SELECT min(day) FROM days WHERE user_id = ?", (uid,)).fetchone()[0]
    hour = day_change_hour(db, uid)
    events = [(game_day(datetime.fromisoformat(t), hour).isoformat(), key) for t, key in db.execute(
        "SELECT time, key FROM events WHERE user_id = ? AND key IN ('event.boss_defeated', 'event.died')", (uid,))]
    result = {}
    for name, length in REVIEW_PERIODS.items():
        first = last - timedelta(days=length - 1)
        before = first - timedelta(days=length)
        complete = bool(start) and before.isoformat() >= start
        result[name] = {
            "first": first.isoformat(), "last": last.isoformat(),
            "partial": not start or first.isoformat() < start,   # the game started inside this period
            "now": period(db, uid, first, last, settled, events),
            "before": period(db, uid, before, first - timedelta(days=1), settled, events) if complete else None,
        }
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


def stats(db, uid, now):
    today = today_of(db, uid, now)
    p = player(db, uid)
    settled = settled_days(db, uid)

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
    def top(kind, bad):
        """The longest streaks of one kind. A habit's plan has the habit's streak, so it is left out.
        A "keep working on" daily ends with its project (see work_ended): from then on it is gone here too.
        Its title comes from the project (with_parent), so a renamed project shows its new name."""
        return [{k: q[k] for k in ("kind", "project_id", "title", "streak", "best_streak", "week_goal")}
                for q in (with_parent(db, r) for r in db.execute(
            "SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL"
            " AND kind = ? AND bad = ? AND habit_id IS NULL AND best_streak > 0"
            " AND NOT EXISTS (SELECT 1 FROM quests p WHERE p.id = quests.project_id AND p.done_day < ?)"
            " ORDER BY streak DESC, best_streak DESC LIMIT ?", (uid, kind, bad, today.isoformat(), STATS_TOP_STREAKS)))]
    owned = {r[0]: r[1] for r in db.execute("SELECT item, count(*) FROM inventory WHERE user_id = ? GROUP BY item",
                                            (uid,))}
    items = logbook(db, uid, "item", ITEMS)
    for entry in items:
        entry["owned"] = owned.get(entry["key"], 0)
    defeated = {r[0]: r[1] for r in db.execute("SELECT key, count(*) FROM bosses WHERE user_id = ?"
                                               " AND status = 'defeated' GROUP BY key", (uid,))}
    bosses = logbook(db, uid, "boss", BOSSES)
    for entry in bosses:
        entry["defeated"] = defeated.get(entry["key"], 0)
    return {
        "heatmap": heatmap(db, uid, today),
        "totals": {"created": count("SELECT count(*) FROM quests WHERE user_id = ?"),
                   "done": sum(done.values()), **done,
                   # not part of "done": a project is finished by its tasks, which are counted already
                   "projects": count("SELECT count(*) FROM quests WHERE user_id = ? AND kind = 'project'"
                                     " AND done_day IS NOT NULL")},
        "streak": {"now": p["streak"], "best": p["best_streak"],
                   # Separate lists: a bad habit's streak counts clean days, that is not the same as a done daily.
                   "dailies": top("daily", 0), "good_habits": top("habit", 0), "bad_habits": top("habit", 1),
                   "best_quest": count("SELECT coalesce(max(best_streak), 0) FROM quests WHERE user_id = ?")},
        "life": life_stats(db, uid, today),
        "bosses": {"defeated": sum(defeated.values()),
                   "fled": count("SELECT count(*) FROM bosses WHERE user_id = ? AND status = 'fled'"),
                   "logbook": bosses},
        "items": {"logbook": items},
        "encounters": {"logbook": encounter_logbook(db, uid, today.isoformat())},
        "reviews": reviews(db, uid, today, settled),
        "weekdays": weekdays(settled),
        "weeks": week_bars(settled, today, week_start_day(db, uid, today.isoformat())),
        "leaderboard": leaderboard(db, uid, today),
        "mood": mood_stats(db, uid, today),   # private: only here, never in the leaderboard
    }


def start_ranking(db, uid, today):
    """After importing a file this server can't check (from another server, or changed by hand):
    the game is all yours, but the leaderboard only counts what happens here from today on.
    So a made-up past is worth nothing there, and an honest move needs no test badge.
    Days and bosses from today on would count as "since the import" at once (the leaderboard counts
    from ranked_from = today), so they go. A boss of the file that started today is lost too: a new
    one comes on the next request."""
    day = today.isoformat()
    db.execute("DELETE FROM days WHERE user_id = ? AND day >= ?", (uid, day))   # today isn't settled yet either
    db.execute("DELETE FROM bosses WHERE user_id = ? AND start_day >= ?", (uid, day))
    db.execute("UPDATE accounts SET ranked_from = ?, ranked_best = 0, ranked_level = "
               "(SELECT level FROM player WHERE user_id = ?) WHERE id = ?", (day, uid, uid))


def streak_since_ranking(account, streak, today):
    """A streak can't be longer here than the days since the import: the part before doesn't count."""
    if not account["ranked_from"]:
        return streak
    return min(streak, (today - date.fromisoformat(account["ranked_from"])).days)


def note_ranked_best(db, uid, streak, today):
    """Keeps the best streak since the import (the player's own best_streak may include the past)."""
    account = db.execute("SELECT ranked_from FROM accounts WHERE id = ?", (uid,)).fetchone()
    if account and account["ranked_from"]:
        db.execute("UPDATE accounts SET ranked_best = MAX(ranked_best, ?) WHERE id = ?",
                   (streak_since_ranking(account, streak, today), uid))


def leaderboard(db, uid, today):
    """Only names and numbers, never quest titles. Never test accounts (test_account stays 1 even
    after the role changed back, their numbers come from time travel), and nobody who hid themselves.
    The rate: of everything due in the last days, how much was done (pause days left out).
    A moved account (ranked_from, see start_ranking) counts only from its import day: level as
    the levels gained since, "since" tells the app to show that.
    Projects count once final: their day is settled (until then the last tick can be taken back) and
    over. A moved account counts only those finished after its import day, so a changed file brings none."""
    since = (today - timedelta(days=LEADERBOARD_RATE_DAYS)).isoformat()
    rows = db.execute("""
        SELECT a.id, a.name, a.ranked_from, a.ranked_level, a.ranked_best, p.level, p.streak, p.best_streak,
               (SELECT count(*) FROM bosses b WHERE b.user_id = a.id AND b.status = 'defeated'
                AND b.start_day >= coalesce(a.ranked_from, '')) AS bosses,
               (SELECT count(*) FROM quests q WHERE q.user_id = a.id AND q.kind = 'project'
                AND q.done_day <= p.settled_until AND q.done_day < ?
                AND q.done_day > coalesce(a.ranked_from, '')) AS projects,
               (SELECT sum(done) / sum(planned) FROM days d
                WHERE d.user_id = a.id AND d.day > ? AND d.day >= coalesce(a.ranked_from, '')
                AND d.pause = 0 AND d.planned > 0) AS rate
        FROM accounts a JOIN player p ON p.user_id = a.id
        WHERE a.test_account = 0 AND a.on_leaderboard = 1 ORDER BY a.name COLLATE NOCASE""", (today.isoformat(), since))
    board = []
    for r in rows:
        level, streak, best = r["level"], r["streak"], r["best_streak"]
        if r["ranked_from"]:
            level = max(0, level - (r["ranked_level"] or level))
            streak = streak_since_ranking(r, streak, today)
            best = max(r["ranked_best"], streak)
        board.append({"name": r["name"], "level": level, "streak": streak, "best_streak": best,
                      "bosses": r["bosses"], "projects": r["projects"], "rate": None if r["rate"] is None else round(r["rate"] * 100),
                      "since": r["ranked_from"], "me": r["id"] == uid})
    return board
