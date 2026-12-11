"""Export and import of one account's game: for backups and for moving to another server.

The file is JSON. Two kinds: "game" (the game state only) and "all" (game state plus settings).
Never in it: password hash, Home Assistant token, session key. The account's name isn't either,
so a file can be imported into an account with another name.

Protection against editing: the server signs the file with an HMAC (like the login cookie), made
with a key only this server knows, plus the account id. Importing is always allowed, but if the
signature does not fit (edited file, another server, another account), the account becomes a
test account: out of the leaderboard, like with the dev mode. Real signatures that other servers
could check would need a package (Ed25519), and on a self-hosted server they would not stop the
owner anyway.

Backwards compatible on purpose: a file only holds rows and columns. Columns a file lacks get the
database's default, things this server doesn't know (a table, a column, an item from another
version) are skipped and listed before the import.
"""
import hashlib
import hmac
import json
import sqlite3
from datetime import date

import accounts
import game
from db import columns, delete_game
from items import BOSSES, ITEMS, PETS

# ---------------------------------------------------------------------------
# Tuning knobs
# ---------------------------------------------------------------------------
FORMAT = 1                  # the file layout; raise it when the meaning of stored data changes
OLDEST_FORMAT = 1           # older files are refused: raise it only if old files can no longer be read right
IMPORT_MAX_BYTES = 5_000_000   # a year of playing is well below 1 MB
TEXT_MAX = 200_000          # longest single value (a battle's plan and log are the longest)

# Tables with a user_id column. The order matters for the import: quests first, the
# tables below point at them.
OWN_TABLES = ["player", "quests", "days", "pauses", "battles", "bosses", "pet", "inventory",
              "rewards", "discoveries", "events"]
# Tables that belong to a quest (quest_id) instead of an account.
QUEST_TABLES = ["completions", "checklist", "habit_taps"]
# Their own id is only a number in this database: on import they get new ones.
NEW_IDS = ["quests", "checklist", "bosses", "inventory", "rewards", "events"]


def signature(key, uid, content):
    """HMAC over the file's content in a fixed form (sorted keys, no spaces), plus the account id.
    The key is derived from the server's secret, so an export signature can never be used as a cookie."""
    export_key = hmac.new(key, b"kwesto export", hashlib.sha256).digest()
    text = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hmac.new(export_key, f"{uid}\n{text}".encode(), hashlib.sha256).hexdigest()


def server_id(key):
    """A short public mark of this server, written into every file. Made from the secret with HMAC,
    so it says nothing about the secret, but tells "from here" apart from "from another server".
    Covered by the signature like everything else: changing it only makes the file "foreign"."""
    return hmac.new(key, b"kwesto server", hashlib.sha256).hexdigest()[:16]


def origin(db, uid, key, content, sent):
    """Where the file comes from, for the message before importing:
    own (signature fits this account), other_account (fits another account of this server,
    deleted ones too), edited (from this server, but no signature fits), other_server,
    unknown (an older file without server mark: edited or foreign can't be told apart)."""
    def fits(account_id):
        return isinstance(sent, str) and hmac.compare_digest(sent, signature(key, account_id, content))
    if fits(uid):
        return "own"
    mark = content.get("server")
    if mark is not None and mark != server_id(key):
        return "other_server"
    last = db.execute("""SELECT max(coalesce((SELECT value FROM counters WHERE name = 'last_account_id'), 0),
                                    coalesce((SELECT max(id) FROM accounts), 0))""").fetchone()[0]
    if any(fits(i) for i in range(1, last + 1) if i != uid):   # a few hundred HMACs at most: quick
        return "other_account"
    return "edited" if mark is not None else "unknown"


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def export(db, uid, now, key, with_settings):
    """The file as text. Sent as text (not as JSON inside JSON): the browser would turn 2.0 into 2,
    and then the signature would no longer fit."""
    account = accounts.get_or_fail(db, uid)
    tables = {}
    for table in OWN_TABLES:
        rows = db.execute(f"SELECT * FROM {table} WHERE user_id = ?", (uid,)).fetchall()
        tables[table] = [{k: r[k] for k in r.keys() if k != "user_id"} for r in rows]
    for table in QUEST_TABLES:
        rows = db.execute(f"SELECT t.* FROM {table} t JOIN quests q ON q.id = t.quest_id"
                          " WHERE q.user_id = ?", (uid,)).fetchall()
        tables[table] = [dict(r) for r in rows]
    content = {
        "kwesto": FORMAT,
        "server": server_id(key),   # older files don't have it (origin() then says "unknown")
        "kind": "all" if with_settings else "game",
        "exported": now.isoformat(timespec="minutes"),
        "day": game.today_of(db, uid, now).isoformat(),
        # Part of the game, so it always travels: a test account stays one.
        "account": {"test_account": account["test_account"], "time_offset": account["time_offset"]},
        "tables": tables,
    }
    if with_settings:
        content["settings"] = settings_of(db, account)
    content["signature"] = signature(key, uid, content)
    return json.dumps(content, ensure_ascii=False, indent=1)


