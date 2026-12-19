"""The game rules of Kwesto.

Everything that is "game" lives here: checking off quests, XP and levels, the daily
settlement, boss battles, the pet, items. The web server (server.py) only calls
these functions.

Every function gets `db` (the database), `uid` (whose game: the account id) and
`now` (the current time) passed in. That way the tests (tests/test_game.py) can
simply use a different time, and every query only touches that account's rows.
Important: a query by id (quest, item, reward) always checks `user_id` too, otherwise
one player could use another player's items.

The server never sends finished sentences. Messages and errors are a key plus
values, e.g. {"key": "msg.level_up", "params": {"level": 3}}. The app looks the key
up in static/i18n.js and shows the text in the player's language.

The rules in words are in RULES.md.
"""
import itertools
import json
import math
import random
import unicodedata
from collections import Counter
from datetime import date, datetime, time, timedelta

import rhythm
from db import delete_game
from items import (ACHIEVEMENTS, BOSSES, DROP_TABLES, ITEMS, PETS, START_ITEMS,
                   STREAK_MILESTONES, achievement_step_ok)

# ---------------------------------------------------------------------------
# Tuning knobs: make the game easier or harder here.
# ---------------------------------------------------------------------------
DAY_CHANGE_HOUR = 4             # the game day ends at 4:00 at night (default, each account can pick its own …)
DAY_CHANGE_HOURS = range(0, 7)  # … between midnight and 6:00; later would leave too little time before the battle deadline
BATTLE_DEADLINE_HOUR = 12       # fight yourself until 12:00 the next day, otherwise auto battle (default, each account can pick …)
BATTLE_DEADLINE_HOURS = range(8, 24)   # … 8:00 to 23:00: always after the latest day change (6:00), always before the next battle
# Difficulty, chosen per account, valid from the next game day on (so nobody switches to "easy" before a bad day).
# damage: boss hits on the hero, pay: XP and gold. Easier means less pay, so "easy" is never simply the smart choice.
# heal: a day without misses heals HEAL_GOOD_DAY. item_loss: times DEATH_ITEM_LOSS_CHANCE when you die.
DIFFICULTIES = {
    "easy":     {"damage": 0.5, "pay": 0.75, "heal": True,  "item_loss": 1},
    "normal":   {"damage": 1.0, "pay": 1.0,  "heal": True,  "item_loss": 1},
    "hard":     {"damage": 1.5, "pay": 1.25, "heal": True,  "item_loss": 1},
    "hardcore": {"damage": 2.0, "pay": 1.5,  "heal": False, "item_loss": 2},   # a fully missed day kills
}
DIFFICULTY_DEFAULT = "normal"
HP_MAX = 100
DAMAGE_FULL_MISSED_DAY = 0.6    # a completely missed day costs 60 % HP
FATIGUE_MAX = 0.3               # at 0 HP you deal 30 % less damage
AUTO_BATTLE_HIT = 0.15          # the auto battle only hits with 15 %
DEATH_ITEM_LOSS_CHANCE = 0.3    # 30 % chance to lose an item when you die
WEAR_SHARE = 0.5                # armor loses half as much durability as you lose HP
HEAL_GOOD_DAY = 10              # a day without missed quests heals 10 HP
SAD_FACTOR = 0.2                # a sad pet only deals 20 % damage
PET_BITE_BASE = 5               # one full pet bite = (5 + 2.5 × pet level) × care
PET_BITE_PER_LEVEL = 2.5
PET_BITES_PER_BATTLE = 3        # the pet's budget: 3 full bites per battle, spread over the turns
XP_PER_WEIGHT = 10
GOLD_PER_WEIGHT = 4
BOSS_WIN_XP = 60
BOSS_WIN_GOLD = 40
PAUSE_MAX_DAYS_AHEAD = 30
CHECKLIST_MAX_ITEMS = 30        # a quest's checklist: at most 30 items …
CHECKLIST_TEXT_MAX = 80         # … of at most 80 characters
TITLE_MAX = 100                 # longest quest title (the form stops typing there too)
NOTE_MAX = 2000                 # longest note on a quest (links, details); line breaks count as one character
REWARD_TITLE_MAX = 60
REWARD_PRICE_MAX = 100_000
PET_NAME_MAX = 30
RHYTHM_MAX = 100                # a rhythm expression is short ("1-5 * *"); more is never needed
HEATMAP_WEEKS = 53              # statistics: the activity map shows the last 53 weeks (one year)
STATS_TOP_STREAKS = 5           # statistics: the quests with the longest streaks
ARCHIVE_SIZE = 15               # chronicle: archive entries per page ("load more" fetches the next ones)
ARCHIVE_SEARCH_MAX = 100        # longest search text for the archive (like the 🔍 search field)
PREVIEW_DAYS = 7                # week preview: the next 7 days from tomorrow on (today is in the quest list already)
REMIND_AHEAD_HOURS = 36         # reminders (Android app): the times of the next 36 hours; the app asks again every few hours
REMIND_BATTLE_BEFORE = 2        # "battle waiting": 2 hours before its deadline (earliest 6:00, the deadline is 8:00 at the earliest)
REMIND_RESULT_AFTER = 5         # "battle result": the app looks 5 minutes after the deadline (its request runs the auto battle)
REMIND_LATE_MINUTES = 15        # times up to 15 minutes ago stay in the answer: the app asks again when its alarm
                                # goes off (often a few minutes late) and shows a reminder only if it is still there
REMIND_EVENING_HOURS = (21, 18, 19, 20, 22, 23)   # "close the day?": the account picks the hour, the first is the default
REMIND_MORNING_HOURS = (8, 6, 7, 9, 10, 11)       # morning overview, HP low, project overdue: after every day change (6:00 at most)
REMIND_WEEK_GOAL_HOUR = 16      # "weekly goal tight": at 16:00 …
REMIND_WEEK_GOAL_DAYS = 2       # … 2 days before the week's last day, only if every day left is needed
REMIND_REVIEW_HOUR = 18         # week review: on the week's last day at 18:00
REMIND_HP_LOW = 30              # "HP low": in the morning below 30 of HP_MAX
REMIND_OVERDUE_DAYS = 3         # an overdue project: after 3 days without a done task, then every 3 days
REMIND_TIME_STEP = 15           # a daily's reminder time: in steps of 15 minutes (the phone is a few minutes off anyway)
REMIND_BEFORE_HOURS = (0, 1, 2, 4, 24, 48, 72, 168)   # a to-do's or project's reminder: hours before the evening hour
STICKY_AHEAD_HOURS = 3          # "right now" (lasting notification): dailies whose time comes within 3 hours
STICKY_SLOTS = {"overdue": 3, "time": 3, "due": 2, "anytime": 1}   # places per group, in order of rank
STICKY_MAX = 9                  # at most 9 entries: places a group leaves free go to the others by rank
STICKY_HOME_MAX = 20            # the home screen widget: as many as fit its size (scrolls), same groups and order
#                                 of its due day (0 = at that hour, 24 = the evening before, 168 = a week before)
LEADERBOARD_RATE_DAYS = 30      # leaderboard: completion rate over the last 30 days
BADGE_NEWS_MAX = 5              # new badges not shown yet: the newest 5 by name (toast, notification), the rest only counted
REVIEW_PERIODS = {"week": 7, "month": 30, "half_year": 182, "year": 365}   # statistics: look-backs in days
STATS_WEEKS = 52                # statistics: one bar per week for the last 52 weeks
STATS_WEEKDAY_MIN_DAYS = 3      # best weekday: only weekdays with at least 3 settled days take part
ID_MAX = 2**63 - 1              # biggest number SQLite can store; a bigger "id" cannot exist
DEV_GOLD = 100                  # dev mode: gold per click
TURNS_PERFECT_DAY = 0.1         # perfect day: 10 % of the quests as turns, rounded up
STREAK_MIN_SHARE = 0.35         # streak: a day counts with 35 % of the due quests done (by count, rounded up, at least 1)
QUEST_STREAK_BONUS = 0.05       # a daily's own streak: +5 % XP and gold per day …
QUEST_STREAK_BONUS_MAX = 0.5    # … up to +50 %
HABIT_REWARDED_TAPS = 3         # a good habit pays XP and gold for the first 3 taps a day (no farming)
HABIT_BAD_MAX_ATTACKS = 3       # a bad habit attacks once per tap in the evening battle, at most 3 times a day
WEEK_GOAL_MAX = 6               # a good habit's weekly goal: 1 to 6 days a week (every day = plan it as a daily)
WEEK_GOAL_MAX_ATTACKS = 3       # a missed weekly goal: one attack per missing day, at most 3
WEEK_GOAL_BONUS = 0.5           # goal reached: half a tap's XP and gold extra for every goal day
WEEK_LIMIT_MAX = 20             # a bad habit's weekly limit: 1 to 20 free taps a week, every tap above it attacks
WEEK_STARTS = (0, 6)            # weeks start on Monday (0) or Sunday (6), Python's weekday numbers
PROJECT_MAX_ATTACKS = 3         # a project's check day: one attack per missing task, at most 3; after the deadline 1 a day
PROJECT_MILESTONES_MAX = 12     # the time until the deadline in 1 to 12 equal parts; at part k, k/N of the tasks are due
PROJECT_DELETED_DAYS = 7        # a deleted task still counts for the goal of its section, but at most 7 days long
PROJECT_BONUS = 0.5             # finishing a project pays half of what all its tasks paid once more
PROJECT_EARLY_MAX = 0.5         # early boost: + the share of the time that was left, at most +50 %
PROJECT_LATE_PER_DAY = 5        # delay penalty: every overdue day -5 % on bonus and critical hit …
PROJECT_EXTEND = ((30, 5), (7, 10), (None, 25))   # … and moving the deadline later: more than 30 days left -5 %,
                                                  # more than 7 days -10 %, otherwise -25 % plus one attack
PROJECT_EXTEND_ATTACK_DAYS = 7  # (the "plus one attack" for the last 7 days: else free with the bonus at 0)
HOURGLASS_DAYS = 7              # an hourglass (found only) moves a deadline up to 7 days later without penalty or attack
CRIT_MIN_ACTIVE_DAYS = 3        # critical hit: only for projects worked on on at least 3 different days
ON_TIME_MIN_TASKS = 5           # on-time badges: only projects with 5 done tasks (and CRIT_MIN_ACTIVE_DAYS),
                                # so splitting work into many tiny projects earns nothing
BIG_PROJECT_MIN_ACTIVE_DAYS = 5 # "big project" badge: only projects worked on on 5 different days …
BIG_PROJECT_TASKS_PER_DAY = 5   # … and at most 5 tasks a day count, so splitting one evening's work earns nothing
WEEK_GOALS_MIN_GOAL = 3         # "week goal hero" badge: only weekly goals of 3 days or more (1 tap a week is too easy)
PERFECT_WEEK_MIN_DAYS = 5       # "perfect week": at least 5 days of the week had something due (pause/empty days are neutral)
CLOSE_CALL_HP = 5               # "close call" badge: hit in a battle and left with 1 to 5 HP
FULL_GEAR = ("weapon", "head", "body", "feet")   # "fully equipped": these slots (the pet's glasses don't count)
CRIT_BASE = 1.2                 # critical hit = highest damage of a turn × (1.2 …
CRIT_PER_WEIGHT = 0.02          # … + 0.02 per weight point of the done tasks …
CRIT_PER_DAY = 0.05             # … + 0.05 per active day), …
CRIT_MAX = 3.0                  # … at most × 3, also with the early boost
# Hint about the next boss attack (pet with x-ray glasses). Hit quality for hint level 3, 2, 1:
# A miss still gives level 1; a hit from this quality on one level more each (green, gold middle).
HINT_STEPS = (0.6, 0.9)
HINT_CANDIDATES = {1: 3, 2: 2, 3: 1}   # level -> how many quests are shown as possible attackers
HINT_CARDS = ("weight", "streak")       # level 1 shows the first card, level 2 both
HINT_CARE_MIN = 0.5                     # below 50 % care the pet sees one level worse (never below 1)
HINT_FIRST_QUALITY = 0.6                # before the first attack you haven't hit yet: counts as a green hit
HINT_SAD_FORGET = 0.7                   # a sad pet forgets the glasses 70 % of the time
# Battle animations: how strong your hit looks (1 graze, 2 in the zone, 3 gold middle).
# From 0.6 (edge of the zone) it is tier 2, only a perfect 1.0 is tier 3. The boss's tier is
# the stars of the missed quest (1–3): a heavy quest attacks wildly even if armor catches most of it.
HIT_TIERS = (0.6, 1.0)

rng = random.Random()           # seeded in the tests so everything is repeatable


class GameError(Exception):
    """An error the player should see (e.g. "not enough gold").
    `key` is looked up in static/i18n.js, `params` fill in the blanks."""

    def __init__(self, key, **params):
        super().__init__(key)
        self.key, self.params = key, params


def msg(key, **params):
    """A message for the app: key plus values, translated in the browser."""
    return {"key": key, "params": params}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def game_day(now, hour=DAY_CHANGE_HOUR):
    """Which game day is it? Before the day change (4:00 by default) it is still the previous day."""
    return (now - timedelta(hours=hour)).date()


def day_change_hour(db, uid):
    """The hour at which this account's game day ends (its own setting)."""
    row = db.execute("SELECT day_change_hour FROM accounts WHERE id = ?", (uid,)).fetchone()
    return row["day_change_hour"] if row else DAY_CHANGE_HOUR


def today_of(db, uid, now):
    """Today's game day for this account. Every rule asks this instead of game_day(now)."""
    return game_day(now, day_change_hour(db, uid))


def battle_deadline_hour(db, uid):
    """Until which hour of the next day this account fights itself (its own setting)."""
    row = db.execute("SELECT battle_deadline_hour FROM accounts WHERE id = ?", (uid,)).fetchone()
    return row["battle_deadline_hour"] if row else BATTLE_DEADLINE_HOUR


def set_battle_deadline(db, uid, hour):
    """Until when you can fight yourself. Every battle stores its own deadline when it is set up,
    so a new choice only counts from the next battle on (no stretching an open one)."""
    if type(hour) is not int or hour not in BATTLE_DEADLINE_HOURS:
        raise GameError("error.invalid_input")
    db.execute("UPDATE accounts SET battle_deadline_hour = ? WHERE id = ?", (hour, uid))
    db.commit()


def difficulty_on(db, uid, day):
    """The difficulty that counts on game day `day`. A change waits in difficulty_next
    until its day (difficulty_from) has come."""
    a = db.execute("SELECT difficulty, difficulty_next, difficulty_from FROM accounts WHERE id = ?", (uid,)).fetchone()
    if not a:
        return DIFFICULTY_DEFAULT
    if a["difficulty_next"] and day >= a["difficulty_from"]:
        return a["difficulty_next"]
    return a["difficulty"]


def set_difficulty(db, uid, now, level):
    """Picks a difficulty from tomorrow on. Picking today's difficulty again cancels a planned change."""
    if level not in DIFFICULTIES:
        raise GameError("error.invalid_input")
    today = today_of(db, uid, now).isoformat()
    current = difficulty_on(db, uid, today)   # a change planned for today or earlier is fixed now
    planned = (None, None) if level == current else (level, day_plus(today, 1))
    db.execute("UPDATE accounts SET difficulty = ?, difficulty_next = ?, difficulty_from = ? WHERE id = ?",
               (current, *planned, uid))
    db.commit()


def pay(db, uid, day, weight, share=1.0):
    """XP and gold for a quest of this weight on game day `day`, scaled by that day's difficulty.
    Taking a tick back happens on the same day, so it always takes back exactly this amount."""
    factor = share * DIFFICULTIES[difficulty_on(db, uid, day)]["pay"]
    return round(XP_PER_WEIGHT * weight * factor), round(GOLD_PER_WEIGHT * weight * factor)


def day_plus(day_text, days):
    return (date.fromisoformat(day_text) + timedelta(days=days)).isoformat()


# Weeks start on Monday or Sunday (⚙ Settings). A change only counts from the next week on, so the
# running week never changes. The account keeps a short list of "eras": [first day, start weekday].
# An era's first week runs from its first day to the day before the next start weekday that is at
# least two days later. Monday and Sunday weeks never fit together, so one bridge week is needed:
# Monday -> Sunday gives a bridge week of 6 days, Sunday -> Monday one of 8 days.
def week_eras(db, uid):
    row = db.execute("SELECT week_starts FROM accounts WHERE id = ?", (uid,)).fetchone()
    eras = json.loads(row["week_starts"]) if row and row["week_starts"] else []
    return [[date.min.isoformat(), 0]] + eras   # before any change: Monday (1 Jan of year 1 is a Monday)


def week_of(db, uid, day_text):
    """First and last day of the week `day_text` lies in, as text."""
    eras = week_eras(db, uid)
    i = [k for k, (first, _) in enumerate(eras) if first <= day_text][-1]
    first, start_day = date.fromisoformat(eras[i][0]), eras[i][1]
    two_later = first + timedelta(days=2)
    regular = two_later + timedelta(days=(start_day - two_later.weekday()) % 7)   # first normal week
    d = date.fromisoformat(day_text)
    if d < regular:   # the era's first week, maybe a bridge week
        start, end = first, regular - timedelta(days=1)
    else:
        start = d - timedelta(days=(d.weekday() - start_day) % 7)
        end = start + timedelta(days=6)
    if i + 1 < len(eras):   # the next era begins where a week ends; a week never crosses it
        end = min(end, date.fromisoformat(eras[i + 1][0]) - timedelta(days=1))
    return start.isoformat(), end.isoformat()


def week_start(db, uid, day_text):
    return week_of(db, uid, day_text)[0]


def next_week_start(db, uid, day_text):
    """The first day of the week after the one `day_text` lies in."""
    return day_plus(week_of(db, uid, day_text)[1], 1)


def week_start_day(db, uid, day_text):
    """The weekday weeks start on by the rule that counts on `day_text` (0 = Monday, 6 = Sunday)."""
    return [wd for first, wd in week_eras(db, uid) if first <= day_text][-1]


def set_week_start(db, uid, now, weekday):
    """Weeks start on Monday (0) or Sunday (6) from the next week on. It can change any time, even
    back: every change waits for the end of the running week, so the running week never changes."""
    if type(weekday) is not int or weekday not in WEEK_STARTS:   # bool is an int too, so no isinstance
        raise GameError("error.invalid_input")
    switch = next_week_start(db, uid, today_of(db, uid, now).isoformat())
    eras = [e for e in week_eras(db, uid) if e[0] < switch]   # a change planned before is replaced
    if eras[-1][1] != weekday:   # the same start day again just cancels a planned change
        eras.append([switch, weekday])
    db.execute("UPDATE accounts SET week_starts = ? WHERE id = ?", (json.dumps(eras[1:]) if eras[1:] else None, uid))
    db.commit()


