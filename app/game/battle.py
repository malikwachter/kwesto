"""Boss, pet and the battle: the plan of a day's battle, turns, hits, hints, winning and dying,
and what the battle decides about the streak.
"""
import json
from datetime import date

import rhythm
from items import ACHIEVEMENTS, BOSSES, PETS, STREAK_MILESTONES

from .knobs import (AUTO_BATTLE_HIT, BOSS_DAYS, BOSS_SIZE_DAYS, BOSS_SIZE_MIN_DAYS, BOSS_WIN_GOLD, BOSS_WIN_XP, CAL_FULL_MOON_BITE, CLOSE_CALL_HP,
                    DAMAGE_FULL_MISSED_DAY, DEATH_ITEM_LOSS_CHANCE, DIFFICULTIES, ENC_PLAYMATE, FATIGUE_MAX,
                    HEAL_GOOD_DAY, HINT_CANDIDATES, HINT_CARDS, HINT_CARE_MIN, HINT_SAD_FORGET,
                    HINT_STEPS, HIT_TIERS, HP_MAX, PET_BITE_BASE, PET_BITE_PER_LEVEL,
                    PET_BITES_PER_BATTLE, PET_JOY_BITE, PET_JOY_DAYS, PET_LONELY_DAYS, SAD_FACTOR, WEAR_SHARE)
from .core import (base_damage, day_plus, discover, drop, equipped, equipped_joker, event,
                   GameError, give_xp, info, msg, pet, pet_params, player, protection_percent,
                   phase_factor, read_plan, rng, running_encounter, set_player, today_of, attack_value)
from .badges import badge_news, badges_seen, check_achievements, count_events, give_badge
from .quests import with_parent
from .shop import use_item
from .calendar import is_full_moon, note_streak_day


def settle_profile_streak(db, uid, now, day, plan, result, messages):
    """At the end of the battle (not at the day change), because only then we know
    whether you died (streak gone anyway, so the joker stays) or beat the boss
    (counts like a fulfilled day, even below STREAK_MIN_SHARE)."""
    status = plan["streak"]
    if status is None:
        return
    if result == "death":   # death() already set the streak to 0
        note_streak_day(db, uid, day, False)
        return
    p = player(db, uid)
    if status["met"] or result == "victory":
        days = p["streak"] + 1
        set_player(db, uid, streak=days, best_streak=max(days, p["best_streak"]))
        extra = [msg("battle.streak", days=days)]
        if days in STREAK_MILESTONES:
            drop(db, uid, now, "streak", extra)
        messages.extend({"who": "info", "damage": 0, **m} for m in extra)
    elif status["needed"] and p["streak"] == 0:
        note_streak_day(db, uid, day, False)   # nothing to break, but not kept either (New Year's resolution)
    elif status["needed"]:
        joker = equipped_joker(db, uid)
        if joker:   # an equipped joker saves the streak once, automatically
            db.execute("DELETE FROM inventory WHERE id = ?", (joker["id"],))
            event(db, uid, now, "event.joker_saved", days=p["streak"])
            messages.append(info("battle.joker_saved", days=p["streak"]))
        else:
            set_player(db, uid, streak=0)
            messages.append(info("battle.streak_broken", days=p["streak"]))
            event(db, uid, now, "event.streak_broken", days=p["streak"], day=day)   # day: for the "got up" badge
            note_streak_day(db, uid, day, False)


# ---------------------------------------------------------------------------
# Boss and pet
# ---------------------------------------------------------------------------
def boss_hp_for(db, uid, level, day):
    """Boss HP so that it falls within a week at about 75 % completed quests.
    A habit's plan counts with its habit's weight (with_parent): its own stored one goes stale when the habit is
    reweighted. A "keep working on" daily is left out: in battle it only takes the place of a task's hit,
    so it adds no damage, and tasks are covered by the +1 for to-dos.
    But to-dos, project tasks and habit taps hit the boss too: with few dailies and many of those, the
    dailies alone would make a tiny boss that falls every day (with a find each time). So the boss is
    at least as big as the average real budget of the last battles. Never smaller than by the dailies,
    so doing less never makes the next boss easier."""
    per_day = sum(with_parent(db, q)["weight"] * rhythm.frequency(q["rhythm"], date.fromisoformat(day))
                  for q in db.execute("SELECT * FROM quests WHERE kind = 'daily' AND project_id IS NULL"
                                      " AND deleted_from IS NULL AND user_id = ?", (uid,)))
    per_day = max(3, per_day + 1, average_budget(db, uid, day))   # +1 for to-dos
    return max(60, round(BOSS_DAYS * per_day * (base_damage(level) + 2) * 0.55))


