"""Reminders for the Android app (GET /api/widget): what is due when, the lasting
"right now" display, the day's summary and the hero card of the widget.
"""
import json
import unicodedata
from datetime import date, datetime, time, timedelta
from functools import cached_property

from items import ENCOUNTERS

from .knobs import (CATCH_UP_PAY, FEED_CARE, HABIT_REWARDED_TAPS, HP_MAX, REMIND_AHEAD_HOURS, REMIND_BATTLE_BEFORE,
                    REMIND_EVENING_HOURS, REMIND_HP_LOW, REMIND_LATE_MINUTES, REMIND_LONELY_DAYS, REMIND_MORNING_HOURS,
                    REMIND_OVERDUE_DAYS, REMIND_RESULT_AFTER,
                    REMIND_WEEK_GOAL_DAYS, REMIND_WEEK_GOAL_HOUR, STICKY_AHEAD_HOURS,
                    STICKY_HOME_MAX, STICKY_MAX, STICKY_SLOTS, WEEK_GOAL_BONUS, ENC_STAY_DAYS)
from .core import (battle_deadline_hour, day_change_hour, day_plus, game_day, is_outage, pay, planned, player, read_plan,
                   today_of, week_of, week_start, xp_needed)
from .projects import (check_days, days_until, deadline_day, plan_start, project_bonus, project_tasks,
                       remind_before_max, shortfall)
from .badges import badge_news, hatch_day
from .series import chain_of, series_links
from .habits import habit_items, habit_taps, tapped_days
from .quests import catch_up_of, is_work, scheduled_on, work_ended
from .balance import day_balance, streak_quests, streak_status, week_goal_missing
from .shop import goal_view
from .battle import boss_now, open_battle
from .pets import care_percent, feed_state, food_left, pet_today
from .encounters import open_encounter
from .calendar import calendar_view, years_on
from .phases import phase_status
from .statistics import rate, settled_days
from .views import due_of, open_today, visible_quests
from .wishes import wish_view


SORT_DOWN = ("weight", "progress")   # a project list's orders that start with the most, must match static/core.js
OUTAGE_QUIET = ("evening", "battle", "result", "hp", "overdue", "week_goal")   # an outage day puts nothing at risk
REMIND_SWITCH = {"milestone": "remind_due"}   # kinds without a switch of their own; the others: "remind_" + kind