def settings_of(db, account):
    """The settings as they will count from tomorrow on: they go through the usual setters on import."""
    uid = account["id"]
    return {
        "language": account["language"],
        "prefs": accounts.prefs(account),
        "custom_css": account["custom_css"] or "",
        "on_leaderboard": bool(account["on_leaderboard"]),
        "battle_deadline_hour": account["battle_deadline_hour"],
        "difficulty": account["difficulty_next"] or account["difficulty"],
        "week_start": game.week_eras(db, uid)[-1][1],
        **accounts.clock_settings(account),   # day_change_hour, timezone
    }


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
def read(db, uid, key, text):
    """Reads and checks a file. Returns (content, facts): facts are what the player sees before
    importing (date, kind, signature fits, unknown things)."""
    if not isinstance(text, str) or len(text) > IMPORT_MAX_BYTES:
        raise game.GameError("error.import_bad_file")
    try:
        content = json.loads(text)
    except ValueError:
        raise game.GameError("error.import_bad_file") from None
    if not isinstance(content, dict) or type(content.get("kwesto")) is not int \
            or not isinstance(content.get("tables"), dict):
        raise game.GameError("error.import_bad_file")
    if content["kwesto"] < OLDEST_FORMAT:
        raise game.GameError("error.import_too_old")
    try:
        date.fromisoformat(content.get("day"))   # the game day of the backup, shown before importing
    except (TypeError, ValueError):
        raise game.GameError("error.import_bad_file") from None
    sent = content.pop("signature", None)
    where = origin(db, uid, key, content, sent)
    facts = {
        "day": content["day"],
        "settings": isinstance(content.get("settings"), dict),
        "trusted": where == "own",
        "origin": where,
        "test": bool((content.get("account") or {}).get("test_account")),
        "newer": content["kwesto"] > FORMAT,
        "unknown": unknown_things(db, content["tables"]),
    }
    return content, facts


def unknown_things(db, tables):
    """Everything this server would skip, e.g. ["item:laser_sword", "quests.color"]."""
    unknown = []
    for table, rows in tables.items():
        if table not in OWN_TABLES + QUEST_TABLES:
            unknown.append(f"table:{table}")
            continue
        if not isinstance(rows, list):
            raise game.GameError("error.import_bad_file")
        known = set(columns(db, table))
        for column in sorted({c for r in rows if isinstance(r, dict) for c in r} - known):
            unknown.append(f"{table}.{column}")
        for row in rows:
            what = unknown_key(table, row)
            if what and what not in unknown:
                unknown.append(what)
    return unknown


def unknown_key(table, row):
    """'item:x', 'boss:x' or 'pet:x' if the row names something items.py doesn't have, otherwise None."""
    if not isinstance(row, dict):
        return None
    check = {"inventory": ("item", "item", ITEMS), "bosses": ("key", "boss", BOSSES), "pet": ("species", "pet", PETS)}
    if table in check:
        column, kind, known = check[table]
        value = row.get(column)
        return None if value in known else f"{kind}:{value}"
    if table == "discoveries":
        known = ITEMS if row.get("kind") == "item" else BOSSES
        return None if row.get("key") in known else f"{row.get('kind')}:{row.get('key')}"
    return None


def import_file(db, uid, now, key, text, password):
    """Replaces the account's whole game with the file's. Asks for the password: a stolen cookie
    must not be enough to wipe a game. Returns messages for the app."""
    account = accounts.get_or_fail(db, uid)
    if not accounts.password_ok(str(password or ""), account["password"]):
        raise game.GameError("error.wrong_old_password")
    content, facts = read(db, uid, key, text)
    delete_game(db, uid)
    try:
        write_tables(db, uid, content["tables"])
    except (sqlite3.Error, ValueError, TypeError, KeyError, AttributeError):
        raise game.GameError("error.import_bad_file") from None   # the server rolls everything back
    data = content.get("account") if isinstance(content.get("account"), dict) else {}
    offset = data.get("time_offset", 0)
    # A test account (dev mode here, or the file says so) stays one. A file this server can't check
    # does NOT make a test account any more (that punished honest moves to another server):
    # the leaderboard just starts over from today (game.start_ranking).
    test = account["test_account"] or bool(data.get("test_account"))
    moved = not facts["trusted"] and not test
    # Time travel only for test accounts: otherwise a changed file could set the clock ahead.
    offset = offset if test and type(offset) is int else 0
    db.execute("UPDATE accounts SET test_account = ?, time_offset = ? WHERE id = ?", (int(test), offset, uid))
    if moved:
        game.start_ranking(db, uid, game.today_of(db, uid, now))
    game.event(db, uid, now, "event.imported", day=facts["day"], test=test)
    db.commit()
    messages = [game.msg("msg.imported")]
    if test and not account["test_account"]:
        messages.append(game.msg("msg.imported_test"))
    if moved:
        messages.append(game.msg("msg.imported_ranked"))
    if facts["settings"]:
        messages += apply_settings(db, uid, now, content["settings"])
    return messages