def week_start_view(db, uid, today):
    """For ⚙ Settings: the start day now, and a planned change with its first day (or None)."""
    first, planned = week_eras(db, uid)[-1]
    now = week_start_day(db, uid, today)
    return {"week_start": now, "week_start_next": planned if first > today else None,
            "week_start_from": first if first > today else None}


def xp_needed(level):
    """How much XP you need to get from this level to the next."""
    return 100 + 50 * (level - 1)


def base_damage(level):
    return 10 + 3 * (level - 1)


def event(db, uid, now, key, **params):
    """Writes an entry into the chronicle."""
    db.execute("INSERT INTO events (user_id, time, key, params) VALUES (?, ?, ?, ?)",
               (uid, now.isoformat(timespec="minutes"), key, json.dumps(params)))


def player(db, uid):
    return db.execute("SELECT * FROM player WHERE user_id = ?", (uid,)).fetchone()


def set_player(db, uid, **values):
    columns = ", ".join(f"{k} = ?" for k in values)
    db.execute(f"UPDATE player SET {columns} WHERE user_id = ?", [*values.values(), uid])


# The two lookups below always check the user_id, so no action can touch another account's
# quest or item just by guessing its number. One place for that check instead of a copy per action.
def own_quest(db, uid, quest_id, kind=None, error="error.quest_not_found"):
    """A quest of this account that is not deleted (and of the given kind), else GameError.
    Not an erased one either (purge_quest): editing it could bring a text back."""
    quest_id = clean_int(quest_id, 1, ID_MAX, error)
    q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ? AND deleted_from IS NULL AND purged IS NULL",
                   (quest_id, uid)).fetchone()
    if not q or (kind and q["kind"] != kind):
        raise GameError(error)
    return q


def own_item(db, uid, inventory_id):
    """An inventory entry of this account, else GameError."""
    inventory_id = clean_int(inventory_id, 1, ID_MAX, "error.item_not_found")
    row = db.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ?", (inventory_id, uid)).fetchone()
    if not row:
        raise GameError("error.item_not_found")
    return row


def pet(db, uid):
    return db.execute("SELECT * FROM pet WHERE user_id = ?", (uid,)).fetchone()


def pet_params(p):
    """Name and species of the pet for messages. Without its own name the app shows the species."""
    return {"pet_name": p["name"], "species": p["species"]}


def create_if_new(db, uid, now):
    """On the very first start: create the player and the starting equipment."""
    if player(db, uid):
        return
    yesterday = (today_of(db, uid, now) - timedelta(days=1)).isoformat()
    db.execute("INSERT INTO player (user_id, settled_until) VALUES (?, ?)", (uid, yesterday))
    for item, equipped in START_ITEMS:
        add_item(db, uid, now, item, equipped)
    event(db, uid, now, "event.welcome")
    db.commit()


# ---------------------------------------------------------------------------
# Equipment
# ---------------------------------------------------------------------------
def equipped(db, uid, item_type):
    rows = db.execute("SELECT * FROM inventory WHERE equipped = 1 AND user_id = ?", (uid,)).fetchall()
    return [r for r in rows if ITEMS[r["item"]]["type"] == item_type]


def weapon_bonus(db, uid):
    return sum(ITEMS[r["item"]].get("attack", 0) for r in equipped(db, uid, "weapon"))


def protection_percent(db, uid):
    """Protection of all equipped armor pieces that are not broken yet."""
    return sum(ITEMS[r["item"]]["protection"] for r in equipped(db, uid, "armor") if r["durability"] > 0)


def equip(db, uid, now, inventory_id):
    """Puts an item on, or takes it off if it is already equipped."""
    row = own_item(db, uid, inventory_id)
    item = ITEMS[row["item"]]
    joker = item.get("effect") == "joker"
    if item["type"] not in ("weapon", "armor", "pet_gear") and not joker:
        raise GameError("error.cannot_equip")
    if row["equipped"]:
        db.execute("UPDATE inventory SET equipped = 0 WHERE id = ?", (inventory_id,))
    elif joker:   # one joker at the ready is enough: it is used up when it saves the streak
        other = equipped_joker(db, uid)
        if other:
            db.execute("UPDATE inventory SET equipped = 0 WHERE id = ?", (other["id"],))
        db.execute("UPDATE inventory SET equipped = 1 WHERE id = ?", (inventory_id,))
    else:
        # Only one piece per slot (head, body, …) may be equipped.
        for other in db.execute("SELECT * FROM inventory WHERE equipped = 1 AND user_id = ?", (uid,)).fetchall():
            if ITEMS[other["item"]].get("slot") == item["slot"]:
                db.execute("UPDATE inventory SET equipped = 0 WHERE id = ?", (other["id"],))
        db.execute("UPDATE inventory SET equipped = 1 WHERE id = ?", (inventory_id,))
    db.commit()


# ---------------------------------------------------------------------------
# XP, levels, drops
# ---------------------------------------------------------------------------
def add_gold(db, uid, amount):
    """Gold earned (amount > 0) or taken back when a check is undone (< 0). Taking back may leave the
    hero in debt, below 0: if it stopped at 0, spending the gold first and unchecking afterwards would
    keep what was bought, and checking again would pay a second time. In debt the shop waits."""
    set_player(db, uid, gold=player(db, uid)["gold"] + amount)


def give_xp(db, uid, now, amount, messages):
    p = player(db, uid)
    xp, level, hp, best = p["xp"] + amount, p["level"], p["hp"], p["best_level"]
    if amount < 0:
        set_player(db, uid, xp=max(0, xp))   # unchecking a quest: XP is gone, but you never lose a level
        return
    while xp >= xp_needed(level):
        xp -= xp_needed(level)
        level += 1
        hp = HP_MAX
        messages.append(msg("msg.level_up", level=level))
        event(db, uid, now, "event.level_up", level=level)
        if level > best:   # drops only for a new highest level, otherwise dying and re-leveling would pay off
            best = level
            drop(db, uid, now, "level", messages)
    set_player(db, uid, xp=xp, level=level, hp=hp, best_level=best)

    pt = pet(db, uid)
    if pt:  # the pet learns along: half the XP
        pet_xp, pet_level = pt["xp"] + amount // 2, pt["level"]
        while pet_xp >= 100 * pet_level:
            pet_xp -= 100 * pet_level
            pet_level += 1
            messages.append(msg("msg.pet_level_up", level=pet_level, **pet_params(pt)))
        db.execute("UPDATE pet SET xp = ?, level = ? WHERE user_id = ?", (pet_xp, pet_level, uid))


def add_item(db, uid, now, key, equipped=False):
    """Every item comes into the inventory through here (start, drop, shop, dev mode),
    so the logbook never misses a first find."""
    db.execute("INSERT INTO inventory (user_id, item, equipped) VALUES (?, ?, ?)", (uid, key, int(equipped)))
    discover(db, uid, "item", key, today_of(db, uid, now).isoformat())


def discover(db, uid, kind, key, day):
    """Notes the first find for the logbook. OR IGNORE: a second find changes nothing."""
    db.execute("INSERT OR IGNORE INTO discoveries (user_id, kind, key, day) VALUES (?, ?, ?, ?)", (uid, kind, key, day))


def drop(db, uid, now, source, messages):
    """A random item, rarity according to DROP_TABLES[source]."""
    table = DROP_TABLES[source]
    rarity = rng.choices(list(table), weights=list(table.values()))[0]
    # An hourglass only moves a deadline: without an open project that has one it would be a dead find
    # (it cannot be sold), taking the place of a joker or half shield.
    deadline = db.execute("SELECT 1 FROM quests WHERE user_id = ? AND kind = 'project' AND due IS NOT NULL"
                          " AND done_day IS NULL AND deleted_from IS NULL LIMIT 1", (uid,)).fetchone()
    key = rng.choice([k for k, v in ITEMS.items() if v["rarity"] == rarity
                      and (deadline or v.get("effect") != "deadline")])
    add_item(db, uid, now, key)
    messages.append(msg("msg.found", item=key, rarity=rarity))
    event(db, uid, now, "event.found", item=key)


# ---------------------------------------------------------------------------
# Quests
# ---------------------------------------------------------------------------
# Small checks shared by add_quest and edit_quest, so both accept exactly the same values.
# ---------------------------------------------------------------------------
# Checking input from outside. Everything a person (or Home Assistant) types or sends
# passes one of these before it is stored. The browser checks too, but a request can be
# made without the browser, so only the server's check really counts.
# ---------------------------------------------------------------------------
KEEP_FORMAT = {"\u200c", "\u200d"}   # zero-width (non-)joiner: needed for emoji like 👨‍👩‍👧 and some scripts


def clean_text(value, max_len, missing="error.title_missing"):
    """A free text, cleaned up. missing=None allows an empty text (it returns "").
    - Only real text: a list or a number from a broken request gets a message, not a crash.
    - One Unicode form (NFC): "é" typed in two different ways becomes the same text.
    - Line breaks and tabs become one space, other invisible characters are removed.
      Among them the direction markers (U+202E turns text around on screen) and null bytes.
    - Too long is refused with a message instead of being cut without a word."""
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise GameError("error.invalid_input")
    value = " ".join(unicodedata.normalize("NFC", value).split())   # split() also splits at \n, \t …
    value = visible_only(value).strip()
    if not value and missing:
        raise GameError(missing)
    if len(value) > max_len:
        raise GameError("error.text_too_long", max=max_len)
    return value


