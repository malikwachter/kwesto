"""The calendar: moon, seasons, festivals, the New Year's resolution and the account's anniversary.

Everything here goes by the real date of the game day, never by chance, so it can be looked forward to:
  full moon     the pet bites CAL_FULL_MOON_BITE harder in that day's battle (not on top of the playmate)
  new moon      shooting stars come more often (encounters.RULES)
  weekend       the merchant comes more often (encounters.weight); he also sells the season's goods
  festivals     four fixed days (FESTIVALS in items.py): visit on the day for a gift (a streak drop, food for the pet)
                and the season's goods at half price. Missed = nothing lost, it comes again next year.
  resolution    1 to 30 January: keep the profile streak every day, with at least 20 days not paused
                → a boss find. One broken day ends it.
  anniversary   every year on the day the account started: a boss find.
Seasons are meteorological, northern hemisphere: December to February is winter.
Nothing of this counts as a random encounter (no cap, no slot).
"""
import json
from datetime import date, datetime, time

from items import FESTIVALS, ITEMS

from .knobs import CAL_FESTIVAL_BUY, CAL_FESTIVAL_PRICE, CAL_RESOLUTION, CAL_WARMTH, HP_MAX
from .core import add_item, day_plus, drop, event, GameError, give_food, is_pause, msg, pet, player, running_boost, set_player, today_of

# The good of each season: {"spring": "spring_herbs", …}
SEASON_GOODS = {v["season"]: k for k, v in ITEMS.items() if v.get("season")}


# ---------------------------------------------------------------------------
# Moon and seasons
# ---------------------------------------------------------------------------
NEW_MOON = datetime(2000, 1, 6, 18, 14)   # a known new moon (UTC); a lunar month lasts 29.530588 days
SYNODIC = 29.530588


def moon_age(day):
    """Days since the last new moon, at noon of `day` (YYYY-MM-DD)."""
    noon = datetime.combine(date.fromisoformat(day), time(12))
    return ((noon - NEW_MOON).total_seconds() / 86400) % SYNODIC


def is_new_moon(day):
    """The one day per lunar month closest to new moon."""
    age = moon_age(day)
    return age < 0.5 or age > SYNODIC - 0.5


def is_full_moon(day):
    """The one day per lunar month closest to full moon."""
    return abs(moon_age(day) - SYNODIC / 2) < 0.5


def moon(day):
    """The moon, but only on days it changes the game: "new", "full" or None."""
    return "new" if is_new_moon(day) else "full" if is_full_moon(day) else None