def write_tables(db, uid, tables):
    quest_ids = {}   # old id from the file -> new id here
    plans = []
    for table in ["quests"] + [t for t in OWN_TABLES + QUEST_TABLES if t != "quests"]:
        known = set(columns(db, table)) - {"user_id"}
        for row in tables.get(table, []):
            if unknown_key(table, row):
                continue   # an item, boss or pet from another version: skipped (listed before)
            values = {k: v for k, v in row.items() if k in known}
            for v in values.values():
                if isinstance(v, bool) or not isinstance(v, (int, float, str, type(None))) \
                        or (isinstance(v, str) and len(v) > TEXT_MAX):
                    raise ValueError("bad value")
            old_id = values.pop("id", None) if table in NEW_IDS else None
            if table == "quests":
                values["habit_id"] = None   # set below, when all quests have their new ids
            if table in QUEST_TABLES:
                values["quest_id"] = quest_ids[values["quest_id"]]   # KeyError: points at no quest
            else:
                values["user_id"] = uid
            names = ", ".join(values)   # only names from the database itself, never from the file
            cursor = db.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(values))})",
                                list(values.values()))
            if table == "quests":
                quest_ids[old_id] = cursor.lastrowid
            if table == "battles":
                plans.append(values["day"])
    for row in tables.get("quests", []):   # a good habit's plan: now that every quest has its new id
        if row.get("habit_id") in quest_ids and row.get("id") in quest_ids:
            db.execute("UPDATE quests SET habit_id = ? WHERE id = ?", (quest_ids[row["habit_id"]], quest_ids[row["id"]]))
    for day in plans:   # the boss's attacks remember their quest (quest_id), see game.prepare_day
        row = db.execute("SELECT plan FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
        plan = json.loads(row["plan"])
        for attack in plan.get("attacks", []):
            attack["quest_id"] = quest_ids.get(attack.get("quest_id"))
        db.execute("UPDATE battles SET plan = ? WHERE user_id = ? AND day = ?", (json.dumps(plan), uid, day))


def apply_settings(db, uid, now, settings):
    """Every setting goes through its usual setter, with its usual checks and delays (difficulty and
    week start from tomorrow or next week, the clock when the game day allows). One that is refused
    (e.g. a time zone this server doesn't know) stays as it was and is named in a message."""
    # name in the file: (its label in the app, "settings.<label>" in i18n.js; the setter)
    setters = {
        "language": ("language", lambda v: accounts.set_language(db, uid, v)),
        "prefs": ("display", lambda v: accounts.set_prefs(db, uid, v)),
        "custom_css": ("custom_css", lambda v: accounts.set_custom_css(db, uid, v)),   # missing in older files
        "on_leaderboard": ("leaderboard", lambda v: accounts.set_leaderboard(db, uid, v)),
        "battle_deadline_hour": ("battle_deadline", lambda v: game.set_battle_deadline(db, uid, v)),
        "difficulty": ("difficulty", lambda v: game.set_difficulty(db, uid, now, v)),
        "week_start": ("week_start", lambda v: game.set_week_start(db, uid, now, v)),
        "day_change_hour": ("day_change", lambda v: accounts.set_clock(db, uid, hour=v)),
        "timezone": ("timezone", lambda v: accounts.set_clock(db, uid, zone=v)),
    }
    messages, planned = [], False
    for name, (label, setter) in setters.items():
        if name not in settings or settings[name] is None:
            continue
        try:
            planned = setter(settings[name]) is True or planned   # only set_clock answers True (= waits)
        except game.GameError:
            messages.append(game.msg("msg.import_setting_skipped", setting=label))
    if planned:
        messages.append(game.msg("msg.clock_planned"))
    return messages