class Reminders:
    """Collects the reminders of the next REMIND_AHEAD_HOURS for game.reminders(). A small class, because
    every kind needs the same few things: the account's days, its hours and the window to fill."""

    def __init__(self, db, uid, now, settings):
        self.db, self.uid, self.now, self.settings = db, uid, now, settings
        self.today = today_of(db, uid, now).isoformat()
        self.tomorrow = day_plus(self.today, 1)
        paused = {r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND outage = 0 AND day IN (?, ?)",
                                                (uid, self.today, self.tomorrow))}
        self.player = player(db, uid)
        self.closed = self.player["settled_until"] >= self.today
        self.outage = is_outage(db, uid, self.today)   # everything can be ticked and pays, only the battle is missing
        # The game days the window reaches (36 hours: today and tomorrow). Nothing is due on a pause day.
        self.days = [d for d in (self.today, self.tomorrow) if d not in paused]
        # … and the days that still run: today ends early when the day was closed ("close day").
        self.running = [d for d in self.days if d != self.today or not self.closed]
        self.quests = visible_quests(db, uid, self.today)
        self.wish = wish_view(db, uid, self.today, self.quests, self.closed)   # the pet's wish for today, or None
        self.evening = settings.get("remind_hour", REMIND_EVENING_HOURS[0])
        self.morning = settings.get("remind_morning_hour", REMIND_MORNING_HOURS[0])
        self.change = day_change_hour(db, uid)
        self.pet = pet_today(db, uid, self.today)
        self.found = {}   # (kind, time) -> entry

    # Several parts of one answer need these two: worked out on first use, then kept.
    @cached_property
    def balance(self):
        """day_balance of the running day."""
        return day_balance(self.db, self.uid, self.today)

    @cached_property
    def open_groups(self):
        """sticky_groups(): the notification and the widget "right now" show the same quests, only not as many."""
        return self.sticky_groups()

    def add(self, kind, day, at, count=1, quest=None, until=None, checkable=False, **info):
        """One notification. The same kind at the same time adds up: five to-dos due together are one.
        quest = the quest row it is about: its title and id go along ("ids").
        checkable = that quest can be checked off as it is (a daily, a to-do): then "check" is its id,
        for the app's "done" button. Only for a notification about this one quest, else null.
        until = when it stops making sense (default: the end of game day `day`); the app offers
        "later" only before it. Both "in" and "until" are seconds from now."""
        if not self.settings.get(REMIND_SWITCH.get(kind, "remind_" + kind)):
            return
        if not self.now - timedelta(minutes=REMIND_LATE_MINUTES) < at <= self.now + timedelta(hours=REMIND_AHEAD_HOURS):
            return
        if self.outage and kind in OUTAGE_QUIET and at < self.on(self.tomorrow, self.change):
            return   # what comes tomorrow is planned today as always
        until = until or self.on(day_plus(day, 1), self.change)
        first = (kind, at) not in self.found
        entry = self.found.setdefault((kind, at), {"kind": kind, "day": day, "at": at.isoformat(), "count": 0,
                                                   "in": self.seconds(at), "until": self.seconds(until),
                                                   "titles": [], "ids": [], "check": None, "info": {}})
        entry["check"] = quest["id"] if first and checkable and quest and count == 1 else None
        entry["count"] += count
        entry["until"] = max(entry["until"], self.seconds(until))
        entry["info"].update(info)
        if quest:
            entry["titles"].append(quest["title"])
            entry["ids"].append(quest["id"])

    def seconds(self, at):
        return int((at - self.now).total_seconds())

    @staticmethod
    def on(day, hour):
        return datetime.combine(date.fromisoformat(day), time(hour))

    def clock(self, day, hh_mm):
        """A daily's own time on game day `day`. A time before the day change belongs to that day's
        night: 1:00 with the day change at 4:00 is the night after `day`, not its early morning."""
        at = datetime.combine(date.fromisoformat(day), time.fromisoformat(hh_mm))
        return at + timedelta(days=1) if at.hour < self.change else at

    def battle(self):
        """Battle waiting (before its deadline) and the battle result (just after it). An open battle has
        its deadline stored. Today's doesn't exist before the day is closed, but its deadline is clear
        already: tomorrow at the account's hour (no battle after a pause day or an outage day, nor after a new
        game's trial day: prepare_day makes none)."""
        deadlines = []
        b = open_battle(self.db, self.uid)
        if b:
            deadlines.append((b["day"], datetime.fromisoformat(b["deadline"])))
        if self.today in self.running and not self.outage and self.player["trial_day"] != self.today:
            deadlines.append((self.today, self.on(self.tomorrow, battle_deadline_hour(self.db, self.uid))))
        for day, deadline in deadlines:
            self.add("battle", day, deadline - timedelta(hours=REMIND_BATTLE_BEFORE), until=deadline)
            # The auto battle runs only on a request: the app's own request after the deadline runs it.
            # It lasts until the deadline's day ends: normally the day after the battle's, later after an outage.
            self.add("result", day, deadline + timedelta(minutes=REMIND_RESULT_AFTER),
                     until=self.on(day_plus(deadline.date().isoformat(), 1), self.change))

    def evening_and_dailies(self):
        """Close the day? (quests still open today, with the streak if it is at risk) and each daily's own time."""
        if self.today in self.running:
            open_quests = open_today(self.quests, self.today)
            if open_quests:
                streak = streak_status(*map(streak_quests, self.balance[:2]))
                # Only a streak there is to lose: at 0 days there is nothing at risk.
                risk = {"streak": self.player["streak"], "done": streak["done"], "needed": streak["needed"]} \
                    if self.player["streak"] and streak["needed"] and not streak["met"] else {}
                self.add("evening", self.today, self.on(self.today, self.evening), len(open_quests), **risk)
        rows = {r["id"]: r for r in self.db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'daily'"
                                                     " AND remind_on = 1 AND deleted_from IS NULL", (self.uid,))}
        for q in self.quests:
            if q["id"] not in rows:
                continue
            for day in self.running:
                p = planned(rows[q["id"]], day)   # a rhythm changed from tomorrow on counts tomorrow
                if not (scheduled_on(p, day) or self.catches_up(q)) or (is_work(q) and work_ended(self.db, q, day)) \
                        or (day == self.today and q["done"]):
                    continue
                self.add("daily", day, self.clock(day, q["remind_time"]), 1, q, checkable=True)

    def catches_up(self, q):
        """A missed daily that came back and is still open: it stays every day until it is done, so it counts
        tomorrow too (its next regular date then stands for itself, see game.catch_up_of)."""
        return bool(q["catch_up_open"]) and not q["done"]

    def deadlines(self):
        """A to-do's or project's own reminder, remind_before hours before the evening hour of its
        deadline, and the same for each milestone of a project that still lacks tasks (as of today)."""
        for q in self.quests:
            if q["kind"] not in ("todo", "project") or q["done"] or q["remind_before"] is None:
                continue
            before = timedelta(hours=min(q["remind_before"], remind_before_max(self.db, q)))
            # A date changed today counts from tomorrow on: only a deadline that still counts tonight keeps the old one
            due = q["due"] if q["due"] and q["due"] <= self.today else (q["pending"] or {}).get("due", q["due"])
            if due:
                due = deadline_day(self.db, self.uid, due)   # no battle on a pause day: it moves on
                if due > self.today or due in self.running:
                    # a project is done by its tasks, only a to-do can be checked off right here
                    self.add("due", due, self.on(due, self.evening) - before, 1, q, checkable=q["kind"] == "todo")
            if q["kind"] != "project":
                continue
            for since, day, k, n in check_days(self.db, q):
                if k == n or day < self.today:   # the last check is the deadline itself, reminded above
                    continue
                missing = shortfall(self.db, q, since, self.today, k, n)
                if missing:
                    self.add("milestone", day, self.on(day, self.evening) - before, missing, q)

    def overdue(self):
        """A project past its deadline: after REMIND_OVERDUE_DAYS quiet days (no task done), then every
        REMIND_OVERDUE_DAYS days, in the morning. Not every day: the boss reminds daily already."""
        for q in self.quests:
            if q["kind"] != "project" or q["done"] or not q["due"] or q["tasks"]["done"] == q["tasks"]["total"]:
                continue
            done = [t["done_day"] for t in project_tasks(self.db, q["id"]) if t["done_day"]]
            last = max([q["deadline"], *done])
            for day in self.days:
                quiet = days_until(last, day)
                if day > q["deadline"] and quiet >= REMIND_OVERDUE_DAYS and quiet % REMIND_OVERDUE_DAYS == 0:
                    self.add("overdue", day, self.on(day, self.morning), 1, q)

    def week(self):
        """Weekly goal tight (only when every day left is needed) and the review of the week before, on a week's first morning."""
        for day in self.days:
            first, last = week_of(self.db, self.uid, day)
            # Asked here already, not only in add(): the app calls often, and the numbers are work for the database
            review = self.review(first) if day == first and self.settings.get("remind_review") else None
            if review:
                self.add("review", day, self.on(day, self.morning), 1, **review)
            if day != day_plus(last, -REMIND_WEEK_GOAL_DAYS):
                continue
            paused = self.db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND day BETWEEN ? AND ?",
                                     (self.uid, day, last)).fetchone()[0]
            for q in self.quests:
                if q["kind"] != "habit" or q["bad"] or q["goal_week"] == week_start(self.db, self.uid, day):
                    continue
                p = planned(self.db.execute("SELECT * FROM quests WHERE id = ?", (q["id"],)).fetchone(), day)
                if not p["week_goal"]:
                    continue
                missing = week_goal_missing(self.db, p, day)
                left = days_until(day, last) + 1 - paused - (1 if habit_taps(self.db, q["id"], day) else 0)
                if missing and missing >= left:
                    self.add("week_goal", day, self.on(day, REMIND_WEEK_GOAL_HOUR), 1, q)

    def review(self, first):
        """The numbers of the week before `first` (the first day of a week), None when nothing of it counts.
        All days are settled by then, whether their battle was fought or not. Planned for tomorrow, the last day
        still runs: it counts as it stands now, and the app asks again before it shows anything.
        Bosses count on the day they fell, like on the statistics page: one beaten in the last day's battle after
        the new week began belongs to the new week. rate_before = the week before that, None if the game
        did not run for all of it."""
        start, last = week_of(self.db, self.uid, day_plus(first, -1))
        before = week_of(self.db, self.uid, day_plus(start, -1))
        settled = settled_days(self.db, self.uid, before[0], last)
        if last in self.running:
            settled[last] = self.balance[2:4]   # it can only be today
        share = lambda a, b: rate([v for day, v in settled.items() if a <= day <= b])
        now = share(start, last)
        if now is None:
            return None
        began = self.db.execute("SELECT min(day) FROM days WHERE user_id = ?", (self.uid,)).fetchone()[0]
        # Dailies and to-dos ticked, a project's tasks too. Its "keep working on" daily ticks itself: not twice.
        quests = self.db.execute("SELECT (SELECT count(*) FROM completions c JOIN quests q ON q.id = c.quest_id"
                                 " WHERE q.user_id = ? AND q.project_id IS NULL AND c.day BETWEEN ? AND ?)"
                                 " + (SELECT count(*) FROM quests WHERE user_id = ? AND kind = 'todo' AND done_day BETWEEN ? AND ?)",
                                 (self.uid, start, last, self.uid, start, last)).fetchone()[0]
        fallen = [game_day(datetime.fromisoformat(r["time"]), self.change).isoformat() for r in self.db.execute(
            "SELECT time FROM events WHERE user_id = ? AND key = 'event.boss_defeated' AND time >= ?", (self.uid, start))]
        boss = self.db.execute("SELECT key, hp, hp_max FROM bosses WHERE user_id = ? AND status = 'active'"
                               " ORDER BY id DESC LIMIT 1", (self.uid,)).fetchone()
        return {"rate": now, "rate_before": share(*before) if began and began <= before[0] else None,
                "quests": quests, "bosses": sum(start <= day <= last for day in fallen),
                "streak": self.player["streak"], "boss": dict(boss) if boss else None}

    def morning_kinds(self):
        """In the morning: HP low, the lonely pet, and the overview of the day (quests, deadlines, battle waiting)."""
        b = open_battle(self.db, self.uid)
        pt = self.pet
        # Twice, then silence: whoever is really gone shall not be nagged. Not on a pause day (self.days has none).
        misses = [day_plus(pt["lonely_since"], n) for n in REMIND_LONELY_DAYS] if pt and pt["mood"] == "lonely" else []
        for day in self.days:
            at = self.on(day, self.morning)
            if day in misses:
                self.add("lonely", day, at, 1, name=pt["name"], species=pt["species"])
            if self.player["hp"] < REMIND_HP_LOW:
                self.add("hp", day, at, 1, hp=self.player["hp"], hp_max=HP_MAX)
            due = [q for q in self.quests if q["kind"] in ("todo", "project") and not q["done"] and due_of(q)
                   and due_of(q) <= day]
            dailies = [q for q in self.quests if q["kind"] == "daily" and (scheduled_on(q, day) or self.catches_up(q))
                       and not (day == self.today and q["done"])]
            battle = bool(b and b["deadline"] > at.isoformat()) or (day == self.tomorrow and self.today in self.running and not self.outage)
            if not (due or dailies or battle):
                continue   # nothing waits today: an empty overview would only be noise
            self.add("morning", day, at, len(due) + len(dailies),
                     deadlines=sum(1 for q in due if due_of(q) == day), battle=battle)

    def last_auto_battle(self):
        """The newest auto battle, for "battle result": the app remembers the event id it has shown.
        report = the battle's numbers (battle.battle_report), None for one from before v0.13."""
        e = self.db.execute("SELECT id, params FROM events WHERE user_id = ? AND key = 'event.auto_battle'"
                            " ORDER BY id DESC LIMIT 1", (self.uid,)).fetchone()
        if not e:
            return None
        day = json.loads(e["params"])["day"]
        b = self.db.execute("SELECT state FROM battles WHERE user_id = ? AND day = ?", (self.uid, day)).fetchone()
        if not b:   # its day was marked as an outage day since then (give_back.py)
            return None
        state = json.loads(b["state"])
        return {"event": e["id"], "day": day, "result": state.get("result"), "report": state.get("report"),
                "hp": self.player["hp"], "hp_max": HP_MAX}

    def sticky(self, most=STICKY_MAX):
        """The lasting notification "right now": what to do next today, in groups (see sticky_groups),
        at most `most` (the home screen widget has more room). count = everything open today, more = what
        didn't get a place.
        Once nothing is open, or the day is closed, "done" holds the day's numbers for the celebration."""
        b = open_battle(self.db, self.uid)
        battle = {"day": b["day"], "until": self.seconds(datetime.fromisoformat(b["deadline"]))} \
            if b and b["deadline"] > self.now.isoformat() else None
        # "until" = seconds to the day change: then it is a new day's list, so the app asks again.
        # "day" = the game day of this list: the app's window sends it when checking off, so a window
        # left open over the day change can't check off the new day's daily (the server refuses it).
        result = {"count": 0, "day": self.today, "until": self.seconds(self.on(self.tomorrow, self.change)), "items": [],
                  "more": 0, "next": None, "battle": battle, "done": None, "pause": False,
                  # Android 16's "live update" (status bar chip): the app can't read the account's prefs itself.
                  "promote": bool(self.settings.get("remind_promote"))}
        if self.today not in self.days:
            result["pause"] = True   # the app says "paused today" instead of "nothing open" (older apps ignore it)
            return result   # a pause day: nothing is due, nothing to celebrate
        if self.today in self.running:
            groups, later, count = self.open_groups
            result["items"] = fill_slots(groups, most)
            result["count"] = count
            result["more"] = count - len(result["items"])
            # The next timed daily after the window: "next: 21:15 …" when nothing is pressing.
            result["next"] = min(later, key=lambda e: e["in"], default=None)
        if not result["count"]:
            result["done"] = day_summary(self.db, self.uid, self.today, self.player, self.balance, closed=self.closed)
        return result

    def sticky_groups(self):
        """Today's open quests in the groups of STICKY_SLOTS, each sorted by rank:
        overdue = a daily whose time has passed ("since 14:00"), then to-dos and projects past their
        deadline (most days over first); time = dailies whose time comes within STICKY_AHEAD_HOURS
        (soonest first); due = to-dos and projects due today, and projects with a milestone today that
        still lacks tasks; anytime = dailies without a time. A daily's time counts even if it doesn't
        notify (remind_on): the time stands for itself, like on its card.
        Never: habits (never due), to-dos without a deadline, a project's tasks (the project stands for them).
        Returns the groups, the timed dailies after the window, and how many quests are open today."""
        groups = {g: [] for g in STICKY_SLOTS}
        later = []
        soon = self.now + timedelta(hours=STICKY_AHEAD_HOURS)
        is_open = {q["id"] for q in open_today(self.quests, self.today)}
        count = len(is_open)
        for q in self.quests:
            m = q.get("milestone")
            milestone = q["kind"] == "project" and not q["done"] and m and m["day"] == self.today and m["missing"]
            if q["id"] not in is_open:
                if not milestone:
                    continue
                count += 1   # due later, but today is a check day: it presses today too
            if q["kind"] == "todo" and q["project_id"]:
                continue
            e = {"id": q["id"], "title": q["title"], "kind": q["kind"], "weight": q["weight"], "in": None,
                 "days": None, "reason": None,
                 # what can be checked off right here: a daily (not a project's own, it ticks itself) or a to-do
                 "check": q["id"] if q["kind"] == "todo" or (q["kind"] == "daily" and not is_work(q)) else None}
            if self.wish and self.wish["id"] == q["id"]:
                e["wish"] = True   # the paw. Only on this one: "right now" asks without the hero, so it can't compare ids
            if q["catch_up_open"]:   # missed and still open: like a to-do past its date, whatever its time of day
                e["reason"], e["days"] = "catch_up", days_until(q["catch_up_open"]["since"], self.today)
                groups["overdue"].append(e)
            elif q["kind"] == "daily":
                if not q["remind_time"]:
                    groups["anytime"].append(e)
                    continue
                e["reason"], e["in"] = "time", self.seconds(self.clock(self.today, q["remind_time"]))
                if e["in"] <= 0:
                    groups["overdue"].append(e)   # "since 14:00"
                elif e["in"] <= self.seconds(soon):
                    groups["time"].append(e)
                else:
                    later.append(e)
            elif q["overdue"]:
                e["reason"], e["days"] = "deadline", days_until(due_of(q), self.today)
                groups["overdue"].append(e)
            else:
                e["reason"] = "deadline" if q["due_is_today"] else "milestone"
                groups["due"].append(e)
        groups["overdue"].sort(key=lambda e: (e["days"] is not None, e["in"] or 0, -(e["days"] or 0), -e["weight"]))
        groups["time"].sort(key=lambda e: e["in"])
        groups["due"].sort(key=lambda e: (-e["weight"], e["id"]))
        groups["anytime"].sort(key=lambda e: (-e["weight"], e["id"]))
        return groups, later, count