def clean_int(value, smallest, largest, error):
    """A whole number within limits, else GameError(error).
    True/False are refused: in Python True counts as the number 1."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise GameError(error)
    try:
        number = int(value)
    except (ValueError, OverflowError):   # "abc", NaN, infinity
        raise GameError(error) from None
    if not smallest <= number <= largest:
        raise GameError(error)
    return number


def clean_title(title):
    return clean_text(title, TITLE_MAX)


def visible_only(text):
    """Removes invisible characters (see clean_text), but keeps the zero-width joiners."""
    return "".join(c for c in text if c in KEEP_FORMAT or unicodedata.category(c) not in ("Cc", "Cf", "Cs"))


def clean_note(note, max_len=NOTE_MAX):
    """A quest's note, written in Markdown (shown by static/markdown.js). Unlike clean_text it keeps
    line breaks and spaces: an indented line in a code block needs them. A tab becomes four spaces,
    spaces at a line's end go, more than one empty line in a row becomes one. Empty = None (no note).
    max_len is only raised by the import, which cuts instead (see backup.fit)."""
    if note is None:
        return None
    if not isinstance(note, str):
        raise GameError("error.invalid_input")
    lines = []
    for line in unicodedata.normalize("NFC", note).splitlines():
        line = visible_only(line.replace("\t", "    ")).rstrip()
        if line or (lines and lines[-1]):
            lines.append(line)
    text = "\n".join(lines).strip()
    if len(text) > max_len:
        raise GameError("error.text_too_long", max=max_len)
    return text or None


def clean_weight(weight):
    return clean_int(weight, 1, 3, "error.bad_weight")


def clean_rhythm(rhythm_expr, first):
    """`first` is the first day the rhythm counts (the start, or tomorrow for an edit).
    An interval's next date may be chosen within one step from there: moving it further would
    be a hidden pause ("every 3 days, from next summer on")."""
    rhythm_expr = clean_text(rhythm_expr, RHYTHM_MAX, missing=None) or "* * *"
    try:
        every = rhythm.check(rhythm_expr)
    except rhythm.RhythmError as e:
        raise GameError(e.key, **e.params) from None
    if every and every[1] > date.fromisoformat(first) + timedelta(days=every[0] - 1):
        raise GameError("rhythm.every_too_late", days=every[0] - 1)
    return rhythm_expr


def clean_remind_time(value):
    """A daily's reminder time, "HH:MM" on the account's clock in steps of REMIND_TIME_STEP. Empty = None."""
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":" or not (value[:2] + value[3:]).isdigit():
        raise GameError("error.bad_remind_time")
    hour, minute = int(value[:2]), int(value[3:])
    if hour > 23 or minute > 59 or minute % REMIND_TIME_STEP:
        raise GameError("error.bad_remind_time")
    return value


def clean_remind_before(value):
    """How many hours before the evening hour of its due day a to-do or project reminds: one of
    REMIND_BEFORE_HOURS. Empty = None (no reminder). One number in hours: a day is simply 24."""
    if value in (None, ""):
        return None
    if isinstance(value, bool) or value not in REMIND_BEFORE_HOURS:
        raise GameError("error.bad_remind_before")
    return value


REMIND_COLUMNS = ("remind_time", "remind_on", "remind_before")   # a quest's own reminder settings (see clean_reminder)


def clean_reminder(kind, project_id, wanted):
    """The reminder columns a quest of this kind may have, from `wanted` (keys remind_time, remind_on,
    remind_before; a missing key is off). Reminders change nothing in the game, so they need no waiting
    like the weight: only the Android app reads them. A daily rings at a time (remind_on is the switch,
    the time stays when it is off), a to-do or project before its due day. A project's task has no due
    day of its own (the project reminds for its milestones), a habit is tapped whenever: neither has one."""
    at = clean_remind_time(wanted.get("remind_time")) if kind == "daily" else None
    before = clean_remind_before(wanted.get("remind_before")) if kind in ("todo", "project") and not project_id else None
    return {"remind_time": at, "remind_on": int(bool(wanted.get("remind_on")) and at is not None),
            "remind_before": before}


def add_quest(db, uid, now, title, kind, weight=2, rhythm_expr="* * *", due=None, source="app", start=None,
              checklist=None, bad=False, habit_id=None, week_goal=None, project_id=None, milestones=None,
              work_of=None, note=None, reminder=None):
    """Creates a quest. Every quest can carry a `note` (see clean_note), even a habit's plan. Dailies get a rhythm (see rhythm.py) and a date from which
    they count and cause damage when missed. Habits are good or bad (`bad`) and are tapped, not checked.
    With `habit_id` the daily becomes the firm plan of that habit (see plan_parent).
    With `work_of` it becomes the "keep working on" daily of that project (see work_parent).
    A good habit can get a `week_goal`; it starts with the next week (see clean_week_goal).
    A project holds to-dos (`project_id` on the to-do) and has an optional deadline (`due`).
    `reminder` is a dict with the reminder columns (see clean_reminder), None = no reminder."""
    today = today_of(db, uid, now).isoformat()
    work_id = None
    if habit_id is not None:
        parent = plan_parent(db, uid, today, habit_id)
        kind, title, weight, checklist = "daily", parent["title"], parent["weight"], None
        habit_id = parent["id"]
    elif work_of is not None:   # stored like a task (project_id), but as a daily
        parent = work_parent(db, uid, today, work_of)
        kind, title, weight, checklist, project_id = "daily", parent["title"], parent["weight"], None, None
        work_id = parent["id"]
    title, note = clean_title(title), clean_note(note)
    if kind not in ("daily", "todo", "habit", "project"):
        raise GameError("error.bad_kind")
    project = None
    if project_id is not None:   # a task of a project: a plain to-do without its own due date (no double punishment)
        project = open_project(db, uid, today, project_id, finished_ok=True)
        kind, due = "todo", None
        # Finished today? Open it again before the task exists, so exactly the bonus that was paid goes back.
        update_project(db, uid, now, project["id"], [], adding=True)
    if kind == "project":
        checklist = None   # the project's tasks are its steps
        if due and due < today:
            raise GameError("error.due_in_past")
    weight = clean_weight(weight)
    if kind == "daily":
        start = start or today
        date.fromisoformat(start)   # checks the format
        if start < today:
            raise GameError("error.start_in_past")
        rhythm_expr = clean_rhythm(rhythm_expr, start)
        due = None
    else:
        rhythm_expr, start = "* * *", None
        if due and kind in ("todo", "project"):
            date.fromisoformat(due)
        else:
            due = None
    if kind == "habit":
        checklist = None   # a habit is one tap, a list of steps makes no sense there
    bad = kind == "habit" and bool(bad)
    goal = clean_week_goal(week_goal, bad) if kind == "habit" else None
    # The goal waits in `pending` like an edit: a week that has already begun never gets a goal.
    # A bad habit's limit too: free taps for a week that has already begun would be a way out of attacks.
    pending = json.dumps({"week_goal": goal, "week_from": next_week_start(db, uid, today)}) if goal else None
    remind = clean_reminder(kind, project_id, reminder or {})
    cur = db.execute(
        "INSERT INTO quests (user_id, title, kind, weight, rhythm, start_day, due, created_day, source, bad, habit_id,"
        " pending, project_id, first_due, milestones, note, remind_time, remind_on, remind_before, on_time)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (uid, title, kind, weight, rhythm_expr, start, due or None, today, source, int(bad), habit_id, pending,
         project["id"] if project else work_id, (due or None) if kind == "project" else None,
         min(clean_milestones(milestones), milestones_max(today, due)) if kind == "project" else 1, note,
         remind["remind_time"], remind["remind_on"], remind["remind_before"], 1 if kind == "project" else None))
    set_checklist(db, cur.lastrowid, checklist)
    db.commit()
    return cur.lastrowid


def clean_week_goal(goal, bad=False):
    """A good habit's weekly goal: 1 to WEEK_GOAL_MAX days. A bad habit's weekly limit (same column
    `week_goal`, it was always empty for bad habits): 1 to WEEK_LIMIT_MAX taps. None for none (empty or 0)."""
    if goal in (None, "", 0, "0"):
        return None
    if bad:
        return clean_int(goal, 1, WEEK_LIMIT_MAX, "error.bad_week_limit")
    return clean_int(goal, 1, WEEK_GOAL_MAX, "error.bad_week_goal")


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


def plan_parent(db, uid, today, habit_id):
    """A daily can be the firm plan of a good habit ("read on Mon, Wed, Fri"). Checking it is a tap
    on the habit, so nothing is counted twice. Only one plan per habit: otherwise one tap would
    fulfil two dailies and fill the battle budget twice. A plan deleted today still counts today,
    so a new one has to wait until tomorrow. Bad habits get no plan ("smoke on Mondays" makes no sense)."""
    p = own_quest(db, uid, habit_id, kind="habit", error="error.plan_parent")
    if p["bad"]:
        raise GameError("error.plan_parent")
    if db.execute("SELECT 1 FROM quests WHERE habit_id = ? AND (deleted_from IS NULL OR deleted_from > ?)",
                  (p["id"], today)).fetchone():
        raise GameError("error.plan_exists")
    return p


def work_parent(db, uid, today, project_id):
    """A daily "keep working on" a project ticks itself whenever a task or a checklist item of the
    project is ticked (see sync_work). Only one per project, for the same reason as a habit's plan:
    one tick would fulfil two dailies. A deleted one still counts today, so a new one waits until tomorrow."""
    p = open_project(db, uid, today, project_id)
    if db.execute("SELECT 1 FROM quests WHERE project_id = ? AND kind = 'daily'"
                  " AND (deleted_from IS NULL OR deleted_from > ?)", (p["id"], today)).fetchone():
        raise GameError("error.work_exists")
    return p


def is_work(q):
    """Is this the "keep working on" daily of a project? (A to-do with project_id is a task.)"""
    return q["kind"] == "daily" and q["project_id"] is not None


def with_parent(db, q):
    """A habit's plan has no title, weight or streak of its own: it shows and counts with its habit's.
    So renaming or reweighting the habit changes the plan too, and there is only one streak.
    A project's "keep working on" daily takes title and weight from its project, but keeps its own streak:
    a project has none."""
    if q["habit_id"]:
        h = db.execute("SELECT title, weight, streak, best_streak FROM quests WHERE id = ?", (q["habit_id"],))
    elif is_work(q):
        h = db.execute("SELECT title, weight FROM quests WHERE id = ?", (q["project_id"],))
    else:
        return q
    return {**dict(q), **dict(h.fetchone())}


def work_ended(db, q, day):
    """A "keep working on" daily ends with its project: from the day after the project was finished."""
    p = db.execute("SELECT done_day FROM quests WHERE id = ?", (q["project_id"],)).fetchone()
    return p["done_day"] is not None and p["done_day"] < day


def scheduled_on(quest, day):
    """Is the daily due on `day`? Only from its start date on, then according to its rhythm."""
    if (quest["start_day"] or quest["created_day"]) > day:
        return False
    return rhythm.matches(quest["rhythm"], date.fromisoformat(day))


def is_done(db, quest, day):
    if quest["kind"] in ("todo", "project"):
        return quest["done_day"] is not None
    if quest["habit_id"]:   # a habit's plan is done as soon as the habit was tapped that day, either way
        return habit_taps(db, quest["habit_id"], day) > 0
    return db.execute("SELECT 1 FROM completions WHERE quest_id = ? AND day = ?",
                      (quest["id"], day)).fetchone() is not None


def check_quest(db, uid, now, quest_id, done=None, day=None):
    """Checks a quest off or takes the check mark back. done=True/False forces a state
    (for Home Assistant and the app's notification button, so calling it twice does no harm).
    day = the game day the caller means (a notification's day): refused once that day is over,
    so an old notification can't check off today's daily."""
    today = today_of(db, uid, now).isoformat()
    if day is not None and day != today:
        raise GameError("error.day_over")
    q = own_quest(db, uid, quest_id)
    if q["kind"] == "habit":
        raise GameError("error.habit_tap")   # habits are tapped (tap_habit), not checked off
    if q["kind"] == "project":
        raise GameError("error.project_check")   # a project is done when all its tasks are
    if is_work(q):
        raise GameError("error.work_auto")   # it ticks itself with the project's tasks (sync_work)
    if q["project_id"]:
        open_project(db, uid, today, q["project_id"], finished_ok=True)   # a settled project is locked
    was = is_done(db, q, today)
    target = (not was) if done is None else bool(done)
    messages = []
    if target == was:
        return messages
    bonus_xp = bonus_gold = 0
    if q["kind"] == "daily":
        if player(db, uid)["settled_until"] >= today:
            raise GameError("error.day_closed", hour=day_change_hour(db, uid))
        if not scheduled_on(q, today):
            raise GameError("error.not_due_today")
        if q["habit_id"]:   # checking a habit's plan is one tap on the habit (its reward, its streak)
            return tap_habit(db, uid, now, q["habit_id"], undo=not target)
        if target:
            bonus_xp, bonus_gold = streak_bonus(db, uid, today, q)
            db.execute("INSERT INTO completions (quest_id, day, bonus_xp, bonus_gold) VALUES (?, ?, ?, ?)",
                       (q["id"], today, bonus_xp, bonus_gold))
        else:
            # Take back exactly the bonus that was given, even if the streak changed since.
            row = db.execute("SELECT * FROM completions WHERE quest_id = ? AND day = ?", (q["id"], today)).fetchone()
            bonus_xp, bonus_gold = row["bonus_xp"], row["bonus_gold"]
            db.execute("DELETE FROM completions WHERE quest_id = ? AND day = ?", (q["id"], today))
    else:
        db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (today if target else None, q["id"]))
    if target:   # done means the whole checklist is done. Taking it back leaves the items as they are.
        if q["kind"] == "daily":
            db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ?", (today, q["id"]))
        else:
            db.execute("UPDATE checklist SET done_day = ? WHERE quest_id = ? AND done_day IS NULL", (today, q["id"]))
    note_uncheck(db, uid, now, today, q["id"], target)

    sign = 1 if target else -1
    xp, gold = pay(db, uid, today, q["weight"])
    if target:   # base and streak bonus as two messages, so you see what the streak brings
        messages.append(msg("msg.quest_done", xp=xp, gold=gold))
        if bonus_xp or bonus_gold:
            messages.append(msg("msg.streak_bonus", xp=bonus_xp, gold=bonus_gold, days=q["streak"]))
    add_gold(db, uid, sign * (gold + bonus_gold))
    give_xp(db, uid, now, sign * (xp + bonus_xp), messages)
    if q["project_id"]:
        sync_work(db, uid, now, q["project_id"], messages)
        update_project(db, uid, now, q["project_id"], messages)
    db.commit()
    return messages


def sync_work(db, uid, now, project_id, messages):
    """The "keep working on" daily of a project is done on a day with any ticked task or checklist item
    of the project. The task pays its reward, the daily only its streak bonus (no double pay).
    It gets a real completion like any daily, so taking back a tick from an earlier day never changes
    a past day. Only while today is open: after "close day" the battle is set up already."""
    today = today_of(db, uid, now).isoformat()
    w = db.execute("SELECT * FROM quests WHERE project_id = ? AND kind = 'daily'"
                   " AND (deleted_from IS NULL OR deleted_from > ?)", (project_id, today)).fetchone()
    if not w or player(db, uid)["settled_until"] >= today or not scheduled_on(w, today):
        return
    worked = db.execute("SELECT 1 FROM quests t WHERE t.project_id = ? AND t.kind = 'todo' AND (t.done_day = ?"
                        " OR EXISTS (SELECT 1 FROM checklist c WHERE c.quest_id = t.id AND c.done_day = ?))",
                        (project_id, today, today)).fetchone() is not None
    if worked == is_done(db, w, today):
        return
    w = with_parent(db, w)
    if worked:
        bonus_xp, bonus_gold = streak_bonus(db, uid, today, w)
        db.execute("INSERT INTO completions (quest_id, day, bonus_xp, bonus_gold) VALUES (?, ?, ?, ?)",
                   (w["id"], today, bonus_xp, bonus_gold))
        messages.append(msg("msg.work_done", title=w["title"], xp=bonus_xp, gold=bonus_gold))
    else:   # nothing left today: exactly the bonus that was given goes back
        row = db.execute("SELECT * FROM completions WHERE quest_id = ? AND day = ?", (w["id"], today)).fetchone()
        bonus_xp, bonus_gold = row["bonus_xp"], row["bonus_gold"]
        db.execute("DELETE FROM completions WHERE quest_id = ? AND day = ?", (w["id"], today))
    sign = 1 if worked else -1
    add_gold(db, uid, sign * bonus_gold)
    give_xp(db, uid, now, sign * bonus_xp, messages)


def habit_taps(db, quest_id, day):
    row = db.execute("SELECT taps FROM habit_taps WHERE quest_id = ? AND day = ?", (quest_id, day)).fetchone()
    return row["taps"] if row else 0


def tap_habit(db, uid, now, quest_id, undo=False):
    """Taps a habit once (+1 for today) or takes one tap back (undo).
    Good habit: XP and gold like checking off, but only for the first HABIT_REWARDED_TAPS taps a day.
    Bad habit: no reward; every tap is a boss attack tonight (day_balance), at most HABIT_BAD_MAX_ATTACKS.
    Like dailies, today's taps are locked once the day is closed, so you cannot undo them before the battle."""
    today = today_of(db, uid, now).isoformat()
    q = own_quest(db, uid, quest_id, kind="habit")
    if player(db, uid)["settled_until"] >= today:
        raise GameError("error.day_closed", hour=day_change_hour(db, uid))
    before = habit_taps(db, q["id"], today)
    if undo and before == 0:
        return []
    after = before - 1 if undo else before + 1
    db.execute("INSERT OR REPLACE INTO habit_taps (quest_id, day, taps) VALUES (?, ?, ?)", (q["id"], today, after))
    messages = []
    if q["bad"]:
        week = week_taps(db, q, today) if q["week_goal"] else 0   # counted once, used twice
        attacks = 0 if undo else bad_habit_attacks(db, q, today, week)
        if not undo and q["week_goal"] and not attacks:   # still within the weekly limit: a free tap
            messages.append(msg("msg.habit_free", left=q["week_goal"] - week, limit=q["week_goal"]))
        elif not undo:
            messages.append(msg("msg.habit_bad", attacks=attacks, max=HABIT_BAD_MAX_ATTACKS))
    else:
        tap = before if undo else after   # the tap that is added or taken back: was it a paid one?
        if tap <= HABIT_REWARDED_TAPS:
            xp, gold = pay(db, uid, today, q["weight"])
            sign = -1 if undo else 1
            if not undo:
                messages.append(msg("msg.quest_done", xp=xp, gold=gold))
            add_gold(db, uid, sign * gold)
            give_xp(db, uid, now, sign * xp, messages)
        elif not undo:
            messages.append(msg("msg.habit_no_reward", max=HABIT_REWARDED_TAPS))
        if before == 0 or after == 0:   # only the first tap of a day counts for the weekly goal
            week_goal_tap(db, uid, now, q, today, undo, messages)
    db.commit()
    return messages


def tapped_days(db, q, day):
    """On how many days of the week of `day` the habit `q` was tapped."""
    return db.execute("SELECT count(*) FROM habit_taps WHERE quest_id = ? AND day BETWEEN ? AND ? AND taps > 0",
                      (q["id"], *week_of(db, q["user_id"], day))).fetchone()[0]


def week_taps(db, q, day):
    """How often the habit `q` was tapped in the week of `day`, up to and including `day`.
    Taps on pause days do not count: there is no battle there, so they must not use up the free taps either."""
    return db.execute("SELECT coalesce(sum(taps), 0) FROM habit_taps WHERE quest_id = ? AND day BETWEEN ? AND ?"
                      " AND day NOT IN (SELECT day FROM pauses WHERE user_id = ?)",
                      (q["id"], week_start(db, q["user_id"], day), day, q["user_id"])).fetchone()[0]


def bad_habit_attacks(db, q, day, week=None):
    """A bad habit's attacks in the battle of `day`: one per tap, at most HABIT_BAD_MAX_ATTACKS.
    With a weekly limit (`week_goal` of a bad habit) the first taps of the week are free and only
    the taps of `day` above the limit attack: limit 3, taps 2 on Monday and 2 on Tuesday = 1 attack on Tuesday.
    `week` = week_taps(), if the caller has counted it already."""
    taps = habit_taps(db, q["id"], day)
    if q["week_goal"] and taps:
        week = week_taps(db, q, day) if week is None else week
        free_left = max(0, q["week_goal"] - (week - taps))   # what earlier days left over
        taps = max(0, taps - free_left)
    return min(taps, HABIT_BAD_MAX_ATTACKS)


def week_goal_tap(db, uid, now, q, today, undo, messages):
    """The weekly goal is reached the moment the goal-th day gets its first tap: bonus and +1 week
    for the habit's streak right away. Taking that tap back takes both back. The best streak is only
    raised when the week is settled (settle_week_goals), so taking a tap back never has to guess it."""
    goal = q["week_goal"]
    if not goal or q["goal_week"] == week_start(db, uid, today):   # no goal, or this week is settled already
        return
    days = tapped_days(db, q, today)
    if days != (goal if not undo else goal - 1):
        return   # not the tap that reaches (or leaves) the goal
    xp, gold = pay(db, uid, today, q["weight"], goal * WEEK_GOAL_BONUS)
    sign = -1 if undo else 1
    db.execute("UPDATE quests SET streak = MAX(0, streak + ?) WHERE id = ?", (sign, q["id"]))
    if not undo:
        messages.append(msg("msg.week_goal_reached", xp=xp, gold=gold, weeks=q["streak"] + 1))
    add_gold(db, uid, sign * gold)
    give_xp(db, uid, now, sign * xp, messages)


def streak_bonus(db, uid, day, q):
    """Extra XP and gold for a daily with a streak: +5 % per day, at most +50 %."""
    return pay(db, uid, day, q["weight"], min(q["streak"] * QUEST_STREAK_BONUS, QUEST_STREAK_BONUS_MAX))


def delete_quest(db, uid, now, quest_id):
    # A quest deleted today still counts today. Otherwise you could quickly delete
    # everything unfinished in the evening and escape the boss.
    today = today_of(db, uid, now)
    tomorrow = (today + timedelta(days=1)).isoformat()
    q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ?", (quest_id, uid)).fetchone()
    task = q and q["kind"] == "todo" and q["project_id"]   # not the "keep working on" daily: it may always go
    if task and q["deleted_from"] is None:
        # A finished project's bonus was counted from its tasks: they stay until it is open again.
        open_project(db, uid, today.isoformat(), q["project_id"])
    db.execute("UPDATE quests SET deleted_from = ? WHERE id = ? AND user_id = ? AND deleted_from IS NULL",
               (tomorrow, quest_id, uid))
    # A habit takes its plan along: a plan without its habit could never be done.
    # A project takes its tasks and its "keep working on" daily.
    db.execute("UPDATE quests SET deleted_from = ? WHERE (habit_id = ? OR project_id = ?) AND user_id = ?"
               " AND deleted_from IS NULL", (tomorrow, quest_id, quest_id, uid))
    messages = []
    if task:   # deleting the last open task: everything that is left is done
        update_project(db, uid, now, q["project_id"], messages)
    db.commit()
    return messages


def edit_quest(db, uid, now, quest_id, title, weight, rhythm_expr=None, due=None, checklist=None, week_goal=None,
               milestones=None, note=None, hourglass=False, reminder=None):
    """Changes a quest. The title changes right away (harmless: tonight's battle reads it anyway),
    and so does the note (it does nothing in the game). note=None keeps it, "" removes it.
    Weight, rhythm and due date only count from tomorrow on. The battle is set up from the
    quest's values at the day change, so changing them today could take the sting out of it:
    a lighter weight, a rhythm that skips today, an overdue to-do pushed into next week.
    They wait in `pending` until settle() reaches tomorrow. The kind (daily/to-do) stays,
    and so does a daily's streak. A habit's weekly goal (or a bad habit's limit) waits even longer, until
    the next week starts: lowering a goal or raising a limit on Saturday would take the sting out of the running week.
    week_goal=None keeps the goal, 0 removes it from the next week on.
    Reminders change right away (they do nothing in the game): `reminder` holds only the keys to change,
    a key left out keeps its value (an older app that knows nothing of them changes nothing)."""
    q = own_quest(db, uid, quest_id)
    if q["habit_id"] or is_work(q):   # title and weight come from the habit or project, only the rhythm is its own
        title, weight, checklist = q["title"], q["weight"], None
    wanted = {"weight": clean_weight(weight)}
    tomorrow = (today_of(db, uid, now) + timedelta(days=1)).isoformat()
    if q["kind"] == "daily":
        # A daily that starts later counts from its start: its next date may lie that far ahead
        wanted["rhythm"] = clean_rhythm(rhythm_expr, max(tomorrow, q["start_day"] or tomorrow))
        if rhythm.same_days(q["rhythm"], wanted["rhythm"]):   # the form sends an interval's next date as its anchor
            wanted["rhythm"] = q["rhythm"]
    elif q["kind"] == "todo" and not q["project_id"]:   # a habit has only its weight (good/bad stays, like the kind)
        if due:
            date.fromisoformat(due)   # checks the format
        wanted["due"] = due or None
    # Only what really differs is planned. Setting a value back cancels its plan.
    changes = {k: v for k, v in wanted.items() if q[k] != v}
    if changes:
        changes["from"] = tomorrow
    old = json.loads(q["pending"]) if q["pending"] else {}
    goal = old.get("week_goal", q["week_goal"]) if week_goal is None else clean_week_goal(week_goal, q["bad"])
    if q["kind"] == "habit" and goal != q["week_goal"]:   # a goal (good) or a limit (bad), both from next week on
        changes |= {"week_goal": goal, "week_from": next_week_start(db, uid, today_of(db, uid, now).isoformat())}
    note = q["note"] if note is None else clean_note(note)
    remind = clean_reminder(q["kind"], q["project_id"] if q["kind"] == "todo" else None,
                            {k: q[k] for k in REMIND_COLUMNS} | (reminder or {}))
    db.execute("UPDATE quests SET title = ?, pending = ?, note = ?, remind_time = ?, remind_on = ?, remind_before = ?"
               " WHERE id = ?", (clean_title(title), json.dumps(changes) if changes else None, note,
                                 remind["remind_time"], remind["remind_on"], remind["remind_before"], q["id"]))
    if q["kind"] == "project":
        set_deadline(db, uid, now, q, due or None, milestones, hourglass)
    else:   # The checklist changes right away: it is only a help, the battle only looks at the quest itself.
        set_checklist(db, q["id"], checklist)
    db.commit()


def check_move(db, uid, now, quest_id, project_id):
    """Everything that can stop move_quest, checked before anything is saved. The edit form saves its
    changes and moves in one go: a move that fails afterwards would leave the edit half done.
    Returns (quest, target project id or None)."""
    q = own_quest(db, uid, quest_id, kind="todo")
    target = None if project_id in (None, "", 0) else clean_int(project_id, 1, ID_MAX, "error.project_not_found")
    if target != q["project_id"]:
        if q["done_day"]:
            raise GameError("error.move_done")
        if target is not None:   # the same check add_quest makes for a new task
            open_project(db, uid, today_of(db, uid, now).isoformat(), target, finished_ok=True)
    return q, target


def move_quest(db, uid, now, quest_id, project_id):
    """Moves an open to-do into a project, a task into another project, or out of it (project_id=None).
    It is a copy plus deleting the original, so every rule of deleting holds on its own: the original
    still counts today (an overdue to-do still attacks tonight) and in its old project's section for up
    to PROJECT_DELETED_DAYS (moving a task out never escapes a milestone). Only open ones: a project's
    bonus and critical hit are counted from its done tasks. A task has no deadline of its own (the project
    sets the pace), so a due date is dropped. Planned changes (`pending`) come along and keep their date:
    moving must not make a heavier weight count earlier. Returns (new id, messages)."""
    q, target = check_move(db, uid, now, quest_id, project_id)
    if target == q["project_id"]:
        return q["id"], []
    pending = json.loads(q["pending"]) if q["pending"] else {}
    pending.pop("due", None)
    new_id = add_quest(db, uid, now, q["title"], "todo", q["weight"], project_id=target, source=q["source"],
                       note=q["note"])
    db.execute("UPDATE quests SET pending = ? WHERE id = ?",
               (json.dumps(pending) if set(pending) - {"from"} else None, new_id))
    # Ticks from today stay behind: in sync_work one tick must not keep two projects' dailies going.
    today = today_of(db, uid, now).isoformat()
    db.execute("INSERT INTO checklist (quest_id, text, position, done_day) SELECT ?, text, position,"
               " CASE WHEN done_day < ? THEN done_day END FROM checklist WHERE quest_id = ?", (new_id, today, q["id"]))
    messages = delete_quest(db, uid, now, q["id"])
    return new_id, messages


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


def deadline_factor(p, day):
    """Early boost minus delay penalty: 1.2 = finished early (+20 %), 0.85 = 15 % penalty. Never below 0.
    The boost grows with the share of the time that was still left (20 % left = +20 %), measured
    against the earliest deadline (extending brings nothing). Only for a deadline set from the start:
    a far deadline added to an almost finished project would be a free boost."""
    boost = 0.0
    if p["due"] and p["first_due"]:
        total, left = days_until(p["created_day"], p["first_due"]), days_until(day, p["first_due"])
        if total > 0 and left > 0:
            boost = min(PROJECT_EARLY_MAX, left / total)
    return max(0.0, 1 + boost - p["late"] / 100)


def project_bonus(db, uid, p, day):
    """The bonus for finishing: PROJECT_BONUS of what all tasks paid, times the deadline factor."""
    weight = sum(t["weight"] for t in project_tasks(db, p["id"]))
    return pay(db, uid, day, weight, PROJECT_BONUS * deadline_factor(p, day))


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
    return round(min(CRIT_MAX, size * deadline_factor(p, p["done_day"])), 2)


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
    else:   # opened again on the same day: the chronicle must not keep a finish that isn't one any more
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


def note_milestones(db, uid, day, now):
    """At the day change: a check day of an open project goes into the chronicle. Met only when at
    least one task was due (a goal of 0 is no achievement), missed with the number of missing tasks.
    The deadline itself can only be missed (finished = no check any more); the days after it are
    not noted, one entry a day would flood the chronicle. A project deleted today is settled
    pro rata (see project_attacks), that is no milestone: no entry."""
    for p in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project' AND due IS NOT NULL"
                        " AND deleted_from IS NULL AND created_day <= ? AND (done_day IS NULL OR done_day > ?)",
                        (uid, day, day)).fetchall():
        check = next((c for c in check_days(db, p) if c[1] == day), None)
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
    if due and not p["due"]:
        start = today   # a new deadline: its milestones count from today
    db.execute("UPDATE quests SET due = ?, late = ?, extended_day = ?, first_due = ?, milestones = ?, plan_start = ?"
               " WHERE id = ?", (due, late, extended, first, milestones, start, p["id"]))


# ---------------------------------------------------------------------------
# Checklists: small steps inside a quest. No XP of their own (otherwise many tiny
# items would pay), but ticking the last one completes the quest.
# ---------------------------------------------------------------------------
def item_done(quest, done_day, today):
    """Dailies start every day with a fresh list, to-dos keep their ticks."""
    return done_day == today if quest["kind"] == "daily" else done_day is not None


def checklist_rows(db, quest_id):
    return db.execute("SELECT * FROM checklist WHERE quest_id = ? ORDER BY position, id", (quest_id,)).fetchall()


def set_checklist(db, quest_id, items):
    """Saves the list from the form: [{"id": 4, "text": "…"}, {"text": "new item"}, …].
    Items with a known id keep their tick, new ones are added, missing ones deleted.
    items=None leaves the list alone (e.g. Home Assistant sends none)."""
    if items is None:
        return
    if not isinstance(items, list) or len(items) > CHECKLIST_MAX_ITEMS:
        raise GameError("error.checklist_too_long", max=CHECKLIST_MAX_ITEMS)
    existing = {r["id"] for r in checklist_rows(db, quest_id)}
    keep = set()
    for position, item in enumerate(items):
        text = clean_text(item.get("text"), CHECKLIST_TEXT_MAX, missing=None) if isinstance(item, dict) else ""
        if not text:
            continue   # empty lines in the form are simply skipped
        if item.get("id") in existing:   # only ids of this quest: nobody can change someone else's items
            db.execute("UPDATE checklist SET text = ?, position = ? WHERE id = ?", (text, position, item["id"]))
            keep.add(item["id"])
        else:
            db.execute("INSERT INTO checklist (quest_id, text, position) VALUES (?, ?, ?)", (quest_id, text, position))
    for item_id in existing - keep:
        db.execute("DELETE FROM checklist WHERE id = ?", (item_id,))


def check_item(db, uid, now, item_id):
    """Ticks an item or takes the tick back. The quest follows the list:
    last item ticked -> quest done, an item of a done quest taken back -> quest open again."""
    today = today_of(db, uid, now).isoformat()
    row = db.execute("SELECT c.id, c.done_day, c.quest_id FROM checklist c JOIN quests q ON q.id = c.quest_id"
                     " WHERE c.id = ? AND q.user_id = ? AND q.deleted_from IS NULL", (item_id, uid)).fetchone()
    if not row:
        raise GameError("error.quest_not_found")
    q = db.execute("SELECT * FROM quests WHERE id = ?", (row["quest_id"],)).fetchone()
    if q["kind"] == "daily":   # same locks as for ticking the daily itself
        if player(db, uid)["settled_until"] >= today:
            raise GameError("error.day_closed", hour=day_change_hour(db, uid))
        if not scheduled_on(q, today):
            raise GameError("error.not_due_today")
    was = item_done(q, row["done_day"], today)
    db.execute("UPDATE checklist SET done_day = ? WHERE id = ?", (None if was else today, row["id"]))
    all_done = all(item_done(q, r["done_day"], today) for r in checklist_rows(db, q["id"]))
    messages = []
    if all_done and not is_done(db, q, today):
        messages = check_quest(db, uid, now, q["id"], done=True)
    elif was and is_done(db, q, today):
        messages = check_quest(db, uid, now, q["id"], done=False)
    if q["project_id"]:   # one item of a project's task is work on the project too
        sync_work(db, uid, now, q["project_id"], messages)
    db.commit()
    return messages


def apply_pending(db, uid, day):
    """Takes over planned changes (see edit_quest) that count from `day` on."""
    for q in db.execute("SELECT id, pending, week_goal FROM quests WHERE user_id = ? AND pending IS NOT NULL",
                        (uid,)).fetchall():
        changes = json.loads(q["pending"])
        # Two dates: "from" for weight, rhythm and due date, "week_from" (a week start) for the weekly goal.
        start = {"week_goal": changes.pop("week_from", None)}
        general = changes.pop("from", None)
        ready = {k: v for k, v in changes.items() if start.get(k, general) <= day}
        if not ready:
            continue
        if "week_goal" in ready and (ready["week_goal"] is None) != (q["week_goal"] is None):
            # Days in a row and weeks in a row are different things: switching between them starts at 0.
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))
        for column, value in ready.items():   # the column names come from edit_quest, never from outside
            db.execute(f"UPDATE quests SET {column} = ? WHERE id = ?", (value, q["id"]))
        rest = {k: v for k, v in changes.items() if k not in ready}
        if rest:   # what still waits keeps its own date
            rest |= {"week_from": start["week_goal"]} if "week_goal" in rest else {}
            rest |= {"from": general} if set(rest) - {"week_goal", "week_from"} else {}
        db.execute("UPDATE quests SET pending = ? WHERE id = ?", (json.dumps(rest) if rest else None, q["id"]))


