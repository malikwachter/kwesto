"""The pet: its care, mood and bite, its food, its name.
"""
from items import TALENTS
from .knobs import (CAL_FULL_MOON_BITE, ENC_PLAYMATE, FEED_CARE, FOOD_FIND, PET_AGES, PET_BITE_BASE, PET_BITE_PER_LEVEL,
                    PET_BITES_PER_BATTLE, PET_JOY_BITE, PET_JOY_DAYS, PET_LONELY_DAYS, PET_NAME_MAX, SAD_FACTOR,
                    TALENT_BITE, TALENT_CATCH, TALENT_COINS, TALENT_FOOD, TALENT_OLD, TALENT_ZONE)
from .core import (any_pet, clean_text, day_plus, event, GameError, give_food, is_pause, pet, pet_level_ups, pet_params, player, rng,
                   running_encounter, set_player)
from .badges import hatch_day
from .balance import day_balance, streak_quests, streak_status
from .calendar import is_full_moon, years_on


# ---------------------------------------------------------------------------
# Care, mood and bite
# ---------------------------------------------------------------------------
def care_days(db, uid, day):
    """(done, planned) weights of the last 7 days before `day` that were no pause days. A holiday changes
    nothing: afterwards the pet's care is what it was before."""
    row = db.execute("SELECT SUM(done) AS done, SUM(planned) AS planned FROM (SELECT done, planned FROM days"
                     " WHERE user_id = ? AND day < ? AND pause = 0 ORDER BY day DESC LIMIT 7) WHERE planned > 0", (uid, day)).fetchone()
    return row["done"] or 0, row["planned"] or 0


def care(db, uid, day):
    """The pet's care = completion rate of those 7 days (0 to 1); 0.5 if nothing was planned."""
    done, planned = care_days(db, uid, day)
    return done / planned if planned else 0.5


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
            since = day   # an older return stays in back_on: a battle from those days may still be open, with its joy
    db.execute("UPDATE pet SET alone = ?, lonely_since = ?, back_on = ?, sad_until = ? WHERE user_id = ?",
               (alone, since, back, sad, uid))


def settle_pet_late(db, uid, day, met):
    """A tick made offline on `day` arrived after its settlement (check_late): that day was not alone.
    The row of days alone starts again at 0, also if later days are settled already: at most two days too kind
    (LATE_CHECK_MAX_DAYS), and simpler than playing those days again."""
    p = pet(db, uid)
    if not p:
        return
    db.execute("UPDATE pet SET alone = 0 WHERE user_id = ?", (uid,))
    since, back = p["lonely_since"], p["back_on"]
    if since is not None and since >= day:
        # It was never that long alone, so a return after that was none either. An older one keeps its joy.
        db.execute("UPDATE pet SET lonely_since = NULL, back_on = ? WHERE user_id = ?",
                   (back if back is not None and back < since else None, uid))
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
    factor *= 1 + TALENT_BITE * talent_strength(p, "fighter", day)
    return (PET_BITE_BASE + PET_BITE_PER_LEVEL * p["level"]) * factor


def pet_damage(db, uid, day, turns):
    """The pet's bite after one of your hits. Like your own damage it comes from a budget
    (3 full bites per battle) spread over the turns: more missed quests = more but smaller
    bites, so missing never brings more pet damage. A lonely pet doesn't bite (0)."""
    bite = full_bite(db, uid, pet(db, uid), day)
    return max(1, round(bite * PET_BITES_PER_BATTLE / max(1, turns))) if bite else 0


# ---------------------------------------------------------------------------
# Talent
# ---------------------------------------------------------------------------
def talent_strength(p, talent, day):
    """How much of its talent the pet `p` shows on `day`: 0 = none (another kind, a baby, no pet, or lonely:
    then nothing reaches it), 1 from "grown" on, TALENT_OLD as an old master. It goes by the level, not by the look."""
    if not p or p["species"] not in TALENTS[talent] or p["level"] < PET_AGES["grown"] or is_lonely(p, day):
        return 0
    return TALENT_OLD if p["level"] >= PET_AGES["old"] else 1


def talent_view(p):
    """For the pet's card: which talent, and the number in its text (percent, HP). None as long as it is a baby."""
    if p["level"] < PET_AGES["grown"]:
        return None
    talent = next(key for key, kinds in TALENTS.items() if p["species"] in kinds)
    strength = TALENT_OLD if p["level"] >= PET_AGES["old"] else 1
    amount = {"finder": 0, "lookout": TALENT_ZONE * 100, "fighter": TALENT_BITE * 100, "guardian": TALENT_CATCH}[talent]
    return {"key": talent, "n": round(amount * strength)}


def zone_width(p, day):
    """The good zone on the battle's bar, as a factor for the browser."""
    return 1 + TALENT_ZONE * talent_strength(p, "lookout", day)


def catches(p, day):
    """How many HP of damage the pet takes off your shoulders in the battle of `day`."""
    return round(TALENT_CATCH * talent_strength(p, "guardian", day))


# ---------------------------------------------------------------------------
# Food
# ---------------------------------------------------------------------------
def food_left(db, uid):
    return db.execute("SELECT COUNT(*) FROM inventory WHERE user_id = ? AND item = 'pet_food'", (uid,)).fetchone()[0]


def care_percent(db, uid, day):
    """The care as the page shows it. Feeding goes by this number too, so "75 %" on the page is always enough."""
    return round(care(db, uid, day) * 100)


