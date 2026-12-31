"""Small helpers every part of the game needs: errors and messages, the game day and the week,
the player row, equipment, XP, gold and drops, and checking plain text and numbers from outside.
"""
import json
import random
import secrets
import unicodedata
from datetime import date, timedelta

from items import DROP_TABLES, ITEMS, LOOT, START_ITEMS

from .knobs import (XP_LEVEL_STEP, XP_LEVEL_STEP_UNTIL, BATTLE_DEADLINE_HOUR, BATTLE_DEADLINE_HOURS, DAY_CHANGE_HOUR, DIFFICULTIES,
                    CAL_HARVEST, DIFFICULTY_DEFAULT, ENC_BARD, ENC_LIBRARIAN, GOLD_PER_WEIGHT, HP_MAX, ID_MAX, WEEK_STARTS,
                    PET_LEVEL_STEP, PET_LEVEL_STEP_UNTIL, PHASE_DAYS, PHASES, XP_PER_WEIGHT)


rng = random.Random()           # seeded in the tests so everything is repeatable


class GameError(Exception):
    """An error the player should see (e.g. "not enough gold").
    `key` is looked up in static/i18n-<language>.js, `params` fill in the blanks."""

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
    Taking a tick back happens on the same day, so it always takes back exactly this amount.
    Nothing on a pause day: otherwise pausing every day would pay without any risk of a battle.
    (A pause for today closes the day, see pause_today, so no tick from before it is taken back.)"""
    if is_day_off(db, uid, day):
        return 0, 0
    factor = share * DIFFICULTIES[difficulty_on(db, uid, day)]["pay"] * phase_factor(phase_on(db, uid, day), "pay")
    xp_factor, gold_factor = encounter_pay(db, uid, day, weight)
    return round(XP_PER_WEIGHT * weight * factor * xp_factor), round(GOLD_PER_WEIGHT * weight * factor * gold_factor)


def running_encounter(db, uid, key, day):
    """The encounter `key` whose effect runs on `day` (bard, map, …), or None. Its effect runs from the
    day it was answered to its `until`, both included."""
    return db.execute("SELECT * FROM encounters WHERE user_id = ? AND key = ? AND status = 'done'"
                      " AND answered <= ? AND until >= ? ORDER BY id DESC LIMIT 1", (uid, key, day, day)).fetchone()


def encounter_pay(db, uid, day, weight):
    """Factors on XP and gold from running encounters. By day, like the difficulty: taking a tick
    back on the same day takes back exactly what it gave."""
    xp, gold = 1.0, 1.0
    if running_encounter(db, uid, "bard", day):
        xp += ENC_BARD[0]
    if weight >= ENC_LIBRARIAN[2] and running_encounter(db, uid, "librarian", day):
        xp += ENC_LIBRARIAN[0]
    if running_encounter(db, uid, "cauldron", day):
        gold *= 2   # the price of the curse: the boss hits twice as hard on these days (prepare_day)
    if running_boost(db, uid, "harvest_basket", day):
        gold += CAL_HARVEST[0]
    return xp, gold


def running_boost(db, uid, item, day):
    """The seasonal good `item` (harvest basket, hot water bottle) whose effect runs on `day`, or None.
    Stored in the calendar table: from the day it was used (`day`) to `until`, both included."""
    return db.execute("SELECT * FROM calendar WHERE user_id = ? AND key = ? AND day <= ? AND until >= ?"
                      " ORDER BY id DESC LIMIT 1", (uid, item, day, day)).fetchone()


def phase_on(db, uid, day):
    """The kind of Schonzeit/Schwungzeit ("rest", "boost") running on game day `day`, or None (game/phases.py).
    By day like the difficulty: taking a tick back on the same day takes back what it paid."""
    row = db.execute("SELECT kind FROM phases WHERE user_id = ? AND start <= ? AND start > ? ORDER BY start DESC LIMIT 1",
                     (uid, day, day_plus(day, -PHASE_DAYS))).fetchone()
    return row["kind"] if row else None


def phase_factor(kind, what):
    """What a phase does to "damage" or "pay": 1.0 without one (also for an unknown kind)."""
    return PHASES[kind][what] if kind in PHASES else 1.0


def is_pause(db, uid, day):
    return db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ?", (uid, day)).fetchone() is not None


def is_outage(db, uid, day):
    """A pause day because nobody could play: the server was off or out of reach (outage.py). No battle, but ticks pay."""
    return db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ? AND outage > 0", (uid, day)).fetchone() is not None


def is_day_off(db, uid, day):
    """A pause day the player chose. On an outage day play goes on, only the battle is missing."""
    return is_pause(db, uid, day) and not is_outage(db, uid, day)


def closed_by_hand(db, uid, today):
    """Is today over because the player ended it: "close day", or a pause for today? Its battle is settled, so it
    can't see what is deleted from now on. Not on a planned pause day (deleting is free there) nor on a new game's
    first day: no battle there that somebody could get around."""
    p = player(db, uid)
    if p["settled_until"] < today or p["trial_day"] == today:
        return False
    pause = db.execute("SELECT spontaneous FROM pauses WHERE user_id = ? AND day = ?", (uid, today)).fetchone()
    return pause is None or bool(pause["spontaneous"])


def refuse_if_paused_today(db, uid, today):
    """A pause for today (spontaneous) closes the day: nothing can be ticked or taken back after it.
    Ticks from before it keep what they paid; a pause day itself pays nothing (see pay)."""
    if db.execute("SELECT 1 FROM pauses WHERE user_id = ? AND day = ? AND spontaneous = 1",
                  (uid, today)).fetchone():
        raise GameError("error.day_paused")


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
    return 100 + XP_LEVEL_STEP * (min(level, XP_LEVEL_STEP_UNTIL) - 1)


def xp_total(level):
    """All the XP it takes from level 1 to this one: xp_needed of every level before it, without going through them."""
    done = level - 1
    growing = min(done, XP_LEVEL_STEP_UNTIL)   # these levels need more each time, the others all the same
    return 100 * done + XP_LEVEL_STEP * (growing * (growing - 1) // 2 + (done - growing) * (XP_LEVEL_STEP_UNTIL - 1))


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
    Not an erased one either (erase): editing it could bring a text back."""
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


