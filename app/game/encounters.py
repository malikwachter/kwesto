"""Random encounters: now and then someone turns up in the morning (a fairy, a merchant, a robber …).

Once a day, when the day before is settled (day.prepare_day), the game rolls whether someone comes:
  nothing in the first week; then 3 % to 30 % a day, only by level (high levels take long, that needs some life),
  + 10 % when things go really badly; never on a pause day, at most 2 in 7 days, 2 days apart.
Who comes: every encounter whose condition fits, drawn by weight. The weights follow the situation:
  need (0..1) = how badly things go (HP, done rate, no gold, a recent death): help comes then,
  luck (0..1) = how well things go: only then come encounters that can cost something,
  so nobody is kicked when down. The difficulty scales help and challenges (ENC_DIFFICULTY).
An encounter waits ENC_STAY_DAYS for an answer (pause days stop the clock), then moves on.
A robber who is not faced strikes when he leaves. Effects that last for days (bard, map, …) are the
row's `until`: core.running_encounter finds them, pay(), the pet and the battle ask it.
Rare and unpredictable on purpose: a short bonus (the bounty on an overdue to-do) is a nudge,
never a reward for missing, because nobody can call it up.
"""
import json
from datetime import date, datetime

from items import ENCOUNTERS, ITEMS, LOOT, SKIN_TONES

from .knobs import (CAL_HARVEST, CAL_RESOLUTION, CAL_WARMTH, DIFFICULTIES, ENC_AVERAGE_DAYS, ENC_BARD, ENC_BUY_RESERVE, ENC_CAULDRON_DAYS, ENC_CHANCE, ENC_CURVE,
                    ENC_DIFFICULTY, ENC_DIG, ENC_FAIRY_HP, ENC_HEALER_PRICE, ENC_HIT, ENC_GOBLIN, ENC_GOBLIN_CHEAT, ENC_LETTER, ENC_LETTER_TARGET_MAX,
                    ENC_LEVEL_DAYS, ENC_LIBRARIAN, ENC_MAP, ENC_MAX_PER_WEEK, ENC_MIN_GAP, ENC_NEED_CHANCE,
                    ENC_NEED_HP, ENC_PLAYMATE, ENC_REF_PACE, ENC_REPLACE_AFTER, ENC_RIVAL, ENC_ROBBER, ENC_SPRING_HP,
                    ENC_STAR_NEW_MOON, ENC_START_DAYS, ENC_STAY_DAYS, ENC_TRADER_CHANCE, ENC_TRADER_EPIC,
                    ENC_TRADER_POTION, ENC_TRADER_POTIONS, ENC_TRADER_RARE, ENC_TRADER_WEEKEND,
                    ENC_TRAINER_LEVEL_MAX, ENC_TRAINER_PRICE, ENC_TRAINER_SHARE, ENC_TRAINER_STUCK, ENC_UPGRADES, ENC_VETERAN_SHARE, GOLD_PER_WEIGHT,
                    FEED_CARE, HP_MAX)
from .core import (add_gold, add_item, day_plus, difficulty_on, drop, equipped, event, GameError, give_xp,
                   is_pause, msg, pet, pet_params, player, rng, running_encounter, set_player, today_of,
                   xp_needed)
from .calendar import is_new_moon, season, SEASON_GOODS
from .pets import care, care_percent, eat, is_lonely, is_sad, pet_now


# How many days each running effect lasts at most (counted from the day it starts), for cap_running().
MAP_DAYS = 30
RUNNING_DAYS = {
    "encounters": {"librarian": ENC_LIBRARIAN[1], "playmate": ENC_PLAYMATE[1], "map": MAP_DAYS, "bard": ENC_BARD[1],
                   "letter": ENC_LETTER[1], "cauldron": ENC_CAULDRON_DAYS},
    "calendar": {"harvest_basket": CAL_HARVEST[1], "hot_water_bottle": CAL_WARMTH[1] + 1,   # its mornings come after
                 "resolution": CAL_RESOLUTION[0]},
}


def cap_running(db, uid, today):
    """After importing a file this server can't check (from another server): a running effect lasts at most
    its normal length from today on. A changed file could otherwise hold a harvest basket until 2099."""
    for table, days in RUNNING_DAYS.items():
        for key, n in days.items():
            db.execute(f"UPDATE {table} SET until = ? WHERE user_id = ? AND key = ? AND until > ?",
                       (day_plus(today, n - 1), uid, key, day_plus(today, n - 1)))
    # The time without a boss after a win ends today at the latest, else no boss would ever come again.
    db.execute("UPDATE bosses SET quiet_until = ? WHERE user_id = ? AND quiet_until > ?", (today, uid, today))


# What a waiting encounter needs in its data (see arrive), and a running effect (see run_effects).
NEEDS_OPEN = {"healer": ("price",), "trainer": ("price",), "trader": ("offers",), "robber": ("gold",),
              "goblin": ("gold",), "apprentice": ("inventory_id", "item", "to", "price")}