def fill_slots(groups, most=STICKY_MAX):
    """The "common pot": first every group takes up to its own places (STICKY_SLOTS), then the places
    left (up to `most` in all) go to the groups with entries left, by rank. So no place is lost, and a
    group with nothing in it simply disappears. Returns the entries in group order, each with its "group"."""
    taken = {g: groups[g][:n] for g, n in STICKY_SLOTS.items()}
    free = most - sum(map(len, taken.values()))
    for g in STICKY_SLOTS:
        extra = groups[g][len(taken[g]):][:max(0, free)]
        taken[g] += extra
        free -= len(extra)
    return [e | {"group": g} for g in STICKY_SLOTS for e in taken[g]]


def earned_today(db, uid, day):
    """XP and gold the quests of game day `day` brought, worked out again from what is stored, so it
    needs no column of its own: a tick pays pay(weight) (a project's own daily only its streak bonus,
    see sync_work), plus the streak bonus kept in completions; a good habit its first
    HABIT_REWARDED_TAPS taps, and its weekly goal bonus if today's tap reached the goal; a project
    finished today its bonus. Not the battle: it belongs to the day before."""
    xp = gold = 0

    def add(pair):
        nonlocal xp, gold
        xp, gold = xp + pair[0], gold + pair[1]

    for q in db.execute("SELECT q.*, c.bonus_xp, c.bonus_gold FROM completions c JOIN quests q ON q.id = c.quest_id"
                        " WHERE q.user_id = ? AND c.day = ?", (uid, day)):
        add((q["bonus_xp"], q["bonus_gold"]))
        if not is_work(q):
            add(pay(db, uid, day, q["weight"], CATCH_UP_PAY if catch_up_of(db, q, day) else 1.0))
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind IN ('todo', 'project') AND done_day = ?",
                        (uid, day)):
        add(pay(db, uid, day, q["weight"]) if q["kind"] == "todo" else project_bonus(db, uid, q, day))
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit' AND bad = 0", (uid,)):
        taps = habit_taps(db, q["id"], day)
        if not taps:
            continue
        for _ in range(min(taps, HABIT_REWARDED_TAPS)):
            add(pay(db, uid, day, q["weight"]))
        goal = q["week_goal"]
        # The goal-th day of the week got its first tap today (see week_goal_tap): today is the newest day.
        if goal and q["goal_week"] != week_start(db, uid, day) and tapped_days(db, q, day) == goal:
            add(pay(db, uid, day, q["weight"], goal * WEEK_GOAL_BONUS))
    return xp, gold