def any_pet(db, uid):
    """The pet, also while its egg is still closed (met = 0): only to show the egg, open it, and never drop a second one."""
    return db.execute("SELECT * FROM pet WHERE user_id = ?", (uid,)).fetchone()


def pet(db, uid):
    """The pet the player knows, None before that. The rules ask for this one, so an egg nobody has opened yet doesn't
    bite, learn or get lonely."""
    p = any_pet(db, uid)
    return p if p and p["met"] else None


def pet_params(p):
    """Name and species of the pet for messages. Without its own name the app shows the species."""
    return {"pet_name": p["name"], "species": p["species"]}


def game_id(db, uid):
    """A random id that stays the same for one game and is new after delete_game replaced it (test mode
    reset, import, deleting the account). The Android app keeps its folder backups of an earlier game
    apart with it. Games from before v0.11 and imported ones get theirs on first use."""
    row = db.execute("SELECT game_id FROM player WHERE user_id = ?", (uid,)).fetchone()
    if not row:
        return None
    if not row["game_id"]:
        db.execute("UPDATE player SET game_id = ? WHERE user_id = ?", (secrets.token_hex(8), uid))
        db.commit()
        return game_id(db, uid)
    return row["game_id"]


def create_if_new(db, uid, now):
    """On the very first start: create the player and the starting equipment. A new game also gets a
    new game_id (see game_id) and today as its trial day."""
    if player(db, uid):
        return
    today = today_of(db, uid, now)
    # The first day is a trial day: no battle that night (prepare_day), to learn the game without a hit.
    db.execute("INSERT INTO player (user_id, settled_until, game_id, trial_day) VALUES (?, ?, ?, ?)",
               (uid, (today - timedelta(days=1)).isoformat(), secrets.token_hex(8), today.isoformat()))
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


def weapon_percent(db, uid):
    """The equipped weapon's bonus in percent of the base damage. In percent, not a fixed number,
    so a weapon still matters at a high level, where the base damage has grown a lot."""
    return sum(ITEMS[r["item"]].get("attack_percent", 0) for r in equipped(db, uid, "weapon"))


def attack_value(db, uid, level):
    """Base damage of this level with the weapon's bonus: the hero's attack."""
    return base_damage(level) * (1 + weapon_percent(db, uid) / 100)


def protection_percent(db, uid):
    """Protection of all equipped armor pieces that are not broken yet."""
    return sum(ITEMS[r["item"]]["protection"] for r in equipped(db, uid, "armor") if r["durability"] > 0)


def equip(db, uid, now, inventory_id, on=None):
    """Puts an item on, or takes it off if it is already equipped; on = how it should be afterwards."""
    row = own_item(db, uid, inventory_id)
    item = ITEMS[row["item"]]
    joker = item.get("effect") == "joker"
    if item["type"] not in ("weapon", "armor", "pet_gear") and not joker:
        raise GameError("error.cannot_equip")
    if on is not None and on == bool(row["equipped"]):
        return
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
def call_next_boss(db, uid, today):
    """A quest done after a win: the next boss comes now, not only tomorrow (battle.boss_now). Not on a closed
    day: its battle is over, so what is done now hits nobody and the evening stays yours."""
    if player(db, uid)["settled_until"] < today:
        db.execute("UPDATE bosses SET quiet_until = NULL WHERE user_id = ? AND quiet_until IS NOT NULL", (uid,))