# ---------------------------------------------------------------------------
# Daily settlement
# ---------------------------------------------------------------------------
def settle(db, uid, now):
    """Prepares the battle for every past game day and starts expired auto battles.
    Runs on every request to the app. No scheduler is needed, so it does not matter
    if the server was off for a while (restart, update): missed days are caught up
    on the next request."""
    create_if_new(db, uid, now)
    today = today_of(db, uid, now)
    day = date.fromisoformat(player(db, uid)["settled_until"]) + timedelta(days=1)
    while day < today:
        apply_pending(db, uid, day.isoformat())   # changes planned for this day, before its battle is set up
        prepare_day(db, uid, day.isoformat(), now)
        set_player(db, uid, settled_until=day.isoformat())
        day += timedelta(days=1)
    apply_pending(db, uid, today.isoformat())
    db.commit()
    auto_battles(db, uid, now)


def close_day(db, uid, now):
    """Fight earlier in the evening: today is settled right away."""
    today = today_of(db, uid, now).isoformat()
    if player(db, uid)["settled_until"] >= today:
        raise GameError("error.already_closed")
    prepare_day(db, uid, today, now)
    set_player(db, uid, settled_until=today)
    db.commit()


def counts_on(quest, day):
    return quest["created_day"] <= day and (quest["deleted_from"] is None or quest["deleted_from"] > day)


def day_balance(db, uid, day):
    """What was due on `day` and what got done. Used for the settlement and for the
    streak status in the app (then for today, while it is still running).
    attacks = due but not done, hits = done; planned/done = sum of weights."""
    attacks, hits, planned, done = [], [], 0, 0
    rows = [with_parent(db, q) for q in db.execute("SELECT * FROM quests WHERE user_id = ?", (uid,)).fetchall()]
    # Habits with a plan for this day: the plan counts for them, so a tap fills the budget only once.
    planned_habits = {q["habit_id"] for q in rows if q["habit_id"] and counts_on(q, day) and scheduled_on(q, day)}
    # The same for projects: their "keep working on" daily is the hit of the first task done that day.
    worked = {q["project_id"] for q in rows if is_work(q) and counts_on(q, day) and scheduled_on(q, day)
              and is_done(db, q, day)}
    for q in rows:
        if not counts_on(q, day) or (is_work(q) and work_ended(db, q, day)):
            continue
        w = q["weight"]
        if q["kind"] == "habit":
            for _ in range(week_goal_attacks(db, q, day)):
                attacks.append(q)   # a missed weekly goal: one attack per missing day, like a missed quest
                planned += w
            taps = habit_taps(db, q["id"], day)
            if not taps:
                continue   # a habit is never due: not tapping costs nothing (apart from its weekly goal)
            if q["bad"]:
                for _ in range(bad_habit_attacks(db, q, day)):
                    attacks.append(q)   # every tap (above the weekly limit) one attack, like a missed quest of this weight
                    planned += w
            elif q["id"] not in planned_habits:
                hits.append(q)   # once a day, however often tapped. Like a to-do without a date:
                # it fills the budget but is not "planned", so it cannot water down tonight's attacks.
        elif q["kind"] == "daily":
            if not scheduled_on(q, day):
                continue
            if is_done(db, q, day):
                hits.append(q)
                planned, done = planned + w, done + w
            else:
                attacks.append(q)
                planned += w
        elif q["kind"] == "project":   # never a hit itself: its tasks are the hits
            for _ in range(project_attacks(db, q, day)):
                attacks.append(q)
                planned += w
        else:
            due = q["due"] is not None and q["due"] <= day
            if q["done_day"] == day:
                if q["project_id"] in worked:
                    worked.discard(q["project_id"])   # counted as the daily already
                else:
                    hits.append(q)
                if due:
                    planned, done = planned + w, done + w
            elif due and (q["done_day"] is None or q["done_day"] > day):
                attacks.append(q)   # overdue to-dos attack again every day
                planned += w
    return attacks, hits, planned, done


def week_check_day(db, q, day):
    """Is `day` the day the habit's week is settled? Normally its last day. If the days up to it
    are pause days (no battle there), the last day before them, so a paused week end is no escape.
    And the day the habit is deleted: deleting it counts the missing days, it is no escape either.
    For a bad habit with a weekly limit it is the day its week streak is settled."""
    if not q["week_goal"] or q["goal_week"] == week_start(db, q["user_id"], day):
        return False
    if q["deleted_from"] == day_plus(day, 1):
        return True
    last = week_of(db, q["user_id"], day)[1]
    later = date.fromisoformat(last) - date.fromisoformat(day)
    paused = db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND day > ? AND day <= ?",
                        (q["user_id"], day, last)).fetchone()[0]
    return paused == later.days


def week_goal_missing(db, q, day):
    """How many days the weekly goal still lacks. Pause days lower the goal: with 4 days of holiday
    only 3 days are left in the week, so a goal of 5 needs just 3. The same for the 6-day bridge week
    after a change of the week start (see week_of): a goal of 6 needs all 6 days there, not 7."""
    first, last = week_of(db, q["user_id"], day)
    paused = db.execute("SELECT count(*) FROM pauses WHERE user_id = ? AND day BETWEEN ? AND ?",
                        (q["user_id"], first, last)).fetchone()[0]
    length = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
    return max(0, min(q["week_goal"], length - paused) - tapped_days(db, q, day))


def week_goal_attacks(db, q, day):
    if q["bad"] or not week_check_day(db, q, day):   # a bad habit's limit attacks tap by tap, not at the week's end
        return 0
    return min(week_goal_missing(db, q, day), WEEK_GOAL_MAX_ATTACKS)