NEEDS_RUNNING = {"letter": ("target",)}
WHOLE = ("price", "gold", "ok", "target", "inventory_id", "paid", "bought")   # whole numbers, never below 0


def data_ok(key, status, until, data):
    """Whether an encounter's data, from an imported file, is what the game reads. A changed file could
    otherwise hold a merchant without goods (the page fails to load), a letter without a target (the day
    can't be settled) or a negative price (paying it gives gold)."""
    def whole(v):
        return isinstance(v, int) and not isinstance(v, bool) and v >= 0
    needs = NEEDS_OPEN.get(key, ()) if status == "open" else NEEDS_RUNNING.get(key, ()) if until else ()
    if any(n not in data for n in needs) or any(not whole(data[n]) for n in WHOLE if n in data):
        return False
    if "skin" in data and not (whole(data["skin"]) and data["skin"] < SKIN_TONES):
        return False
    if any(n in data and data[n] not in ITEMS for n in ("item", "to")):   # the apprentice's and the dig's item
        return False
    odds = data.get("odds", 0)   # the goblin's: never better than his best offer
    if isinstance(odds, bool) or not isinstance(odds, (int, float)) or not 0 <= odds <= ENC_GOBLIN[2]:
        return False
    offers = data.get("offers", {})
    return isinstance(offers, dict) and all(
        k in ITEMS and isinstance(v, list) and len(v) == 2 and all(whole(x) for x in v) for k, v in offers.items())


# ---------------------------------------------------------------------------
# The situation: what the conditions and weights look at
# ---------------------------------------------------------------------------
def clamp(x):
    return max(0.0, min(1.0, x))


def days_since_level_up(db, uid, day):
    """Played days from the last level-up (the chronicle knows it) to `day`. Pause days don't count: after a
    holiday nobody is stuck, they were just away. Never levelled up yet = 0."""
    row = db.execute("SELECT time FROM events WHERE user_id = ? AND key = 'event.level_up' ORDER BY id DESC LIMIT 1",
                     (uid,)).fetchone()
    if not row:
        return 0
    last = today_of(db, uid, datetime.fromisoformat(row["time"])).isoformat()
    paused = db.execute("SELECT COUNT(*) FROM days WHERE user_id = ? AND day > ? AND day < ? AND pause != 0",
                        (uid, last, day)).fetchone()[0]
    return (date.fromisoformat(day) - date.fromisoformat(last)).days - paused


def situation(db, uid, day):
    """Everything the roll needs on the morning of `day` (the new game day), as a dict."""
    p, pt = player(db, uid), pet(db, uid)
    recent = db.execute("SELECT done FROM days WHERE user_id = ? AND day < ? AND day >= ? AND pause = 0",
                        (uid, day, day_plus(day, -ENC_AVERAGE_DAYS))).fetchall()
    # Gold per day from the weights done, not from the bank: buying something is no smaller income.
    done = sum(r["done"] for r in recent) / len(recent) if recent else 0
    pay = DIFFICULTIES[difficulty_on(db, uid, day)]["pay"]
    income = max(10, done * GOLD_PER_WEIGHT * pay)
    armor = [r["durability"] for r in equipped(db, uid, "armor")]
    inventory = [r["item"] for r in db.execute("SELECT item FROM inventory WHERE user_id = ?", (uid,))]
    died = (date.fromisoformat(day) - date.fromisoformat(p["died_on"])).days if p["died_on"] else 9999
    rate = care(db, uid, day)
    c = dict(day=day, hp=p["hp"], gold=p["gold"], level=p["level"], streak=p["streak"], rate=rate, care=care_percent(db, uid, day),
             income=income, gold_days=max(0, p["gold"]) / income, level_days=xp_needed(p["level"]) / ENC_REF_PACE,
             stuck_days=days_since_level_up(db, uid, day),
             played=db.execute("SELECT COUNT(*) FROM days WHERE user_id = ? AND day < ?", (uid, day)).fetchone()[0],
             died=died, pet=pt is not None and not is_lonely(pt, day), pet_sad=bool(pt and is_sad(pt, day)),
             armor_min=min(armor) if armor else 100,
             potions=inventory.count("healing_potion"), joker="joker" in inventory,
             difficulty=difficulty_on(db, uid, day))
    c["need"] = clamp(0.45 * (1 - c["hp"] / HP_MAX) + 0.35 * (1 - rate) + 0.2 * (p["gold"] < 40)
                      + (0.4 if died <= 3 else 0))
    c["luck"] = clamp(0.4 * c["hp"] / HP_MAX + 0.4 * rate + 0.2 * min(1, c["gold_days"] / 14))
    return c


def lost_gold(db, uid, c):
    """Gold lost at the last death, if it was at most 3 days ago and the veteran hasn't come since."""
    if c["died"] > 3:
        return 0
    died_on = player(db, uid)["died_on"]
    if any(json.loads(r["data"]).get("died_on") == died_on for r in
           db.execute("SELECT data FROM encounters WHERE user_id = ? AND key = 'veteran'", (uid,))):
        return 0   # one veteran per death
    row = db.execute("SELECT params FROM events WHERE user_id = ? AND key = 'event.died' ORDER BY id DESC LIMIT 1",
                     (uid,)).fetchone()
    return max(0, json.loads(row["params"]).get("gold", 0)) if row else 0   # older deaths noted no gold


