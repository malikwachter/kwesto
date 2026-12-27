"""Boss and battle: the plan of a day's battle, turns, hits, hints, winning and dying,
and what the battle decides about the streak.
"""
import json
from datetime import date

import rhythm
from items import ACHIEVEMENTS, BOSSES, PETS, STREAK_MILESTONES

from .knobs import (AUTO_BATTLE_HIT, BOSS_DAYS, BOSS_MEDALS, BOSS_REST, BOSS_SIZE_DAYS, BOSS_SIZE_MIN_DAYS,
                    BOSS_WIN_BONUS, BOSS_WIN_DAYS, BOSS_WIN_GOLD, BOSS_WIN_GOOD, BOSS_WIN_HITS, BOSS_WIN_PERFECT_HIT,
                    BOSS_WIN_XP, CLOSE_CALL_HP, DAMAGE_FULL_MISSED_DAY, DEATH_ITEM_LOSS_CHANCE, DIFFICULTIES, FATIGUE_MAX,
                    HEAL_GOOD_DAY, HINT_CANDIDATES, HINT_CARDS, HINT_CARE_MIN, HINT_SAD_FORGET, HINT_STEPS, HIT_TIERS,
                    HP_MAX, WEAR_SHARE)
from .core import (any_pet, base_damage, day_plus, discover, drop, equipped, equipped_joker, event,
                   GameError, give_xp, info, msg, pet, pet_params, player, protection_percent,
                   phase_factor, read_plan, rng, set_player, today_of, attack_value, xp_needed)