def feed_state(db, uid, p, day):
    """Can the pet `p` be fed on `day`? "now", or what is in the way: "lonely", "fed" (once a day) or "care"."""
    if is_lonely(p, day):
        return "lonely"
    if p["fed_on"] == day:
        return "fed"
    return "now" if care_percent(db, uid, day) >= FEED_CARE else "care"


def eat(db, uid, day):
    """The pet eats: it fills up to its next level, with full care one level more. Returns the new level.
    What it had already learned for this level is part of the filling, so its XP start again at 0."""
    p = pet(db, uid)
    level = pet_level_ups(p["level"], p["xp"])[0] + (2 if care_percent(db, uid, day) >= 100 else 1)
    db.execute("UPDATE pet SET level = ?, xp = 0 WHERE user_id = ?", (level, uid))
    return level


def pet_today(db, uid, today):
    """The pet as it is right now, also in its egg (None before the first boss), with its mood (pet_mood). As soon as
    today counts for the streak, a lonely pet notices you: it shows that at once, not only after the day
    change (unticked again, it is as lonely as before; settle_pet decides for good)."""
    p = any_pet(db, uid)
    if not p:
        return None
    p = dict(p)
    if is_lonely(p, today) and not is_pause(db, uid, today):
        attacks, hits = day_balance(db, uid, today)[:2]
        if streak_status(streak_quests(attacks), streak_quests(hits))["met"]:
            p.update(back_on=today, sad_until=None)
    return p | pet_mood(p, today)


def pet_now(db, uid, day):
    """The pet the player knows as the page shows it right now (pet_today): a lonely one that noticed you today
    already eats today. None without one."""
    return pet_today(db, uid, day) if pet(db, uid) else None


def feed_pet(db, uid, now, day):
    """The player feeds it (shop.use_item takes the food out of the bag). Returns the new level."""
    p = pet_now(db, uid, day)
    if not p:
        raise GameError("error.no_pet")
    state = feed_state(db, uid, p, day)
    if state != "now":
        raise GameError("error.feed_" + state, percent=FEED_CARE, **pet_params(p))
    level = eat(db, uid, day)
    db.execute("UPDATE pet SET fed_on = ? WHERE user_id = ?", (day, uid))
    event(db, uid, now, "event.pet_fed", level=level, **pet_params(p))
    return level


def pet_morning(db, uid, day, now):
    """Runs when game day `day` is settled: maybe the pet finds food in the morning after it, the better its care
    the more likely. Not on a pause day, not while it is lonely, and not without anything planned lately: care
    counts as 50 % then, so an account nobody uses would collect food. On its birthday there is always some."""
    new, p = day_plus(day, 1), pet(db, uid)
    if not p:
        return
    if years_on(hatch_day(db, uid), new):
        give_food(db, uid, now, p, "event.food_birthday")
    if is_pause(db, uid, new) or is_lonely(p, new) or not care_days(db, uid, new)[1]:
        return
    finder = talent_strength(p, "finder", new)
    if rng.random() < FOOD_FIND * (1 + TALENT_FOOD * finder) * care(db, uid, new):
        give_food(db, uid, now, p, "event.food_found")
    elif finder and rng.random() < TALENT_COINS[0] * care(db, uid, new):   # one find a morning
        coins = round(TALENT_COINS[1] * finder)
        set_player(db, uid, gold=player(db, uid)["gold"] + coins)
        event(db, uid, now, "event.pet_coins", gold=coins, **pet_params(p))


# ---------------------------------------------------------------------------
# Growing up
# ---------------------------------------------------------------------------
def grows_to(p):
    """The age (PET_AGES) the pet `p` has the level for but hasn't shown yet, None if there is none. Its column
    "age" is what you know it as: growing is a moment on the quest page, and until you have seen it, it looks as
    before everywhere. It only ever gets older: a pet that was grown before there were babies stays grown."""
    ages = list(PET_AGES)
    due = [age for age in ages if p["level"] >= PET_AGES[age]][-1]
    known = p["age"] if p["age"] in ages else "grown"   # an age of a later version, from a backup
    return due if ages.index(due) > ages.index(known) else None


def grow_pet(db, uid, now):
    """The player has seen it grow: from now on it looks like that everywhere."""
    p = pet(db, uid)
    age = grows_to(p) if p else None
    if age:   # two open pages may both play the moment: the second one changes nothing
        db.execute("UPDATE pet SET age = ? WHERE user_id = ?", (age, uid))
        event(db, uid, now, "event.pet_" + age, **pet_params(p))
        db.commit()


# ---------------------------------------------------------------------------
# Name
# ---------------------------------------------------------------------------
def rename_pet(db, uid, name, now=None):
    """Names the pet. A real change goes into the chronicle (old = the name before, None the first time):
    the "identity crisis" badge counts those."""
    name = clean_text(name, PET_NAME_MAX, "error.name_missing")
    pt = any_pet(db, uid)   # it may get its name while the egg opens (meet_pet)
    db.execute("UPDATE pet SET name = ? WHERE user_id = ?", (name, uid))
    if pt and now and pt["name"] != name:
        event(db, uid, now, "event.pet_renamed", name=name, old=pt["name"])
    db.commit()


def meet_pet(db, uid, name, now):
    """The player opened the egg: from now on the pet stands on the page. It may get its name right away."""
    if isinstance(name, str) and name.strip():
        rename_pet(db, uid, name, now)
    db.execute("UPDATE pet SET met = 1 WHERE user_id = ?", (uid,))
    db.commit()