def overdue_todo(db, uid, day):
    """The oldest real overdue to-do: created before its due date and overdue already the day before.
    So a to-do made with a date in the past, or due yesterday, does not call up a bounty."""
    return db.execute("SELECT * FROM quests WHERE user_id = ? AND kind = 'todo' AND done_day IS NULL"
                      " AND deleted_from IS NULL AND due IS NOT NULL AND created_day < due AND due < ?"
                      " ORDER BY due, id LIMIT 1", (uid, day_plus(day, -1))).fetchone()


def upgrades(db, uid):
    """Equipped pieces the apprentice can make one tier better: [(inventory row, new item, price)]."""
    return [(r, *ENC_UPGRADES[r["item"]]) for r in
            db.execute("SELECT * FROM inventory WHERE user_id = ? AND equipped = 1 ORDER BY id", (uid,))
            if r["item"] in ENC_UPGRADES]


def running(db, uid, key, day):
    return running_encounter(db, uid, key, day) is not None


def ever(db, uid, key):
    return db.execute("SELECT 1 FROM encounters WHERE user_id = ? AND key = ?", (uid, key)).fetchone() is not None


# Condition and weight of every encounter: (db, uid, c) -> True/False, c -> weight.
RULES = {
    "fairy": (lambda db, uid, c: c["hp"] < 45 or c["died"] <= 3, lambda c: 3 * c["need"]),
    "witch": (lambda db, uid, c: c["hp"] < 70 and not c["potions"] and c["gold"] < 60, lambda c: 2 * c["need"]),
    "healer": (lambda db, uid, c: c["hp"] < 60 and c["gold"] >= healer_price(c["difficulty"]),
               lambda c: 1.5 * c["need"] + 0.2),
    "spring": (lambda db, uid, c: c["hp"] < 80, lambda c: 0.5 + 2 * c["need"] + c["level_days"] / 20),
    "smith": (lambda db, uid, c: c["armor_min"] < 35, lambda c: 1.5),
    "veteran": (lambda db, uid, c: lost_gold(db, uid, c) > 0, lambda c: 3.0),
    "trader": (lambda db, uid, c: c["gold"] >= 40, lambda c: 1 + min(2, c["gold_days"] / 7)),
    "playmate": (lambda db, uid, c: c["pet"], lambda c: 3.0 if c["pet_sad"] else 0.8),
    "dig": (lambda db, uid, c: c["pet"] and c["rate"] >= 0.6, lambda c: c["rate"]),
    "friend": (lambda db, uid, c: c["pet"] and c["care"] >= FEED_CARE, lambda c: 0.8),
    "kobold": (lambda db, uid, c: c["streak"] >= 14 and not c["joker"], lambda c: min(2, 0.5 + c["streak"] / 60)),
    "map": (lambda db, uid, c: not running(db, uid, "map", c["day"]) and c["rate"] >= 0.45, lambda c: 1.5),
    "trainer": (lambda db, uid, c: c["stuck_days"] >= ENC_TRAINER_STUCK[0] and c["rate"] >= ENC_TRAINER_STUCK[1]
                and c["gold"] >= trainer_price(c["level"]) + ENC_BUY_RESERVE,
                lambda c: min(ENC_TRAINER_STUCK[3], (c["stuck_days"] - ENC_TRAINER_STUCK[0]) / ENC_TRAINER_STUCK[2])),
    "bard": (lambda db, uid, c: c["luck"] >= 0.7, lambda c: 1.0),
    "star": (lambda db, uid, c: True, lambda c: 0.2 * (ENC_STAR_NEW_MOON if is_new_moon(c["day"]) else 1)),
    "bounty": (lambda db, uid, c: overdue_todo(db, uid, c["day"]) is not None, lambda c: 1.0),
    "letter": (lambda db, uid, c: c["played"] >= ENC_LETTER[0] and not ever(db, uid, "letter"), lambda c: 0.8),
    "librarian": (lambda db, uid, c: c["rate"] >= 0.5, lambda c: 0.6),
    "apprentice": (lambda db, uid, c: any(c["gold"] >= price + ENC_BUY_RESERVE for _, _, price in upgrades(db, uid)),
                   lambda c: 0.8),
    "cauldron": (lambda db, uid, c: c["luck"] >= 0.8 and c["hp"] >= 85 and c["died"] > 14, lambda c: 0.6),
    "robber": (lambda db, uid, c: c["luck"] >= 0.75 and c["hp"] >= 70 and c["died"] > 14
               and c["gold"] >= max(ENC_ROBBER[2], ENC_ROBBER[3] * c["income"]), lambda c: min(1.2, c["gold_days"] / 20)),
    "rival": (lambda db, uid, c: c["luck"] >= 0.75 and c["hp"] >= 80 and c["level"] >= 10, lambda c: 0.8),
    "goblin": (lambda db, uid, c: c["luck"] >= 0.6 and c["gold_days"] >= ENC_GOBLIN_CHEAT[0], lambda c: 0.7),
}