def add_gold(db, uid, amount):
    """Gold earned (amount > 0) or taken back when a check is undone (< 0). Taking back may leave the
    hero in debt, below 0: if it stopped at 0, spending the gold first and unchecking afterwards would
    keep what was bought, and checking again would pay a second time. In debt the shop waits."""
    set_player(db, uid, gold=player(db, uid)["gold"] + amount)


def pet_xp_needed(level):
    """XP the pet needs from this level to the next."""
    return PET_LEVEL_STEP * min(level, PET_LEVEL_STEP_UNTIL)


def pet_level_ups(level, xp):
    """(level, XP) after every level these XP are enough for."""
    while xp >= pet_xp_needed(level):
        xp -= pet_xp_needed(level)
        level += 1
    return level, xp


def give_xp(db, uid, now, amount, messages, pet_too=True):
    p = player(db, uid)
    xp, level, hp, best = p["xp"] + amount, p["level"], p["hp"], p["best_level"]
    if amount < 0:
        set_player(db, uid, xp=max(0, xp))   # unchecking a quest: XP is gone, but you never lose a level
        # The pet gives back the half it got for the tick, the same way (else tick and untick raised it)
        db.execute("UPDATE pet SET xp = max(0, xp - ?) WHERE user_id = ?", ((-amount) // 2, uid))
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
    if pt and pet_too:  # the pet learns along: half the XP
        pet_level, pet_xp = pet_level_ups(pt["level"], pt["xp"] + amount // 2)
        messages.extend(msg("msg.pet_level_up", level=n, **pet_params(pt)) for n in range(pt["level"] + 1, pet_level + 1))
        db.execute("UPDATE pet SET xp = ?, level = ? WHERE user_id = ?", (pet_xp, pet_level, uid))


def add_item(db, uid, now, key, equipped=False):
    """Every item comes into the inventory through here (start, drop, shop, dev mode),
    so the logbook never misses a first find."""
    db.execute("INSERT INTO inventory (user_id, item, equipped) VALUES (?, ?, ?)", (uid, key, int(equipped)))
    discover(db, uid, "item", key, today_of(db, uid, now).isoformat())


def give_food(db, uid, now, p, key):
    """A bowl of food for the pet `p`, noted as `key`. Not "event.found": what the pet brings is no loot for
    the collector's badge. Returns the message."""
    add_item(db, uid, now, "pet_food")
    event(db, uid, now, key, **pet_params(p))
    return msg(key, **pet_params(p))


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
    key = rng.choice([k for k in LOOT if ITEMS[k]["rarity"] == rarity
                      and (deadline or ITEMS[k].get("effect") != "deadline")])
    add_item(db, uid, now, key)
    messages.append(msg("msg.found", item=key, rarity=rarity))
    event(db, uid, now, "event.found", item=key)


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


def visible_only(text):
    """Removes invisible characters (see clean_text), but keeps the zero-width joiners."""
    return "".join(c for c in text if c in KEEP_FORMAT or unicodedata.category(c) not in ("Cc", "Cf", "Cs"))


def counts_on(quest, day):
    return quest["created_day"] <= day and (quest["deleted_from"] is None or quest["deleted_from"] > day)


def equipped_joker(db, uid):
    rows = db.execute("SELECT * FROM inventory WHERE user_id = ? AND equipped = 1", (uid,)).fetchall()
    return next((r for r in rows if ITEMS[r["item"]].get("effect") == "joker"), None)


def read_plan(battle):
    """Reads the stored plan. If the format ever changes, older battles get converted here."""
    plan = json.loads(battle["plan"])
    plan.setdefault("streak", None)   # battles from before this streak rule: no streak change
    plan.setdefault("difficulty", DIFFICULTY_DEFAULT)   # battles from before difficulties: normal
    plan.setdefault("crits", [])   # battles from before projects: no critical hits
    return plan


def info(key, **params):
    """A message in the battle that is not a hit (found item, streak, …)."""
    return {"who": "info", "damage": 0, **msg(key, **params)}


# What a quest's `pending` may hold (see edit_quest): the planned columns and the two dates they count from.
# apply_pending writes these keys as column names, so nothing else may ever pass (a crafted backup file did).
PENDING_COLUMNS = ("weight", "rhythm", "due", "week_goal")
PENDING_DATES = ("from", "week_from")


def pending_changes(text):
    """The planned changes stored in a quest's `pending`, only the known keys."""
    changes = json.loads(text) if text else {}
    return {k: v for k, v in changes.items() if k in PENDING_COLUMNS + PENDING_DATES}


def planned(q, day):
    """The quest as it will be on `day`: changes waiting in `pending` (see edit_quest) count from their date on.
    Without this a rhythm changed today would show the old days in the week preview."""
    d = dict(q)
    if q["pending"]:
        changes = pending_changes(q["pending"])
        starts = {"week_goal": changes.pop("week_from", None)}
        general = changes.pop("from", None)
        d.update({k: v for k, v in changes.items() if (starts.get(k, general) or day) <= day})
    return d
