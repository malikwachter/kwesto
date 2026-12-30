"""Using and selling items, the shop, own rewards, the reward calculator (pause days: day.py).
"""
import json
import math
from datetime import date

from items import ITEMS

from .knobs import (CAL_HARVEST, CAL_WARMTH, HP_MAX, REWARD_PRICE_MAX, REWARD_TITLE_MAX, SAVINGS_DAYS, SELL_PRICE, SAVINGS_MIN_DAYS,
                    SAVINGS_SURE_DAYS)
from .core import (add_gold, add_item, clean_int, clean_text, day_plus, equipped, event, GameError, msg, own_item,
                   pet, pet_params, player, running_boost, set_player, today_of)
from .pets import feed_pet
from .quests import clean_note


# ---------------------------------------------------------------------------
# Using items, shop, pause
# ---------------------------------------------------------------------------
def battle_started(db, uid):
    """An open battle in which a turn was already taken or an attack already came."""
    for row in db.execute("SELECT state FROM battles WHERE user_id = ? AND status = 'open'", (uid,)):
        st = json.loads(row["state"])
        if st.get("turn_i") or st.get("attack_i"):
            return True
    return False


def use_item(db, uid, now, inventory_id, battle_state=None, attacks_left=0):
    """Uses a consumable. Half shield and jester only work in battle, the joker is equipped instead."""
    row = own_item(db, uid, inventory_id)
    item = ITEMS[row["item"]]
    if item["type"] != "consumable":
        raise GameError("error.cannot_use")
    effect = item["effect"]
    if battle_state is None and effect in ("heal", "repair") and battle_started(db, uid):
        # Inside the fight an item costs the turn. Healing in another tab meanwhile would be free
        # and leave every turn for attacks, so once the fight has begun it only works in there.
        raise GameError("error.item_in_fight", item=row["item"])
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
    elif effect in ("gold", "warmth"):   # seasonal goods that run for days (see game/calendar.py)
        today = today_of(db, uid, now).isoformat()
        if running_boost(db, uid, row["item"], today):
            raise GameError("error.boost_running", item=row["item"])   # one at a time: no stacking
        # The basket pays more from today on (3 days: today + 2); the bottle warms the next 7 mornings.
        until = day_plus(today, CAL_HARVEST[1] - 1 if effect == "gold" else CAL_WARMTH[1])
        db.execute("INSERT INTO calendar (user_id, key, day, until) VALUES (?, ?, ?, ?)",
                   (uid, row["item"], today, until))
        event(db, uid, now, "event.cal.boost", item=row["item"], day=until)
        result = msg("msg.boost_on", item=row["item"], day=until)
    elif effect == "feed":
        level = feed_pet(db, uid, now, today_of(db, uid, now).isoformat())
        result = msg("event.pet_fed", level=level, **pet_params(pet(db, uid)))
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