def healer_price(difficulty):
    return ENC_HEALER_PRICE[1] if difficulty == "hardcore" else ENC_HEALER_PRICE[0]


def trainer_price(level):
    return ENC_TRAINER_PRICE[0] + ENC_TRAINER_PRICE[1] * min(level, ENC_TRAINER_LEVEL_MAX)


def goblin_odds(gold_days):
    """The chance to win against the dice goblin: the richer you are, the more he cheats."""
    start, step, lowest = ENC_GOBLIN_CHEAT
    return max(lowest, ENC_GOBLIN[2] - step * max(0, gold_days - start))


def weight(key, c):
    rules = ENC_DIFFICULTY[c["difficulty"]]
    w = RULES[key][1](c)
    kind = ENCOUNTERS[key]["kind"]
    if kind == "help":
        w *= rules["help"]
    elif kind == "challenge":
        w *= rules["challenge"]
    if key == "trader" and date.fromisoformat(c["day"]).weekday() >= 5:
        w *= ENC_TRADER_WEEKEND   # weekend market
    return w


def chance(c):
    """The chance that someone comes on this morning."""
    if c["played"] < ENC_START_DAYS:
        return 0.0
    low, high = ENC_LEVEL_DAYS
    p = ENC_CHANCE[0] + (ENC_CHANCE[1] - ENC_CHANCE[0]) * clamp((c["level_days"] - low) / (high - low)) ** ENC_CURVE
    if ENC_DIFFICULTY[c["difficulty"]]["need_chance"] and (c["hp"] < ENC_NEED_HP or c["died"] <= 3):
        p += ENC_NEED_CHANCE
    return p


# ---------------------------------------------------------------------------
# Every morning
# ---------------------------------------------------------------------------
def open_encounter(db, uid, day):
    """The encounter waiting for an answer on `day`, or None."""
    return db.execute("SELECT * FROM encounters WHERE user_id = ? AND status = 'open' AND day <= ?"
                      " ORDER BY id DESC LIMIT 1", (uid, day)).fetchone()


def encounter_morning(db, uid, day, now):
    """Runs when game day `day` is settled (also a pause day): first the effects that look at that day
    (treasure map, letter), then the morning of the next day: a waiting encounter waits one day
    longer or moves on, and maybe someone new comes."""
    run_effects(db, uid, day, now)
    new = day_plus(day, 1)
    if is_pause(db, uid, new):
        return   # a pause day stops the clock and nobody comes
    waiting = open_encounter(db, uid, day)
    if waiting:
        waited = waiting["waited"] + 1
        db.execute("UPDATE encounters SET waited = ? WHERE id = ?", (waited, waiting["id"]))
        if waited >= ENC_STAY_DAYS:
            leave(db, uid, now, waiting, "left")
            waiting = None
    roll(db, uid, new, now, waiting)


def roll(db, uid, day, now, waiting):
    recent = db.execute("SELECT day FROM encounters WHERE user_id = ? AND day > ? ORDER BY day DESC",
                        (uid, day_plus(day, -7))).fetchall()
    if len(recent) >= ENC_MAX_PER_WEEK or (recent and recent[0]["day"] > day_plus(day, -ENC_MIN_GAP)):
        return
    if waiting and (waiting["waited"] + 1 < ENC_REPLACE_AFTER or waiting["key"] == "robber"):
        return   # too new to be replaced, and a robber doesn't step aside for anyone
    c = situation(db, uid, day)
    if rng.random() >= chance(c):
        return
    options = [(key, weight(key, c)) for key, rule in RULES.items() if rule[0](db, uid, c)]
    options = [(key, w) for key, w in options if w > 0]
    if not options:
        return
    key = rng.choices([k for k, _ in options], weights=[w for _, w in options])[0]
    if waiting:
        leave(db, uid, now, waiting, "replaced")
    arrive(db, uid, day, key, c)


