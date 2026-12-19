"""Using items, the shop, own rewards, the pet's name and pause days.
"""
from datetime import date, timedelta

from items import ITEMS

from .knobs import HP_MAX, PAUSE_MAX_DAYS_AHEAD, PET_NAME_MAX, REWARD_PRICE_MAX, REWARD_TITLE_MAX
from .core import (add_item, clean_int, clean_text, equipped, event, GameError, msg, own_item, pet,
                   player, set_player, today_of)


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
