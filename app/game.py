"""The game rules of Kwesto.

Everything that is "game" lives here: checking off quests, XP and levels, the daily
settlement, boss battles, the pet, items. The web server (server.py) only calls
these functions.

Every function gets `db` (the database) and `now` (the current time) passed in.
That way the tests (tests/test_game.py) can simply use a different time.

The server never sends finished sentences. Messages and errors are a key plus
values, e.g. {"key": "msg.level_up", "params": {"level": 3}}. The app looks the key
up in static/i18n.js and shows the text in the player's language.

The rules in words are in RULES.md.
"""
import json
import math
import random
from datetime import date, datetime, time, timedelta

import rhythm
from items import BOSSES, DROP_TABLES, ITEMS, PETS, START_ITEMS, STREAK_MILESTONES

# ---------------------------------------------------------------------------
# Tuning knobs: make the game easier or harder here.
# ---------------------------------------------------------------------------
DAY_CHANGE_HOUR = 4             # the game day ends at 4:00 at night
BATTLE_DEADLINE_HOUR = 12       # fight yourself until 12:00 the next day, otherwise auto battle
HP_MAX = 100
DAMAGE_FULL_MISSED_DAY = 0.6    # a completely missed day costs 60 % HP
FATIGUE_MAX = 0.3               # at 0 HP you deal 30 % less damage
AUTO_BATTLE_HIT = 0.15          # the auto battle only hits with 15 %
DEATH_ITEM_LOSS_CHANCE = 0.3    # 30 % chance to lose an item when you die
WEAR_SHARE = 0.5                # armor loses half as much durability as you lose HP
HEAL_GOOD_DAY = 10              # a day without missed quests heals 10 HP
SAD_FACTOR = 0.2                # a sad pet only deals 20 % damage
XP_PER_WEIGHT = 10
GOLD_PER_WEIGHT = 4
BOSS_WIN_XP = 60
BOSS_WIN_GOLD = 40
PAUSE_MAX_DAYS_AHEAD = 30
TURNS_PERFECT_DAY = 0.1         # perfect day: 10 % of the quests as turns, rounded up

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
def game_day(now):
    """Which game day is it? Before 4:00 it is still the previous day."""
    return (now - timedelta(hours=DAY_CHANGE_HOUR)).date()


def day_plus(day_text, days):
    return (date.fromisoformat(day_text) + timedelta(days=days)).isoformat()


def xp_needed(level):
    """How much XP you need to get from this level to the next."""
    return 100 + 50 * (level - 1)


def base_damage(level):
    return 10 + 3 * (level - 1)


def event(db, now, key, **params):
    """Writes an entry into the chronicle."""
    db.execute("INSERT INTO events (time, key, params) VALUES (?, ?, ?)",
               (now.isoformat(timespec="minutes"), key, json.dumps(params)))


def player(db):
    return db.execute("SELECT * FROM player WHERE id = 1").fetchone()


def set_player(db, **values):
    columns = ", ".join(f"{k} = ?" for k in values)
    db.execute(f"UPDATE player SET {columns} WHERE id = 1", list(values.values()))


def pet(db):
    return db.execute("SELECT * FROM pet WHERE id = 1").fetchone()


def pet_params(p):
    """Name and species of the pet for messages. Without its own name the app shows the species."""
    return {"pet_name": p["name"], "species": p["species"]}


def create_if_new(db, now):
    """On the very first start: create the player and the starting equipment."""
    if player(db):
        return
    yesterday = (game_day(now) - timedelta(days=1)).isoformat()
    db.execute("INSERT INTO player (id, settled_until) VALUES (1, ?)", (yesterday,))
    for item, equipped in START_ITEMS:
        db.execute("INSERT INTO inventory (item, equipped) VALUES (?, ?)", (item, int(equipped)))
    event(db, now, "event.welcome")
    db.commit()


# ---------------------------------------------------------------------------
# Equipment
# ---------------------------------------------------------------------------
def equipped(db, item_type):
    rows = db.execute("SELECT * FROM inventory WHERE equipped = 1").fetchall()
    return [r for r in rows if ITEMS[r["item"]]["type"] == item_type]


def weapon_bonus(db):
    return sum(ITEMS[r["item"]].get("attack", 0) for r in equipped(db, "weapon"))


def protection_percent(db):
    """Protection of all equipped armor pieces that are not broken yet."""
    return sum(ITEMS[r["item"]]["protection"] for r in equipped(db, "armor") if r["durability"] > 0)