def sell_price(key):
    """Gold for one piece of an item: by rarity, at most half of what it costs to buy."""
    item = ITEMS[key]
    cost = item.get("price") or item.get("season_price")
    return min(SELL_PRICE[item["rarity"]], cost // 2) if cost else SELL_PRICE[item["rarity"]]


def sell(db, uid, now, item_key, all_but_one=False):
    """Sells pieces of one item that are not worn: one (the most worn spare), or all but one,
    so a piece stays for the collection (a worn one, else the best spare).
    The logbook keeps the find, so badges never go away by selling."""
    if not isinstance(item_key, str) or item_key not in ITEMS:
        raise GameError("error.item_not_found")
    rows = db.execute("SELECT * FROM inventory WHERE user_id = ? AND item = ? ORDER BY durability DESC, id",
                      (uid, item_key)).fetchall()
    spare = [r for r in rows if not r["equipped"]]   # best first, the most worn last
    if not rows:
        raise GameError("error.item_not_found")
    if not spare:
        raise GameError("error.item_worn", item=item_key)
    if all_but_one:
        gone = spare[0 if len(spare) < len(rows) else 1:]
        if not gone:
            raise GameError("error.nothing_to_sell", item=item_key)
    else:
        gone = spare[-1:]
    gold = sell_price(item_key) * len(gone)
    db.executemany("DELETE FROM inventory WHERE id = ?", [(r["id"],) for r in gone])
    add_gold(db, uid, gold)
    event(db, uid, now, "event.sold", item=item_key, n=len(gone), gold=gold)
    db.commit()
    return msg("msg.sold", item=item_key, n=len(gone), gold=gold)


def clean_reward(title, price):
    return (clean_text(title, REWARD_TITLE_MAX, "error.reward_invalid"),
            clean_int(price, 1, REWARD_PRICE_MAX, "error.reward_invalid"))


def add_reward(db, uid, title, price):
    db.execute("INSERT INTO rewards (user_id, title, price) VALUES (?, ?, ?)", (uid, *clean_reward(title, price)))
    db.commit()


def edit_reward(db, uid, reward_id, title, price, note):
    """Name, price and note at once, as the window sends them. A lower price needs no rule: it is the player's own
    reward, and deleting it and adding a cheaper one was always possible. It stays the goal if it was."""
    changed = db.execute("UPDATE rewards SET title = ?, price = ?, note = ? WHERE id = ? AND user_id = ?",
                         (*clean_reward(title, price), clean_note(note), reward_id, uid)).rowcount
    if not changed:
        raise GameError("error.reward_not_found")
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


def set_goal(db, uid, reward_id):
    """Makes a reward the one the player saves for (the app's widget and its "enough gold" notification
    follow it). The goal again = no goal. At most one: the others lose the mark. Buying the goal keeps it,
    a reward bought often (a pizza each week) may stay the goal."""
    r = db.execute("SELECT goal FROM rewards WHERE id = ? AND user_id = ?", (reward_id, uid)).fetchone()
    if not r:
        raise GameError("error.reward_not_found")
    db.execute("UPDATE rewards SET goal = 0 WHERE user_id = ?", (uid,))
    if not r["goal"]:
        db.execute("UPDATE rewards SET goal = 1 WHERE id = ?", (reward_id,))
    db.commit()


# ---------------------------------------------------------------------------
# Reward calculator: how long until the gold is there
# ---------------------------------------------------------------------------
def savings_rate(db, uid, today):
    """Gold gained per day, measured, not computed from the quests: the gold now minus the gold of the
    oldest settled day of the last SAVINGS_DAYS, divided by the days in between. So everything that costs
    gold (potions, small rewards, the merchant, a death) is in it by itself, and someone who buys a
    treat every other day sees a longer wait than the bare income would promise.
    Returns (rate, days measured), or (None, days) with fewer than SAVINGS_MIN_DAYS days known
    (a new game, or the first days after the update to v0.10: older days have no gold)."""
    row = db.execute("SELECT day, gold FROM days WHERE user_id = ? AND day >= ? AND day < ? AND gold IS NOT NULL"
                     " ORDER BY day LIMIT 1", (uid, day_plus(today, -SAVINGS_DAYS), today)).fetchone()
    if not row:
        return None, 0
    days = (date.fromisoformat(today) - date.fromisoformat(row["day"])).days
    if days < SAVINGS_MIN_DAYS:
        return None, days
    return (player(db, uid)["gold"] - row["gold"]) / days, days


def estimate(price, gold, rate, days):
    """Days until `gold` reaches `price` at `rate` (savings_rate), for one reward.
    days = 0: there already. None with never = False: not enough known yet; never = True: the gold
    did not grow over the last weeks, so no wait can be named. rough: fewer than SAVINGS_SURE_DAYS
    known, the number may still move a lot."""
    if gold >= price:
        return {"days": 0, "rough": False, "never": False}
    if rate is None:
        return {"days": None, "rough": False, "never": False}
    if rate <= 0:
        return {"days": None, "rough": False, "never": True}
    return {"days": math.ceil((price - gold) / rate), "rough": days < SAVINGS_SURE_DAYS, "never": False}


def rewards_view(db, uid, today):
    """The own rewards with their wait (estimate), cheapest first, and the savings rate for the
    price field ("≈ 5 days of saving" while typing). rate None = not enough known yet."""
    rate, days = savings_rate(db, uid, today)
    gold = player(db, uid)["gold"]
    rewards = [{**dict(r), "wait": estimate(r["price"], gold, rate, days)}
               for r in db.execute("SELECT * FROM rewards WHERE user_id = ? ORDER BY price, id", (uid,))]
    return rewards, {"rate": rate, "rough": days < SAVINGS_SURE_DAYS}


def goal_view(db, uid, today):
    """The reward the player saves for, for the app (/api/widget): None without a goal.
    days_estimate as in estimate() ("days"), with rough and never beside it."""
    r = db.execute("SELECT * FROM rewards WHERE user_id = ? AND goal = 1 ORDER BY id LIMIT 1", (uid,)).fetchone()
    if not r:
        return None
    rate, days = savings_rate(db, uid, today)
    gold = player(db, uid)["gold"]
    wait = estimate(r["price"], gold, rate, days)
    return {"id": r["id"], "title": r["title"], "cost": r["price"], "gold": gold,
            "days_estimate": wait["days"], "rough": wait["rough"], "never": wait["never"]}
