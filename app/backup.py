"""Export and import of one account's game: for backups and for moving to another server.

The file is JSON. Two kinds: "game" (the game state only) and "all" (game state plus settings).
Never in it: password hash, Home Assistant token, logins (sessions). The account's name isn't either,
so a file can be imported into an account with another name.

Protection against editing: the server signs the file with an HMAC (like the login cookie), made
with a key only this server knows, plus the account id. Importing is always allowed, but if the
signature does not fit (edited file, another server, another account), days and bosses dated from the
import day on are dropped, running effects are cut to their normal length and time travel is dropped.
Real signatures that other servers could check would need a package (Ed25519), and on a self-hosted
server they would not stop the owner anyway.

Backwards compatible on purpose: a file only holds rows and columns. Columns a file lacks get the
database's default, things this server doesn't know (a table, a column, an item from another
version) are skipped and listed before the import.
"""
import hashlib
import hmac
import json
import sqlite3
from datetime import date, datetime, timedelta

import accounts
import game
import prefs
import rhythm
from db import columns, delete_game, guess_along, replace_old_boss
from items import BOSSES, ENCOUNTERS, ITEMS, OLD_BOSSES, PETS, achievement_step_ok

# ---------------------------------------------------------------------------
# Tuning knobs
# ---------------------------------------------------------------------------
# The file layout; raise it when the meaning of stored data changes.
# 2: a daily's rhythm may be an interval ("every 3 2026-12-16"), which version 1 cannot read.
# 3: an erased quest (column "purged") has an empty title, which versions 1 and 2 refuse.
# 4: gold may be below 0 (a debt from an undone check, game.add_gold), which versions 1 to 3 refuse.
FORMAT = 4
OLDEST_FORMAT = 1           # older files are refused: raise it only if old files can no longer be read right
IMPORT_MAX_BYTES = 5_000_000   # a year of playing is well below 1 MB
TEXT_MAX = 200_000          # longest single value (a battle's plan and log are the longest)
IMPORT_MAX_AGE_DAYS = 400   # older backups are refused: every day in between is caught up (battles, pet), which takes a while
TRAVEL_MAX_DAYS = 3650      # a test file's own clock may run at most this far ahead: what counts up to today must come to an end
# Biggest number a file may hold. No real game comes near it; a made-up 1e300 as XP would make the
# level-up loop run forever (1e300 - 100 is still 1e300) and stop the whole server.
NUMBER_MAX = 10**9
# Highest level of the hero and the pet in a file. From level 100 on a level takes about six weeks, so no real game
# comes near it.
LEVEL_MAX = 10_000
# Most turns left in a file's open battle. A real one has one turn per missed quest; a made-up billion would
# keep the battle that runs on its own (game.auto_battles) busy for hours, and every other request waiting.
BATTLE_TURNS_MAX = 1000
# Numbers the game itself keeps in a range: out of range is moved into it instead of refused, like a
# too long text is cut (see fit). So a later version may lower a limit and old backups still work.
CLAMPED = {("player", "hp"): (0, game.HP_MAX),
           ("quests", "catch_up"): (0, 1),
           ("sections", "folded"): (0, 1),
           ("quests", "checks_kept"): (0, 1),
           ("quests", "along"): (0, 1),
           ("quests", "finish_seen"): (0, 1),
           ("project_checks", "goal"): (0, 10**6),
           ("project_checks", "missing"): (0, 10**6),
           ("quests", "milestones"): (1, game.PROJECT_MILESTONES_MAX),
           ("labels", "color"): (1, game.LABEL_COLORS),
           ("pauses", "outage"): (0, 2),
           ("pet", "alone"): (0, game.PET_LONELY_DAYS),
           ("pet", "met"): (0, 1)}

# Tables with a user_id column. The order matters for the import: quests first, the
# tables below point at them.
OWN_TABLES = ["player", "quests", "sections", "ideas", "days", "pauses", "battles", "bosses", "pet", "inventory",
              "rewards", "discoveries", "achievements", "events", "encounters", "calendar", "phases", "moods", "labels"]   # older files lack the newer ones: fine
# Columns of `player` that never travel. game_id names this game on this server, an import is a new game
# (game.game_id). trial_day: an import is no first day, and a file must not be able to skip a battle.
OWN_TO_SERVER = ("game_id", "trial_day", "outage_news")
# Tables that belong to a quest (quest_id) instead of an account.
QUEST_TABLES = ["completions", "catch_ups", "checklist", "habit_taps", "quest_labels", "wishes", "project_checks"]
# … or to an idea (idea_id).
IDEA_TABLES = ["idea_labels"]
# Their own id is only a number in this database: on import they get new ones.
NEW_IDS = ["quests", "sections", "ideas", "checklist", "bosses", "inventory", "rewards", "events", "encounters", "calendar", "phases", "labels"]
# Texts the player typed: cleaned like in the app (see fit). (table, column) -> (longest, may be empty)
TEXTS = {("quests", "title"): (game.TITLE_MAX, False),
         ("quests", "note"): (game.NOTE_MAX, True),
         ("quests", "went_well"): (game.LOOK_BACK_MAX, True),
         ("quests", "next_time"): (game.LOOK_BACK_MAX, True),
         ("ideas", "title"): (game.TITLE_MAX, False),
         ("ideas", "note"): (game.NOTE_MAX, True),
         ("checklist", "text"): (game.CHECKLIST_TEXT_MAX, False),
         ("rewards", "title"): (game.REWARD_TITLE_MAX, False),
         ("rewards", "note"): (game.NOTE_MAX, True),
         ("labels", "name"): (game.LABEL_NAME_MAX, False),
         ("sections", "name"): (game.SECTION_NAME_MAX, False)}