def settle_week_goals(db, uid, day):
    """At the settlement of a habit's week (see week_check_day): goal reached = the week stays in
    the streak (added when it was reached) and may raise the best streak. Only short because of pause
    days = the streak stays as it is, like pause days leave every streak alone. Missed = back to 0.
    A bad habit's limit: the week counts (+1) if it stayed within the limit, else the streak is back to 0.
    No bonus for that: a bad habit you never tap would pay every week for nothing."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit'", (uid,)).fetchall():
        if not counts_on(q, day) or not week_check_day(db, q, day):
            continue
        if q["bad"]:
            kept = week_taps(db, q, day) <= q["week_goal"]
            db.execute("UPDATE quests SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1)"
                       " WHERE id = ?" if kept else "UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))
        elif tapped_days(db, q, day) >= q["week_goal"]:
            db.execute("UPDATE quests SET best_streak = MAX(best_streak, streak) WHERE id = ?", (q["id"],))
        elif week_goal_missing(db, q, day):
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))
        db.execute("UPDATE quests SET goal_week = ? WHERE id = ?", (week_start(db, uid, day), q["id"]))


def streak_quests(quests):
    """What counts for the profile streak. Habits don't: one quick tap on "drank water" must not save it
    (and a missed weekly goal must not sink it). Nor do a project's attacks (missed check day, passed
    deadline): the boss punishes them already, and up to 3 at once, then one every day after the
    deadline, would make every following day's streak harder. A project's done tasks still count."""
    return [q for q in quests if q["kind"] not in ("habit", "project")]


def streak_status(attacks, hits):
    """Profile streak: how many quests are needed for the day to count, and how many are done.
    needed = 0 means nothing was due and nothing done: the day does not count either way.
    Callers pass only what counts for it (see streak_quests)."""
    due = len(attacks) + len(hits)
    # round(…, 6) first: 30 * 0.1 is 3.0000000000000004 in floating point and would round up to 4
    needed = max(1, math.ceil(round(due * STREAK_MIN_SHARE, 6))) if due else 0
    return {"done": len(hits), "needed": needed, "met": needed > 0 and len(hits) >= needed,
            "percent": round(STREAK_MIN_SHARE * 100)}   # for the app's hint, so the number lives only here


def equipped_joker(db, uid):
    rows = db.execute("SELECT * FROM inventory WHERE user_id = ? AND equipped = 1", (uid,)).fetchall()
    return next((r for r in rows if ITEMS[r["item"]].get("effect") == "joker"), None)


def settle_quest_streaks(db, attacks, hits):
    """At the day change: every daily's own streak, +1 if done, 0 if missed.
    Days a quest is not scheduled are not in attacks/hits, so they change nothing."""
    for q in hits:
        if q["kind"] == "daily" and not q["habit_id"]:   # a habit's plan has no streak, the habit has it
            db.execute("UPDATE quests SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1)"
                       " WHERE id = ?", (q["id"],))
    for q in attacks:
        if q["kind"] == "daily" and not q["habit_id"]:
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))


def settle_habit_streaks(db, uid, day):
    """At the day change: a habit's own streak. Good habit: +1 for a day it was tapped.
    Bad habit: +1 for a clean day without a tap. Otherwise back to 0.
    Every day counts (habits have no rhythm), except pause days: prepare_day stops before."""
    for q in db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'habit'", (uid,)).fetchall():
        if not counts_on(q, day) or q["week_goal"]:   # with a weekly goal the streak counts weeks
            continue
        kept = (habit_taps(db, q["id"], day) > 0) != bool(q["bad"])
        if kept:
            db.execute("UPDATE quests SET streak = streak + 1, best_streak = MAX(best_streak, streak + 1)"
                       " WHERE id = ?", (q["id"],))
        else:
            db.execute("UPDATE quests SET streak = 0 WHERE id = ?", (q["id"],))


def settle_profile_streak(db, uid, now, day, plan, result, messages):
    """At the end of the battle (not at the day change), because only then we know
    whether you died (streak gone anyway, so the joker stays) or beat the boss
    (counts like a fulfilled day, even below STREAK_MIN_SHARE)."""
    status = plan["streak"]
    if status is None or result == "death":   # death() already set the streak to 0
        return
    p = player(db, uid)
    if status["met"] or result == "victory":
        days = p["streak"] + 1
        set_player(db, uid, streak=days, best_streak=max(days, p["best_streak"]))
        note_ranked_best(db, uid, days, today_of(db, uid, now))   # only does something after a move
        extra = [msg("battle.streak", days=days)]
        if days in STREAK_MILESTONES:
            drop(db, uid, now, "streak", extra)
        messages.extend({"who": "info", "damage": 0, **m} for m in extra)
    elif status["needed"] and p["streak"] > 0:
        joker = equipped_joker(db, uid)
        if joker:   # an equipped joker saves the streak once, automatically
            db.execute("DELETE FROM inventory WHERE id = ?", (joker["id"],))
            event(db, uid, now, "event.joker_saved", days=p["streak"])
            messages.append(info("battle.joker_saved", days=p["streak"]))
        else:
            set_player(db, uid, streak=0)
            messages.append(info("battle.streak_broken", days=p["streak"]))
            event(db, uid, now, "event.streak_broken", days=p["streak"], day=day)   # day: for the "got up" badge


def prepare_day(db, uid, day, now):
    """Looks at what was done and missed on `day` and sets up the battle from it."""
    if db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ?", (uid, day)).fetchone():
        db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause) VALUES (?, ?, 0, 0, 1)", (uid, day))
        return

    attacks, hits, planned, done = day_balance(db, uid, day)
    db.execute("INSERT OR REPLACE INTO days (user_id, day, planned, done, pause) VALUES (?, ?, ?, ?, 0)",
               (uid, day, planned, done))
    settle_habit_streaks(db, uid, day)   # before the early return: a clean day without a battle counts too
    settle_week_goals(db, uid, day)
    settle_projects(db, uid, day)
    note_milestones(db, uid, day, now)
    check_achievements(db, uid, now, day)   # the day is fixed now: a tick taken back can't earn a badge any more
    if not attacks and not hits:
        return

    rng.shuffle(attacks)
    # The boss opens with the least important quest: lowest streak (0 first), then the lightest.
    # The pet's first prediction comes for free, so a heavy opening would make the jester too easy.
    if attacks:
        attacks.insert(0, attacks.pop(attacks.index(min(attacks, key=lambda q: (q["streak"], q["weight"])))))
    settle_quest_streaks(db, attacks, hits)
    # Turns: one before every boss attack. Without a miss, 10 % of the quests (rounded up).
    turns = len(attacks) or math.ceil((len(attacks) + len(hits)) * TURNS_PERFECT_DAY)
    plan = {
        "difficulty": difficulty_on(db, uid, day),   # the battle keeps the difficulty of its own day
        "planned": planned,
        "turns": turns,
        # Daily budget: sum of the weights of all completed quests. It is spread over the turns
        # so a bad day with many turns does not deal more damage to the boss than a good one.
        "budget": sum(q["weight"] for q in hits),
        # share: how much of a "fully missed day" this attack is worth.
        # That way a missed day always hurts the same, no matter how many quests you have.
        # quest_id and streak (before it was reset): so a later item can give a quest its streak back.
        "attacks": [{"title": q["title"], "weight": q["weight"], "share": q["weight"] / planned,
                     "quest_id": q["id"], "streak": q["streak"]} for q in attacks],
        "done": [q["title"] for q in hits],
        # Critical hits of finished projects: only on a day with hits, else the highest damage would be 0.
        "crits": project_crits(db, uid, day) if hits else [],
        "streak": streak_status(streak_quests(attacks), streak_quests(hits)),   # share reached? The profile streak is decided after the battle
    }
    state = {"attack_i": 0, "turn_i": 0, "shield": None, "blocked": 0,
             "was_hit": False, "log": [], "result": None}
    deadline = datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(battle_deadline_hour(db, uid)))
    db.execute("INSERT OR REPLACE INTO battles (user_id, day, status, deadline, plan, state) VALUES (?, ?, 'open', ?, ?, ?)",
               (uid, day, deadline.isoformat(), json.dumps(plan), json.dumps(state)))


# ---------------------------------------------------------------------------
# Boss and pet
# ---------------------------------------------------------------------------
def boss_hp_for(db, uid, level, day):
    """Boss HP so that it falls within a week at about 75 % completed quests.
    A habit's plan counts with its habit's weight (with_parent): its own stored one goes stale when the habit is
    reweighted. A "keep working on" daily is left out: in battle it only takes the place of a task's hit,
    so it adds no damage, and tasks are covered by the +1 for to-dos."""
    per_day = sum(with_parent(db, q)["weight"] * rhythm.frequency(q["rhythm"], date.fromisoformat(day))
                  for q in db.execute("SELECT * FROM quests WHERE kind = 'daily' AND project_id IS NULL"
                                      " AND deleted_from IS NULL AND user_id = ?", (uid,)))
    per_day = max(3, per_day + 1)   # +1 for to-dos
    return max(60, round(7 * per_day * (base_damage(level) + 2) * 0.55))


def active_boss(db, uid, day, now):
    """The boss you fight on game day `day`. Creates a new one if needed.
    `now` is passed in (not datetime.now()) so the dev mode's time travel works here too."""
    b = db.execute("SELECT * FROM bosses WHERE user_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                       (uid,)).fetchone()
    if b and b["end_day"] < day:
        db.execute("UPDATE bosses SET status = 'fled' WHERE id = ?", (b["id"],))
        event(db, uid, now, "event.boss_fled", boss=b["key"])
        b = None
    if not b:
        key = rng.choice(list(BOSSES))
        hp = boss_hp_for(db, uid, player(db, uid)["level"], day)
        db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (uid, key, BOSSES[key]["strength"], hp, hp, day, day_plus(day, 6)))
        discover(db, uid, "boss", key, day)
        b = db.execute("SELECT * FROM bosses WHERE user_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                       (uid,)).fetchone()
    return b


def boss_view(b):
    """What the app needs to show a boss."""
    return dict(b) | {"image": BOSSES[b["key"]]["image"]}


def care(db, uid, day):
    """The pet's care = completion rate of the 7 days before `day` (0 to 1)."""
    row = db.execute("SELECT SUM(done) AS done, SUM(planned) AS planned FROM days"
                     " WHERE user_id = ? AND day < ? AND day >= ? AND planned > 0",
                     (uid, day, day_plus(day, -7))).fetchone()
    if not row["planned"]:
        return 0.5
    return row["done"] / row["planned"]


def is_sad(p, day):
    return p["sad_until"] is not None and day <= p["sad_until"]


def pet_damage(db, uid, day, turns):
    """The pet's bite after one of your hits. Like your own damage it comes from a budget
    (3 full bites per battle) spread over the turns: more missed quests = more but smaller
    bites, so missing never brings more pet damage."""
    p = pet(db, uid)
    factor = max(0.1, care(db, uid, day))
    if is_sad(p, day):
        factor *= SAD_FACTOR
    bite = (PET_BITE_BASE + PET_BITE_PER_LEVEL * p["level"]) * factor
    return max(1, round(bite * PET_BITES_PER_BATTLE / max(1, turns)))


# ---------------------------------------------------------------------------
# Battle
# ---------------------------------------------------------------------------
def read_plan(battle):
    """Reads the stored plan. If the format ever changes, older battles get converted here."""
    plan = json.loads(battle["plan"])
    plan.setdefault("streak", None)   # battles from before this streak rule: no streak change
    plan.setdefault("difficulty", DIFFICULTY_DEFAULT)   # battles from before difficulties: normal
    plan.setdefault("crits", [])   # battles from before projects: no critical hits
    return plan


def max_damage(db, uid, level, plan):
    """Highest damage of one turn (slider exactly in the middle, full HP)."""
    if not plan["turns"]:
        return 0
    return (base_damage(level) + weapon_bonus(db, uid)) * plan["budget"] / plan["turns"]


def open_battle(db, uid):
    return db.execute("SELECT * FROM battles WHERE user_id = ? AND status = 'open' ORDER BY day LIMIT 1",
                      (uid,)).fetchone()


def fatigue(hp):
    """1.0 at full HP, 0.7 at 0 HP."""
    return 1 - FATIGUE_MAX * (1 - hp / HP_MAX)


def info(key, **params):
    """A message in the battle that is not a hit (found item, streak, …)."""
    return {"who": "info", "damage": 0, **msg(key, **params)}


def battle_turn(db, uid, now, action, quality=0.0, inventory_id=None):
    """One turn: you (attack, item or continue), then your pet, then the boss.
    `quality` comes from the slider: 1.0 = exactly in the middle, 0.15 = missed."""
    b = open_battle(db, uid)
    if not b:
        raise GameError("error.no_battle")
    plan, st = read_plan(b), json.loads(b["state"])
    messages = []
    day = b["day"]
    boss = active_boss(db, uid, day, now)

    boss_hp, hit = hero_turn(db, uid, now, day, plan, st, boss, action, quality, inventory_id, messages)
    db.execute("UPDATE bosses SET hp = ? WHERE id = ?", (max(0, boss_hp), boss["id"]))
    if boss_hp <= 0:
        boss_defeated(db, uid, now, boss, plan, messages)
        return end_battle(db, uid, now, b, plan, st, "victory", messages)

    if boss_turn(db, uid, now, plan, st, boss, messages):
        return end_battle(db, uid, now, b, plan, st, "death", messages)

    # A hint about the next attack only after your own hit. Rolled once and stored,
    # so reloading the page cannot roll a better one.
    st["hint"] = make_hint(db, uid, day, plan, st, hit)
    if st["hint"] and "level" in st["hint"]:   # a real prediction through the x-ray glasses
        give_badge(db, uid, now, "xray", messages)

    finished = st["attack_i"] >= len(plan["attacks"]) and st["turn_i"] >= plan["turns"]
    if finished:
        return end_battle(db, uid, now, b, plan, st, "normal", messages)
    st["log"] = (st["log"] + [msg(m["key"], **m["params"]) for m in messages])[-30:]
    db.execute("UPDATE battles SET state = ? WHERE user_id = ? AND day = ?", (json.dumps(st), uid, day))
    db.commit()
    return {"messages": messages, "over": False}


def hero_turn(db, uid, now, day, plan, st, boss, action, quality, inventory_id, messages):
    """Your half of the turn: attack (your pet bites along), use an item, or just go on.
    Returns the boss's HP afterwards and how well you hit (None when you did not attack)."""
    boss_hp, hit = boss["hp"], None
    turns_left = plan["turns"] - st["turn_i"]
    if action == "attack":
        if turns_left <= 0:
            raise GameError("error.no_turns_left")
        st["turn_i"] += 1
        p = player(db, uid)
        hit = min(1.0, max(0.0, float(quality)))
        damage = round(max_damage(db, uid, p["level"], plan) * hit * fatigue(p["hp"]))
        boss_hp -= damage
        key = "battle.you_hit" if plan["budget"] else "battle.no_strength"
        messages.append({"who": "you", "damage": damage, "quality": hit, "tier": hit_tier(hit),
                         **msg(key, damage=damage)})
        note_bullseye(db, uid, now, hit, messages)
        if not st.get("crits_done"):   # finished projects strike once, right after your first attack
            st["crits_done"] = True
            for c in plan["crits"]:
                damage = round(max_damage(db, uid, p["level"], plan) * c["factor"] * fatigue(p["hp"]))
                boss_hp -= damage
                messages.append({"who": "you", "damage": damage, "crit": True,
                                 **msg("battle.crit", project=c["title"], factor=c["factor"], damage=damage)})
                event(db, uid, now, "event.project_crit", title=c["title"], factor=c["factor"], damage=damage)
        if pet(db, uid) and boss_hp > 0:
            pd = pet_damage(db, uid, day, plan["turns"])
            boss_hp -= pd
            messages.append({"who": "pet", "damage": pd, **msg("battle.pet_bites", damage=pd, **pet_params(pet(db, uid)))})
    elif action == "item":
        m = use_item(db, uid, now, inventory_id, st, attacks_left=len(plan["attacks"]) - st["attack_i"])
        if turns_left > 0:
            st["turn_i"] += 1   # an item costs your turn
        messages.append({"who": "you", "damage": 0, **m})   # m["effect"] tells the browser which animation
    elif action == "continue":
        if turns_left > 0:
            raise GameError("error.turns_left")
    else:
        raise GameError("error.unknown_action")
    return boss_hp, hit


def hit_tier(quality):
    """How strong your hit looks in battle: 1 graze, 2 in the zone, 3 gold middle (HIT_TIERS)."""
    return 1 + sum(quality >= limit for limit in HIT_TIERS)


def note_bullseye(db, uid, now, hit, messages):
    """"Bullseye" (secret): gold middle hits in a row, across battles. Any weaker hit starts over
    (an auto battle's weak hits too). Counted over battles: inside one battle 5 hits need 5 turns,
    and only 5 missed quests give that many, which would reward missing."""
    row = player(db, uid)["gold_row"] + 1 if hit_tier(hit) == 3 else 0
    set_player(db, uid, gold_row=row)
    if row >= ACHIEVEMENTS["bullseye"][0]:
        give_badge(db, uid, now, "bullseye", messages)


def attack_tier(attack):
    """How wild a boss attack looks: the stars of the missed quest, 1–3."""
    return min(3, max(1, attack.get("weight", 2)))   # .get: in case an old stored plan lacks it


def boss_turn(db, uid, now, plan, st, boss, messages):
    """The boss's half: the next missed quest attacks, unless a shield catches it.
    Returns True when the hit was deadly."""
    if st["attack_i"] >= len(plan["attacks"]):
        return False   # no attacks left, only your own turns remain
    attack = plan["attacks"][st["attack_i"]]
    st["attack_i"] += 1
    hp = player(db, uid)["hp"]   # read now: a potion in your half may have healed you
    if st["shield"] in ("jester", "joker"):   # "joker": battles from before the joker became passive
        st["blocked"] += 1
        messages.append({"who": "boss", "damage": 0, "tier": attack_tier(attack), "guard": "block",
                         **msg(f"battle.{st['shield']}_blocks", boss=boss["key"], quest=attack["title"])})
        if st["shield"] == "jester":
            restore_streak(db, uid, now, attack, messages)
    else:
        damage = HP_MAX * DAMAGE_FULL_MISSED_DAY * attack["share"] * boss["strength"]
        damage *= DIFFICULTIES[plan["difficulty"]]["damage"]
        damage *= 1 - protection_percent(db, uid) / 100
        if st["shield"] == "half":
            damage /= 2
        damage = max(1, round(damage))
        hp -= damage
        st["was_hit"] = True
        messages.append({"who": "boss", "damage": damage, "tier": attack_tier(attack),
                         "guard": "half" if st["shield"] == "half" else None,
                         **msg("battle.boss_hits", boss=boss["key"], quest=attack["title"], damage=damage)})
        wear(db, uid, now, damage, messages)
    st["shield"] = None
    set_player(db, uid, hp=max(0, hp))
    return hp <= 0


def restore_streak(db, uid, now, attack, messages):
    """The jester gives the attacking quest its streak back from before the missed day.
    Days the quest was kept up since then count on top, so: current streak + old streak."""
    old = attack.get("streak", 0)   # battles from before quest streaks have no value: nothing to restore
    q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ?", (attack.get("quest_id"), uid)).fetchone()
    if q and q["habit_id"]:   # a habit's plan: its streak is the habit's
        q = db.execute("SELECT * FROM quests WHERE id = ?", (q["habit_id"],)).fetchone()
    if not old or not q:
        return
    days = q["streak"] + old
    db.execute("UPDATE quests SET streak = ?, best_streak = MAX(best_streak, ?) WHERE id = ?", (days, days, q["id"]))
    messages.append(info("battle.jester_restores", quest=attack["title"], days=days))
    event(db, uid, now, "event.jester_restored", quest=attack["title"], days=days)


def hint_level(db, uid, day, quality):
    """How clear the prediction is: 1 (three candidates) to 3 (the one attacker).
    Every hit counts, even a miss. Bad care blurs the pet's view by one level."""
    level = 1 + sum(quality >= step for step in HINT_STEPS)
    if care(db, uid, day) < HINT_CARE_MIN:
        level -= 1
    return max(1, level)


def make_hint(db, uid, day, plan, st, quality):
    """The pet's prediction which quest attacks next: candidates (the real one plus random
    other missed quests, shuffled) and hint cards with facts about the real one.
    None = no speech bubble at all (no pet, no glasses, no attack left).
    quality None = you used an item instead of hitting, so the pet watched you, not the boss."""
    pt = pet(db, uid)
    rest = plan["attacks"][st["attack_i"]:]
    if not pt or not equipped(db, uid, "pet_gear") or not rest:
        return None
    if quality is None:
        return {"reason": "item"}
    if is_sad(pt, day) and rng.random() < HINT_SAD_FORGET:
        return {"reason": "sad"}
    level = hint_level(db, uid, day, quality)
    nxt = rest[0]
    # A project or bad habit can attack several times: each title only once, otherwise a double would give it away.
    titles = list(dict.fromkeys(a["title"] for a in rest[1:] if a["title"] != nxt["title"]))
    candidates = [nxt["title"]] + rng.sample(titles, min(len(titles), HINT_CANDIDATES[level] - 1))
    rng.shuffle(candidates)
    cards = [] if len(candidates) == 1 else [{"kind": k, "value": nxt.get(k, 0)} for k in HINT_CARDS[:level]]
    return {"level": level, "candidates": candidates, "cards": cards}


def wear(db, uid, now, damage, messages):
    """A random equipped armor piece takes part of the hit."""
    pieces = [r for r in equipped(db, uid, "armor") if r["durability"] > 0]
    if not pieces:
        return
    piece = rng.choice(pieces)
    new = max(0, piece["durability"] - max(1, round(damage * WEAR_SHARE)))
    db.execute("UPDATE inventory SET durability = ? WHERE id = ?", (new, piece["id"]))
    if new == 0:
        messages.append(info("battle.broken", item=piece["item"]))
        event(db, uid, now, "event.broken", item=piece["item"])


def boss_defeated(db, uid, now, boss, plan, messages):
    db.execute("UPDATE bosses SET status = 'defeated', hp = 0 WHERE id = ?", (boss["id"],))
    factor = DIFFICULTIES[plan["difficulty"]]["pay"]
    xp, gold = round(BOSS_WIN_XP * factor), round(BOSS_WIN_GOLD * factor)
    found = [msg("battle.boss_defeated", boss=boss["key"], xp=xp, gold=gold)]
    event(db, uid, now, "event.boss_defeated", boss=boss["key"])
    set_player(db, uid, gold=player(db, uid)["gold"] + gold)
    give_xp(db, uid, now, xp, found)
    drop(db, uid, now, "boss", found)
    if not pet(db, uid):
        species = rng.choice(PETS)
        db.execute("INSERT INTO pet (user_id, species) VALUES (?, ?)", (uid, species))
        found.append(msg("battle.egg_hatched", species=species))
        event(db, uid, now, "event.pet_hatched", species=species)
    messages.extend({"who": "info", "damage": 0, **m} for m in found)


def death(db, uid, now, battle_day, plan, messages):
    p = player(db, uid)
    new_level = max(1, p["level"] - 1)
    lost = [msg("battle.you_died", level=new_level)]
    # Half the gold is lost. A debt (see add_gold) stays whole: dying must never pay off half of it.
    gold = p["gold"] // 2 if p["gold"] > 0 else p["gold"]
    set_player(db, uid, level=new_level, xp=0, gold=gold, streak=0, hp=HP_MAX,
               died_on=today_of(db, uid, now).isoformat())
    pt = pet(db, uid)
    if pt:
        days = 1 + round(3 * (1 - care(db, uid, battle_day)))   # 1 day with the best care, 4 with bad care
        db.execute("UPDATE pet SET sad_until = ? WHERE user_id = ?", (day_plus(battle_day, days), uid))
        lost.append(msg("battle.pet_sad", days=days, **pet_params(pt)))
    items = db.execute("SELECT * FROM inventory WHERE user_id = ?", (uid,)).fetchall()
    if items and rng.random() < DEATH_ITEM_LOSS_CHANCE * DIFFICULTIES[plan["difficulty"]]["item_loss"]:
        gone = rng.choice(items)
        db.execute("DELETE FROM inventory WHERE id = ?", (gone["id"],))
        lost.append(msg("battle.item_lost", item=gone["item"]))
    event(db, uid, now, "event.died")
    messages.extend({"who": "info", "damage": 0, **m} for m in lost)


def end_battle(db, uid, now, b, plan, st, result, messages):
    if result == "death":
        death(db, uid, now, b["day"], plan, messages)
    settle_profile_streak(db, uid, now, b["day"], plan, result, messages)
    if result != "death":
        battle_badges(db, uid, now, b["day"], plan, st, messages)   # before healing: "close call" looks at the HP left
        if not plan["attacks"] and DIFFICULTIES[plan["difficulty"]]["heal"]:   # hardcore never heals
            set_player(db, uid, hp=min(HP_MAX, player(db, uid)["hp"] + HEAL_GOOD_DAY))
            messages.append(info("battle.good_day", hp=HEAL_GOOD_DAY))
    check_achievements(db, uid, now, b["day"], messages)   # a boss beaten or the streak grown: shown in the battle
    st["result"] = result
    st["log"] = (st["log"] + [msg(m["key"], **m["params"]) for m in messages])[-30:]
    db.execute("UPDATE battles SET status = 'done', state = ? WHERE user_id = ? AND day = ?",
               (json.dumps(st), uid, b["day"]))
    event(db, uid, now, "event.battle_over", day=b["day"], result=result)
    db.commit()
    return {"messages": messages, "over": True, "result": result}


def battle_badges(db, uid, now, day, plan, st, messages):
    """Badges only the end of a survived battle knows about.
    Close call: hit in this battle and left with 1 to CLOSE_CALL_HP (already low before, but not hit, isn't close).
    Got up (secret): everything done on the day right after the streak broke."""
    if st.get("was_hit") and 1 <= player(db, uid)["hp"] <= CLOSE_CALL_HP:
        give_badge(db, uid, now, "close_call", messages)
    if plan["done"] and not plan["attacks"] and count_events(
            db, uid, "event.streak_broken", "json_extract(params, '$.day') = ?", day_plus(day, -1)):
        give_badge(db, uid, now, "got_up", messages)


def auto_battles(db, uid, now):
    """Battles whose deadline has passed run on their own with weak hits."""
    while True:
        b = open_battle(db, uid)
        if not b or now.isoformat() < b["deadline"]:
            return
        result = {"over": False}
        while not result["over"]:
            st, plan = json.loads(b["state"]), read_plan(b)
            action = "attack" if st["turn_i"] < plan["turns"] else "continue"
            result = battle_turn(db, uid, now, action, AUTO_BATTLE_HIT)
            b = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (uid, b["day"])).fetchone()
        event(db, uid, now, "event.auto_battle", day=b["day"])
        db.commit()