def equip(db, now, inventory_id):
    """Puts an item on, or takes it off if it is already equipped."""
    row = db.execute("SELECT * FROM inventory WHERE id = ?", (inventory_id,)).fetchone()
    if not row:
        raise GameError("error.item_not_found")
    item = ITEMS[row["item"]]
    if item["type"] not in ("weapon", "armor"):
        raise GameError("error.cannot_equip")
    if row["equipped"]:
        db.execute("UPDATE inventory SET equipped = 0 WHERE id = ?", (inventory_id,))
    else:
        # Only one piece per slot (head, body, …) may be equipped.
        for other in db.execute("SELECT * FROM inventory WHERE equipped = 1").fetchall():
            if ITEMS[other["item"]].get("slot") == item["slot"]:
                db.execute("UPDATE inventory SET equipped = 0 WHERE id = ?", (other["id"],))
        db.execute("UPDATE inventory SET equipped = 1 WHERE id = ?", (inventory_id,))
    db.commit()


# ---------------------------------------------------------------------------
# XP, levels, drops
# ---------------------------------------------------------------------------
def give_xp(db, now, amount, messages):
    p = player(db)
    xp, level, hp, best = p["xp"] + amount, p["level"], p["hp"], p["best_level"]
    if amount < 0:
        set_player(db, xp=max(0, xp))   # unchecking a quest: XP is gone, but you never lose a level
        return
    while xp >= xp_needed(level):
        xp -= xp_needed(level)
        level += 1
        hp = HP_MAX
        messages.append(msg("msg.level_up", level=level))
        event(db, now, "event.level_up", level=level)
        if level > best:   # drops only for a new highest level, otherwise dying and re-leveling would pay off
            best = level
            drop(db, now, "level", messages)
    set_player(db, xp=xp, level=level, hp=hp, best_level=best)

    pt = pet(db)
    if pt:  # the pet learns along: half the XP
        pet_xp, pet_level = pt["xp"] + amount // 2, pt["level"]
        while pet_xp >= 100 * pet_level:
            pet_xp -= 100 * pet_level
            pet_level += 1
            messages.append(msg("msg.pet_level_up", level=pet_level, **pet_params(pt)))
        db.execute("UPDATE pet SET xp = ?, level = ? WHERE id = 1", (pet_xp, pet_level))


def drop(db, now, source, messages):
    """A random item, rarity according to DROP_TABLES[source]."""
    table = DROP_TABLES[source]
    rarity = rng.choices(list(table), weights=list(table.values()))[0]
    key = rng.choice([k for k, v in ITEMS.items() if v["rarity"] == rarity])
    db.execute("INSERT INTO inventory (item) VALUES (?)", (key,))
    messages.append(msg("msg.found", item=key, rarity=rarity))
    event(db, now, "event.found", item=key)