# Columns that hold a game day. The game counts with them and the page shows them: anything that is no date refuses the
# file. Not here: encounters.until, phases.start and moods.day, there the game lets an odd row go (see write_tables).
DAYS = {"player": ["settled_until", "died_on", "suggest_after"],
        "quests": ["start_day", "due", "done_day", "created_day", "deleted_from", "goal_week", "first_due",
                   "extended_day", "plan_start", "purged", "trashed", "working"],
        "ideas": ["created_day", "gone", "trashed"],
        "days": ["day"], "pauses": ["day"], "battles": ["day"], "bosses": ["start_day", "end_day", "quiet_until"],
        "pet": ["sad_until", "lonely_since", "back_on", "fed_on"], "discoveries": ["day"], "achievements": ["day"],
        "encounters": ["day", "answered"], "calendar": ["day", "until"], "completions": ["day"],
        "catch_ups": ["day", "until"], "checklist": ["done_day"], "habit_taps": ["day"], "wishes": ["day"], "project_checks": ["day"]}
# The same for a moment, and how exactly the game writes it (isoformat's timespec).
TIMES = {("events", "time"): "minutes", ("battles", "deadline"): "seconds"}


def signature(key, uid, content):
    """HMAC over the file's content in a fixed form (sorted keys, no spaces), plus the account id.
    The key is derived from the server's secret, so an export signature can never be used as a cookie."""
    return sign_text(key, uid, json.dumps(content, sort_keys=True, separators=(",", ":")))


def sign_text(key, uid, text):
    """signature() for content already turned into text. origin() tries many account ids on the same
    file: turning a big file into text once instead of once per account saves most of the work."""
    export_key = hmac.new(key, b"kwesto export", hashlib.sha256).digest()
    return hmac.new(export_key, f"{uid}\n{text}".encode(), hashlib.sha256).hexdigest()


def server_id(key):
    """A short public mark of this server, written into every file. Made from the secret with HMAC,
    so it says nothing about the secret, but tells "from here" apart from "from another server".
    Covered by the signature like everything else: changing it only makes the file "foreign"."""
    return hmac.new(key, b"kwesto server", hashlib.sha256).hexdigest()[:16]


def origin(db, uid, key, content, sent, others=True):
    """Where the file comes from, for the message before importing:
    own (signature fits this account), other_account (fits another account of this server,
    deleted ones too), edited (from this server, but no signature fits), other_server,
    unknown (an older file without server mark: edited or foreign can't be told apart).
    others=False skips trying every other account (one HMAC over the whole file each): the preview
    has no password and no lock-out, so it must stay cheap. It says this_server instead of
    other_account/edited; the real import (with password) tells them apart."""
    if not isinstance(sent, str) or not sent.isascii():   # compare_digest refuses other characters
        sent = ""
    text = json.dumps(content, sort_keys=True, separators=(",", ":"))   # the form signature() uses

    def fits(account_id):
        return hmac.compare_digest(sent, sign_text(key, account_id, text))
    if fits(uid):
        return "own"
    mark = content.get("server")
    if mark is not None and mark != server_id(key):
        return "other_server"
    if not others:
        return "this_server" if mark is not None else "unknown"
    last = accounts.last_account_id(db)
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
        # In the order they were written (rowid): an index (db.upgrade) would otherwise hand them out sorted
        # by key, and the import gives new ids in file order, so the chronicle would come back mixed up.
        rows = db.execute(f"SELECT * FROM {table} WHERE user_id = ? ORDER BY rowid", (uid,)).fetchall()
        tables[table] = [{k: r[k] for k in r.keys() if k not in ("user_id", *OWN_TO_SERVER)} for r in rows]
    for table in QUEST_TABLES:
        rows = db.execute(f"SELECT t.* FROM {table} t JOIN quests q ON q.id = t.quest_id"
                          " WHERE q.user_id = ? ORDER BY t.rowid", (uid,)).fetchall()
        tables[table] = [dict(r) for r in rows]
    for table in IDEA_TABLES:
        tables[table] = [dict(r) for r in db.execute(f"SELECT t.* FROM {table} t JOIN ideas i ON i.id = t.idea_id"
                                                     " WHERE i.user_id = ? ORDER BY t.rowid", (uid,))]
    content = {
        "kwesto": FORMAT,
        "server": server_id(key),   # older files don't have it (origin() then says "unknown")
        "kind": "all" if with_settings else "game",
        "exported": now.isoformat(timespec="minutes"),
        "day": game.today_of(db, uid, now).isoformat(),
        # Part of the game, so it always travels: a test account stays one. (Files up to v0.11 also hold
        # "ranked", the leaderboard's move mark: ignored since the leaderboard is gone.)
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
        "prefs": prefs.prefs(account),
        "custom_css": account["custom_css"] or "",
        "battle_deadline_hour": account["battle_deadline_hour"],
        "difficulty": account["difficulty_next"] or account["difficulty"],
        "week_start": game.week_eras(db, uid)[-1][1],
        **prefs.clock_settings(account),   # day_change_hour, timezone
        "mood": game.mood_settings(db, uid),   # logbook on, which suggestions
    }


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------
def read(db, uid, now, key, text, others=False):
    """Reads and checks a file. Returns (content, facts): facts are what the player sees before
    importing (date, kind, signature fits, unknown things). others: see origin()."""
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
        day = date.fromisoformat(content.get("day"))   # the game day of the backup, shown before importing
    except (TypeError, ValueError):
        raise game.GameError("error.import_bad_file") from None
    if (game.today_of(db, uid, now) - day).days > IMPORT_MAX_AGE_DAYS:
        raise game.GameError("error.import_too_old_backup", days=IMPORT_MAX_AGE_DAYS)
    if abs(file_clock(accounts.get(db, uid), content)) > TRAVEL_MAX_DAYS * 24 * 60:
        raise game.GameError("error.import_bad_file")
    if runs_ahead(db, uid, now, content):
        raise game.GameError("error.import_future")
    sent = content.pop("signature", None)
    where = origin(db, uid, key, content, sent, others)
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