def season(day):
    month = date.fromisoformat(day).month
    return ("winter", "spring", "summer", "autumn")[month % 12 // 3]


def festival_on(day):
    """The festival on `day`, or None."""
    d = date.fromisoformat(day)
    return next((key for key, (m, dd, _) in FESTIVALS.items() if (d.month, d.day) == (m, dd)), None)


def festival_price(item):
    return max(1, round(ITEMS[item]["season_price"] * CAL_FESTIVAL_PRICE))


# ---------------------------------------------------------------------------
# Every morning
# ---------------------------------------------------------------------------
def calendar_morning(db, uid, day, now):
    """Runs when game day `day` is settled (also a pause day): the morning of the next day."""
    new = day_plus(day, 1)
    bottle = running_boost(db, uid, "hot_water_bottle", new)
    if bottle and bottle["day"] < new:   # the morning after it was used is the first warm one
        set_player(db, uid, hp=min(HP_MAX, player(db, uid)["hp"] + CAL_WARMTH[0]))
    check_resolution(db, uid, day, now)
    if new[5:] == "01-01" and not row_on(db, uid, "resolution", new):
        db.execute("INSERT INTO calendar (user_id, key, day, until) VALUES (?, 'resolution', ?, ?)",
                   (uid, new, day_plus(new, CAL_RESOLUTION[0] - 1)))
        event(db, uid, now, "event.cal.resolution_start", day=day_plus(new, CAL_RESOLUTION[0] - 1))
    years = anniversary(db, uid, new)
    if years and not row_on(db, uid, "anniversary", new):
        db.execute("INSERT INTO calendar (user_id, key, day) VALUES (?, 'anniversary', ?)", (uid, new))
        event(db, uid, now, "event.cal.anniversary", years=years)
        drop(db, uid, now, "boss", [])


def row_on(db, uid, key, day):
    return db.execute("SELECT * FROM calendar WHERE user_id = ? AND key = ? AND day = ?", (uid, key, day)).fetchone()


def start_day(db, uid):
    """The account's first game day (its first settled day), or None."""
    return db.execute("SELECT MIN(day) AS d FROM days WHERE user_id = ?", (uid,)).fetchone()["d"]


def anniversary(db, uid, day):
    """How many years the account turns on `day` (0 = not its anniversary)."""
    return years_on(start_day(db, uid), day)


def years_on(first, day):
    """How many years ago `first` was, if `day` is its anniversary, else 0 (also without a first day).
    29 February: 28 February in the other years."""
    if not first:
        return 0
    s, d = date.fromisoformat(first), date.fromisoformat(day)
    years = d.year - s.year
    if years < 1:
        return 0
    try:
        same = s.replace(year=d.year)
    except ValueError:
        same = date(d.year, 2, 28)
    return years if same == d else 0


# ---------------------------------------------------------------------------
# New Year's resolution
# ---------------------------------------------------------------------------
def running_resolution(db, uid, day):
    """The resolution that covers `day` and is not decided yet, or None."""
    return db.execute("SELECT * FROM calendar WHERE user_id = ? AND key = 'resolution' AND day <= ? AND until >= ?"
                      " AND json_extract(data, '$.result') IS NULL", (uid, day, day)).fetchone()


def note_streak_day(db, uid, day, kept):
    """The profile streak of `day` is decided (battle.settle_profile_streak): a broken day ends the resolution."""
    row = running_resolution(db, uid, day)
    if row and not kept:
        data = json.loads(row["data"])
        data.setdefault("broken", day)
        db.execute("UPDATE calendar SET data = ? WHERE id = ?", (json.dumps(data), row["id"]))


def check_resolution(db, uid, day, now):
    """Decides an open resolution: lost as soon as a day broke it, won after its last day once every
    battle of its days is fought (a battle can still be open the morning after)."""
    row = db.execute("SELECT * FROM calendar WHERE user_id = ? AND key = 'resolution' AND day <= ?"
                     " AND json_extract(data, '$.result') IS NULL", (uid, day)).fetchone()
    if not row:
        return
    data = json.loads(row["data"])
    played = None
    if not data.get("broken"):
        if day < row["until"] or db.execute("SELECT 1 FROM battles WHERE user_id = ? AND status = 'open'"
                                             " AND day >= ? AND day <= ?", (uid, row["day"], row["until"])).fetchone():
            return
        # Played = something was due and the day was not paused. A day with nothing due never breaks
        # the streak, so without this an account with no quests at all would win the find.
        played = db.execute("""SELECT COUNT(*) AS n FROM days d WHERE d.user_id = ? AND d.day >= ? AND d.day <= ?
                               AND d.planned > 0 AND NOT EXISTS (SELECT 1 FROM pauses p
                               WHERE p.user_id = d.user_id AND p.day = d.day)""",
                            (uid, row["day"], row["until"])).fetchone()["n"]
    data["result"] = "lost" if data.get("broken") or played < CAL_RESOLUTION[1] else "won"
    db.execute("UPDATE calendar SET data = ? WHERE id = ?", (json.dumps(data), row["id"]))
    if data["result"] == "won":
        event(db, uid, now, "event.cal.resolution_won", days=played)
        drop(db, uid, now, "boss", [])
    elif data.get("broken"):
        event(db, uid, now, "event.cal.resolution_broken", day=data["broken"])
    else:
        event(db, uid, now, "event.cal.resolution_paused", days=played, need=CAL_RESOLUTION[1])


# ---------------------------------------------------------------------------
# Festival
# ---------------------------------------------------------------------------
def answer_festival(db, uid, now, action):
    """Today's festival: "gift" takes the gift (once), "buy" one of the season's goods at half price."""
    today = today_of(db, uid, now).isoformat()
    key = festival_on(today)
    if not key or is_pause(db, uid, today):
        raise GameError("error.no_festival")
    row = row_on(db, uid, key, today)
    if not row:
        db.execute("INSERT INTO calendar (user_id, key, day) VALUES (?, ?, ?)", (uid, key, today))
        row = row_on(db, uid, key, today)
    data = json.loads(row["data"])
    messages = []
    if action == "gift":
        if data.get("gift"):
            raise GameError("error.festival_gift_taken")
        data["gift"] = True
        event(db, uid, now, "event.cal.festival", festival=key)
        drop(db, uid, now, "streak", messages)
        p = pet(db, uid)
        if p and p["met"]:
            messages.append(give_food(db, uid, now, p, "event.food_festival"))
    elif action == "buy":
        item = SEASON_GOODS[FESTIVALS[key][2]]
        if data.get("bought", 0) >= CAL_FESTIVAL_BUY:
            raise GameError("error.item_not_found")
        price = festival_price(item)
        if player(db, uid)["gold"] < price:
            raise GameError("error.not_enough_gold")
        set_player(db, uid, gold=player(db, uid)["gold"] - price)
        add_item(db, uid, now, item)
        data["bought"] = data.get("bought", 0) + 1
        event(db, uid, now, "event.cal.festival_bought", item=item, gold=price)
        messages.append(msg("event.cal.festival_bought", item=item, gold=price))
    else:
        raise GameError("error.unknown_action")
    db.execute("UPDATE calendar SET data = ? WHERE id = ?", (json.dumps(data), row["id"]))
    db.commit()
    return messages


# ---------------------------------------------------------------------------
# For the page and the widget
# ---------------------------------------------------------------------------
def calendar_view(db, uid, today):
    """What the calendar says about `today`. moon and events only name what changes the game,
    so the app can show them as they come and never has to decide itself."""
    events = []
    paused = is_pause(db, uid, today)
    fest = festival_on(today)
    festival = None
    if fest and not paused:
        events.append(fest)
        row = row_on(db, uid, fest, today)
        data = json.loads(row["data"]) if row else {}
        item = SEASON_GOODS[FESTIVALS[fest][2]]
        festival = {"key": fest, "season": FESTIVALS[fest][2], "gift": bool(data.get("gift")), "item": item,
                    "price": festival_price(item), "left": CAL_FESTIVAL_BUY - data.get("bought", 0)}
    if date.fromisoformat(today).weekday() >= 5:
        events.append("market")
    resolution = None
    row = db.execute("SELECT * FROM calendar WHERE user_id = ? AND key = 'resolution' AND day <= ? AND until >= ?",
                     (uid, today, today)).fetchone()
    if row:
        data = json.loads(row["data"])
        if not data.get("broken"):
            events.append("resolution")
            resolution = {"day": (date.fromisoformat(today) - date.fromisoformat(row["day"])).days + 1,
                          "days": CAL_RESOLUTION[0], "until": row["until"]}
    if row_on(db, uid, "anniversary", today):
        events.append("anniversary")
    boosts = [{"item": r["key"], "until": r["until"]} for r in db.execute(
        "SELECT key, until FROM calendar WHERE user_id = ? AND key IN ('harvest_basket', 'hot_water_bottle')"
        " AND day <= ? AND until >= ? ORDER BY id", (uid, today, today))]
    return {"day": today, "moon": moon(today), "season": season(today), "events": events,
            "festival": festival, "resolution": resolution, "boosts": boosts}