from .badges import badge_news, badges_seen, check_achievements, count_events, give_badge
from .quests import with_parent
from .calendar import note_streak_day
from .pets import care, catches, is_lonely, is_sad, pet_damage, pet_mood
from .shop import use_item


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
# The boss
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
    """The boss to show today, or None: on the first day of a new game (it has no battle, so the first boss comes
    with the next day), and after a win, when all the land is yours for a while. The next boss comes with
    the next quest done (core.call_next_boss), at the latest with the next game day or for a battle that waits.
    While a battle waits it is that battle's boss: on the morning after its last day it still has to fight it."""
    b = open_battle(db, uid)
    if b:
        return active_boss(db, uid, b["day"], now)
    last = db.execute("SELECT status, quiet_until FROM bosses WHERE user_id = ? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    if not last and player(db, uid)["trial_day"] == today:
        return None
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
        key = rng.choice(boss_pool(db, uid))
        hp = boss_hp_for(db, uid, player(db, uid)["level"], day)
        db.execute("INSERT INTO bosses (user_id, key, strength, hp_max, hp, start_day, end_day)"
                   " VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (uid, key, BOSSES[key]["strength"], hp, hp, day, day_plus(day, BOSS_DAYS - 1)))
        discover(db, uid, "boss", key, day)
        b = db.execute("SELECT * FROM bosses WHERE user_id = ? AND status = 'active' ORDER BY id DESC LIMIT 1",
                       (uid,)).fetchone()
    return b


def boss_pool(db, uid):
    """The kinds the next boss is rolled from: all of them, each equally likely, except those beaten in the last
    BOSS_REST bosses. One that fled stays in: it may come back right away, you still have a score to settle."""
    beaten = {b["key"] for b in db.execute("SELECT key, status FROM bosses WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                                           (uid, BOSS_REST)) if b["status"] == "defeated"}
    return [key for key in BOSSES if key not in beaten]


def boss_view(b):
    """What the app needs to show a boss."""
    return dict(b) | {"image": BOSSES[b["key"]]["image"]}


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
        # Added up for the battle report and the statistics (history.fight_numbers): the log below keeps only its last lines
        st["dealt"] = st["taken"] = st["bitten"] = st["caught"] = st["best_hit"] = 0

    boss_hp, hit = hero_turn(db, uid, now, day, plan, st, boss, action, quality, inventory_id, messages)
    st["hits"] = st.get("hits", []) + ([] if hit is None else [round(hit, 3)])   # for win_score
    add_up(st, "dealt", messages, ("you", "pet"))
    add_up(st, "bitten", messages, ("pet",))
    if "best_hit" in st:   # your own hit, not a finished project's
        st["best_hit"] = max([st["best_hit"]] + [m["damage"] for m in messages if m["who"] == "you" and not m.get("crit")])
    db.execute("UPDATE bosses SET hp = ? WHERE id = ?", (max(0, boss_hp), boss["id"]))
    if boss_hp <= 0:
        boss_defeated(db, uid, now, boss, plan, messages, *win_score(db, uid, boss, day, st["hits"]))
        return end_battle(db, uid, now, b, plan, st, "victory", messages)

    dead = boss_turn(db, uid, now, day, plan, st, boss, messages)
    add_up(st, "taken", messages, ("boss",))
    add_up(st, "caught", messages, ("boss",), "caught")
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


def add_up(st, key, messages, who, what="damage"):
    """Adds this turn's damage of `who` to the battle's sum. A battle begun before v0.13 has no sum: it gets none."""
    if key in st:
        st[key] += sum(m.get(what, 0) for m in messages if m.get("who") in who)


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


def boss_turn(db, uid, now, day, plan, st, boss, messages):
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
        p = pet(db, uid)
        left = st.setdefault("catch", catches(p, day))   # a guardian: so many HP of this battle are its
        caught = min(damage, left)
        st["catch"] = left - caught
        damage -= caught
        hp -= damage
        texts = {"boss": boss["key"], "quest": attack["title"], "damage": damage}
        key = "battle.boss_hits"
        if caught:
            key = "battle.pet_catches" if damage else "battle.pet_blocks"
            texts |= {"caught": caught, **pet_params(p)}
        messages.append({"who": "boss", "damage": damage, "tier": attack_tier(attack), "caught": caught,
                         "guard": "half" if st["shield"] == "half" else "block" if not damage else None, **msg(key, **texts)})
        if damage:
            st["was_hit"] = True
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


def win_score(db, uid, boss, day, hits):
    """How well the days with this boss went: (score from 0 to 1, how many days count).
    Mostly the share of quests done over all its days up to the battle of `day` (one bad day is absorbed by good
    ones; pause days and days with nothing planned don't count), a bit how well you hit. `hits` are those of the
    battle that beat it, the earlier ones lie in their battles (a battle begun before v0.14 has none)."""
    days = db.execute("SELECT SUM(done) AS done, SUM(planned) AS planned, COUNT(*) AS n FROM days WHERE user_id = ?"
                      " AND day BETWEEN ? AND ? AND planned > 0 AND pause = 0", (uid, boss["start_day"], day)).fetchone()
    if not days["n"]:
        return 0, 0
    for b in db.execute("SELECT state FROM battles WHERE user_id = ? AND day >= ? AND day < ?", (uid, boss["start_day"], day)):
        hits = hits + json.loads(b["state"]).get("hits", [])
    hit = min(1, sum(hits) / len(hits) / BOSS_WIN_PERFECT_HIT) if hits else 0
    return (1 - BOSS_WIN_HITS) * days["done"] / days["planned"] + BOSS_WIN_HITS * hit, days["n"]


def win_bonus(score, days):
    """How much of BOSS_WIN_BONUS comes on top of a win's XP, 0 to 1."""
    return max(0, (score - BOSS_WIN_GOOD) / (1 - BOSS_WIN_GOOD)) * min(1, days / BOSS_WIN_DAYS)


def boss_defeated(db, uid, now, boss, plan, messages, score=0, days=0):
    """The boss is beaten. score and days (win_score) decide the extra XP. The medal follows the score alone: from the
    XP, which stay at the minimum for most wins, 80 % done would bring almost only bronze."""
    medal = next(m for m, least in BOSS_MEDALS.items() if score >= least)
    db.execute("UPDATE bosses SET status = 'defeated', hp = 0, quiet_until = ?, medal = ? WHERE id = ?",
               (today_of(db, uid, now).isoformat(), medal, boss["id"]))
    factor = DIFFICULTIES[plan["difficulty"]]["pay"] * phase_factor(plan.get("phase"), "pay")
    xp, gold = round(BOSS_WIN_XP * (1 + BOSS_WIN_BONUS * win_bonus(score, days)) * factor), round(BOSS_WIN_GOLD * factor)
    found = [msg("battle.boss_defeated", boss=boss["key"], xp=xp, gold=gold, medal=medal)]
    event(db, uid, now, "event.boss_defeated", boss=boss["key"])
    set_player(db, uid, gold=player(db, uid)["gold"] + gold)
    give_xp(db, uid, now, xp, found)
    drop(db, uid, now, "boss", found)
    if not any_pet(db, uid):
        species = rng.choice(PETS)
        db.execute("INSERT INTO pet (user_id, species, met, age) VALUES (?, ?, 0, 'baby')", (uid, species))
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
    # The gold lost: the old veteran gives some back. The day: if it was an outage, the death doesn't count (give_back.py)
    event(db, uid, now, "event.died", gold=p["gold"] - gold, day=battle_day)
    messages.extend({"who": "info", "damage": 0, **m} for m in lost)


def end_battle(db, uid, now, b, plan, st, result, messages):
    if result == "death":
        death(db, uid, now, b["day"], plan, messages)
    settle_profile_streak(db, uid, now, b["day"], plan, result, messages)
    if result == "victory" and not plan["budget"]:   # nothing done, so all your hits were 0: the pet did it alone
        lucky_day(db, uid, now, st, messages)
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
    return {"messages": messages, "over": True, "result": result, "lucky": lucky_news(db, uid)}


def lucky_day(db, uid, now, st, messages):
    """Lucky Day: after a day with nothing done the pet beat the boss alone. The day counts like any win. That is no
    reward for missing: it takes strong days before (a boss nearly beaten, a pet well cared for), and skipping a day
    on purpose for it costs more XP than it brings (simulated). A secret badge, so no rule invites to try it.
    What the win brought is kept in the battle, for the picture the page shows once (lucky_news)."""
    st["lucky"] = next(m["params"] for m in messages if m["key"] == "battle.boss_defeated")
    give_badge(db, uid, now, "lucky_day", messages)
    event(db, uid, now, "event.lucky_day", boss=st["lucky"]["boss"], **pet_params(pet(db, uid)))


def lucky_news(db, uid):
    """The Lucky Day the page hasn't shown yet, or None. Most come in an auto battle, while nobody looks. Only the
    last battle counts: once the next one is over, it would be old news (the chronicle still knows it)."""
    b = db.execute("SELECT day, state FROM battles WHERE user_id = ? AND status = 'done' ORDER BY day DESC LIMIT 1",
                   (uid,)).fetchone()
    st = json.loads(b["state"]) if b else {}
    if "lucky" not in st or st.get("lucky_seen"):
        return None
    return {"day": b["day"], "image": BOSSES[st["lucky"]["boss"]]["image"], **st["lucky"]}


def lucky_seen(db, uid, day):
    """The page showed the Lucky Day of this battle: no news any more, on no device."""
    b = db.execute("SELECT state FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
    if b and "lucky" in (st := json.loads(b["state"])):
        db.execute("UPDATE battles SET state = ? WHERE user_id = ? AND day = ?",
                   (json.dumps(st | {"lucky_seen": True}), uid, day))
        db.commit()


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
        boss, before, bag, pt = active_boss(db, uid, b["day"], now), player(db, uid), bag_of(db, uid), pet(db, uid)
        while not result["over"]:
            st, plan = json.loads(b["state"]), read_plan(b)
            action = "attack" if st["turn_i"] < plan["turns"] else "continue"
            result = battle_turn(db, uid, now, action, AUTO_BATTLE_HIT)
            messages += result["messages"]
            b = db.execute("SELECT * FROM battles WHERE user_id = ? AND day = ?", (uid, b["day"])).fetchone()
        st = json.loads(b["state"])
        if "dealt" in st:
            st["report"] = battle_report(db, uid, st, boss, before, messages)
        st["took"] = what_it_took(db, uid, st, before, bag, pt and pt["sad_until"])
        db.execute("UPDATE battles SET state = ? WHERE user_id = ? AND day = ?", (json.dumps(st), uid, b["day"]))
        event(db, uid, now, "event.auto_battle", day=b["day"])
        db.commit()


def what_it_took(db, uid, st, before, bag, sad):
    """What an auto battle cost the hero, in case the admin finds out later that nobody could reach the server
    (give_back.py). before (the hero), bag and sad (the pet's sad_until) are from before its first turn. Only losses:
    what it won stays anyway."""
    hero, left, dead = player(db, uid), bag_of(db, uid), st["result"] == "death"
    total = lambda p: p["xp"] + sum(xp_needed(level) for level in range(1, p["level"]))
    pt = pet(db, uid)
    took = {"xp": total(before) - total(hero) if dead else 0,
            "gold": before["gold"] - hero["gold"] if dead else 0,
            "hp": 0 if dead else max(0, before["hp"] - hero["hp"]),   # death heals
            "streak": before["streak"] if not hero["streak"] else 0,
            "items": [{"item": r["item"], "durability": r["durability"], "worn": r["equipped"]} for i, r in bag.items() if i not in left],
            "wear": {str(i): r["durability"] - left[i]["durability"] for i, r in bag.items()
                     if i in left and r["durability"] > left[i]["durability"]},
            "sad": pt["sad_until"] if pt and pt["sad_until"] != sad else None}
    return {key: value for key, value in took.items() if value}


def bag_of(db, uid):
    return {r["id"]: r for r in db.execute("SELECT * FROM inventory WHERE user_id = ?", (uid,))}


def battle_report(db, uid, st, boss, before, messages):
    """What the app's notification "battle result" tells about an auto battle. Kept in the battle, so it still
    says the same after the next boss came or the hero healed. `boss` and `before` (the hero) are from before
    the auto battle's first turn, `messages` from all of its turns."""
    won = [m["params"] for m in messages if m["key"] == "battle.boss_defeated"]
    hero = player(db, uid)
    dead = st["result"] == "death"
    # lucky = the pet won it alone (lucky_day): the notification tells it, also after the page has shown the scene
    return {"boss": boss["key"], "defeated": bool(won), "lucky": "lucky" in st, "boss_hp_max": boss["hp_max"],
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