def file_clock(account, content):
    """How many minutes the file's game runs ahead of the real time (dev mode's time travel). Only a test
    account keeps it: otherwise a changed file could set the clock ahead."""
    data = content.get("account") if isinstance(content.get("account"), dict) else {}
    offset = data.get("time_offset")
    return offset if (account["test_account"] or data.get("test_account")) and type(offset) is int else 0


def runs_ahead(db, uid, now, content):
    """True if the file's game day, last settled day or last death lies after today. A settled day in
    the future means no day change, no boss and no cost until then: a free pause from an edited file, or
    a game locked without a word when the exporting server's clock ran ahead. A test account's time travel
    comes along with the file (replace_game), so its later days are fine. Values that are no dates are
    left to the trial run."""
    account = accounts.get(db, uid)
    today = game.today_of(db, uid, now + timedelta(minutes=file_clock(account, content) - account["time_offset"]))
    rows = content["tables"].get("player")
    days = [content.get("day")] + [row.get(column) for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict)
                    for column in ("settled_until", "died_on")]
    for value in days:
        try:
            if date.fromisoformat(value) > today:
                return True
        except (TypeError, ValueError):
            pass
    return False


def unknown_things(db, tables):
    """Everything this server would skip, e.g. ["item:laser_sword", "quests.color"]."""
    unknown = []
    for table, rows in tables.items():
        if table not in OWN_TABLES + QUEST_TABLES + IDEA_TABLES:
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
    bosses = BOSSES.keys() | OLD_BOSSES
    check = {"inventory": ("item", "item", ITEMS), "bosses": ("key", "boss", bosses), "pet": ("species", "pet", PETS)}
    if table in check:
        column, kind, known = check[table]
        value = row.get(column)
        return None if value in known else f"{kind}:{value}"
    if table == "encounters":
        return None if row.get("key") in ENCOUNTERS else f"encounter:{row.get('key')}"
    if table == "discoveries":
        known = ITEMS if row.get("kind") == "item" else bosses
        return None if row.get("key") in known else f"{row.get('kind')}:{row.get('key')}"
    if table == "achievements":   # a badge or step this version doesn't know (or made up): skipped
        key = row.get("key") if isinstance(row.get("key"), str) else None
        return None if achievement_step_ok(key, row.get("step")) else f"achievement:{row.get('key')}"
    return None


def import_file(db, uid, now, key, text, password):
    """Replaces the account's whole game with the file's. Asks for the password: a stolen cookie
    must not be enough to wipe a game. Returns messages for the app."""
    account = accounts.require_password(db, uid, password)
    content, facts = read(db, uid, now, key, text, others=True)
    trial_run(db, uid, now, content, facts, account)
    test, label_ids = replace_game(db, uid, now, content, facts, account)
    prefs.drop_label_filters(db, uid)   # the old game's label ids; the file's settings set theirs below
    messages = [game.msg("msg.imported")]
    if facts["origin"] == "other_account":   # the preview couldn't tell (see origin)
        messages.append(game.msg("msg.imported_other_account"))
    if test and not account["test_account"]:
        messages.append(game.msg("msg.imported_test"))
    if facts["settings"]:
        messages += apply_settings(db, uid, now, content["settings"], label_ids)
    return messages


def trial_run(db, uid, now, content, facts, account):
    """Imports into a copy of the database in memory first and catches up the days there, like the
    next request would. A file that only breaks then (a date that is no date, a game whose last
    settled day is decades ago) is refused before the real game is touched. Without this, such a
    game would fail on every request, keep the server busy for minutes, or even stop it from starting
    (main() in server.py catches up every account). Then it opens what the page and the app open next, and lets
    an open battle run on its own: a file may get through the day change and break only there. The copy is needed
    because settle() saves (commit) along the way, which a rollback could not take back."""
    db.commit()   # backup() waits forever for changes that are not saved yet
    copy = sqlite3.connect(":memory:")
    copy.row_factory = sqlite3.Row
    try:
        db.backup(copy)   # the whole database: small, and importing is rare
        replace_game(copy, uid, now, content, facts, account)
        # The next request's time: the same clock, with the time travel the file brought along. Before the limit
        # below, or a file could travel past it.
        now += timedelta(minutes=accounts.get(copy, uid)["time_offset"] - account["time_offset"])
        row = game.player(copy, uid)
        if row and (game.today_of(copy, uid, now) - date.fromisoformat(row["settled_until"])).days \
                > IMPORT_MAX_AGE_DAYS + 1:   # +1: a backup's last settled day is the day before it
            raise ValueError("too many days to catch up")
        game.settle(copy, uid, now)
        open_everything(copy, uid, now)
        game.settle(copy, uid, now + timedelta(days=2))   # by then an open battle's deadline has passed
        game.state(copy, uid, now + timedelta(days=2))
    except game.GameError:
        raise
    except Exception:   # any other failure means: this file does not work here
        raise game.GameError("error.import_bad_file") from None
    finally:
        copy.close()