# ---------------------------------------------------------------------------
# Achievements (badges, no reward)
# ---------------------------------------------------------------------------
def achievement_counts(db, uid, day):
    """What each badge in ACHIEVEMENTS counts, up to the settled game day `day`. All of it comes from
    data the game keeps anyway, so a game from before this feature gets the badges it already earned
    at its next day change. Only the on-time badges need the new column on_time: they count from then on."""
    p = player(db, uid)
    finished = finished_projects(db, uid, day)   # read once: four badges look at them
    judged = on_time_list(db, finished)
    pt = pet(db, uid)
    hatched = pt or db.execute("SELECT 1 FROM events WHERE user_id = ? AND key = 'event.pet_hatched'",
                                         (uid,)).fetchone()
    bosses = db.execute("SELECT count(*) FROM bosses WHERE user_id = ? AND status = 'defeated'", (uid,)).fetchone()[0]
    return {
        "bosses": bosses,
        "streak": p["best_streak"],
        "level": p["best_level"],
        "on_time": sum(judged),
        "first_pet": 1 if hatched else 0,
        "first_project": len(finished),
        "on_time_row": longest_run(judged),
        "keep_going": db.execute("SELECT max(best_streak) FROM quests WHERE user_id = ? AND kind = 'daily'"
                                 " AND project_id IS NOT NULL", (uid,)).fetchone()[0] or 0,
        # Good habits only: a bad habit's limit counts weeks too, and one never tapped would earn it for nothing.
        "week_goals": db.execute("SELECT max(best_streak) FROM quests WHERE user_id = ? AND kind = 'habit'"
                                 " AND bad = 0 AND week_goal >= ?", (uid, WEEK_GOALS_MIN_GOAL)).fetchone()[0] or 0,
        "unbreakable": days_without_death(db, uid, p, day),
        "companion": pt["level"] if pt else 0,   # a pet can't be lost and its level never sinks
        "collector": len(found_items(db, uid)),
        "monsters": min(db.execute("SELECT count(*) FROM bosses WHERE user_id = ? AND key = ? AND status = 'defeated'",
                                   (uid, key)).fetchone()[0] for key in BOSSES),
        "big_project": max((big_project_tasks(db, p) for p in finished), default=0),
        "perfect_week": perfect_weeks(db, uid, day),
        "anniversary": full_years(first_day(db, uid), day),
        "first_win": bosses,
        "rewarded": count_events(db, uid, "event.reward_bought"),
        "namer": 1 if pt and pt["name"] else 0,
        "fully_equipped": 1 if set(FULL_GEAR) <= equipped_slots(db, uid) else 0,
        "saver": p["gold"],
        "comeback": p["streak"] if last_death(db, uid, p) else 0,   # death sets the streak to 0: all of it is after
        "identity_crisis": count_events(db, uid, "event.pet_renamed", "json_extract(params, '$.old') IS NOT NULL"),
        "regular": most_bought_reward(db, uid),
        "back_from_holiday": holiday_return(db, uid, day),
        "final_whistle": sum(1 for p in finished if p["done_day"] == p["due"] and big_enough(db, p)),
        "weekend_warrior": full_weekends(db, uid, day),
        "pet_birthday": full_years(hatch_day(db, uid), day),
        # Only quests of their own: a project's tasks would count twice (as tasks and as the project).
        "archivist": db.execute("SELECT count(*) FROM quests WHERE user_id = ? AND kind IN ('todo', 'project')"
                                " AND project_id IS NULL AND done_day <= ?", (uid, day)).fetchone()[0],
    }


def count_events(db, uid, key, where="1", *values):
    """How many chronicle entries of this kind there are. `where`: an extra condition, fixed SQL from
    this file only, with ? for `values` (never a value written into the SQL text)."""
    return db.execute(f"SELECT count(*) FROM events WHERE user_id = ? AND key = ? AND {where}",
                      (uid, key, *values)).fetchone()[0]


def most_bought_reward(db, uid):
    """How often the most bought own reward was bought. "The same" = the same title (the chronicle
    keeps titles, not ids)."""
    row = db.execute("SELECT count(*) FROM events WHERE user_id = ? AND key = 'event.reward_bought'"
                     " GROUP BY json_extract(params, '$.title') ORDER BY 1 DESC LIMIT 1", (uid,)).fetchone()
    return row[0] if row else 0


def equipped_slots(db, uid):
    """The slots something is worn in right now, e.g. {"weapon", "body"}."""
    rows = db.execute("SELECT item FROM inventory WHERE user_id = ? AND equipped = 1", (uid,)).fetchall()
    return {ITEMS[r["item"]].get("slot") for r in rows if r["item"] in ITEMS}


def hatch_day(db, uid):
    """The day the pet hatched (from the chronicle), or None."""
    row = db.execute("SELECT min(time) FROM events WHERE user_id = ? AND key = 'event.pet_hatched'", (uid,)).fetchone()
    return row[0][:10] if row[0] else None


def fulfilled(d):
    """A settled day (row of `days`) with something due, all of it done."""
    return not d["pause"] and 0 < d["planned"] <= d["done"]


def holiday_return(db, uid, day):
    """"Back from holiday": the longest run of pause days after which the first day with something due
    was fully done. Days with nothing due in between are neutral; a day not fully done ends the run."""
    best = run = 0
    for d in db.execute("SELECT * FROM days WHERE user_id = ? AND day <= ? ORDER BY day", (uid, day)).fetchall():
        if d["pause"]:
            run += 1
        elif d["planned"] > 0:
            if fulfilled(d):
                best = max(best, run)
            run = 0
    return best


def full_weekends(db, uid, day):
    """Weekends with Saturday and Sunday both fully done."""
    good = {d["day"] for d in db.execute("SELECT * FROM days WHERE user_id = ? AND day <= ?", (uid, day)) if fulfilled(d)}
    return sum(1 for d in good if date.fromisoformat(d).weekday() == 5 and day_plus(d, 1) in good)


def first_day(db, uid):
    """The first settled game day: the start of the game. It is in every backup, so it survives a move."""
    return db.execute("SELECT min(day) FROM days WHERE user_id = ?", (uid,)).fetchone()[0]


def full_years(start, day):
    """Whole years from `start` to `day` (texts YYYY-MM-DD); 0 without a start. A 29 February start
    has its anniversary on 1 March in other years: the tuple comparison handles that."""
    if not start:
        return 0
    a, b = date.fromisoformat(start), date.fromisoformat(day)
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def days_without_death(db, uid, p, day):
    """Settled game days since the last death, pause days left out (a pause protects you, so it must
    not count). Never died: every day counts."""
    since = last_death(db, uid, p) or ""
    return db.execute("SELECT count(*) FROM days WHERE user_id = ? AND pause = 0 AND day > ? AND day <= ?",
                      (uid, since, day)).fetchone()[0]


def last_death(db, uid, p):
    """The day of the last death, or None: died_on, for old games the last "died" chronicle entry."""
    if p["died_on"]:
        return p["died_on"]
    row = db.execute("SELECT max(time) FROM events WHERE user_id = ? AND key = 'event.died'", (uid,)).fetchone()
    return row[0][:10] if row[0] else None   # the real date of the entry: close enough for old games


def found_items(db, uid):
    """Items found as loot (drops), each kind once. The logbook doesn't tell finds from purchases, the
    chronicle does: "found" is written only by drop(). Start kit, shop and the dev tools don't count."""
    rows = db.execute("SELECT DISTINCT json_extract(params, '$.item') FROM events"
                      " WHERE user_id = ? AND key = 'event.found'", (uid,)).fetchall()
    return {r[0] for r in rows if r[0] in ITEMS}


def big_project_tasks(db, p):
    """Done tasks of a finished project for the "big project" badge: at least BIG_PROJECT_MIN_ACTIVE_DAYS
    active days, and per day at most BIG_PROJECT_TASKS_PER_DAY count (300 tasks need 60 working days)."""
    tasks = finished_tasks(db, p)
    if active_days(tasks) < BIG_PROJECT_MIN_ACTIVE_DAYS:
        return 0
    per_day = Counter(t["done_day"] for t in tasks)
    return sum(min(n, BIG_PROJECT_TASKS_PER_DAY) for n in per_day.values())


def perfect_weeks(db, uid, day):
    """Finished game weeks (the player's own week start) in which every day with something due was fully
    done. Pause days and days with nothing due are neutral, but at least PERFECT_WEEK_MIN_DAYS days must
    have had something due: an empty week is no achievement."""
    weeks = {}   # week start -> [days with something due, all of them done?]
    start = end = ""
    for d in db.execute("SELECT * FROM days WHERE user_id = ? AND day <= ? ORDER BY day", (uid, day)).fetchall():
        if d["pause"] or d["planned"] <= 0:
            continue
        if d["day"] > end:   # a new week: look it up only then (sorted days, years of them)
            start, end = week_of(db, uid, d["day"])
        if end > day:   # the week isn't over yet
            continue
        w = weeks.setdefault(start, [0, True])
        w[0] += 1
        w[1] = w[1] and d["done"] >= d["planned"]
    return sum(1 for n, perfect in weeks.values() if perfect and n >= PERFECT_WEEK_MIN_DAYS)


def finished_projects(db, uid, day):
    """Projects finished up to `day`, oldest first. One deleted later still counts: it was finished."""
    return db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'project' AND done_day <= ?"
                      " AND (deleted_from IS NULL OR deleted_from > done_day) ORDER BY done_day, id",
                      (uid, day)).fetchall()


def on_time_list(db, finished):
    """For every finished project (finished_projects) that counts for the on-time badges, oldest first: was it on time?
    Counts = has a deadline, was made after this feature (on_time not empty) and is big enough
    (ON_TIME_MIN_TASKS, CRIT_MIN_ACTIVE_DAYS). On time = no milestone missed, no delay penalty
    (overdue day or late extension), finished by the deadline. An hourglass move stays on time: it is a find."""
    judged = []
    for p in finished:
        if p["on_time"] is None or not p["due"] or not big_enough(db, p):
            continue
        judged.append(bool(p["on_time"]) and not p["late"] and p["done_day"] <= p["due"])
    return judged


def big_enough(db, p):
    """A finished project big enough for a deadline badge: ON_TIME_MIN_TASKS done tasks on at least
    CRIT_MIN_ACTIVE_DAYS days. Otherwise a one-task project due today would earn it in a minute."""
    tasks = finished_tasks(db, p)
    return len(tasks) >= ON_TIME_MIN_TASKS and active_days(tasks) >= CRIT_MIN_ACTIVE_DAYS


def longest_run(values):
    """The most True in a row: [True, True, False, True] -> 2."""
    best = run = 0
    for v in values:
        run = run + 1 if v else 0
        best = max(best, run)
    return best


def check_achievements(db, uid, now, day, messages=None):
    """Gives every badge whose count is reached and that the player doesn't have yet. Called at the
    day change and at the end of a battle, so it only sees settled days. A badge is never taken back."""
    have = {(r["key"], r["step"]) for r in db.execute("SELECT key, step FROM achievements WHERE user_id = ?", (uid,))}
    counts = achievement_counts(db, uid, day)
    for key, steps in ACHIEVEMENTS.items():
        n = counts.get(key, 0)   # missing: a badge given the moment it happens (give_badge), not counted here
        for step in steps or range(1, n + 1):   # None: every whole number up to the count (anniversary)
            if n >= step and (key, step) not in have:
                grant(db, uid, now, key, step, day, messages)


def grant(db, uid, now, key, step, day, messages=None):
    """Stores one badge and writes it into the chronicle (and the battle, if `messages` is given)."""
    db.execute("INSERT INTO achievements (user_id, key, step, day) VALUES (?, ?, ?, ?)", (uid, key, step, day))
    event(db, uid, now, "event.achievement", badge=key, step=step)   # not key=: event() has its own
    if messages is not None:
        messages.append(info("battle.achievement", badge=key, step=step))


def give_badge(db, uid, now, key, messages=None):
    """A single badge right when it happens (in battle, when saving a setting), if not had yet.
    For things no table remembers, so the day change could not find them later."""
    step = ACHIEVEMENTS[key][0]
    if not db.execute("SELECT 1 FROM achievements WHERE user_id = ? AND key = ? AND step = ?", (uid, key, step)).fetchone():
        grant(db, uid, now, key, step, today_of(db, uid, now).isoformat(), messages)


def achievement_tier(key, step):
    """The seal color of a badge: 0-5 = bronze, silver, gold, ruby, sapphire, amethyst, 6 = emerald
    (a single badge). Counted, not looked up: an older "all items" step from a backup is not in the
    list any more, but still lies above the steps before it."""
    steps = ACHIEVEMENTS[key]
    if steps is None:
        return min(step, 6) - 1   # anniversary: year n has color n, from year 6 on amethyst
    if len(steps) == 1:
        return 6
    return max(0, sum(s <= step for s in steps) - 1)


def achievement_list(db, uid):
    """The player's badges for the profile: one entry per badge with its highest step, and how many
    badges there are in all. Nothing about badges not earned yet, not even their names: finding
    them is the fun, so the profile only shows "12/35"."""
    best = {}
    for r in db.execute("SELECT key, step, day FROM achievements WHERE user_id = ? ORDER BY step", (uid,)):
        if achievement_step_ok(r["key"], r["step"]):
            best[r["key"]] = r   # ordered by step: the highest comes last
    earned = []
    for key, steps in ACHIEVEMENTS.items():   # always in the same order, like a collection book
        if key in best:
            step = best[key]["step"]
            following = [s for s in steps if s > step] if steps else [step + 1]
            earned.append({"key": key, "step": step, "day": best[key]["day"],
                           "tier": achievement_tier(key, step), "next": following[0] if following else None})
    return {"earned": earned, "total": len(ACHIEVEMENTS)}


def badge_news(db, uid):
    """Badges the player has not been shown yet, or None. The page shows them as toasts, the Android
    app as a notification (whoever comes first), then they say so (badges_seen). Needed because many
    badges come at the day change: in no battle, often while nobody looks.
    The marker player.badges_seen is a count of rows, oldest first: rows are never taken back (dev
    mode's reset deletes the player with them, so the marker starts at 0 again). Capped all the same."""
    rows = db.execute("SELECT key, step, day FROM achievements WHERE user_id = ? ORDER BY rowid", (uid,)).fetchall()
    seen = min(player(db, uid)["badges_seen"], len(rows))
    new = [r for r in rows[seen:] if achievement_step_ok(r["key"], r["step"])]
    if not new:
        return None
    return {"steps": len(rows), "count": len(new),   # steps: send it back to badges_seen
            "new": [{"key": r["key"], "step": r["step"], "day": r["day"], "tier": achievement_tier(r["key"], r["step"])}
                    for r in reversed(new[-BADGE_NEWS_MAX:])]}   # newest first


def badges_seen(db, uid, steps=None):
    """The player was shown the badges up to `steps` (badge_news' "steps"; None = all there are).
    Never more than there are: a badge earned meanwhile stays news."""
    have = db.execute("SELECT count(*) FROM achievements WHERE user_id = ?", (uid,)).fetchone()[0]
    seen = min(player(db, uid)["badges_seen"], have)
    if steps is None or type(steps) is not int:
        steps = have
    set_player(db, uid, badges_seen=max(seen, min(steps, have)))


def player_battle_turn(db, uid, now, action, quality=0.0, inventory_id=None):
    """A turn the player fights (an auto battle calls battle_turn directly). Badges it brings show in
    the battle itself, so they are no news afterwards. Only if nothing older is still waiting: that
    the page shows with the rest."""
    caught_up = badge_news(db, uid) is None
    result = battle_turn(db, uid, now, action, quality, inventory_id)
    if caught_up:
        badges_seen(db, uid)
    return result


def check_style(db, uid, now, own_css_on):
    """"Stylish": own CSS saved and switched on. Checked when the settings are saved, because a
    setting is no game day: waiting for the day change would feel broken."""
    if own_css_on:
        give_badge(db, uid, now, "stylish")
        db.commit()


