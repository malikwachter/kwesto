"""The practice fight: a training dummy instead of the boss, for learning the battle before the first
real one. It is made up from a pretend day (PRACTICE_QUESTS dailies, PRACTICE_MISSED missed) but uses the
real formulas with the hero's level, weapon, armor and pet, so the numbers look like a real battle.

Nothing is stored: no HP lost, no XP, gold, badges, wear or chronicle. The browser keeps the round and
the dummy's HP itself and sends them along; a wrong value only changes what that browser shows.
"""
from .knobs import DAMAGE_FULL_MISSED_DAY, DIFFICULTIES, HP_MAX, PRACTICE_DUMMY_HP, PRACTICE_MISSED, PRACTICE_QUESTS
from .core import (attack_value, clean_int, difficulty_on, GameError, msg, pet, pet_params, player,
                   protection_percent, today_of)
from .battle import fatigue, hit_tier
from .pets import pet_damage, pet_mood, zone_width

WEIGHT = 2   # every pretend quest has 2 stars


def practice_damage(db, uid):
    """Your full hit: like max_damage() for the pretend day (the done quests' weights spread over the rounds)."""
    budget = WEIGHT * (PRACTICE_QUESTS - PRACTICE_MISSED)
    return attack_value(db, uid, player(db, uid)["level"]) * budget / PRACTICE_MISSED


def practice_view(db, uid, now):
    """The practice fight as the battle screen shows it (the same fields as battle_view)."""
    p, pt = player(db, uid), pet(db, uid)
    day = today_of(db, uid, now).isoformat()
    hp = round(practice_damage(db, uid) * fatigue(p["hp"]) * PRACTICE_MISSED * PRACTICE_DUMMY_HP)
    return {
        "practice": True, "day": day, "deadline": None,
        "turns": PRACTICE_MISSED, "turns_left": PRACTICE_MISSED, "perfect": False, "budget": 1, "zone": zone_width(pt, day),
        "max_damage": round(practice_damage(db, uid)), "shield": None, "hint": None, "log": [],
        "player": {"hp": p["hp"], "hp_max": HP_MAX, "level": p["level"], "fatigue": round(fatigue(p["hp"]), 2)},
        "boss": {"key": "training_dummy", "image": "dummy", "hp": max(1, hp), "hp_max": max(1, hp)},
        "pet": ({"name": pt["name"], "species": pt["species"], "age": pt["age"]} | pet_mood(pt, day) if pt else None),
        "items": [],
    }


def practice_turn(db, uid, now, turn, quality, dummy_hp):
    """One round: your hit (your pet bites along), then a pretend missed quest "attacks" (shown, not taken).
    turn: 1 to PRACTICE_MISSED. Returns the messages, the dummy's new HP and whether it is over."""
    turn = clean_int(turn, 1, PRACTICE_MISSED, "error.invalid_input")
    dummy_hp = clean_int(dummy_hp, 1, 10**6, "error.invalid_input")
    if isinstance(quality, bool) or not isinstance(quality, (int, float)):
        raise GameError("error.invalid_input")
    p = player(db, uid)
    day = today_of(db, uid, now).isoformat()
    hit = min(1.0, max(0.0, float(quality)))
    damage = round(practice_damage(db, uid) * hit * fatigue(p["hp"]))
    messages = [{"who": "you", "damage": damage, "quality": hit, "tier": hit_tier(hit), **msg("battle.you_hit", damage=damage)}]
    dummy_hp -= damage
    pt = pet(db, uid)
    if pt and dummy_hp > 0:
        bite = pet_damage(db, uid, day, PRACTICE_MISSED)
        dummy_hp -= bite
        if bite:   # none from a lonely pet
            messages.append({"who": "pet", "damage": bite, **msg("battle.pet_bites", damage=bite, **pet_params(pt))})
    if dummy_hp <= 0:
        messages.append({"who": "info", **msg("practice.won")})
        return {"messages": messages, "hp": 0, "over": True}
    # What a missed 2-star quest of this day would cost you, with difficulty and armor, as in boss_turn
    share = WEIGHT / (WEIGHT * PRACTICE_QUESTS)
    taken = HP_MAX * DAMAGE_FULL_MISSED_DAY * share * DIFFICULTIES[difficulty_on(db, uid, day)]["damage"]
    taken = max(1, round(taken * (1 - protection_percent(db, uid) / 100)))
    messages.append({"who": "boss", "damage": taken, "tier": 2, "guard": None, **msg("practice.attack", n=turn, damage=taken)})
    return {"messages": messages, "hp": dummy_hp, "over": turn >= PRACTICE_MISSED}