def arrive(db, uid, day, key, c=None):
    """Someone turns up on `day`. What they offer is fixed now, so the card shows a price that holds."""
    c = c or situation(db, uid, day)
    data = {}
    if ENCOUNTERS[key].get("person"):
        data["skin"] = rng.randrange(SKIN_TONES)   # every visit its own skin tone, all equally likely
    if key == "healer":
        data["price"] = healer_price(c["difficulty"])
    elif key == "veteran":
        data.update(gold=round(lost_gold(db, uid, c) * ENC_VETERAN_SHARE), died_on=player(db, uid)["died_on"])
    elif key == "trader":
        offers = {"healing_potion": [ENC_TRADER_POTION, ENC_TRADER_POTIONS]}
        luck = rng.random()
        table = ENC_TRADER_EPIC if luck < ENC_TRADER_CHANCE[0] else \
            ENC_TRADER_RARE if luck < ENC_TRADER_CHANCE[0] + ENC_TRADER_CHANCE[1] else None
        if table:
            item = rng.choice(sorted(table))
            offers[item] = [table[item], 1]
        good = SEASON_GOODS[season(day)]   # the season's good, at its full price (half at the festival)
        offers[good] = [ITEMS[good]["season_price"], 1]
        data["offers"] = offers
    elif key == "trainer":
        data["price"] = trainer_price(c["level"])
    elif key == "apprentice":
        options = [u for u in upgrades(db, uid) if c["gold"] >= u[2] + ENC_BUY_RESERVE] or upgrades(db, uid)
        row, new, price = rng.choice(options)
        data.update(inventory_id=row["id"], item=row["item"], to=new, price=price)
    elif key == "bounty":
        q = overdue_todo(db, uid, day)
        data.update(quest_id=q["id"] if q else None, title=q["title"] if q else "")
    elif key == "robber":
        data["gold"] = stake_gold(c, ENC_ROBBER[0], ENC_ROBBER[1])
    elif key == "goblin":
        # The odds are fixed now, like the bet: spending gold before the throw must not improve them.
        data.update(gold=stake_gold(c, ENC_GOBLIN[0], ENC_GOBLIN[1]), odds=goblin_odds(c["gold_days"]))
    db.execute("INSERT INTO encounters (user_id, key, day, data) VALUES (?, ?, ?, ?)",
               (uid, key, day, json.dumps(data)))


def stake_gold(c, share, days):
    """What a robber takes or a goblin bets: a share of the gold, at most some days of income,
    times the difficulty's stake. At least 1."""
    gold = min(round(max(0, c["gold"]) * share), days * round(c["income"]))
    return max(1, round(gold * ENC_DIFFICULTY[c["difficulty"]]["stake"]))


def leave(db, uid, now, row, status):
    """An unanswered encounter moves on (status "left") or makes room for a new one ("replaced")."""
    db.execute("UPDATE encounters SET status = ? WHERE id = ?", (status, row["id"]))
    if row["key"] == "robber":   # not faced: he takes his share on the way out
        gold = min(json.loads(row["data"]).get("gold", 0), max(0, player(db, uid)["gold"]))
        add_gold(db, uid, -gold)
        event(db, uid, now, "event.enc.robber_robbed", gold=gold)
    else:
        event(db, uid, now, "event.enc_left", encounter=row["key"])