# ---------------------------------------------------------------------------
# Quests
# ---------------------------------------------------------------------------
def add_quest(db, now, title, kind, weight=2, rhythm_expr="* * *", due=None, source="app", start=None):
    """Creates a quest. Dailies get a rhythm (see rhythm.py) and a date from which
    they count and cause damage when missed."""
    title = (title or "").strip()
    if not title:
        raise GameError("error.title_missing")
    if kind not in ("daily", "todo"):
        raise GameError("error.bad_kind")
    weight = int(weight)
    if weight not in (1, 2, 3):
        raise GameError("error.bad_weight")
    today = game_day(now).isoformat()
    if kind == "daily":
        rhythm_expr = (rhythm_expr or "* * *").strip()
        try:
            rhythm.parse(rhythm_expr)
        except rhythm.RhythmError as e:
            raise GameError(e.key, **e.params) from None
        start = start or today
        date.fromisoformat(start)   # checks the format
        if start < today:
            raise GameError("error.start_in_past")
        due = None
    else:
        rhythm_expr, start = "* * *", None
        if due:
            date.fromisoformat(due)
    cur = db.execute(
        "INSERT INTO quests (title, kind, weight, rhythm, start_day, due, created_day, source)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (title, kind, weight, rhythm_expr, start, due or None, today, source))
    db.commit()
    return cur.lastrowid


def scheduled_on(quest, day):
    """Is the daily due on `day`? Only from its start date on, then according to its rhythm."""
    if (quest["start_day"] or quest["created_day"]) > day:
        return False
    return rhythm.matches(quest["rhythm"], date.fromisoformat(day))


def is_done(db, quest, day):
    if quest["kind"] == "todo":
        return quest["done_day"] is not None
    return db.execute("SELECT 1 FROM completions WHERE quest_id = ? AND day = ?",
                      (quest["id"], day)).fetchone() is not None


def check_quest(db, now, quest_id, done=None):
    """Checks a quest off or takes the check mark back. done=True/False forces a state
    (for Home Assistant, so calling it twice does no harm)."""
    today = game_day(now).isoformat()
    q = db.execute("SELECT * FROM quests WHERE id = ? AND deleted_from IS NULL", (quest_id,)).fetchone()
    if not q:
        raise GameError("error.quest_not_found")
    was = is_done(db, q, today)
    target = (not was) if done is None else bool(done)
    messages = []
    if target == was:
        return messages
    if q["kind"] == "daily":
        if player(db)["settled_until"] >= today:
            raise GameError("error.day_closed", hour=DAY_CHANGE_HOUR)
        if not scheduled_on(q, today):
            raise GameError("error.not_due_today")
        if target:
            db.execute("INSERT INTO completions (quest_id, day) VALUES (?, ?)", (q["id"], today))
        else:
            db.execute("DELETE FROM completions WHERE quest_id = ? AND day = ?", (q["id"], today))
    else:
        db.execute("UPDATE quests SET done_day = ? WHERE id = ?", (today if target else None, q["id"]))

    sign = 1 if target else -1
    gold = max(0, player(db)["gold"] + sign * GOLD_PER_WEIGHT * q["weight"])
    set_player(db, gold=gold)
    give_xp(db, now, sign * XP_PER_WEIGHT * q["weight"], messages)
    db.commit()
    return messages


def delete_quest(db, now, quest_id):
    # A quest deleted today still counts today. Otherwise you could quickly delete
    # everything unfinished in the evening and escape the boss.
    tomorrow = (game_day(now) + timedelta(days=1)).isoformat()
    db.execute("UPDATE quests SET deleted_from = ? WHERE id = ? AND deleted_from IS NULL",
               (tomorrow, quest_id))
    db.commit()


# ---------------------------------------------------------------------------
# Daily settlement
# ---------------------------------------------------------------------------
def settle(db, now):
    """Prepares the battle for every past game day and starts expired auto battles.
    Runs on every request to the app. No scheduler is needed, so it does not matter
    if the server was off for a while (restart, update): missed days are caught up
    on the next request."""
    create_if_new(db, now)
    today = game_day(now)
    day = date.fromisoformat(player(db)["settled_until"]) + timedelta(days=1)
    while day < today:
        prepare_day(db, day.isoformat())
        set_player(db, settled_until=day.isoformat())
        day += timedelta(days=1)
    db.commit()
    auto_battles(db, now)


def close_day(db, now):
    """Fight earlier in the evening: today is settled right away."""
    today = game_day(now).isoformat()
    if player(db)["settled_until"] >= today:
        raise GameError("error.already_closed")
    prepare_day(db, today)
    set_player(db, settled_until=today)
    db.commit()


def counts_on(quest, day):
    return quest["created_day"] <= day and (quest["deleted_from"] is None or quest["deleted_from"] > day)


def prepare_day(db, day):
    """Looks at what was done and missed on `day` and sets up the battle from it."""
    if db.execute("SELECT 1 FROM pauses WHERE day = ?", (day,)).fetchone():
        db.execute("INSERT OR REPLACE INTO days (day, planned, done, pause) VALUES (?, 0, 0, 1)", (day,))
        return

    attacks, hits, planned, done = [], [], 0, 0
    for q in db.execute("SELECT * FROM quests").fetchall():
        if not counts_on(q, day):
            continue
        w = q["weight"]
        if q["kind"] == "daily":
            if not scheduled_on(q, day):
                continue
            if is_done(db, q, day):
                hits.append(q)
                planned, done = planned + w, done + w
            else:
                attacks.append(q)
                planned += w
        else:
            due = q["due"] is not None and q["due"] <= day
            if q["done_day"] == day:
                hits.append(q)
                if due:
                    planned, done = planned + w, done + w
            elif due and (q["done_day"] is None or q["done_day"] > day):
                attacks.append(q)   # overdue to-dos attack again every day
                planned += w

    db.execute("INSERT OR REPLACE INTO days (day, planned, done, pause) VALUES (?, ?, ?, 0)",
               (day, planned, done))
    if not attacks and not hits:
        return

    rng.shuffle(attacks)
    # Turns: one before every boss attack. Without a miss, 10 % of the quests (rounded up).
    turns = len(attacks) or math.ceil((len(attacks) + len(hits)) * TURNS_PERFECT_DAY)
    plan = {
        "planned": planned,
        "turns": turns,
        # Daily budget: sum of the weights of all completed quests. It is spread over the turns
        # so a bad day with many turns does not deal more damage to the boss than a good one.
        "budget": sum(q["weight"] for q in hits),
        # share: how much of a "fully missed day" this attack is worth.
        # That way a missed day always hurts the same, no matter how many quests you have.
        "attacks": [{"title": q["title"], "weight": q["weight"], "share": q["weight"] / planned}
                    for q in attacks],
        "done": [q["title"] for q in hits],
    }
    state = {"attack_i": 0, "turn_i": 0, "shield": None, "blocked": 0,
             "was_hit": False, "log": [], "result": None}
    deadline = datetime.combine(date.fromisoformat(day) + timedelta(days=1), time(BATTLE_DEADLINE_HOUR))
    db.execute("INSERT OR REPLACE INTO battles (day, status, deadline, plan, state) VALUES (?, 'open', ?, ?, ?)",
               (day, deadline.isoformat(), json.dumps(plan), json.dumps(state)))


# ---------------------------------------------------------------------------
# Boss and pet
# ---------------------------------------------------------------------------
def boss_hp_for(db, level):
    """Boss HP so that it falls within a week at about 75 % completed quests."""
    per_day = sum(q["weight"] * rhythm.frequency(q["rhythm"], date.today())
                  for q in db.execute("SELECT * FROM quests WHERE kind = 'daily' AND deleted_from IS NULL"))
    per_day = max(3, per_day + 1)   # +1 for to-dos
    return max(60, round(7 * per_day * (base_damage(level) + 2) * 0.55))


def active_boss(db, day):
    """The boss you fight on game day `day`. Creates a new one if needed."""
    b = db.execute("SELECT * FROM bosses WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
    if b and b["end_day"] < day:
        db.execute("UPDATE bosses SET status = 'fled' WHERE id = ?", (b["id"],))
        event(db, datetime.now(), "event.boss_fled", boss=b["key"])
        b = None
    if not b:
        key = rng.choice(list(BOSSES))
        hp = boss_hp_for(db, player(db)["level"])
        db.execute("INSERT INTO bosses (key, strength, hp_max, hp, start_day, end_day)"
                   " VALUES (?, ?, ?, ?, ?, ?)",
                   (key, BOSSES[key]["strength"], hp, hp, day, day_plus(day, 6)))
        b = db.execute("SELECT * FROM bosses WHERE status = 'active' ORDER BY id DESC LIMIT 1").fetchone()
    return b


def boss_view(b):
    """What the app needs to show a boss."""
    return dict(b) | {"image": BOSSES[b["key"]]["image"]}


def care(db, day):
    """The pet's care = completion rate of the 7 days before `day` (0 to 1)."""
    row = db.execute("SELECT SUM(done) AS done, SUM(planned) AS planned FROM days"
                     " WHERE day < ? AND day >= ? AND planned > 0",
                     (day, day_plus(day, -7))).fetchone()
    if not row["planned"]:
        return 0.5
    return row["done"] / row["planned"]


def is_sad(p, day):
    return p["sad_until"] is not None and day <= p["sad_until"]


def pet_damage(db, day):
    p = pet(db)
    factor = max(0.1, care(db, day))
    if is_sad(p, day):
        factor *= SAD_FACTOR
    return max(1, round((4 + 2 * p["level"]) * factor))


# ---------------------------------------------------------------------------
# Battle
# ---------------------------------------------------------------------------
def read_plan(battle):
    """Reads the stored plan. If the format ever changes, older battles get converted here."""
    return json.loads(battle["plan"])


def max_damage(db, level, plan):
    """Highest damage of one turn (slider exactly in the middle, full HP)."""
    if not plan["turns"]:
        return 0
    return (base_damage(level) + weapon_bonus(db)) * plan["budget"] / plan["turns"]


def open_battle(db):
    return db.execute("SELECT * FROM battles WHERE status = 'open' ORDER BY day LIMIT 1").fetchone()


def fatigue(hp):
    """1.0 at full HP, 0.7 at 0 HP."""
    return 1 - FATIGUE_MAX * (1 - hp / HP_MAX)


def info(key, **params):
    """A message in the battle that is not a hit (found item, streak, …)."""
    return {"who": "info", "damage": 0, **msg(key, **params)}


def battle_turn(db, now, action, quality=0.0, inventory_id=None):
    """One turn: you (attack, item or continue), then your pet, then the boss.
    `quality` comes from the slider: 1.0 = exactly in the middle, 0.15 = missed."""
    b = open_battle(db)
    if not b:
        raise GameError("error.no_battle")
    plan, st = read_plan(b), json.loads(b["state"])
    messages = []
    day = b["day"]
    boss = active_boss(db, day)
    boss_hp = boss["hp"]
    p = player(db)
    hp = p["hp"]
    turns_left = plan["turns"] - st["turn_i"]

    # --- 1. Your turn ---
    if action == "attack":
        if turns_left <= 0:
            raise GameError("error.no_turns_left")
        st["turn_i"] += 1
        q = min(1.0, max(0.0, float(quality)))
        damage = round(max_damage(db, p["level"], plan) * q * fatigue(hp))
        boss_hp -= damage
        key = "battle.you_hit" if plan["budget"] else "battle.no_strength"
        messages.append({"who": "you", "damage": damage, "quality": q, **msg(key, damage=damage)})
        if pet(db) and boss_hp > 0:
            pd = pet_damage(db, day)
            boss_hp -= pd
            messages.append({"who": "pet", "damage": pd, **msg("battle.pet_bites", damage=pd, **pet_params(pet(db)))})
    elif action == "item":
        m = use_item(db, now, inventory_id, st)
        if turns_left > 0:
            st["turn_i"] += 1   # an item costs your turn
        messages.append({"who": "you", "damage": 0, **m})
        hp = player(db)["hp"]
    elif action == "continue":
        if turns_left > 0:
            raise GameError("error.turns_left")
    else:
        raise GameError("error.unknown_action")

    db.execute("UPDATE bosses SET hp = ? WHERE id = ?", (max(0, boss_hp), boss["id"]))
    if boss_hp <= 0:
        boss_defeated(db, now, boss, messages)
        return end_battle(db, now, b, plan, st, "victory", messages)

    # --- 2. The boss's turn ---
    if st["attack_i"] < len(plan["attacks"]):
        attack = plan["attacks"][st["attack_i"]]
        st["attack_i"] += 1
        raw = HP_MAX * DAMAGE_FULL_MISSED_DAY * attack["share"] * boss["strength"]
        if st["shield"] == "joker":
            st["blocked"] += 1
            messages.append({"who": "boss", "damage": 0,
                             **msg("battle.joker_blocks", boss=boss["key"], quest=attack["title"])})
        else:
            damage = raw * (1 - protection_percent(db) / 100)
            if st["shield"] == "half":
                damage /= 2
            damage = max(1, round(damage))
            hp -= damage
            st["was_hit"] = True
            messages.append({"who": "boss", "damage": damage,
                             **msg("battle.boss_hits", boss=boss["key"], quest=attack["title"], damage=damage)})
            wear(db, now, damage, messages)
        st["shield"] = None
        set_player(db, hp=max(0, hp))
        if hp <= 0:
            return end_battle(db, now, b, plan, st, "death", messages)

    finished = st["attack_i"] >= len(plan["attacks"]) and st["turn_i"] >= plan["turns"]
    if finished:
        return end_battle(db, now, b, plan, st, "normal", messages)
    st["log"] = (st["log"] + [msg(m["key"], **m["params"]) for m in messages])[-30:]
    db.execute("UPDATE battles SET state = ? WHERE day = ?", (json.dumps(st), day))
    db.commit()
    return {"messages": messages, "over": False}


def wear(db, now, damage, messages):
    """A random equipped armor piece takes part of the hit."""
    pieces = [r for r in equipped(db, "armor") if r["durability"] > 0]
    if not pieces:
        return
    piece = rng.choice(pieces)
    new = max(0, piece["durability"] - max(1, round(damage * WEAR_SHARE)))
    db.execute("UPDATE inventory SET durability = ? WHERE id = ?", (new, piece["id"]))
    if new == 0:
        messages.append(info("battle.broken", item=piece["item"]))
        event(db, now, "event.broken", item=piece["item"])


def boss_defeated(db, now, boss, messages):
    db.execute("UPDATE bosses SET status = 'defeated', hp = 0 WHERE id = ?", (boss["id"],))
    found = [msg("battle.boss_defeated", boss=boss["key"], xp=BOSS_WIN_XP, gold=BOSS_WIN_GOLD)]
    event(db, now, "event.boss_defeated", boss=boss["key"])
    set_player(db, gold=player(db)["gold"] + BOSS_WIN_GOLD)
    give_xp(db, now, BOSS_WIN_XP, found)
    drop(db, now, "boss", found)
    if not pet(db):
        species = rng.choice(PETS)
        db.execute("INSERT INTO pet (id, species) VALUES (1, ?)", (species,))
        found.append(msg("battle.egg_hatched", species=species))
        event(db, now, "event.pet_hatched", species=species)
    messages.extend({"who": "info", "damage": 0, **m} for m in found)


def death(db, now, battle_day, messages):
    p = player(db)
    new_level = max(1, p["level"] - 1)
    lost = [msg("battle.you_died", level=new_level)]
    set_player(db, level=new_level, xp=0, gold=p["gold"] // 2, streak=0, hp=HP_MAX,
               died_on=game_day(now).isoformat())
    pt = pet(db)
    if pt:
        days = 1 + round(3 * (1 - care(db, battle_day)))   # 1 day with the best care, 4 with bad care
        db.execute("UPDATE pet SET sad_until = ? WHERE id = 1", (day_plus(battle_day, days),))
        lost.append(msg("battle.pet_sad", days=days, **pet_params(pt)))
    items = db.execute("SELECT * FROM inventory").fetchall()
    if items and rng.random() < DEATH_ITEM_LOSS_CHANCE:
        gone = rng.choice(items)
        db.execute("DELETE FROM inventory WHERE id = ?", (gone["id"],))
        lost.append(msg("battle.item_lost", item=gone["item"]))
    event(db, now, "event.died")
    messages.extend({"who": "info", "damage": 0, **m} for m in lost)


def end_battle(db, now, b, plan, st, result, messages):
    if result == "death":
        death(db, now, b["day"], messages)
    else:
        p = player(db)
        # The streak only holds if not a single attack got through (jokers count as blocked).
        if plan["planned"] > 0:
            if st["blocked"] == len(plan["attacks"]):
                streak = p["streak"] + 1
                set_player(db, streak=streak, best_streak=max(streak, p["best_streak"]))
                extra = [msg("battle.streak", days=streak)]
                if streak in STREAK_MILESTONES:
                    drop(db, now, "streak", extra)
                messages.extend({"who": "info", "damage": 0, **m} for m in extra)
            elif p["streak"] > 0:
                set_player(db, streak=0)
                messages.append(info("battle.streak_broken", days=p["streak"]))
        if not plan["attacks"]:
            set_player(db, hp=min(HP_MAX, player(db)["hp"] + HEAL_GOOD_DAY))
            messages.append(info("battle.good_day", hp=HEAL_GOOD_DAY))
    st["result"] = result
    st["log"] = (st["log"] + [msg(m["key"], **m["params"]) for m in messages])[-30:]
    db.execute("UPDATE battles SET status = 'done', state = ? WHERE day = ?", (json.dumps(st), b["day"]))
    event(db, now, "event.battle_over", day=b["day"], result=result)
    db.commit()
    return {"messages": messages, "over": True, "result": result}


def auto_battles(db, now):
    """Battles whose deadline has passed run on their own with weak hits."""
    while True:
        b = open_battle(db)
        if not b or now.isoformat() < b["deadline"]:
            return
        result = {"over": False}
        while not result["over"]:
            st, plan = json.loads(b["state"]), read_plan(b)
            action = "attack" if st["turn_i"] < plan["turns"] else "continue"
            result = battle_turn(db, now, action, AUTO_BATTLE_HIT)
            b = db.execute("SELECT * FROM battles WHERE day = ?", (b["day"],)).fetchone()
        event(db, now, "event.auto_battle", day=b["day"])
        db.commit()


# ---------------------------------------------------------------------------
# Using items, shop, pause
# ---------------------------------------------------------------------------
def use_item(db, now, inventory_id, battle_state=None):
    """Uses a consumable. Joker and half shield only work in battle."""
    row = db.execute("SELECT * FROM inventory WHERE id = ?", (inventory_id,)).fetchone()
    if not row:
        raise GameError("error.item_not_found")
    item = ITEMS[row["item"]]
    if item["type"] != "consumable":
        raise GameError("error.cannot_use")
    effect = item["effect"]
    if effect == "heal":
        hp = min(HP_MAX, player(db)["hp"] + item["value"])
        set_player(db, hp=hp)
        result = msg("msg.healed", item=row["item"], hp=hp)
    elif effect == "repair":
        pieces = sorted(equipped(db, "armor"), key=lambda r: r["durability"])
        if not pieces or pieces[0]["durability"] >= 100:
            raise GameError("error.nothing_to_repair")
        new = min(100, pieces[0]["durability"] + item["value"])
        db.execute("UPDATE inventory SET durability = ? WHERE id = ?", (new, pieces[0]["id"]))
        result = msg("msg.repaired", item=pieces[0]["item"], durability=new)
    elif effect in ("joker", "half"):
        if battle_state is None:
            raise GameError("error.only_in_battle", item=row["item"])
        if battle_state["shield"]:
            raise GameError("error.shield_active")
        battle_state["shield"] = effect
        result = msg("msg.shield_on", item=row["item"])
    else:
        raise GameError("error.unknown_effect")
    db.execute("DELETE FROM inventory WHERE id = ?", (inventory_id,))
    db.commit()
    return result


def buy(db, now, item_key):
    item = ITEMS.get(item_key)
    if not item or "price" not in item:
        raise GameError("error.not_in_shop")
    p = player(db)
    if p["gold"] < item["price"]:
        raise GameError("error.not_enough_gold")
    set_player(db, gold=p["gold"] - item["price"])
    db.execute("INSERT INTO inventory (item) VALUES (?)", (item_key,))
    db.commit()


def add_reward(db, title, price):
    title, price = (title or "").strip(), int(price or 0)
    if not title or price < 1:
        raise GameError("error.reward_invalid")
    db.execute("INSERT INTO rewards (title, price) VALUES (?, ?)", (title, price))
    db.commit()


def buy_reward(db, now, reward_id):
    r = db.execute("SELECT * FROM rewards WHERE id = ?", (reward_id,)).fetchone()
    if not r:
        raise GameError("error.reward_not_found")
    p = player(db)
    if p["gold"] < r["price"]:
        raise GameError("error.not_enough_gold")
    set_player(db, gold=p["gold"] - r["price"])
    event(db, now, "event.reward_bought", title=r["title"], price=r["price"])
    db.commit()


def rename_pet(db, name):
    name = (name or "").strip()[:30]
    if not name:
        raise GameError("error.name_missing")
    db.execute("UPDATE pet SET name = ? WHERE id = 1", (name,))
    db.commit()


def set_pause(db, now, day, on=True):
    """Sick or on holiday: only for coming days, never in hindsight."""
    date.fromisoformat(day)
    today = game_day(now)
    if day <= today.isoformat():
        raise GameError("error.pause_tomorrow")
    if day > (today + timedelta(days=PAUSE_MAX_DAYS_AHEAD)).isoformat():
        raise GameError("error.pause_too_far", days=PAUSE_MAX_DAYS_AHEAD)
    if on:
        db.execute("INSERT OR IGNORE INTO pauses (day) VALUES (?)", (day,))
    else:
        db.execute("DELETE FROM pauses WHERE day = ?", (day,))
    db.commit()


# ---------------------------------------------------------------------------
# Overviews for the app and Home Assistant
# ---------------------------------------------------------------------------
def visible_quests(db, today):
    result = []
    for q in db.execute("SELECT * FROM quests WHERE deleted_from IS NULL ORDER BY kind, weight DESC, id"):
        if q["kind"] == "todo" and q["done_day"] and q["done_day"] < today:
            continue   # hide old completed to-dos
        d = dict(q)
        d["done"] = is_done(db, q, today)
        d["due_today"] = q["kind"] == "todo" or scheduled_on(q, today)
        d["rhythm_parts"] = rhythm.describe(q["rhythm"]) if q["kind"] == "daily" else None
        d["starts_later"] = q["kind"] == "daily" and (q["start_day"] or "") > today
        d["overdue"] = q["kind"] == "todo" and not d["done"] and bool(q["due"]) and q["due"] < today
        result.append(d)
    return result


def inventory_view(rows):
    return [dict(r) | {"info": ITEMS[r["item"]]} for r in rows]


def state(db, now):
    """Everything the app needs for its screens."""
    today = game_day(now).isoformat()
    p = dict(player(db))
    p.update(hp_max=HP_MAX, xp_needed=xp_needed(p["level"]),
             attack=base_damage(p["level"]) + weapon_bonus(db), protection=protection_percent(db))
    pt = pet(db)
    if pt:
        pt = dict(pt)
        pt.update(care=round(care(db, today) * 100), sad=is_sad(pt, today))
    boss = active_boss(db, today)
    db.commit()
    b = open_battle(db)
    return {
        "today": today,
        "day_change_hour": DAY_CHANGE_HOUR,
        "closed": p["settled_until"] >= today,
        "player": p,
        "pet": pt,
        "boss": boss_view(boss),
        "battle_open": b is not None,
        "battle_deadline": b["deadline"] if b else None,
        "quests": visible_quests(db, today),
        "inventory": inventory_view(db.execute("SELECT * FROM inventory ORDER BY item")),
        "shop": [{"key": k, **v} for k, v in ITEMS.items() if "price" in v],
        "rewards": [dict(r) for r in db.execute("SELECT * FROM rewards ORDER BY price")],
        "pauses": [r["day"] for r in db.execute("SELECT day FROM pauses WHERE day > ? ORDER BY day", (today,))],
        "events": [{"time": e["time"], "key": e["key"], "params": json.loads(e["params"])}
                   for e in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 30")],
    }


def battle_view(db, now):
    b = open_battle(db)
    if not b:
        return None
    plan, st = read_plan(b), json.loads(b["state"])
    p = player(db)
    boss = active_boss(db, b["day"])
    db.commit()
    pt = pet(db)
    return {
        "day": b["day"],
        "deadline": b["deadline"],
        # How often and how hard the boss strikes stays secret.
        "turns_left": plan["turns"] - st["turn_i"],
        "turns": plan["turns"],
        "perfect": not plan["attacks"],
        "budget": plan["budget"],
        "max_damage": round(max_damage(db, p["level"], plan)),
        "shield": st["shield"],
        "log": st["log"],
        "player": {"hp": p["hp"], "hp_max": HP_MAX, "level": p["level"], "fatigue": round(fatigue(p["hp"]), 2)},
        "boss": {k: v for k, v in boss_view(boss).items() if k in ("key", "image", "hp", "hp_max")},
        "pet": ({"name": pt["name"], "species": pt["species"], "sad": is_sad(pt, b["day"])} if pt else None),
        "items": [i for i in inventory_view(db.execute("SELECT * FROM inventory"))
                  if i["info"]["type"] == "consumable"],
    }


def ha_status(db, now):
    """Compact values for Home Assistant sensors."""
    today = game_day(now).isoformat()
    p = player(db)
    quests = visible_quests(db, today)
    open_quests = [q for q in quests if q["due_today"] and not q["done"]
                   and (q["kind"] == "daily" or (q["due"] and q["due"] <= today))]
    pt = pet(db)
    boss = active_boss(db, today)
    db.commit()
    return {
        "level": p["level"], "xp": p["xp"], "xp_needed": xp_needed(p["level"]),
        "gold": p["gold"], "hp": p["hp"], "hp_max": HP_MAX,
        "streak": p["streak"], "best_streak": p["best_streak"],
        "open_today": len(open_quests),
        "open_titles": [q["title"] for q in open_quests],
        "overdue": sum(1 for q in quests if q["overdue"]),
        "day_closed": p["settled_until"] >= today,
        "battle_open": open_battle(db) is not None,
        "died_today": p["died_on"] == today,
        "pause_today": db.execute("SELECT 1 FROM pauses WHERE day = ?", (today,)).fetchone() is not None,
        "boss": boss["key"], "boss_hp": boss["hp"], "boss_hp_max": boss["hp_max"],
        "pet": (pt["name"] or pt["species"]) if pt else None,
        "pet_sad": bool(pt and is_sad(pt, today)),
        "care": round(care(db, today) * 100),
    }


def ha_complete(db, now, quest_id=None, title=None):
    """For Home Assistant: check off by id or title. Doing it twice does no harm."""
    if quest_id is None:
        today = game_day(now).isoformat()
        found = [q for q in visible_quests(db, today)
                 if q["title"].casefold() == (title or "").strip().casefold() and not q["done"]]
        if not found:
            raise GameError("error.no_open_quest", title=title)
        quest_id = found[0]["id"]
    return check_quest(db, now, quest_id, done=True)