def average_budget(db, uid, day):
    """What was really hit per battle (the plan's budget: every done weight), over the last
    BOSS_SIZE_DAYS battles before `day`. Pause days have no battle, so they do not pull it down."""
    budgets = [row["budget"] or 0 for row in db.execute(
        "SELECT json_extract(plan, '$.budget') AS budget FROM battles WHERE user_id = ? AND day < ?"
        " ORDER BY day DESC LIMIT ?", (uid, day, BOSS_SIZE_DAYS))]
    return sum(budgets) / len(budgets) if len(budgets) >= BOSS_SIZE_MIN_DAYS else 0


def boss_now(db, uid, today, now):
    """The boss to show today, or None: after a win all the land is yours for a while. The next boss comes with
    the next quest done (core.call_next_boss), at the latest with the next game day or for a battle that waits.
    While a battle waits it is that battle's boss: on the morning after its last day it still has to fight it."""
    b = open_battle(db, uid)
    if b:
        return active_boss(db, uid, b["day"], now)
    last = db.execute("SELECT status, quiet_until FROM bosses WHERE user_id = ? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    if last and last["status"] == "defeated" and last["quiet_until"] and today <= last["quiet_until"]:
        return None
    return active_boss(db, uid, today, now)


def active_boss(db, uid, day, now):
    """The boss you fight in the battle of game day `day`. Creates a new one if needed.
    `now` is passed in (not datetime.now()) so the dev mode's time travel works here too."""
    b = db.execute("SELECT * FROM bosses WHERE user_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                       (uid,)).fetchone()
    if b and b["end_day"] < day:
        db.execute("UPDATE bosses SET status = 'fled' WHERE id = ?", (b["id"],))
        event(db, uid, now, "event.boss_fled", boss=b["key"])
        b = None
    if not b:
        key = rng.choice(list(BOSSES))
        p = player(db, uid)
        hp = boss_hp_for(db, uid, p["level"], day)
        # A new game's first boss comes on the trial day, which has no battle: it stays one day longer,
        # so it can be fought on BOSS_DAYS days like every other (its HP are sized for that many).
        days = BOSS_DAYS + (p["trial_day"] == day)
        db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (uid, key, BOSSES[key]["strength"], hp, hp, day, day_plus(day, days - 1)))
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


def is_lonely(p, day):
    """Lonely: nothing done for PET_LONELY_DAYS (settle_pet), and no streak day since. It asks for a day, because
    a battle can be fought after later days are settled already."""
    since, back = p["lonely_since"], p["back_on"]
    return since is not None and since <= day and not (back is not None and since < back <= day)


def is_overjoyed(p, day):
    """You are back: that day's battle and PET_JOY_DAYS more."""
    return p["back_on"] is not None and p["back_on"] <= day <= day_plus(p["back_on"], PET_JOY_DAYS)


def pet_mood(p, day):
    """How the pet looks on `day`. until = the last overjoyed day. sad is also true for a lonely pet:
    apps and pages that know no loneliness show the next best thing."""
    if is_lonely(p, day):
        return {"mood": "lonely", "until": None, "sad": True}
    if is_overjoyed(p, day):
        return {"mood": "overjoyed", "until": day_plus(p["back_on"], PET_JOY_DAYS), "sad": False}
    return {"mood": None, "until": None, "sad": is_sad(p, day)}


def settle_pet(db, uid, day, planned, hits, met):
    """At the day change: does the pet get lonely, or are you back? planned = weight due that day, hits =
    everything done, met = the day counts for the profile streak. Anything done at all ends the row of days
    alone, but only a streak day ends the loneliness: opening the app and one quick tap are not coming back.
    A day without anything planned, and pause days (never settled here), change nothing."""
    p = pet(db, uid)
    if not p:
        return
    alone, since, back, sad = p["alone"], p["lonely_since"], p["back_on"], p["sad_until"]
    if hits:
        alone = 0
        if met and is_lonely(p, day):
            back, sad = day, None   # the sadness of all the deaths meanwhile is forgotten
    elif planned:
        alone = min(alone + 1, PET_LONELY_DAYS)
        if alone == PET_LONELY_DAYS and not is_lonely(p, day):
            since, back = day, None
    db.execute("UPDATE pet SET alone = ?, lonely_since = ?, back_on = ?, sad_until = ? WHERE user_id = ?",
               (alone, since, back, sad, uid))


def settle_pet_late(db, uid, day, met):
    """A tick made offline on `day` arrived after its settlement (check_late): that day was not alone."""
    p = pet(db, uid)
    if not p:
        return
    db.execute("UPDATE pet SET alone = 0 WHERE user_id = ?", (uid,))
    if p["lonely_since"] is not None and p["lonely_since"] >= day and not p["back_on"]:
        db.execute("UPDATE pet SET lonely_since = NULL WHERE user_id = ?", (uid,))   # it was never that long alone
    elif met and is_lonely(p, day):
        db.execute("UPDATE pet SET back_on = ?, sad_until = NULL WHERE user_id = ?", (day, uid))


def full_bite(db, uid, p, day):
    """One full bite of the pet `p` in the battle of `day` (the hero page shows it, rounded). Lonely: none."""
    if is_lonely(p, day):
        return 0
    factor = max(0.1, care(db, uid, day))
    if is_sad(p, day):
        factor *= SAD_FACTOR
    else:   # a friendly animal played with it, or full moon: bites harder (the stronger one, not both)
        factor *= max(ENC_PLAYMATE[0] if running_encounter(db, uid, "playmate", day) else 1,
                      CAL_FULL_MOON_BITE if is_full_moon(day) else 1)
    if is_overjoyed(p, day):   # after a long absence its care is low: the joy doesn't ask for it
        factor = max(factor, PET_JOY_BITE)
    return (PET_BITE_BASE + PET_BITE_PER_LEVEL * p["level"]) * factor


def pet_damage(db, uid, day, turns):
    """The pet's bite after one of your hits. Like your own damage it comes from a budget
    (3 full bites per battle) spread over the turns: more missed quests = more but smaller
    bites, so missing never brings more pet damage. A lonely pet doesn't bite (0)."""
    bite = full_bite(db, uid, pet(db, uid), day)
    return max(1, round(bite * PET_BITES_PER_BATTLE / max(1, turns))) if bite else 0


# ---------------------------------------------------------------------------
# Battle
# ---------------------------------------------------------------------------


def max_damage(db, uid, level, plan):
    """Highest damage of one turn (slider exactly in the middle, full HP)."""
    if not plan["turns"]:
        return 0
    return attack_value(db, uid, level) * plan["budget"] / plan["turns"]


def open_battle(db, uid):
    return db.execute("SELECT * FROM battles WHERE user_id = ? AND status = 'open' ORDER BY day LIMIT 1",
                      (uid,)).fetchone()


def fatigue(hp):
    """1.0 at full HP, 0.7 at 0 HP."""
    return 1 - FATIGUE_MAX * (1 - hp / HP_MAX)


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
    if not st["turn_i"] and not st["attack_i"]:
        st["dealt"] = st["taken"] = 0   # added up for the battle report: the log below keeps only its last lines

    boss_hp, hit = hero_turn(db, uid, now, day, plan, st, boss, action, quality, inventory_id, messages)
    add_up(st, "dealt", messages, ("you", "pet"))
    db.execute("UPDATE bosses SET hp = ? WHERE id = ?", (max(0, boss_hp), boss["id"]))
    if boss_hp <= 0:
        boss_defeated(db, uid, now, boss, plan, messages)
        return end_battle(db, uid, now, b, plan, st, "victory", messages)

    dead = boss_turn(db, uid, now, plan, st, boss, messages)
    add_up(st, "taken", messages, ("boss",))
    if dead:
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


def add_up(st, key, messages, who):
    """Adds this turn's damage of `who` to the battle's sum. A battle begun before v0.13 has no sum: it gets none."""
    if key in st:
        st[key] += sum(m["damage"] for m in messages if m.get("who") in who)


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
            if pd:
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
        damage *= phase_factor(plan.get("phase"), "damage")   # Schonzeit/Schwungzeit of the battle's day (older plans: none)
        damage *= plan.get("boss_factor", 1)   # the cursed cauldron (older plans have none)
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
    if is_lonely(pt, day):
        return {"reason": "lonely"}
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
    db.execute("UPDATE bosses SET status = 'defeated', hp = 0, quiet_until = ? WHERE id = ?",
               (today_of(db, uid, now).isoformat(), boss["id"]))
    factor = DIFFICULTIES[plan["difficulty"]]["pay"] * phase_factor(plan.get("phase"), "pay")
    xp, gold = round(BOSS_WIN_XP * factor), round(BOSS_WIN_GOLD * factor)
    found = [msg("battle.boss_defeated", boss=boss["key"], xp=xp, gold=gold)]
    event(db, uid, now, "event.boss_defeated", boss=boss["key"])
    set_player(db, uid, gold=player(db, uid)["gold"] + gold)
    give_xp(db, uid, now, xp, found)
    drop(db, uid, now, "boss", found)
    if not pet(db, uid):
        species = rng.choice(PETS)
        db.execute("INSERT INTO pet (user_id, species, met) VALUES (?, ?, 0)", (uid, species))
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
    if pt and not pet_mood(pt, battle_day)["mood"]:   # a lonely pet doesn't notice, an overjoyed one forgives
        days = 1 + round(3 * (1 - care(db, uid, battle_day)))   # 1 day with the best care, 4 with bad care
        db.execute("UPDATE pet SET sad_until = ? WHERE user_id = ?", (day_plus(battle_day, days), uid))
        lost.append(msg("battle.pet_sad", days=days, **pet_params(pt)))
    items = db.execute("SELECT * FROM inventory WHERE user_id = ?", (uid,)).fetchall()
    if items and rng.random() < DEATH_ITEM_LOSS_CHANCE * DIFFICULTIES[plan["difficulty"]]["item_loss"]:
        # First the kind, then a piece of it: a pile of potions or ducks must not shield the good gear.
        kind = rng.choice(sorted({r["item"] for r in items}))
        gone = rng.choice([r for r in items if r["item"] == kind])
        db.execute("DELETE FROM inventory WHERE id = ?", (gone["id"],))
        lost.append(msg("battle.item_lost", item=gone["item"]))
    event(db, uid, now, "event.died", gold=p["gold"] - gold)   # the gold lost: the old veteran gives some back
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
        result, messages = {"over": False}, []
        boss, before = active_boss(db, uid, b["day"], now), player(db, uid)
        while not result["over"]:
            st, plan = json.loads(b["state"]), read_plan(b)
            action = "attack" if st["turn_i"] < plan["turns"] else "continue"
            result = battle_turn(db, uid, now, action, AUTO_BATTLE_HIT)
            messages += result["messages"]
            b = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (uid, b["day"])).fetchone()
        st = json.loads(b["state"])
        if "dealt" in st:
            st["report"] = battle_report(db, uid, st, boss, before, messages)
            db.execute("UPDATE battles SET state = ? WHERE user_id = ? AND day = ?", (json.dumps(st), uid, b["day"]))
        event(db, uid, now, "event.auto_battle", day=b["day"])
        db.commit()