# "Undecided" (secret) counts in memory only: uid -> (game day, quest id, unchecks so far). The badge
# brings nothing, so a restart that forgets the count does no harm, and the database needs nothing.
UNCHECKS = {}


def note_uncheck(db, uid, now, today, quest_id, done):
    """Counts how often one quest is unchecked on one day; checking it again after the 5th earns the badge."""
    day, qid, n = UNCHECKS.get(uid, (None, None, 0))
    if (day, qid) != (today, quest_id):
        n = 0
    if not done:
        UNCHECKS[uid] = (today, quest_id, n + 1)
    elif n >= ACHIEVEMENTS["undecided"][0]:
        give_badge(db, uid, now, "undecided")


# ---------------------------------------------------------------------------
# Using items, shop, pause
# ---------------------------------------------------------------------------
def use_item(db, uid, now, inventory_id, battle_state=None, attacks_left=0):
    """Uses a consumable. Half shield and jester only work in battle, the joker is equipped instead."""
    row = own_item(db, uid, inventory_id)
    item = ITEMS[row["item"]]
    if item["type"] != "consumable":
        raise GameError("error.cannot_use")
    effect = item["effect"]
    if effect == "heal":
        hp = min(HP_MAX, player(db, uid)["hp"] + item["value"])
        set_player(db, uid, hp=hp)
        result = msg("msg.healed", item=row["item"], hp=hp)
    elif effect == "repair":
        pieces = sorted(equipped(db, uid, "armor"), key=lambda r: r["durability"])
        if not pieces or pieces[0]["durability"] >= 100:
            raise GameError("error.nothing_to_repair")
        new = min(100, pieces[0]["durability"] + item["value"])
        db.execute("UPDATE inventory SET durability = ? WHERE id = ?", (new, pieces[0]["id"]))
        result = msg("msg.repaired", item=pieces[0]["item"], durability=new)
    elif effect == "joker":
        raise GameError("error.joker_passive")   # since 2026-12-09: equip it, it works by itself
    elif effect in ("half", "jester"):
        if battle_state is None:
            raise GameError("error.only_in_battle", item=row["item"])
        if battle_state["shield"]:
            raise GameError("error.shield_active")
        if effect == "jester" and not attacks_left:   # nothing left to block: do not waste it
            raise GameError("error.no_attack_left")
        battle_state["shield"] = effect
        result = msg("msg.shield_on", item=row["item"])
    else:
        raise GameError("error.unknown_effect")
    db.execute("DELETE FROM inventory WHERE id = ?", (inventory_id,))
    db.commit()
    return {**result, "effect": effect}   # the kind of item, for its animation in battle


def buy(db, uid, now, item_key):
    item = ITEMS.get(item_key)
    if not item or "price" not in item:
        raise GameError("error.not_in_shop")
    p = player(db, uid)
    if p["gold"] < item["price"]:
        raise GameError("error.not_enough_gold")
    set_player(db, uid, gold=p["gold"] - item["price"])
    add_item(db, uid, now, item_key)
    db.commit()


def add_reward(db, uid, title, price):
    title = clean_text(title, REWARD_TITLE_MAX, "error.reward_invalid")
    price = clean_int(price, 1, REWARD_PRICE_MAX, "error.reward_invalid")
    db.execute("INSERT INTO rewards (user_id, title, price) VALUES (?, ?, ?)", (uid, title, price))
    db.commit()


def buy_reward(db, uid, now, reward_id):
    r = db.execute("SELECT * FROM rewards WHERE id = ? AND user_id = ?", (reward_id, uid)).fetchone()
    if not r:
        raise GameError("error.reward_not_found")
    p = player(db, uid)
    if p["gold"] < r["price"]:
        raise GameError("error.not_enough_gold")
    set_player(db, uid, gold=p["gold"] - r["price"])
    event(db, uid, now, "event.reward_bought", title=r["title"], price=r["price"])
    db.commit()


def delete_reward(db, uid, reward_id):
    db.execute("DELETE FROM rewards WHERE id = ? AND user_id = ?", (reward_id, uid))
    db.commit()


def rename_pet(db, uid, name, now=None):
    """Names the pet. A real change goes into the chronicle (old = the name before, None the first time):
    the "identity crisis" badge counts those."""
    name = clean_text(name, PET_NAME_MAX, "error.name_missing")
    pt = pet(db, uid)
    db.execute("UPDATE pet SET name = ? WHERE user_id = ?", (name, uid))
    if pt and now and pt["name"] != name:
        event(db, uid, now, "event.pet_renamed", name=name, old=pt["name"])
    db.commit()


def set_pause(db, uid, now, day, on=True):
    """Sick or on holiday: only for coming days, never in hindsight."""
    date.fromisoformat(day)
    today = today_of(db, uid, now)
    if day <= today.isoformat():
        raise GameError("error.pause_tomorrow")
    if day > (today + timedelta(days=PAUSE_MAX_DAYS_AHEAD)).isoformat():
        raise GameError("error.pause_too_far", days=PAUSE_MAX_DAYS_AHEAD)
    if on:
        db.execute("INSERT OR IGNORE INTO pauses (user_id, day) VALUES (?, ?)", (uid, day))
    else:
        db.execute("DELETE FROM pauses WHERE user_id = ? AND day = ?", (uid, day))
    db.commit()


# ---------------------------------------------------------------------------
# Overviews for the app and Home Assistant
# ---------------------------------------------------------------------------
def planned(q, day):
    """The quest as it will be on `day`: changes waiting in `pending` (see edit_quest) count from their date on.
    Without this a rhythm changed today would show the old days in the week preview."""
    d = dict(q)
    if q["pending"]:
        changes = json.loads(q["pending"])
        starts = {"week_goal": changes.pop("week_from", None)}
        general = changes.pop("from", None)
        d.update({k: v for k, v in changes.items() if (starts.get(k, general) or day) <= day})
    return d