def run_effects(db, uid, day, now):
    """Effects that look at a settled day: the treasure map counts it, the letter is decided on its last day."""
    map_row = running_encounter(db, uid, "map", day)
    if map_row and map_row["answered"] < day and not is_pause(db, uid, day):
        row = db.execute("SELECT planned, done FROM days WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
        if row and row["planned"]:   # a day with nothing due neither counts nor breaks the map
            data = json.loads(map_row["data"])
            if row["done"] / row["planned"] >= ENC_MAP[1]:
                data["ok"] = data.get("ok", 0) + 1
                if data["ok"] >= ENC_MAP[0]:
                    drop(db, uid, now, "boss", [])
                    add_gold(db, uid, ENC_MAP[2])
                    event(db, uid, now, "event.enc.map_won", gold=ENC_MAP[2])
                    end_effect(db, map_row, day, data)
                else:
                    db.execute("UPDATE encounters SET data = ? WHERE id = ?", (json.dumps(data), map_row["id"]))
            else:
                event(db, uid, now, "event.enc.map_lost", days=data.get("ok", 0))
                end_effect(db, map_row, day, data)
    letter = running_encounter(db, uid, "letter", day)
    if letter and letter["until"] == day:
        data = json.loads(letter["data"])
        row = db.execute("SELECT SUM(done) AS done, SUM(planned) AS planned FROM days WHERE user_id = ?"
                         " AND day >= ? AND day <= ? AND planned > 0", (uid, letter["answered"], day)).fetchone()
        rate = row["done"] / row["planned"] if row["planned"] else 0
        target = min(ENC_LETTER_TARGET_MAX, data["target"])   # letters from before the cap was there
        if rate > target / 100:
            xp = round(xp_needed(player(db, uid)["level"]) * ENC_LETTER[2])
            give_xp(db, uid, now, xp, [])
            event(db, uid, now, "event.enc.letter_won", xp=xp, percent=round(rate * 100))
        else:
            event(db, uid, now, "event.enc.letter_missed", percent=round(rate * 100), target=target)


def end_effect(db, row, day, data):
    db.execute("UPDATE encounters SET until = ?, data = ? WHERE id = ?", (day, json.dumps(data), row["id"]))


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------
# What the card can answer. Gifts are taken; trades bought or declined; a challenge is accepted
# (cauldron, goblin) or fought with the slider (rival) or declined. The robber can't be declined.
ACTIONS = {"help": {"take"}, "pet": {"take"}, "bonus": {"take"}, "task": {"take"}, "trade": {"buy", "decline"},
           "cauldron": {"accept", "decline"}, "goblin": {"accept", "decline"}, "rival": {"fight", "decline"},
           "robber": {"fight"}}


def answer_encounter(db, uid, now, encounter_id, action, item=None, quality=None):
    """The player answers the waiting encounter. Returns the messages for the app."""
    today = today_of(db, uid, now).isoformat()
    row = open_encounter(db, uid, today)
    if not row or row["id"] != encounter_id:
        raise GameError("error.encounter_gone")
    key, data = row["key"], json.loads(row["data"])
    if action not in ACTIONS.get(key, ACTIONS.get(ENCOUNTERS[key]["kind"], ())):
        raise GameError("error.unknown_action")
    messages = []
    if action == "decline":
        if key == "trader" and data.get("bought"):
            finish(db, row, today, data)   # bought something, then went on: that was a visit, not a no
            return messages
        db.execute("UPDATE encounters SET status = 'declined', answered = ? WHERE id = ?", (today, row["id"]))
        note(db, uid, now, messages, "event.enc_declined", encounter=key)
        db.commit()
        return messages
    until = ANSWERS[key](db, uid, now, today, data, messages, item=item, quality=quality)
    if until != "open":
        finish(db, row, today, data, until)
    else:
        db.execute("UPDATE encounters SET data = ? WHERE id = ?", (json.dumps(data), row["id"]))
    db.commit()
    return messages


def finish(db, row, today, data, until=None):
    db.execute("UPDATE encounters SET status = 'done', answered = ?, until = ?, data = ? WHERE id = ?",
               (today, until, json.dumps(data), row["id"]))
    db.commit()


def note(db, uid, now, messages, key, **params):
    """One result: a message for the app and the same line in the chronicle."""
    messages.append(msg(key, **params))
    event(db, uid, now, key, **params)


def heal(db, uid, hp):
    before = player(db, uid)["hp"]
    set_player(db, uid, hp=min(HP_MAX, before + hp))
    return min(HP_MAX, before + hp) - before


def pay_gold(db, uid, price):
    if player(db, uid)["gold"] < price:
        raise GameError("error.not_enough_gold")
    add_gold(db, uid, -price)


def hit(quality):
    """A slider hit from the app: a number from 0 to 1, like in the battle."""
    if isinstance(quality, bool) or not isinstance(quality, (int, float)):
        raise GameError("error.unknown_action")
    return min(1.0, max(0.0, float(quality)))


# Each answer returns the last day of its effect (None = no lasting effect) or "open" (still waiting).
def do_fairy(db, uid, now, today, data, messages, **_):
    hp = ENC_FAIRY_HP[1] if player(db, uid)["hp"] < ENC_FAIRY_HP[2] else ENC_FAIRY_HP[0]
    note(db, uid, now, messages, "event.enc.fairy", hp=heal(db, uid, hp))


def do_spring(db, uid, now, today, data, messages, **_):
    note(db, uid, now, messages, "event.enc.spring", hp=heal(db, uid, ENC_SPRING_HP))


def do_witch(db, uid, now, today, data, messages, **_):
    add_item(db, uid, now, "healing_potion")
    note(db, uid, now, messages, "event.enc.witch", item="healing_potion")


def do_smith(db, uid, now, today, data, messages, **_):
    pieces = [r for r in equipped(db, uid, "armor") if r["durability"] < 100]
    for r in pieces:
        db.execute("UPDATE inventory SET durability = 100 WHERE id = ?", (r["id"],))
    note(db, uid, now, messages, "event.enc.smith", count=len(pieces))


def do_veteran(db, uid, now, today, data, messages, **_):
    add_gold(db, uid, data.get("gold", 0))
    note(db, uid, now, messages, "event.enc.veteran", gold=data.get("gold", 0))


def do_kobold(db, uid, now, today, data, messages, **_):
    add_item(db, uid, now, "joker")
    note(db, uid, now, messages, "event.enc.kobold", item="joker")


def do_librarian(db, uid, now, today, data, messages, **_):
    note(db, uid, now, messages, "event.enc.librarian", days=ENC_LIBRARIAN[1])
    return day_plus(today, ENC_LIBRARIAN[1] - 1)


def do_playmate(db, uid, now, today, data, messages, **_):
    pt = pet(db, uid)
    if not pt:
        raise GameError("error.encounter_gone")
    if is_sad(pt, today):
        db.execute("UPDATE pet SET sad_until = NULL WHERE user_id = ?", (uid,))
        note(db, uid, now, messages, "event.enc.playmate_cheered", **pet_params(pt))
        return None
    note(db, uid, now, messages, "event.enc.playmate", days=ENC_PLAYMATE[1], **pet_params(pt))
    return day_plus(today, ENC_PLAYMATE[1] - 1)


def do_dig(db, uid, now, today, data, messages, **_):
    pt = pet(db, uid)
    if not pt:
        raise GameError("error.encounter_gone")
    if rng.random() < ENC_DIG[0]:
        item = rng.choice(sorted(k for k in LOOT if ITEMS[k]["rarity"] == "common"))
        add_item(db, uid, now, item)
        data["item"] = item
        note(db, uid, now, messages, "event.enc.dig_item", item=item, **pet_params(pt))
    else:
        gold = rng.randint(ENC_DIG[1], ENC_DIG[2])
        add_gold(db, uid, gold)
        data["gold"] = gold
        note(db, uid, now, messages, "event.enc.dig_gold", gold=gold, **pet_params(pt))


def do_friend(db, uid, now, today, data, messages, **_):
    """Feeds the pet right away: nothing lands in the bag, so it can't be saved up. It is a gift, so it doesn't
    use up the day's own feeding, and it holds if the care fell while he was waiting. A pet that got lonely
    meanwhile eats from nobody: he stays (until his last day) and can be asked again once it noticed you."""
    pt = pet_now(db, uid, today)
    if not pt:
        raise GameError("error.encounter_gone")
    if is_lonely(pt, today):
        raise GameError("error.feed_lonely", **pet_params(pt))
    sad = is_sad(pt, today)
    if sad:
        db.execute("UPDATE pet SET sad_until = NULL WHERE user_id = ?", (uid,))
    note(db, uid, now, messages, "event.enc.friend_cheered" if sad else "event.enc.friend",
         level=eat(db, uid, today), **pet_params(pt))


def do_healer(db, uid, now, today, data, messages, **_):
    pay_gold(db, uid, data["price"])
    note(db, uid, now, messages, "event.enc.healer", hp=heal(db, uid, HP_MAX), gold=data["price"])


def do_trader(db, uid, now, today, data, messages, item=None, **_):
    offer = data["offers"].get(item) if isinstance(item, str) else None
    if not offer or offer[1] < 1:
        raise GameError("error.item_not_found")
    pay_gold(db, uid, offer[0])
    add_item(db, uid, now, item)
    offer[1] -= 1
    data["bought"] = data.get("bought", 0) + 1
    note(db, uid, now, messages, "event.enc.trader", item=item, gold=offer[0])
    # Everything sold: the merchant goes on. Otherwise he waits for more (or for "decline").
    return None if all(left < 1 for _, left in data["offers"].values()) else "open"


def do_trainer(db, uid, now, today, data, messages, **_):
    pay_gold(db, uid, data["price"])
    xp = round(xp_needed(player(db, uid)["level"]) * ENC_TRAINER_SHARE)
    note(db, uid, now, messages, "event.enc.trainer", xp=xp, gold=data["price"])
    give_xp(db, uid, now, xp, messages)


def do_apprentice(db, uid, now, today, data, messages, **_):
    row = db.execute("SELECT * FROM inventory WHERE id = ? AND user_id = ? AND item = ?",
                     (data["inventory_id"], uid, data["item"])).fetchone()
    if not row:
        raise GameError("error.encounter_item_gone", item=data["item"])
    pay_gold(db, uid, data["price"])
    db.execute("UPDATE inventory SET item = ?, durability = 100 WHERE id = ?", (data["to"], row["id"]))
    add_item_seen(db, uid, now, data["to"])
    note(db, uid, now, messages, "event.enc.apprentice", item=data["to"], gold=data["price"])


def add_item_seen(db, uid, now, key):
    """The upgraded piece counts as found for the logbook (add_item would add a second piece)."""
    db.execute("INSERT OR IGNORE INTO discoveries (user_id, kind, key, day) VALUES (?, 'item', ?, ?)",
               (uid, key, today_of(db, uid, now).isoformat()))


def do_map(db, uid, now, today, data, messages, **_):
    data["ok"] = 0
    note(db, uid, now, messages, "event.enc.map", days=ENC_MAP[0], percent=round(ENC_MAP[1] * 100))
    return day_plus(today, MAP_DAYS - 1)   # ends earlier: found or failed. The limit: so pauses can't keep it forever


def do_bounty(db, uid, now, today, data, messages, **_):
    q = db.execute("SELECT * FROM quests WHERE id = ? AND user_id = ? AND done_day IS NULL AND deleted_from IS NULL",
                   (data.get("quest_id"), uid)).fetchone()
    if not q:
        raise GameError("error.encounter_gone")
    note(db, uid, now, messages, "event.enc.bounty", title=q["title"])
    return today


def do_bard(db, uid, now, today, data, messages, **_):
    note(db, uid, now, messages, "event.enc.bard", days=ENC_BARD[1], percent=round(ENC_BARD[0] * 100))
    return day_plus(today, ENC_BARD[1] - 1)


def do_star(db, uid, now, today, data, messages, **_):
    note(db, uid, now, messages, "event.enc.star")
    drop(db, uid, now, "star", messages)


def do_letter(db, uid, now, today, data, messages, **_):
    row = db.execute("SELECT SUM(done) AS done, SUM(planned) AS planned FROM days WHERE user_id = ? AND day < ?"
                     " AND day >= ? AND planned > 0", (uid, today, day_plus(today, -28))).fetchone()
    data["target"] = min(ENC_LETTER_TARGET_MAX, round(100 * row["done"] / row["planned"])) if row["planned"] else 60
    note(db, uid, now, messages, "event.enc.letter", target=data["target"], days=ENC_LETTER[1])
    return day_plus(today, ENC_LETTER[1] - 1)


def do_cauldron(db, uid, now, today, data, messages, **_):
    note(db, uid, now, messages, "event.enc.cauldron", days=ENC_CAULDRON_DAYS)
    return day_plus(today, ENC_CAULDRON_DAYS - 1)


def do_robber(db, uid, now, today, data, messages, quality=None, **_):
    data["hit"] = hit(quality)
    if data["hit"] >= ENC_HIT:
        note(db, uid, now, messages, "event.enc.robber_fended")
        return None
    gold = min(data.get("gold", 0), max(0, player(db, uid)["gold"]))
    add_gold(db, uid, -gold)
    note(db, uid, now, messages, "event.enc.robber_robbed", gold=gold)


def do_rival(db, uid, now, today, data, messages, quality=None, **_):
    if not isinstance(quality, list) or len(quality) != ENC_RIVAL[0]:
        raise GameError("error.unknown_action")
    data["hits"] = [hit(q) for q in quality]
    if sum(data["hits"]) / len(data["hits"]) >= ENC_HIT:
        note(db, uid, now, messages, "event.enc.rival_won")
        drop(db, uid, now, "boss", messages)
        return None
    p = player(db, uid)
    stake = round(ENC_RIVAL[1] * ENC_DIFFICULTY[difficulty_on(db, uid, today)]["stake"])
    hp = max(min(p["hp"], ENC_RIVAL[2]), p["hp"] - stake)   # never below 30 (and never up)
    set_player(db, uid, hp=hp)
    note(db, uid, now, messages, "event.enc.rival_lost", hp=p["hp"] - hp)


def do_goblin(db, uid, now, today, data, messages, **_):
    pay_gold(db, uid, data["gold"])   # the bet goes on the table: only with the gold in hand
    if rng.random() < data.get("odds", ENC_GOBLIN[2]):   # none noted: he came before he cheated
        add_gold(db, uid, 2 * data["gold"])
        data["won"] = True
        note(db, uid, now, messages, "event.enc.goblin_won", gold=data["gold"])
    else:
        data["won"] = False
        note(db, uid, now, messages, "event.enc.goblin_lost", gold=data["gold"])


ANSWERS = {key: globals()["do_" + key] for key in ENCOUNTERS}


# ---------------------------------------------------------------------------
# For the page
# ---------------------------------------------------------------------------
def encounter_view(db, uid, today):
    """The waiting encounter (or None) and the effects that run today, for the page."""
    row = open_encounter(db, uid, today)
    waiting = None
    if row:
        data = json.loads(row["data"])
        waiting = {"id": row["id"], "key": row["key"], "kind": ENCOUNTERS[row["key"]]["kind"],
                   "image": ENCOUNTERS[row["key"]]["image"], "stay": ENC_STAY_DAYS - row["waited"], **view_data(data)}
        if row["key"] == "trader":
            waiting["offers"] = [{"item": k, "price": v[0], "left": v[1]} for k, v in data["offers"].items() if v[1] > 0]
    running_now = []
    for r in db.execute("SELECT * FROM encounters WHERE user_id = ? AND status = 'done' AND until IS NOT NULL"
                        " AND answered <= ? AND until >= ? ORDER BY id", (uid, today, today)):
        data = json.loads(r["data"])
        running_now.append({"key": r["key"], "image": ENCOUNTERS[r["key"]]["image"], "until": r["until"],
                            **view_data(data)})
    return {"encounter": waiting, "encounter_effects": running_now}


def view_data(data):
    """What the card may show of the stored data (no inventory ids)."""
    keep = ("skin", "price", "gold", "item", "to", "title", "ok", "target", "paid")
    out = {k: data[k] for k in keep if k in data}
    if "ok" in out:
        out["need"] = ENC_MAP[0]
    return out


def summon(db, uid, now, key):
    """Dev mode: this encounter turns up right now (any waiting one moves on)."""
    if key not in ENCOUNTERS:
        raise GameError("error.bad_dev_tool")
    today = today_of(db, uid, now).isoformat()
    waiting = open_encounter(db, uid, today)
    if waiting:
        leave(db, uid, now, waiting, "replaced")
    c = situation(db, uid, today)
    if key == "apprentice" and not upgrades(db, uid):
        raise GameError("error.bad_dev_tool")
    if key == "veteran":
        c["died"] = 0
    arrive(db, uid, today, key, c)
    if key == "bounty" and not json.loads(open_encounter(db, uid, today)["data"]).get("quest_id"):
        db.execute("DELETE FROM encounters WHERE id = (SELECT MAX(id) FROM encounters WHERE user_id = ?)", (uid,))
        raise GameError("error.bad_dev_tool")