def battle_report(db, uid, st, boss, before, messages):
    """What the app's notification "battle result" tells about an auto battle. Kept in the battle, so it still
    says the same after the next boss came or the hero healed. `boss` and `before` (the hero) are from before
    the auto battle's first turn, `messages` from all of its turns."""
    won = [m["params"] for m in messages if m["key"] == "battle.boss_defeated"]
    hero = player(db, uid)
    dead = st["result"] == "death"
    return {"boss": boss["key"], "defeated": bool(won), "boss_hp_max": boss["hp_max"],
            "boss_hp": db.execute("SELECT hp FROM bosses WHERE id = ?", (boss["id"],)).fetchone()["hp"],
            "dealt": st["dealt"], "taken": st["taken"], "hp": hero["hp"],
            "xp": sum(p["xp"] for p in won), "gold": sum(p["gold"] for p in won),
            "items": sum(m["key"] == "msg.found" for m in messages),
            "level": hero["level"] if hero["level"] > before["level"] else None,
            "death": {"level_before": before["level"], "level": hero["level"],
                      "gold_lost": before["gold"] - hero["gold"]} if dead else None}


def player_battle_turn(db, uid, now, action, quality=0.0, inventory_id=None):
    """A turn the player fights (an auto battle calls battle_turn directly). Badges it brings show in
    the battle itself, so they are no news afterwards. Only if nothing older is still waiting: that
    the page shows with the rest."""
    caught_up = badge_news(db, uid) is None
    result = battle_turn(db, uid, now, action, quality, inventory_id)
    if caught_up:
        badges_seen(db, uid)
    return result