def open_everything(db, uid, now):
    """Works out what the page and the Android app ask for: state, statistics, archive, trash bin, reminders and widgets."""
    game.state(db, uid, now)
    game.long_notes(db, uid)
    game.stats(db, uid, now)
    game.archive(db, uid, now)
    game.trash(db, uid, now)
    game.reminders(db, uid, now, prefs.prefs_or_default(accounts.get(db, uid)), home=True,
                   hero=True, boss=True, habits=True, projects=True, streak=True)


def replace_game(db, uid, now, content, facts, account):
    """Puts the file's game in place of the account's game. Returns (test, label_ids): the account is
    a test account now / the labels' ids in the file and here (see write_tables)."""
    delete_game(db, uid)
    try:
        label_ids = write_tables(db, uid, content["tables"])
    except (sqlite3.Error, ValueError, TypeError, KeyError, AttributeError):
        raise game.GameError("error.import_bad_file") from None   # the server rolls everything back
    game.badges_seen(db, uid)   # the file's badges are no news: one toast for each would be a flood
    data = content.get("account") if isinstance(content.get("account"), dict) else {}
    # A test account (dev mode here, or the file says so) stays one. A file this server can't check
    # does NOT make a test account (that punished honest moves to another server): it only loses what
    # is dated from today on (game.drop_from_import_day) and its running effects are cut (game.cap_running).
    test = account["test_account"] or bool(data.get("test_account"))
    moved = not facts["trusted"] and not test
    offset = file_clock(account, content)
    db.execute("UPDATE accounts SET test_account = ?, time_offset = ? WHERE id = ?", (int(test), offset, uid))
    travelled = now + timedelta(minutes=offset - account["time_offset"])   # a test file's own clock
    game.drop_odd_phases(db, uid, game.today_of(db, uid, travelled).isoformat())
    game.drop_odd_wishes(db, uid, game.today_of(db, uid, travelled).isoformat())
    # The trash bin's days start anew: the next day change must not erase what lay in an old file for long.
    # Tomorrow is the latest (thrown away today): a later day would count down later than the bin says.
    today = game.today_of(db, uid, travelled).isoformat()
    for table in ("quests", "ideas"):
        db.execute(f"UPDATE {table} SET trashed = max(?, min(trashed, ?)) WHERE user_id = ? AND trashed IS NOT NULL",
                   (today, game.day_plus(today, 1), uid))
    # No server knows its outages beforehand: such a row would be a day without a battle that still pays.
    db.execute("DELETE FROM pauses WHERE user_id = ? AND outage > 0 AND day > ?", (uid, today))
    if moved:
        game.drop_from_import_day(db, uid, game.today_of(db, uid, now))
        game.cap_running(db, uid, game.today_of(db, uid, now).isoformat())
    # Off since the file was made? This server knows its own gaps: those days are no missed ones in this game either.
    game.mark_outages(db, uid, travelled)
    game.event(db, uid, now, "event.imported", day=facts["day"], test=test)
    # What the calendar link may show and when the trash bin erases come in the same step (set_prefs saves both
    # together): a server that stops right here must not hand out the new game's titles under the old choice, nor
    # erase what the file's "never" keeps. The other settings: apply_settings.
    saved = content["settings"].get("prefs") if facts["settings"] else None
    shown = {k: v for k, v in saved.items() if k in (*prefs.CALENDAR, "trash_days") and prefs.allowed_pref(k, v)} if isinstance(saved, dict) else {}
    if shown:
        prefs.set_prefs(db, uid, shown)
    db.commit()
    return test, label_ids