def streak_card(db, uid, day, p, balance, paused=False):
    """The profile streak on the running day, for the app's tile "streak" and the day's summary. days = as it stands
    now, done/needed = the quests that count for it (streak_status), met = this day counts, counted = `days` is
    final for this day. So "days, plus 1 if met and not counted" is always right, and the app knows no rule.
    The streak grows at the end of the day's battle (settle_profile_streak): fought early, right after "close
    day", it is in already. A win counts even below the share, dying never. On a pause day and on a new
    game's trial day there is no battle, so nothing is added. On an outage day neither, and nothing is asked: 0 of 0.
    Once the day is closed the battle's plan decides, not the day as it is now: a to-do can still be ticked then, but
    the streak doesn't see it any more. closed = that is so and the battle still waits: done/needed can't change any
    more, so nothing is "missing" that a tick could bring. Only a win still counts the day then.
    Closed with nothing due and nothing done: no battle, so no day for it."""
    battle = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
    fought = battle is not None and battle["status"] == "done"
    result = json.loads(battle["state"]).get("result") if fought else None
    outage = is_outage(db, uid, day)
    final = fought or paused or outage or p["trial_day"] == day
    status = streak_status((), ()) if outage else streak_status(*map(streak_quests, balance[:2]))
    if battle:
        status = read_plan(battle)["streak"] or status
    elif not final and p["settled_until"] >= day:
        status, final = streak_status((), ()), True
    return {"days": p["streak"], "done": status["done"], "needed": status["needed"],
            "met": result == "victory" or (status["met"] and result != "death"), "counted": final,
            "closed": battle is not None and not fought}