def week_preview(db, uid, now):
    """What comes in the next PREVIEW_DAYS days: per day the dailies due, to-do deadlines, project checks
    (the deadline is the last one) and weekly goals settled that day. Only ids and numbers: the app has
    every active quest with its title already. No attacks are foretold: which tasks are missing changes
    every day, so a check shows its goal and the tasks done as of today."""
    today = today_of(db, uid, now).isoformat()
    rows = db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL ORDER BY weight DESC, id",
                      (uid,)).fetchall()
    pauses = {r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND day > ?", (uid, today))}
    days = [day_plus(today, i) for i in range(1, PREVIEW_DAYS + 1)]
    result = {d: {"day": d, "pause": d in pauses, "dailies": [], "todos": [], "checks": [], "week_goals": []}
              for d in days}
    for q in rows:
        if q["kind"] == "todo" and q["due"] and not q["done_day"]:
            due = deadline_day(db, uid, q["due"])   # no battle on a pause day: the deadline moves on
            if due in result:
                result[due]["todos"].append(q["id"])
        elif q["kind"] == "project" and not q["done_day"]:
            for since, day, k, n in check_days(db, q):
                if day in result:
                    goal, done = milestone_goal(db, q, since, day, k, n)
                    result[day]["checks"].append({"id": q["id"], "k": k, "n": n, "goal": goal, "done": done})
        for d in days:
            if d in pauses:
                continue   # nothing is due on a pause day
            p = planned(q, d)
            if q["kind"] == "daily" and scheduled_on(p, d) and not (is_work(q) and work_ended(db, q, d)):
                result[d]["dailies"].append(q["id"])
            elif q["kind"] == "habit" and not q["bad"] and week_check_day(db, p, d):   # a limit has nothing to plan
                missing = week_goal_missing(db, p, d)
                done = tapped_days(db, q, d)
                result[d]["week_goals"].append({"id": q["id"], "done": done, "goal": done + missing})
    return {"days": list(result.values())}


def visible_quests(db, uid, today):
    result = []
    rows = db.execute("SELECT * FROM quests WHERE user_id = ? AND deleted_from IS NULL"
                      " ORDER BY kind, weight DESC, id", (uid,)).fetchall()
    # A finished project disappears the next day like a to-do. Until then its done tasks stay in its view.
    shown_projects = {q["id"] for q in rows if q["kind"] == "project" and not (q["done_day"] and q["done_day"] < today)}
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
            d["has_work"] = any(is_work(r) for r in rows if r["project_id"] == q["id"])
            d["deadline"] = deadline_day(db, uid, q["due"]) if q["due"] else None   # moved past pause days
            d["milestones"] = milestones_of(q)   # an older project may hold more than fit
            d["factor"] = round(deadline_factor(q, today), 2)   # early boost and delay penalty, as of today
            d["crit"] = crit_factor(db, q) if q["done_day"] else None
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
        d["due_today"] = q["kind"] == "todo" or scheduled_on(q, today)
        d["rhythm_parts"] = rhythm.describe(q["rhythm"]) if q["kind"] == "daily" else None
        d["starts_later"] = q["kind"] == "daily" and (q["start_day"] or "") > today
        d["overdue"] = q["kind"] in ("todo", "project") and not d["done"] and bool(q["due"]) \
            and q["due"] < today and (q["kind"] == "todo" or d["deadline"] < today)
        # Due today: last chance before it counts as overdue (a project's deadline skips pause days)
        d["due_is_today"] = q["kind"] in ("todo", "project") and not d["done"] and bool(q["due"]) \
            and (q["due"] if q["kind"] == "todo" else d["deadline"]) == today
        d["checklist"] = [{"id": r["id"], "text": r["text"], "done": item_done(q, r["done_day"], today)}
                          for r in checklist_rows(db, q["id"])]
        d["pending"] = json.loads(q["pending"]) if q["pending"] else None   # changes from tomorrow on
        if d["pending"] and "rhythm" in d["pending"]:
            d["pending"]["rhythm_parts"] = rhythm.describe(d["pending"]["rhythm"])
        result.append(d)
    return result


def inventory_view(rows):
    return [dict(r) | {"info": ITEMS[r["item"]]} for r in rows]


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


# ---------------------------------------------------------------------------
# Archive (shown in the chronicle): what left the quest list, read only.
# A finished to-do or project leaves the list the day after; from then on it is final
# (nothing can be taken back), so the archive only shows what was done before today.
# ---------------------------------------------------------------------------
def project_bonuses(db, uid):
    """Project id → its finishing bonus. Read from the chronicle: it depended on that day's
    difficulty, so it can't be worked out again later."""
    bonus = {}
    for r in db.execute("SELECT params FROM events WHERE user_id = ? AND key = 'event.project_done' ORDER BY id", (uid,)):
        params = json.loads(r["params"])
        bonus[params.get("id")] = params
    return bonus


def project_summary(db, p, bonus):
    """One finished project for the archive. xp/gold None = no chronicle entry (very old game)."""
    tasks = finished_tasks(db, p)
    paid = bonus.get(p["id"], {})
    return {"id": p["id"], "kind": "project", "title": p["title"], "weight": p["weight"],
            "created_day": p["created_day"], "done_day": p["done_day"], "due": p["due"], "note": bool(p["note"]),
            "xp": paid.get("xp"), "gold": paid.get("gold"), "crit": crit_factor(db, p),
            "late": p["late"], "active_days": active_days(tasks), "tasks": len(tasks)}


def todo_summary(q):
    """One done to-do for the archive. early = days done before its due date (negative = late)."""
    return {"id": q["id"], "kind": "todo", "title": q["title"], "weight": q["weight"],
            "created_day": q["created_day"], "done_day": q["done_day"], "due": q["due"],
            "early": days_until(q["done_day"], q["due"]) if q["due"] else None}


def deleted_summary(db, q):
    """One deleted daily or habit for the archive. count = days a daily was done, or a habit's taps in all."""
    if q["kind"] == "daily":
        count = db.execute("SELECT count(*) FROM completions WHERE quest_id = ?", (q["id"],)).fetchone()[0]
    else:
        count = db.execute("SELECT COALESCE(SUM(taps), 0) FROM habit_taps WHERE quest_id = ?", (q["id"],)).fetchone()[0]
    return {"id": q["id"], "kind": q["kind"], "title": q["title"], "weight": q["weight"],
            "created_day": q["created_day"], "deleted_day": day_plus(q["deleted_from"], -1),
            "rhythm_parts": rhythm.describe(q["rhythm"]) if q["kind"] == "daily" else None,
            "bad": bool(q["bad"]), "weeks": bool(q["week_goal"]), "best_streak": q["best_streak"], "count": count}


# What the archive holds, by filter. Each kind only once:
# - finished projects (deleted ones too: they were finished, the total in the statistics counts them),
# - done to-dos outside projects (not deleted ones: deleting means "throw away", and moving a to-do
#   deletes the original, which would then show up twice; a project's tasks are in its own view),
# - deleted dailies and habits, without a habit's plan and a project's "keep working on" daily
#   (they went along with their habit or project, they are no quests of their own).
ARCHIVE_FILTERS = {
    "project": "kind = 'project' AND done_day IS NOT NULL",
    "todo": "kind = 'todo' AND project_id IS NULL AND deleted_from IS NULL AND done_day IS NOT NULL",
    "deleted": "kind IN ('daily', 'habit') AND habit_id IS NULL AND project_id IS NULL AND deleted_from IS NOT NULL",
}
ARCHIVE_FILTERS["all"] = " OR ".join(f"({where})" for where in ARCHIVE_FILTERS.values())


def archive_query(show):
    """The archive's rows as SQL (parameters :uid and :today), each with its "gone" day (see archive).
    One place for the list, copying and erasing, so they always agree on what is in the archive.
    Erased quests (purge_quest) are never in it again."""
    return ("SELECT * FROM (SELECT *, CASE WHEN kind IN ('daily', 'habit') THEN deleted_from"
            " ELSE date(done_day, '+1 day') END AS gone FROM quests WHERE user_id = :uid AND purged IS NULL AND ("
            + ARCHIVE_FILTERS[show] + ")) WHERE gone <= :today")


def archive(db, uid, now, show="all", before=None, words=None):
    """One page of the archive, newest first: at most ARCHIVE_SIZE entries, mixed kinds.
    show = one of ARCHIVE_FILTERS. words: only entries with these words in the title or note.
    before = "day,id" from the last page's "next": the page goes on after that entry.
    A bookmark instead of a count ("skip 15"): if something lands in the archive meanwhile,
    counting would show an entry twice, the bookmark doesn't.

    "gone" is the first day an entry was no longer in the quest list: the day after it was done,
    or its deleted_from. Something done or deleted today still counts today (it can be taken back),
    so it lands in the archive tomorrow. A project's note and tasks come with archived_project,
    so a page stays a small answer."""
    if show not in ARCHIVE_FILTERS:
        raise GameError("error.invalid_input")
    # Upper and lower case alike, also for "Ä" (SQLite's LIKE only knows A–Z): compared here in Python.
    words = clean_text(words, ARCHIVE_SEARCH_MAX, missing=None).casefold()
    sql = archive_query(show)
    params = {"uid": uid, "today": today_of(db, uid, now).isoformat()}
    if before:
        day, _, quest_id = str(before).partition(",")
        try:
            params["day"] = date.fromisoformat(day).isoformat()
        except ValueError:
            raise GameError("error.invalid_input") from None
        params["id"] = clean_int(quest_id, 1, ID_MAX, "error.invalid_input")
        sql += " AND (gone, id) < (:day, :id)"   # everything after the bookmark in the order below
    sql += " ORDER BY gone DESC, id DESC"
    rows = db.execute(sql + ("" if words else " LIMIT :limit"), params | {"limit": ARCHIVE_SIZE + 1})
    if words:
        rows = (r for r in rows if words in r["title"].casefold() or words in (r["note"] or "").casefold())
    page = list(itertools.islice(rows, ARCHIVE_SIZE + 1))   # one more than shown: is there a next page?
    bonus = project_bonuses(db, uid) if any(r["kind"] == "project" for r in page) else {}
    entries = [project_summary(db, r, bonus) if r["kind"] == "project" else todo_summary(r) if r["kind"] == "todo"
               else deleted_summary(db, r) for r in page[:ARCHIVE_SIZE]]
    last = page[ARCHIVE_SIZE - 1] if len(page) > ARCHIVE_SIZE else None
    return {"entries": entries, "next": f"{last['gone']},{last['id']}" if last else None}


def archived_project(db, uid, now, project_id):
    """One finished project of the archive with its note and its done tasks, read only.
    Only what the archive lists (finished before today), anything else is "not found"."""
    p = archive_entry(db, uid, now, project_id, "project", "error.project_not_found")
    return project_summary(db, p, project_bonuses(db, uid)) | {
        "note": p["note"] or "", "task_list": [todo_summary(t) for t in finished_tasks(db, p)]}


def archive_entry(db, uid, now, quest_id, show="all", error="error.quest_not_found"):
    """One quest the archive lists (with this filter), else GameError(error)."""
    quest_id = clean_int(quest_id, 1, ID_MAX, error)
    q = db.execute(archive_query(show) + " AND id = :id",
                   {"uid": uid, "today": today_of(db, uid, now).isoformat(), "id": quest_id}).fetchone()
    if not q:
        raise GameError(error)
    return q


def archived_copy(db, uid, now, quest_id):
    """A done to-do or deleted daily/habit of the archive, with what the app's edit form needs to make
    a copy of it ("duplicate", startCopy in app.js). The copy itself is a new quest (add_quest with all
    its rules): new streak, no done days, so copying gains nothing. Not a project: it would need its
    tasks and deadline copied too (like "duplicate" in the quest list)."""
    q = archive_entry(db, uid, now, quest_id)
    if q["kind"] == "project":
        raise GameError("error.quest_not_found")
    return {k: q[k] for k in ("id", "kind", "title", "weight", "rhythm", "due", "week_goal", "note")} | {
        "bad": bool(q["bad"]), "checklist": [{"text": c["text"]} for c in checklist_rows(db, q["id"])]}


def purge_quest(db, uid, now, quest_id):
    """Erases an archived quest for good: its title, note and checklist. Only what the archive lists,
    so only what is final (done or deleted before today): nothing in today's battle can change.
    The row itself stays with its days, streaks and weight, so statistics, leaderboard, boss HP and
    old battles count exactly as before: erasing can never make a game look better.
    What belongs to it goes along (a project's tasks and "keep working on" daily, a habit's plan):
    they carry the same text. The chronicle keeps its entries as they were written (a diary).
    `purged` (the day) marks it: never in the archive again, never editable (own_quest)."""
    q = archive_entry(db, uid, now, quest_id)
    ids = [q["id"]] + [r[0] for r in db.execute(
        "SELECT id FROM quests WHERE (habit_id = ? OR project_id = ?) AND user_id = ?", (q["id"], q["id"], uid))]
    marks = ", ".join("?" * len(ids))   # one "?" per id: the ids are numbers from the database, never typed text
    db.execute(f"UPDATE quests SET title = '', note = NULL, purged = ? WHERE id IN ({marks})",
               [today_of(db, uid, now).isoformat(), *ids])
    db.execute(f"DELETE FROM checklist WHERE quest_id IN ({marks})", ids)
    db.commit()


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
        "reviews": reviews(db, uid, today, settled),
        "weekdays": weekdays(settled),
        "weeks": week_bars(settled, today, week_start_day(db, uid, today.isoformat())),
        "leaderboard": leaderboard(db, uid, today),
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


def event_view(e):
    """A chronicle entry for the app. A badge also gets its seal color: only for showing it, so it is
    worked out here and not stored (older entries get it too)."""
    params = json.loads(e["params"])
    if e["key"] == "event.achievement" and achievement_step_ok(params.get("badge"), params.get("step")):
        params["tier"] = achievement_tier(params["badge"], params["step"])
    return {"time": e["time"], "key": e["key"], "params": params}


def state(db, uid, now):
    """Everything the app needs for its screens."""
    today = today_of(db, uid, now).isoformat()
    p = dict(player(db, uid))
    p.update(hp_max=HP_MAX, xp_needed=xp_needed(p["level"]),
             attack=base_damage(p["level"]) + weapon_bonus(db, uid), protection=protection_percent(db, uid))
    pt = pet(db, uid)
    if pt:
        pt = dict(pt)
        pt.update(care=round(care(db, uid, today) * 100), sad=is_sad(pt, today))
    boss = active_boss(db, uid, today, now)
    db.commit()
    b = open_battle(db, uid)
    return {
        "today": today,
        "day_change_hour": day_change_hour(db, uid),
        "difficulty": difficulty_on(db, uid, today),
        "difficulty_tomorrow": difficulty_on(db, uid, day_plus(today, 1)),   # differs = a change is planned
        **week_start_view(db, uid, today),
        "streak_today": streak_status(*map(streak_quests, day_balance(db, uid, today)[:2])) | {"joker": equipped_joker(db, uid) is not None},
        "closed": p["settled_until"] >= today,
        "player": p,
        "pet": pt,
        "boss": boss_view(boss),
        "battle_open": b is not None,
        "battle_deadline": b["deadline"] if b else None,
        "quests": visible_quests(db, uid, today),
        "inventory": inventory_view(db.execute("SELECT * FROM inventory WHERE user_id = ? ORDER BY item", (uid,))),
        "shop": [{"key": k, **v} for k, v in ITEMS.items() if "price" in v],
        "rewards": [dict(r) for r in db.execute("SELECT * FROM rewards WHERE user_id = ? ORDER BY price", (uid,))],
        "pauses": [r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND day > ? ORDER BY day",
                                                 (uid, today))],
        "events": [event_view(e) for e in db.execute("SELECT * FROM events WHERE user_id = ? ORDER BY id DESC LIMIT 30", (uid,))],
        "achievements": achievement_list(db, uid),
        "badge_news": badge_news(db, uid),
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
        "max_damage": round(max_damage(db, uid, p["level"], plan)),
        "shield": st["shield"],
        "hint": st.get("hint"),   # battles from before hints have none
        "log": st["log"],
        "player": {"hp": p["hp"], "hp_max": HP_MAX, "level": p["level"], "fatigue": round(fatigue(p["hp"]), 2)},
        "boss": {k: v for k, v in boss_view(boss).items() if k in ("key", "image", "hp", "hp_max")},
        "pet": ({"name": pt["name"], "species": pt["species"], "sad": is_sad(pt, b["day"])} if pt else None),
        "items": [i for i in inventory_view(db.execute("SELECT * FROM inventory WHERE user_id = ?", (uid,)))
                  if i["info"]["type"] == "consumable" and i["info"]["effect"] not in ("joker", "deadline")],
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


REMIND_SWITCH = {"milestone": "remind_due"}   # kinds without a switch of their own; the others: "remind_" + kind


class Reminders:
    """Collects the reminders of the next REMIND_AHEAD_HOURS for game.reminders(). A small class, because
    every kind needs the same few things: the account's days, its hours and the window to fill."""

    def __init__(self, db, uid, now, settings):
        self.db, self.uid, self.now, self.settings = db, uid, now, settings
        self.today = today_of(db, uid, now).isoformat()
        self.tomorrow = day_plus(self.today, 1)
        paused = {r["day"] for r in db.execute("SELECT day FROM pauses WHERE user_id = ? AND day IN (?, ?)",
                                                (uid, self.today, self.tomorrow))}
        self.player = player(db, uid)
        self.closed = self.player["settled_until"] >= self.today
        # The game days the window reaches (36 hours: today and tomorrow). Nothing is due on a pause day.
        self.days = [d for d in (self.today, self.tomorrow) if d not in paused]
        # … and the days that still run: today ends early when the day was closed ("close day").
        self.running = [d for d in self.days if d != self.today or not self.closed]
        self.quests = visible_quests(db, uid, self.today)
        self.evening = settings.get("remind_hour", REMIND_EVENING_HOURS[0])
        self.morning = settings.get("remind_morning_hour", REMIND_MORNING_HOURS[0])
        self.change = day_change_hour(db, uid)
        self.found = {}   # (kind, time) -> entry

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
        already: tomorrow at the account's hour (no battle after a pause day)."""
        deadlines = []
        b = open_battle(self.db, self.uid)
        if b:
            deadlines.append((b["day"], datetime.fromisoformat(b["deadline"])))
        if self.today in self.running:
            deadlines.append((self.today, self.on(self.tomorrow, battle_deadline_hour(self.db, self.uid))))
        for day, deadline in deadlines:
            self.add("battle", day, deadline - timedelta(hours=REMIND_BATTLE_BEFORE), until=deadline)
            # The auto battle runs only on a request: the app's own request after the deadline runs it.
            # It comes on the day after the battle's day, so it lasts until that day ends.
            self.add("result", day, deadline + timedelta(minutes=REMIND_RESULT_AFTER),
                     until=self.on(day_plus(day, 2), self.change))

    def evening_and_dailies(self):
        """Close the day? (quests still open today, with the streak if it is at risk) and each daily's own time."""
        if self.today in self.running:
            open_quests = open_today(self.quests, self.today)
            if open_quests:
                streak = streak_status(*map(streak_quests, day_balance(self.db, self.uid, self.today)[:2]))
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
                if not scheduled_on(p, day) or (is_work(q) and work_ended(self.db, q, day)) \
                        or (day == self.today and q["done"]):
                    continue
                self.add("daily", day, self.clock(day, q["remind_time"]), 1, q, checkable=True)

    def deadlines(self):
        """A to-do's or project's own reminder, remind_before hours before the evening hour of its
        deadline, and the same for each milestone of a project that still lacks tasks (as of today)."""
        for q in self.quests:
            if q["kind"] not in ("todo", "project") or q["done"] or q["remind_before"] is None:
                continue
            before = timedelta(hours=min(q["remind_before"], remind_before_max(self.db, q)))
            if q["due"]:
                due = deadline_day(self.db, self.uid, q["due"])   # no battle on a pause day: it moves on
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
        """Weekly goal tight (only when every day left is needed) and the week review on its last day."""
        for day in self.days:
            first, last = week_of(self.db, self.uid, day)
            if day == last:
                self.add("review", day, self.on(day, REMIND_REVIEW_HOUR), 1, **self.review(first))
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
        """The week so far: weights done of planned (settled days only, the battle decides the others),
        the streak and the boss."""
        row = self.db.execute("SELECT sum(planned), sum(done) FROM days WHERE user_id = ? AND day >= ?"
                              " AND pause = 0", (self.uid, first)).fetchone()
        boss = self.db.execute("SELECT key, hp, hp_max FROM bosses WHERE user_id = ? AND status = 'active'"
                               " ORDER BY id DESC LIMIT 1", (self.uid,)).fetchone()
        return {"rate": round(100 * row[1] / row[0]) if row[0] else None, "streak": self.player["streak"],
                "boss": dict(boss) if boss else None}

    def morning_kinds(self):
        """In the morning: HP low, and the overview of the day (quests, deadlines, battle waiting)."""
        b = open_battle(self.db, self.uid)
        for day in self.days:
            at = self.on(day, self.morning)
            if self.player["hp"] < REMIND_HP_LOW:
                self.add("hp", day, at, 1, hp=self.player["hp"], hp_max=HP_MAX)
            due = [q for q in self.quests if q["kind"] in ("todo", "project") and not q["done"] and due_of(q)
                   and due_of(q) <= day]
            dailies = [q for q in self.quests if q["kind"] == "daily" and scheduled_on(q, day)
                       and not (day == self.today and q["done"])]
            battle = bool(b and b["deadline"] > at.isoformat()) or (day == self.tomorrow and self.today in self.running)
            if not (due or dailies or battle):
                continue   # nothing waits today: an empty overview would only be noise
            self.add("morning", day, at, len(due) + len(dailies),
                     deadlines=sum(1 for q in due if due_of(q) == day), battle=battle)

    def last_auto_battle(self):
        """The newest auto battle, for "battle result": the app remembers the event id it has shown."""
        e = self.db.execute("SELECT id, params FROM events WHERE user_id = ? AND key = 'event.auto_battle'"
                            " ORDER BY id DESC LIMIT 1", (self.uid,)).fetchone()
        if not e:
            return None
        day = json.loads(e["params"])["day"]
        b = self.db.execute("SELECT state FROM battles WHERE user_id = ? AND day = ?", (self.uid, day)).fetchone()
        return {"event": e["id"], "day": day, "result": json.loads(b["state"]).get("result") if b else None,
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
                  "more": 0, "next": None, "battle": battle, "done": None,
                  # Android 16's "live update" (status bar chip): the app can't read the account's prefs itself.
                  "promote": bool(self.settings.get("remind_promote"))}
        if self.today not in self.days:
            return result   # a pause day: nothing is due, nothing to celebrate
        if self.today in self.running:
            groups, later, count = self.sticky_groups()
            result["items"] = fill_slots(groups, most)
            result["count"] = count
            result["more"] = count - len(result["items"])
            # The next timed daily after the window: "next: 21:15 …" when nothing is pressing.
            result["next"] = min(later, key=lambda e: e["in"], default=None)
        if not result["count"]:
            result["done"] = day_summary(self.db, self.uid, self.today, self.player, closed=self.closed)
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
            if q["kind"] == "daily":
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
            add(pay(db, uid, day, q["weight"]))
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


def day_summary(db, uid, day, p, closed):
    """The numbers of the "all done" celebration (and of a day closed with quests left, then without
    celebration: closed=True). quests/of = what counts for the streak (dailies, to-dos), done and due.
    streak = the profile streak after this day. perfect = no boss attack tonight: only yes or no,
    how often the boss strikes stays secret (like in battle_view)."""
    attacks, hits = day_balance(db, uid, day)[:2]
    counted = streak_status(*map(streak_quests, (attacks, hits)))
    # The streak counts at the end of the day's battle (settle_profile_streak). Fought early, right after
    # "close day", it is in already; else this day still adds to it.
    fought = db.execute("SELECT 1 FROM battles WHERE user_id = ? AND day = ? AND status = 'done'",
                        (uid, day)).fetchone()
    streak = p["streak"] + (1 if counted["met"] and not fought else 0)
    xp, gold = earned_today(db, uid, day)
    taps = db.execute("SELECT coalesce(sum(t.taps), 0) FROM habit_taps t JOIN quests q ON q.id = t.quest_id"
                      " WHERE q.user_id = ? AND q.bad = 0 AND t.day = ?", (uid, day)).fetchone()[0]
    boss = db.execute("SELECT hp, hp_max FROM bosses WHERE user_id = ? AND status = 'active'"
                      " ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    return {"quests": counted["done"], "of": len(streak_quests(attacks)) + counted["done"], "xp": xp, "gold": gold,
            "taps": taps, "streak": streak, "perfect": not attacks, "boss": dict(boss) if boss else None,
            "closed": closed}


def hero_card(db, uid, now):
    """For the app's home screen widget "hero": the hero's bars and the pet, only to read.
    pet = None before the first boss (the widget shows the egg then). Gold may be below 0 (debt)."""
    p = player(db, uid)
    pt = pet(db, uid)
    today = today_of(db, uid, now).isoformat()
    return {"level": p["level"], "xp": p["xp"], "xp_needed": xp_needed(p["level"]),
            "hp": p["hp"], "hp_max": HP_MAX, "gold": p["gold"],
            "pet": ({"species": pt["species"], "name": pt["name"], "level": pt["level"],
                     "sad": is_sad(pt, today)} if pt else None)}


def reminders(db, uid, now, settings, home=False, hero=False):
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
    "badges": badges not shown yet (badge_news), for the notification "new badge", if switched on."""
    r = Reminders(db, uid, now, settings)
    r.battle()
    r.evening_and_dailies()
    r.deadlines()
    r.overdue()
    r.week()
    r.morning_kinds()
    return {"reminders": sorted(r.found.values(), key=lambda e: (e["in"], e["kind"])),
            "last_auto_battle": r.last_auto_battle() if settings.get("remind_result") else None,
            "sticky": r.sticky() if settings.get("remind_sticky") else None,
            "home": r.sticky(STICKY_HOME_MAX) if home else None,
            "hero": hero_card(db, uid, now) if hero else None,
            "badges": badge_news(db, uid) if settings.get("remind_badge") else None}


def ha_status(db, uid, now):
    """Compact values for Home Assistant sensors."""
    today = today_of(db, uid, now).isoformat()
    p = player(db, uid)
    quests = visible_quests(db, uid, today)
    open_quests = open_today(quests, today)
    pt = pet(db, uid)
    boss = active_boss(db, uid, today, now)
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
        "pause_today": db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ?", (uid, today)).fetchone() is not None,
        "boss": boss["key"], "boss_hp": boss["hp"], "boss_hp_max": boss["hp_max"],
        "pet": (pt["name"] or pt["species"]) if pt else None,
        "pet_sad": bool(pt and is_sad(pt, today)),
        "care": round(care(db, uid, today) * 100),
        # A bad habit's weekly limit: how many free taps are left this week (week_days counts its taps).
        "limits": [{"title": q["title"], "taps": q["week_days"], "limit": q["week_goal"],
                    "free_left": max(0, q["week_goal"] - q["week_days"])}
                   for q in quests if q["kind"] == "habit" and q["bad"] and q["week_goal"]],
        # A project's raid boss (the stars of its open tasks), next check and deadline, as in the app.
        # visible_quests has no deleted (and so no purged) projects: they are only in the archive.
        "projects": [ha_project(db, q, today) for q in quests if q["kind"] == "project"],
        "badges": ha_badges(db, uid),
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


# ---------------------------------------------------------------------------
# Dev mode: tools for testers and admins (who may use it is checked in server.py)
# ---------------------------------------------------------------------------
# The tools bend the rules (gold from nowhere, time travel). So switching the dev mode
# on turns the account into a test account for good: its game never counts as a real
# one, the app shows a TEST badge, and every use of a tool lands in the chronicle.
DEV_TIME_STEPS = {"hour": 60, "day": 24 * 60}   # minutes; "day_change" is computed


def is_test_account(db, uid):
    row = db.execute("SELECT test_account FROM accounts WHERE id = ?", (uid,)).fetchone()
    return bool(row and row["test_account"])


def time_offset(db, uid):
    """How many minutes this account's clock runs ahead of the real time."""
    row = db.execute("SELECT time_offset FROM accounts WHERE id = ?", (uid,)).fetchone()
    return row["time_offset"] if row else 0


def dev_enable(db, uid, now):
    """There is no way back: once a test account, always a test account."""
    if is_test_account(db, uid):
        return
    db.execute("UPDATE accounts SET test_account = 1 WHERE id = ?", (uid,))
    event(db, uid, now, "event.dev_enabled")
    db.commit()


def dev_note(db, uid, now, messages, key, **params):
    """Same key for the chronicle and the message, so one text in i18n.js does both."""
    event(db, uid, now, key, **params)
    messages.append(msg(key, **params))


def dev_minutes(db, uid, now, step):
    """How far a time travel step goes. Only forward: going back would settle days twice."""
    if step == "day_change":
        next_change = datetime.combine(today_of(db, uid, now) + timedelta(days=1), time(day_change_hour(db, uid)))
        return math.ceil((next_change - now).total_seconds() / 60)
    if step not in DEV_TIME_STEPS:
        raise GameError("error.bad_dev_tool")
    return DEV_TIME_STEPS[step]


def dev_tool(db, uid, now, tool, item=None, step=None):
    """One click in the dev card. Returns the messages for the app."""
    if not is_test_account(db, uid):
        raise GameError("error.dev_off")
    messages = []
    p = player(db, uid)
    if tool == "level":
        # Through give_xp, like a real level up: full HP and a drop for a new highest level.
        dev_note(db, uid, now, messages, "event.dev_level", level=p["level"] + 1)
        give_xp(db, uid, now, xp_needed(p["level"]) - p["xp"], messages)
    elif tool == "gold":
        set_player(db, uid, gold=p["gold"] + DEV_GOLD)
        dev_note(db, uid, now, messages, "event.dev_gold", gold=DEV_GOLD)
    elif tool == "heal":
        set_player(db, uid, hp=HP_MAX)
        dev_note(db, uid, now, messages, "event.dev_heal")
    elif tool == "item":
        if item not in ITEMS:
            raise GameError("error.item_not_found")
        add_item(db, uid, now, item)
        dev_note(db, uid, now, messages, "event.dev_item", item=item)
    elif tool == "time":
        minutes = dev_minutes(db, uid, now, step)
        db.execute("UPDATE accounts SET time_offset = time_offset + ? WHERE id = ?", (minutes, uid))
        dev_note(db, uid, now, messages, "event.dev_time", minutes=minutes)
        # The days in between are settled by the next request (settle), as after a server pause.
    elif tool == "reset":
        # Everything of this game goes, the account (name, password, language, TEST) stays.
        # The clock goes back to the real time: with no settled days left, nothing can break.
        real_now = now - timedelta(minutes=time_offset(db, uid))
        delete_game(db, uid)
        db.execute("UPDATE accounts SET time_offset = 0 WHERE id = ?", (uid,))
        create_if_new(db, uid, real_now)
        dev_note(db, uid, real_now, messages, "event.dev_reset")
    else:
        raise GameError("error.bad_dev_tool")
    db.commit()
    return messages


def dev_view(db, uid, now):
    """What the dev card needs. None for normal accounts, so the app shows no card."""
    if not is_test_account(db, uid):
        return None
    return {"now": now.isoformat(timespec="minutes"), "time_offset": time_offset(db, uid), "items": list(ITEMS)}