def write_tables(db, uid, tables):
    """Writes the file's rows. Returns the labels' ids, old (in the file) -> new (here): the saved list
    filters of the settings point at them too (apply_prefs).
    Labels keep the game's limits (LABELS_MAX, LABELS_PER_QUEST, one per name) by cutting, not refusing,
    like texts that are too long: a second label of a name becomes the first one, labels and a quest's
    labels above the limit are left out. So are open ideas above IDEAS_MAX."""
    quest_ids = {}   # old id from the file -> new id here
    idea_ids, ideas_open, ideas_cut = {}, 0, set()   # the same for ideas; how many are open; old ids left out
    section_ids, sections_in = {}, {}   # the same for sections; new project id -> how many it has
    label_ids = {}   # the same for labels: a quest's labels point at them
    label_names, labels_cut, labels_of = {}, set(), {}   # name -> new id; old ids left out; new quest or idea id -> its label ids
    plans, turns = [], 0
    item_ids = {}   # the same for the inventory: what a battle wore down points at its pieces
    for table in ["quests"] + [t for t in OWN_TABLES + QUEST_TABLES + IDEA_TABLES if t != "quests"]:
        known = set(columns(db, table)) - {"user_id", *OWN_TO_SERVER}
        types = column_types(db, table)
        for row in tables.get(table, []):
            if unknown_key(table, row):
                continue   # an item, boss or pet from another version: skipped (listed before)
            values = {k: v for k, v in row.items() if k in known}
            for column, v in values.items():
                values[column] = check_value(v, types[column])
            for column in values.keys() & set(DAYS.get(table, [])):
                values[column] = check_day(values[column])
            for (t, column), exact in TIMES.items():
                if t == table and column in values:
                    values[column] = datetime.fromisoformat(values[column]).isoformat(timespec=exact)
            if table == "quests" and values.get("purged"):
                values["title"] = ""
                values["note"] = values["went_well"] = values["next_time"] = None   # erased for good (game.erase): stays erased
            else:
                for column in values.keys() & {c for t, c in TEXTS if t == table}:
                    values[column] = fit(values[column], table, column, values.get("kind"))
            for (t, column), (lowest, highest) in CLAMPED.items():
                if t == table and values.get(column) is not None:
                    values[column] = min(max(values[column], lowest), highest)
            if table in ("player", "pet"):
                check_levels(table, values)
            old_id = values.pop("id", None) if table in NEW_IDS else None
            if table == "quests":
                check_reminders(values)
                if "trashed" not in row and values.get("deleted_from") and (
                        values["kind"] == "todo" or values["kind"] == "project" and not values.get("done_day")):
                    values["trashed"] = values["deleted_from"]   # a file from before v0.15, see db.to_v0_15
                values["habit_id"] = values["project_id"] = values["moved_to"] = values["idea_id"] = values["section_id"] = values["follows_id"] = values["streak_from"] = None   # set below, when all quests have their new ids
                check_rhythms(values)
                values["pending"] = clean_pending(values.get("pending"), values.get("bad"))
            if table == "events" and not isinstance(json.loads(values.get("params", "{}")), dict):
                raise ValueError("an event's values are no object")
            if table == "sections":
                values["project_id"] = quest_ids[values["project_id"]]   # KeyError: points at no quest
                if sections_in.get(values["project_id"], 0) >= game.SECTIONS_MAX:
                    continue   # like labels: what is above the limit is left out, its tasks have none then
                sections_in[values["project_id"]] = sections_in.get(values["project_id"], 0) + 1
            if table == "ideas":
                if not values.get("gone"):
                    if ideas_open >= game.IDEAS_MAX:
                        ideas_cut.add(old_id)
                        continue
                    ideas_open += 1
                values["project_id"] = quest_ids.get(values.get("project_id"))
                values["along"] = int(values.get("along") == 1 and values["project_id"] is not None and bool(values.get("gone")))
                values["checklist"] = json.dumps(game.idea_items(values.get("checklist"))) if values.get("checklist") else None
            if table in IDEA_TABLES and values["idea_id"] in ideas_cut:
                continue
            if table in QUEST_TABLES + IDEA_TABLES:
                owner, new_ids = ("quest_id", quest_ids) if table in QUEST_TABLES else ("idea_id", idea_ids)
                values[owner] = new_ids[values[owner]]   # KeyError: points at no quest or idea
                if table in ("quest_labels", "idea_labels"):
                    if values["label_id"] in labels_cut:
                        continue
                    values["label_id"] = label_ids[values["label_id"]]   # KeyError: points at no label
                    mine = labels_of.setdefault((owner, values[owner]), set())
                    if values["label_id"] in mine or len(mine) >= game.LABELS_PER_QUEST:
                        continue
                    mine.add(values["label_id"])
            else:
                values["user_id"] = uid
            if table == "labels":
                name = values["name"].lower()
                if name in label_names:   # the same name twice: one label
                    label_ids[old_id] = label_names[name]
                    continue
                if len(label_names) >= game.LABELS_MAX:
                    labels_cut.add(old_id)
                    continue
            names = ", ".join(values)   # only names from the database itself, never from the file
            cursor = db.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(values))})",
                                list(values.values()))
            if table == "quests":
                quest_ids[old_id] = cursor.lastrowid
            if table == "sections":
                section_ids[old_id] = cursor.lastrowid
            if table == "ideas":
                idea_ids[old_id] = cursor.lastrowid
            if table == "labels":
                label_ids[old_id] = label_names[name] = cursor.lastrowid
            if table == "inventory":
                item_ids[old_id] = cursor.lastrowid
            if table == "battles":
                plans.append(values["day"])
    # A good habit's plan, a project's tasks and a moved original point at another quest: now that every quest has its new id.
    for row in tables.get("quests", []):
        for column in ("habit_id", "project_id", "moved_to", "follows_id", "streak_from"):   # fixed names, never from the file
            if row.get(column) in quest_ids and row.get("id") in quest_ids:
                db.execute(f"UPDATE quests SET {column} = ? WHERE id = ?", (quest_ids[row[column]], quest_ids[row["id"]]))
        if row.get("idea_id") in idea_ids and row.get("id") in quest_ids:
            db.execute("UPDATE quests SET idea_id = ? WHERE id = ?", (idea_ids[row["idea_id"]], quest_ids[row["id"]]))
        if row.get("section_id") in section_ids and row.get("id") in quest_ids:   # only one of its own project
            db.execute("UPDATE quests SET section_id = (SELECT s.id FROM sections s WHERE s.id = ? AND s.project_id = quests.project_id)"
                       " WHERE id = ?", (section_ids[row["section_id"]], quest_ids[row["id"]]))
    if any("along" in row for row in tables.get("quests", [])):
        # Only with a project that left on the same day: edited by hand it would be neither in the project nor on its own
        db.execute("UPDATE quests SET along = 0 WHERE user_id = ? AND along = 1 AND NOT EXISTS (SELECT 1 FROM quests p"
                   " WHERE p.id = quests.project_id AND p.deleted_from = quests.deleted_from)", (uid,))
    else:
        guess_along(db, uid)   # a file from before v0.15
    game.clean_links(db, uid)   # no circles of projects
    for table in ("quests", "ideas"):   # links in notes
        for row in db.execute(f"SELECT * FROM {table} WHERE user_id = ? AND note LIKE ?", (uid, game.LINKED)).fetchall():
            longest = game.PROJECT_NOTE_MAX if table == "quests" and row["kind"] == "project" else game.NOTE_MAX
            db.execute(f"UPDATE {table} SET note = ? WHERE id = ?", (game.renumber_links(row["note"], quest_ids, longest), row["id"]))
    for day in plans:   # the boss's attacks remember their quest (quest_id), see game.prepare_day
        row = db.execute("SELECT status, plan, state FROM battles WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
        plan, state = json.loads(row["plan"]), json.loads(row["state"])
        if row["status"] == "open":
            turns += turns_left(plan, state)
        state.pop("lucky", None)   # a Lucky Day still to be shown is read on every page: nothing from a file gets there
        took = clean_took(state.pop("took", None), item_ids)
        if took:
            state["took"] = took
        if "given" in state:
            state["given"] = bool(state["given"])
        for attack in plan.get("attacks", []):
            attack["quest_id"] = quest_ids.get(attack.get("quest_id"))
        db.execute("UPDATE battles SET plan = ?, state = ? WHERE user_id = ? AND day = ?", (json.dumps(plan), json.dumps(state), uid, day))
    if turns > BATTLE_TURNS_MAX:
        raise ValueError("a battle without an end")
    # An encounter's data is JSON the game reads on every page: a broken one is emptied, so the page still
    # loads. A bounty notice points at its to-do there. Data the game can't use (game.data_ok): a waiting
    # encounter moves on, a running effect ends. The row stays, for the chronicle and the badges.
    for row in db.execute("SELECT id, key, status, until, data FROM encounters WHERE user_id = ?", (uid,)).fetchall():
        try:
            data = json.loads(row["data"])
        except (TypeError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        if row["key"] == "bounty":
            old = data.get("quest_id")
            data["quest_id"] = quest_ids.get(old) if isinstance(old, int) else None
        status, until = row["status"], row["until"]
        if not game.data_ok(row["key"], status, until, data):
            status, until = ("left", None) if status == "open" else (status, None)
        db.execute("UPDATE encounters SET data = ?, status = ?, until = ? WHERE id = ?",
                   (json.dumps(data), status, until, row["id"]))
    # Schonzeit/Schwungzeit: a made-up kind or a start that is no date would break pay() and the page.
    for row in db.execute("SELECT id, kind, start FROM phases WHERE user_id = ?", (uid,)).fetchall():
        if not game.phase_row_ok(row["kind"], row["start"]):
            db.execute("DELETE FROM phases WHERE id = ?", (row["id"],))
    # Moods: a level outside 0-6 or a day that is no date would break the statistics.
    for row in db.execute("SELECT day, level FROM moods WHERE user_id = ?", (uid,)).fetchall():
        if not game.mood_row_ok(row["day"], row["level"]):
            db.execute("DELETE FROM moods WHERE user_id = ? AND day = ?", (uid, row["day"]))
    for row in db.execute("SELECT id, data FROM calendar WHERE user_id = ?", (uid,)).fetchall():
        try:   # the same for the calendar: a broken entry becomes an empty one
            data = json.loads(row["data"])
        except (TypeError, ValueError):
            data = {}
        db.execute("UPDATE calendar SET data = ? WHERE id = ?",
                   (json.dumps(data if isinstance(data, dict) else {}), row["id"]))
    # A project's finish in the chronicle remembers the project: taking the last task back on the
    # same day deletes the entry by that id (see game.update_project).
    for row in db.execute("SELECT id, params FROM events WHERE user_id = ? AND key = 'event.project_done'",
                          (uid,)).fetchall():
        params = json.loads(row["params"])
        params["id"] = quest_ids.get(params.get("id"))
        db.execute("UPDATE events SET params = ? WHERE id = ?", (json.dumps(params), row["id"]))
    replace_old_boss(db)
    return label_ids


def column_types(db, table):
    """{column: "INTEGER", "REAL" or "TEXT"}, as SCHEMA in db.py declares it."""
    return {row["name"]: row["type"].upper() for row in db.execute(f"PRAGMA table_info({table})")}


def check_value(value, kind):
    """One value from the file: only text, a number or empty. Numbers stay within ±NUMBER_MAX
    (that also refuses NaN and Infinity: they compare false with everything). In an INTEGER column
    only whole numbers: 3.0 becomes 3, 2.5 is a broken file. REAL (days.done, bosses.strength) may hold 1.5.
    SQLite would store a text in either of them, too: the game could not count with it, and the page puts
    numbers into its HTML as they are. Returns the value to store."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str, type(None))) \
            or (isinstance(value, str) and len(value) > TEXT_MAX):
        raise ValueError("bad value")
    if isinstance(value, str) and kind != "TEXT":
        raise ValueError("text in a number column")
    if isinstance(value, (int, float)):
        if not -NUMBER_MAX <= value <= NUMBER_MAX:
            raise ValueError("number out of range")
        if kind == "INTEGER":
            if value != int(value):
                raise ValueError("not a whole number")
            value = int(value)
    return value


def check_day(value):
    """A game day from the file as the game writes it (YYYY-MM-DD), or None. An empty text is None too: a column that
    needs a day refuses that itself."""
    return None if value in (None, "") else date.fromisoformat(value).isoformat()


def clean_took(took, item_ids):
    """What an auto battle took (game.what_it_took), or None. The game hands it out again if the battle's day is marked as
    an outage day later (game.give_battle), so it is checked like every other value of a file. Above all the XP: a
    made-up amount would level the hero up for minutes, inside a request everybody else waits for. A death costs one
    level and what was gathered in the next, never more. Items only as items.py knows them, like the inventory's rows.
    `wear` names the inventory's pieces, which have new ids here (item_ids)."""
    if not isinstance(took, dict):
        return None

    def number(value, highest):
        return min(max(check_value(value or 0, "INTEGER") or 0, 0), highest)
    clean = {"xp": number(took.get("xp"), 2 * game.xp_needed(game.XP_LEVEL_STEP_UNTIL)), "gold": number(took.get("gold"), NUMBER_MAX),
             "hp": number(took.get("hp"), game.HP_MAX), "streak": number(took.get("streak"), NUMBER_MAX)}
    items = took.get("items") if isinstance(took.get("items"), list) else []
    clean["items"] = [{"item": i["item"], "durability": number(i.get("durability"), NUMBER_MAX), "worn": int(bool(i.get("worn")))}
                      for i in items if isinstance(i, dict) and isinstance(i.get("item"), str) and i["item"] in ITEMS]
    wear = took.get("wear") if isinstance(took.get("wear"), dict) else {}
    clean["wear"] = {str(item_ids[int(old)]): number(n, NUMBER_MAX) for old, n in wear.items()
                     if old.isdigit() and int(old) in item_ids and number(n, NUMBER_MAX)}
    clean["sad"] = check_day(took["sad"]) if isinstance(took.get("sad"), str) else None
    return {key: value for key, value in clean.items() if value}


def turns_left(plan, state):
    """How many turns an open battle from the file still takes: yours, or the boss's attacks if there are more."""
    turn, attack = state["turn_i"], state["attack_i"]
    if not type(turn) is type(attack) is type(plan["turns"]) is int or turn < 0 or attack < 0:
        raise ValueError("impossible battle")
    return max(plan["turns"] - turn, len(plan["attacks"]) - attack, 0)


def check_levels(table, values):
    """The hero and the pet as a real game leaves them: level from 1 to LEVEL_MAX, and less XP than the next
    level needs (give_xp levels up until it is so). A file that breaks this was changed by hand:
    refused, not repaired. Gold may be below 0
    since FORMAT 4 (a debt, see game.add_gold): a made-up debt only hurts its maker."""
    level, xp = values.get("level", 1), values.get("xp", 0)
    # The two old curves below had no end. Here they stop where the hero's stops today: a made-up level would
    # allow XP for thousands of level-ups at the next tick.
    old = min(level, game.XP_LEVEL_STEP_UNTIL)
    needed = game.xp_needed(level) if table == "player" else game.pet_xp_needed(level)
    if table == "player":
        # Before v0.10 each level needed 50 XP more (now XP_LEVEL_STEP): a file from then may hold
        # more XP than the new curve allows. Fine: the next XP the hero earns levels them up.
        needed = max(needed, 100 + 50 * (old - 1))
    else:   # … and before v0.14 a pet's level needed 100 XP more each time, without an end
        needed = max(needed, 100 * old)
    if not 1 <= level <= LEVEL_MAX or not 0 <= xp < needed:
        raise ValueError(f"impossible {table}")


def check_rhythms(quest):
    """A rhythm this version cannot read would break every day's settlement later, so the file is
    refused now (RhythmError is a ValueError). The planned rhythm in `pending`: see clean_pending."""
    rhythm.check(quest.get("rhythm") or "* * *")


def clean_pending(text, bad):
    """A quest's planned changes (see game.edit_quest), rebuilt from the known keys with the checks the
    app uses. The keys become column names at the day change (game.apply_pending), so a file must never
    bring its own. Unknown keys are dropped; a known one with a value the app would refuse, or without
    its date, refuses the file (ValueError)."""
    if text is None:
        return None
    changes = json.loads(text)   # not a text: TypeError, refused like the rest
    if not isinstance(changes, dict):
        raise ValueError("pending is no object")
    clean = {k: date.fromisoformat(changes[k]).isoformat() for k in game.PENDING_DATES if k in changes}
    try:
        if "weight" in changes:
            clean["weight"] = game.clean_weight(changes["weight"])
        if "week_goal" in changes:
            clean["week_goal"] = game.clean_week_goal(changes["week_goal"], bad)
    except game.GameError:
        raise ValueError("planned value out of range") from None
    if "rhythm" in changes:
        if not isinstance(changes["rhythm"], str):
            raise ValueError("rhythm is no text")
        rhythm.check(changes["rhythm"])
        clean["rhythm"] = changes["rhythm"]
    if "due" in changes:
        clean["due"] = changes["due"] and date.fromisoformat(changes["due"]).isoformat()
    if (clean.keys() & {"weight", "rhythm", "due"} and "from" not in clean) \
            or ("week_goal" in clean and "week_from" not in clean):
        raise ValueError("planned change without its date")
    return json.dumps(clean) if clean.keys() & set(game.PENDING_COLUMNS) else None


def check_reminders(quest):
    """A quest's reminder settings, cleaned like the app cleans them (game.clean_reminder). A value this
    version does not offer (another step, another choice) turns that reminder off instead of refusing the
    file: a reminder does nothing in the game. Files from before reminders have none of the keys: the
    columns' defaults (off) count then."""
    if not set(game.REMIND_COLUMNS) & quest.keys():
        return
    try:
        quest.update(game.clean_reminder(quest.get("kind"), quest.get("project_id"), quest))
    except game.GameError:   # one bad value: only that one goes, the other settings stay
        wanted = {k: quest.get(k) for k in game.REMIND_COLUMNS}
        for column, clean in (("remind_time", game.clean_remind_time), ("remind_before", game.clean_remind_before)):
            try:
                clean(wanted[column])
            except game.GameError:
                wanted[column] = None
        quest.update(game.clean_reminder(quest.get("kind"), quest.get("project_id"), wanted))


def fit(value, table, column, kind=None):
    """A text from the file, cleaned like the app cleans what is typed (no invisible characters,
    one Unicode form). Too long is cut instead of refused: a later version may lower a limit, and
    old backups must still work then. An empty title is a broken file (ValueError)."""
    longest, may_be_empty = TEXTS[(table, column)]
    if kind == "project" and column == "note":
        longest = game.PROJECT_NOTE_MAX
    if value is None and may_be_empty:
        return None
    if not isinstance(value, str):
        raise ValueError("bad text")
    if column in ("note", "went_well", "next_time"):
        return (game.clean_note(value, TEXT_MAX) or "")[:longest].rstrip() or None
    text = game.clean_text(value, TEXT_MAX, missing=None)[:longest].rstrip()
    if not text:
        raise ValueError("empty text")
    return text


def apply_mood(db, uid, now, value):
    """The mood logbook's settings from a file: {"on", "rest", "boost"}."""
    if not isinstance(value, dict):
        raise game.GameError("error.invalid_input")
    game.set_mood_log(db, uid, now, bool(value.get("on")))
    for kind in ("rest", "boost"):
        game.set_suggest(db, uid, kind, value.get(kind) is not False)


def apply_prefs(db, uid, value, messages, label_ids):
    """The display settings one by one: a file from a newer server may hold a setting (or a choice) this
    server doesn't know. That one is left out and named once; all the others are still taken over.
    A list's label filter holds label ids: the import gave the labels new ones (label_ids, old -> new),
    so the filter follows. An id the file's game doesn't have goes; 0 = "without label" stays."""
    if not isinstance(value, dict):
        raise game.GameError("error.invalid_input")
    if isinstance(value.get("lists"), dict):
        def moved(view):
            if not isinstance(view, dict) or not isinstance(view.get("labels"), list):
                return view   # an older file's view without a filter, or a broken one (refused below)
            ids = [0 if i == 0 else label_ids.get(i) for i in view["labels"] if type(i) is int]
            return view | {"labels": list(dict.fromkeys(i for i in ids if i is not None))}
        value = value | {"lists": {name: moved(view) for name, view in value["lists"].items()}}
    if value.get("theme") == "lava":   # old backups still say lava: Glut now (like set_prefs)
        value = value | {"theme": "glut"}
    kept = {k: v for k, v in value.items() if prefs.allowed_pref(k, v)}
    prefs.set_prefs(db, uid, kept)
    if len(kept) < len(value):
        messages.append(game.msg("msg.import_setting_skipped", setting="display"))


def apply_settings(db, uid, now, settings, label_ids):
    """Every setting goes through its usual setter, with its usual checks and delays (difficulty and
    week start from tomorrow or next week, the clock when the game day allows). One that is refused
    (e.g. a time zone this server doesn't know) stays as it was and is named in a message."""
    # name in the file: (its label in the app, "settings.<label>" in i18n-<language>.js; the setter)
    setters = {
        "language": ("language", lambda v: prefs.set_language(db, uid, v)),
        "prefs": ("display", lambda v: apply_prefs(db, uid, v, messages, label_ids)),   # key by key, see there
        "custom_css": ("custom_css", lambda v: prefs.set_custom_css(db, uid, v)),   # missing in older files
        "battle_deadline_hour": ("battle_deadline", lambda v: game.set_battle_deadline(db, uid, v)),
        "difficulty": ("difficulty", lambda v: game.set_difficulty(db, uid, now, v)),
        "week_start": ("week_start", lambda v: game.set_week_start(db, uid, now, v)),
        "day_change_hour": ("day_change", lambda v: prefs.set_clock(db, uid, hour=v)),
        "timezone": ("timezone", lambda v: prefs.set_clock(db, uid, zone=v)),
        "mood": ("mood_log", lambda v: apply_mood(db, uid, now, v)),   # missing in older files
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