def day_summary(db, uid, day, p, balance, closed):
    """The numbers of the "all done" celebration (and of a day closed with quests left, then without
    celebration: closed=True). quests/of = what counts for the streak (dailies, to-dos), done and due.
    streak = the profile streak after this day. perfect = no boss attack tonight: only yes or no,
    how often the boss strikes stays secret (like in battle_view)."""
    attacks, hits = balance[:2]
    counted = streak_card(db, uid, day, p, balance)
    streak = counted["days"] + (1 if counted["met"] and not counted["counted"] else 0)
    xp, gold = earned_today(db, uid, day)
    taps = db.execute("SELECT coalesce(sum(t.taps), 0) FROM habit_taps t JOIN quests q ON q.id = t.quest_id"
                      " WHERE q.user_id = ? AND q.bad = 0 AND t.day = ?", (uid, day)).fetchone()[0]
    boss = db.execute("SELECT hp, hp_max FROM bosses WHERE user_id = ? AND status = 'active'"
                      " ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    done = len(streak_quests(hits))
    return {"quests": done, "of": len(streak_quests(attacks)) + done, "xp": xp, "gold": gold,
            "taps": taps, "streak": streak, "perfect": not attacks, "boss": dict(boss) if boss else None,
            "closed": closed}


def hero_card(db, uid, now, pt, wish):
    """For the app's home screen widget "hero": the hero's bars and the pet (pt, from pet_today), only to read.
    pet = None before the first win and until its egg is opened on the page (egg = there is one to open): age "baby",
    "grown" or "old" (it grows when the page shows it, never by itself), mood "lonely", "overjoyed" or None,
    until = its last overjoyed day, sad is true for a lonely pet too (older apps know only that), care in
    percent, birthday = today, food = how much it has in the bag, feed = can it be fed now: "now", or what is in
    the way: "fed" (it had something today), "care" (too low) or "lonely", feed_care = the care in percent it eats
    from (the number itself, so the app never has to know it), wish = today's wish as on the page (wish_view: the
    quest and whether it is done) or None. Gold may be below 0 (debt)."""
    p = player(db, uid)
    today = today_of(db, uid, now).isoformat()
    return {"level": p["level"], "xp": p["xp"], "xp_needed": xp_needed(p["level"]),
            "hp": p["hp"], "hp_max": HP_MAX, "gold": p["gold"], "egg": bool(pt and not pt["met"]),
            "pet": ({"species": pt["species"], "age": pt["age"], "name": pt["name"], "level": pt["level"],
                     "sad": pt["sad"], "mood": pt["mood"], "until": pt["until"],
                     "care": care_percent(db, uid, today), "food": food_left(db, uid), "feed": feed_state(db, uid, pt, today),
                     "feed_care": FEED_CARE,
                     "birthday": years_on(hatch_day(db, uid), today) > 0, "wish": wish} if pt and pt["met"] else None)}


def sort_name(title):
    """A title for sorting by name like the page does (localeCompare with sensitivity "base"): "Äpfel" comes with
    the A, not after the Z. NFKD takes a letter and its dots apart, then the dots are left out."""
    return "".join(c for c in unicodedata.normalize("NFKD", title.casefold()) if not unicodedata.combining(c))


def project_items(quests, today, view, links):
    """The open projects for the app's widget "project", in the order the quest page shows them (view = the
    list's saved order; its filter doesn't count: the player picks the project when placing the widget).
    The timeline comes from projects.timeline, so the app knows no rule. working = the newest task in progress.
    follows = the finished parts of its series before it, the newest first (links = series.series_links): a widget whose
    project is finished moves on to the part that names it."""
    items = [q for q in quests if q["kind"] == "project" and not q["done"]]
    # The page's rules (sortValue and viewList in static/quests.js): a project without the value comes last,
    # equal ones by weight, then age
    value = {"created": lambda q: q["id"], "title": lambda q: sort_name(q["title"]),
             "urgency": lambda q: (q["milestone"] or {}).get("day") or q["deadline"],
             "progress": lambda q: q["tasks"]["done"] / q["tasks"]["total"] if q["tasks"]["total"] else None,
             }.get(view.get("sort"), lambda q: q["weight"])
    down = view.get("sort", "weight") in SORT_DOWN
    items.sort(key=lambda q: (-q["weight"], q["id"]))
    known = sorted((q for q in items if value(q) is not None), key=value, reverse=down != bool(view.get("rev")))
    result = []
    for q in known + [q for q in items if value(q) is None]:
        line, chain = q["timeline"] or {}, chain_of(links, q["id"])
        working = max((t for t in quests if t["kind"] == "todo" and t["project_id"] == q["id"] and t["working"]
                       and not t["done"]), key=lambda t: (t["working"], t["id"]), default=None)
        result.append({"id": q["id"], "title": q["title"], "done": q["tasks"]["done"], "total": q["tasks"]["total"],
                       "start": line.get("start") or plan_start(q), "deadline": q["deadline"],
                       "days_left": days_until(today, q["deadline"]) if q["deadline"] else None,
                       "plan": line.get("plan"), "behind_days": line.get("behind_days", 0), "asked": line.get("asked", 0),
                       "checks": [{k: c.get(k, 0) for k in ("day", "result", "need", "missing")} for c in line.get("checks", [])],
                       "follows": [i for i in reversed(chain[:chain.index(q["id"])]) if links[0][i]["done_day"]],
                       "working": {"id": working["id"], "title": working["title"]} if working else None})
    return result


def reminders(db, uid, now, settings, home=False, hero=False, boss=False, habits=False, projects=False, streak=False):
    """The reminders of the next REMIND_AHEAD_HOURS for the Android app, which plans them on the phone.
    The server works out every time (day change, battle deadline and pause days per account), so the app
    knows no game rule. settings = the account's prefs: which kinds are on, and the hours.
    One entry per kind and time, with a count, titles and a few numbers in "info". "in" = seconds from
    now: the phone may be in another time zone than the account, and dev mode's time travel moves `now`,
    so a plain clock time would be wrong there. Besides the list: the newest auto battle ("battle result")
    and the open quests for the quiet lasting notification, each only if switched on.
    home = the app has a home screen widget "right now": its own longer list under "home", always (it
    is the player's choice to place it). Its own key, so older apps never see a notification switched off.
    hero = the app has a home screen widget "hero": the hero's values under "hero" (hero_card).
    boss = the app has a home screen widget "boss & encounter": today's boss under "boss" (boss_card).
    "badges": badges not shown yet (badge_news), for the notification "new badge", if switched on.
    "today": always the game day and the seconds to its change, so the app can end the day while offline
    (a tick it queues counts for the day it was made on, game.check_late).
    "goal": the reward the player saves for (shop.goal_view), None without one or with remind_goal off:
    the notification "enough gold" compares gold and cost.
    "encounter": always the random encounter waiting for an answer (encounter_card), None without one:
    the boss widget shows it whatever the switch says. "encounter_notify" = remind_encounter, whether the
    app may also notify about it (an older server sends none: the app takes that as on).
    "calendar": always what the calendar says about today (calendar_card).
    "paused": always, whether today is a pause day (planned or paused in the game today).
    "outage": always, whether today is an outage day (outage.py): no battle, but ticks and taps pay. "paused" is false then.
    "first_day": always, whether this is a new game's trial day: no battle and no boss before tomorrow.
    "phase": {"kind": "rest" | "boost", "until": last day} while Schonzeit/Schwungzeit runs today, else missing
    (an older server never sends it: the app reads missing as none).
    habits = the app has a home screen widget "habits": {"closed": today is closed (no taps), "items": every
    habit (habit_item)} under "habits", else missing (so the app knows an older server by it too).
    projects = the app has a home screen widget "project": the open projects under "projects" (project_items), else missing.
    streak = the app has a home screen tile "streak": the profile streak and today's share under "streak" (streak_card), else missing."""
    r = Reminders(db, uid, now, settings)
    r.battle()
    r.evening_and_dailies()
    r.deadlines()
    r.overdue()
    r.week()
    r.morning_kinds()
    running = phase_status(db, uid, r.today)["running"]
    phase = {"phase": {"kind": running["kind"], "until": running["until"]}} if running and running["start"] <= r.today else {}
    return {**phase, "today": {"day": r.today, "until": r.seconds(r.on(r.tomorrow, r.change))},
            "paused": r.today not in r.days,   # always: the app's "paused today" bar and the hero widget's tag
            "outage": r.outage,
            "first_day": r.player["trial_day"] == r.today,
            "reminders": sorted(r.found.values(), key=lambda e: (e["in"], e["kind"])),
            "last_auto_battle": r.last_auto_battle() if settings.get("remind_result") else None,
            "sticky": r.sticky() if settings.get("remind_sticky") else None,
            "home": r.sticky(STICKY_HOME_MAX) if home else None,
            "hero": hero_card(db, uid, now, r.pet, r.wish) if hero else None,
            "badges": badge_news(db, uid) if settings.get("remind_badge") else None,
            "goal": goal_view(db, uid, r.today) if settings.get("remind_goal") else None,
            "encounter": encounter_card(db, uid, r),
            "encounter_notify": bool(settings.get("remind_encounter")),
            "calendar": calendar_card(db, uid, r.today),
            "boss": boss_card(db, uid, r) if boss else None,
            **({"habits": {"closed": player(db, uid)["settled_until"] >= r.today,
                           "items": habit_items(db, uid, r.today)}} if habits else {}),
            **({"projects": project_items(r.quests, r.today, (settings.get("lists") or {}).get("project") or {}, series_links(db, uid))} if projects else {}),
            **({"streak": streak_card(db, uid, r.today, r.player, r.balance, r.today not in r.days)} if streak else {})}


def boss_card(db, uid, r):
    """Today's boss for the app's widget "boss & encounter", the same as on the page (boss_now: None after a win,
    until the next one comes, and on a new game's first day, see "first_day" in reminders). threatened_hits = the quests still open today that would attack
    in tonight's battle (day_balance), battle_until = seconds to that battle (the day change). On a pause
    or outage day, on a new game's trial day (no battle that night) and once today is closed ("close day") nothing
    threatens: 0 and None, like the page's boss card. paused = today is a pause day, so the widget can say
    so (a closed day looks the same otherwise). days_left = days until it flees, today included; still 1 on the
    morning after its last day, while that day's battle waits."""
    b = boss_now(db, uid, r.today, r.now)
    db.commit()
    if not b:
        return None
    paused = r.today not in r.days
    quiet = r.closed or paused or r.outage or r.player["trial_day"] == r.today
    return {"key": b["key"], "hp": b["hp"], "hp_max": b["hp_max"], "paused": paused,
            "days_left": max(1, days_until(r.today, b["end_day"]) + 1),
            "threatened_hits": 0 if quiet else len(r.balance[0]),
            "battle_until": None if quiet else r.seconds(r.on(r.tomorrow, r.change))}


def calendar_card(db, uid, today):
    """Today's calendar for the app: "moon" only on days it changes the game ("new", "full", else None),
    "events" = what is special today (a festival's key, "market", "resolution", "anniversary"; texts
    "festival.<key>" and "cal.<key>"), "season". The server decides what matters, the app only shows it."""
    c = calendar_view(db, uid, today)
    return {k: c[k] for k in ("day", "moon", "events", "season")}


def encounter_card(db, uid, r):
    """The waiting random encounter for the app: who (key, kind: its texts are "encounter.<key>") and
    "until" = seconds to the day change after which it moves on if nobody answers (pause days in
    between stop its clock, the app asks again anyway). The page answers it: /#go=encounter."""
    row = open_encounter(db, uid, r.today)
    if not row:
        return None
    leaves = day_plus(r.today, ENC_STAY_DAYS - row["waited"])   # the morning it moves on
    return {"id": row["id"], "key": row["key"], "kind": ENCOUNTERS[row["key"]]["kind"],
            "until": r.seconds(r.on(leaves, r.change))}
