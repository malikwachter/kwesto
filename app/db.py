"""Database: a single SQLite file. Tables are created on startup.

You can look inside the file with e.g. `sqlite3 data/kwesto.db` or the
program "DB Browser for SQLite".

Every account has its own game. That's why almost every table has a `user_id` column
(the id from `accounts`). `completions` doesn't need one: it belongs to a quest,
and the quest belongs to an account.
"""
import hashlib
import os
import sqlite3
import sys
import time
from pathlib import Path

SCHEMA = """
-- Who may log in. The password is stored only as a hash (see accounts.py).
CREATE TABLE IF NOT EXISTS accounts (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Anna" and "anna" are the same account
    password TEXT NOT NULL,
    role     TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'tester', 'admin')),
    language TEXT,                                 -- empty = the app follows the browser
    test_account INTEGER NOT NULL DEFAULT 0,       -- 1 = dev mode was switched on (for good)
    time_offset  INTEGER NOT NULL DEFAULT 0,       -- dev mode: minutes this account's clock runs ahead
    session_key  TEXT NOT NULL DEFAULT '',         -- no longer used (always ''): logins live in "sessions"
    on_leaderboard INTEGER NOT NULL DEFAULT 1,     -- unused since v0.12 (the leaderboard is gone), kept for old databases
    ha_token      TEXT UNIQUE,                     -- sha256 of the account's Home Assistant token, NULL = none
    ha_token_used TEXT,                            -- when Home Assistant last used it ("2026-12-10 20:00")
    calendar_key  TEXT,                            -- sha256 of the key in the calendar feed's link, NULL = no link
    calendar_used TEXT,                            -- when a calendar app last fetched it ("2026-12-10 20:00")
    day_change_hour INTEGER NOT NULL DEFAULT 4,    -- the game day ends at this hour (0-6)
    timezone TEXT NOT NULL DEFAULT '',             -- e.g. "Europe/Berlin"; empty = the server's clock
    battle_deadline_hour INTEGER NOT NULL DEFAULT 12,   -- fight yourself until this hour the next day (8-23)
    difficulty      TEXT NOT NULL DEFAULT 'normal',     -- easy, normal, hard, hardcore
    difficulty_next TEXT,                          -- a change waiting for its day (NULL = none) …
    difficulty_from TEXT,                          -- … which is this game day
    week_starts     TEXT,                          -- JSON [[first day, weekday], …] of week-start changes, NULL = Monday
    prefs           TEXT,                          -- JSON {"font": "large", …} display settings (prefs.PREFS), NULL = never saved
    custom_css      TEXT,                          -- the player's own CSS (prefs.set_custom_css), NULL = none
    news_seen       TEXT,                          -- last version whose news the player closed ("0.4.0", changes.py), NULL = none yet
    last_active     INTEGER,                       -- unix time of the last use of any login (sessions.py), NULL = unknown
    clock_next      TEXT,                          -- JSON {"day_change_hour": 5, "timezone": "…"} waiting for the next game day (prefs.set_clock)
    ranked_from     TEXT,                          -- unused since v0.12 (was the leaderboard's move mark), kept for old databases
    ranked_level    INTEGER,                       -- unused since v0.12
    ranked_best     INTEGER NOT NULL DEFAULT 0,    -- unused since v0.12
    totp_secret     TEXT,                          -- two-factor login (totp.py): the shared secret, NULL = off
    totp_pending    TEXT,                          -- a secret being set up, until its first code was right
    totp_step       INTEGER,                       -- the last time step whose code was used (each works once)
    totp_recovery   TEXT,                          -- JSON list of the sha256 hashes of the unused recovery codes
    mood_since      TEXT,                          -- mood logbook (game/mood.py) on since this game day, NULL = off
    suggest_rest    INTEGER NOT NULL DEFAULT 1,    -- 0 = "don't suggest Schonzeit again"
    suggest_boost   INTEGER NOT NULL DEFAULT 1     -- 0 = "don't suggest Schwungzeit again"
);

-- One row per account: the hero.
CREATE TABLE IF NOT EXISTS player (
    user_id       INTEGER PRIMARY KEY,
    level         INTEGER NOT NULL DEFAULT 1,
    xp            INTEGER NOT NULL DEFAULT 0,
    gold          INTEGER NOT NULL DEFAULT 0,
    hp            INTEGER NOT NULL DEFAULT 100,
    streak        INTEGER NOT NULL DEFAULT 0,
    best_streak   INTEGER NOT NULL DEFAULT 0,
    best_level    INTEGER NOT NULL DEFAULT 1,
    settled_until TEXT NOT NULL,       -- last game day a battle was prepared for
    died_on       TEXT,                -- game day of the last death (for Home Assistant)
    gold_row      INTEGER NOT NULL DEFAULT 0,  -- gold middle hits in a row, across battles ("bullseye" badge)
    badges_seen   INTEGER NOT NULL DEFAULT 0,  -- how many achievements rows the player was shown (game.badge_news)
    suggest_after TEXT,                -- no Schonzeit/Schwungzeit suggestion before this game day (game/mood.py), NULL = any day
    game_id       TEXT,                -- random, new for each game (game.game_id); never in a backup file, NULL = not made yet
    trial_day     TEXT,                -- first game day of a new game: no battle that night (game/day.py); never in a backup file
    outage_news   TEXT                 -- JSON: outage days the page hasn't told about yet (game.outage_news); never in a backup file
);

CREATE TABLE IF NOT EXISTS quests (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL DEFAULT 1,
    title        TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('daily', 'todo', 'habit', 'project')),
    weight       INTEGER NOT NULL DEFAULT 2 CHECK (weight BETWEEN 1 AND 3),
    rhythm       TEXT NOT NULL DEFAULT '* * *',     -- dailies only: "day month weekday" like cron (rhythm.py)
    start_day    TEXT,                               -- dailies only: counts (and punishes) from this game day
    due          TEXT,                               -- to-dos only: game day YYYY-MM-DD or empty
    done_day     TEXT,                               -- to-dos only: game day it was completed
    created_day  TEXT NOT NULL,
    deleted_from TEXT,                               -- from this game day on the quest no longer counts
    source       TEXT NOT NULL DEFAULT 'app',        -- 'app' or 'ha'
    streak       INTEGER NOT NULL DEFAULT 0,         -- dailies only: scheduled days done in a row
    best_streak  INTEGER NOT NULL DEFAULT 0,
    pending      TEXT,                               -- planned changes as JSON, count from "from" on (game.edit_quest)
    bad          INTEGER NOT NULL DEFAULT 0,         -- habits only: 1 = a bad habit (tapping it costs), 0 = a good one
    habit_id     INTEGER REFERENCES quests(id),      -- dailies only: the firm plan of this good habit (game.add_quest)
    week_goal    INTEGER,                            -- good habits only: days a week it should be tapped (empty = no goal)
    goal_week    TEXT,                               -- good habits only: Monday of the last week whose goal was settled
    project_id   INTEGER REFERENCES quests(id),      -- to-dos only: the project this task belongs to (empty = none)
    first_due    TEXT,                               -- projects only: the deadline it was created with (early boost)
    late         INTEGER NOT NULL DEFAULT 0,         -- projects only: delay penalty in percent (overdue days, extensions)
    extended_day TEXT,                               -- projects only: game day of a late extension (one attack that night)
    crit_used    INTEGER NOT NULL DEFAULT 0,         -- projects only: 1 = its critical hit was put into a battle
    milestones   INTEGER NOT NULL DEFAULT 1,         -- projects only: checks until the deadline (1 = only the deadline)
    plan_start   TEXT,                               -- projects only: day a later deadline was set (empty = created_day)
    note         TEXT,                               -- free text for the player (links, details), no effect on the game
    purged       TEXT,                               -- day its texts were erased for good, see game.erase (title is "" then)
    remind_time  TEXT,                               -- dailies only: reminder time "HH:MM" on the account's clock (empty = none)
    remind_on    INTEGER NOT NULL DEFAULT 0,         -- dailies only: 1 = the Android app reminds at remind_time
    remind_before INTEGER,                           -- to-dos and projects only: reminder hours before the evening hour of the due day (empty = none)
    catch_up     INTEGER NOT NULL DEFAULT 0,         -- dailies only: 1 = missed, it comes back until it is done (catch_ups)
    along        INTEGER NOT NULL DEFAULT 0,         -- tasks only: 1 = it was removed together with its project, no entry of its own (as on ideas)
    trashed      TEXT,                               -- in the trash bin since this game day, its days count from here (empty = in the archive, once it left the list: game/chronicle.py)
    moved_to     INTEGER REFERENCES quests(id),      -- to-dos only: the copy it lives on as after moving (game.move_quest)
    section_id   INTEGER REFERENCES sections(id),    -- tasks only: the section of its project it is in (empty = none)
    working      TEXT,                               -- to-dos only: marked "in progress" since this game day (game.set_working), no effect on the game
    follows_id   INTEGER REFERENCES quests(id),      -- projects only: the project it continues (game/series.py)
    went_well    TEXT,                               -- projects only: the look back when it was finished, both optional
    next_time    TEXT,
    finish_seen  INTEGER NOT NULL DEFAULT 0,         -- projects only: 1 = the window "project finished" was answered
    streak_from  INTEGER REFERENCES quests(id),      -- a follow-up's "keep working on" daily: the one whose streak it took over (game/series.py)
    checks_kept  INTEGER NOT NULL DEFAULT 0,         -- projects only: 1 = every past check is in project_checks (0: worked out once, game.keep_checks)
    idea_id      INTEGER REFERENCES ideas(id),       -- to-dos only: the idea it went back to being (game.to_idea)
    gone_late    INTEGER NOT NULL DEFAULT 0,         -- 1 = deleted after that day was closed: what was missing attacks in the next battle (balance.late_attacks)
    on_time      INTEGER                             -- projects only: 1 = no milestone missed so far, 0 = one was; empty = from before achievements (never counts)
);

-- Checklist items of a quest (game.set_checklist). Only a help for the player: no XP of their own.
-- done_day: game day the item was ticked. Dailies count it only on that day (fresh list every day).
CREATE TABLE IF NOT EXISTS checklist (
    id        INTEGER PRIMARY KEY,
    quest_id  INTEGER NOT NULL REFERENCES quests(id),
    text      TEXT NOT NULL,
    position  INTEGER NOT NULL DEFAULT 0,
    done_day  TEXT
);

-- Which quest the pet wished for on which game day (game/wishes.py). Whether it came true: was the quest done that day?
CREATE TABLE IF NOT EXISTS wishes (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    PRIMARY KEY (quest_id, day)
);

-- Which daily was completed on which game day.
CREATE TABLE IF NOT EXISTS completions (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    bonus_xp   INTEGER NOT NULL DEFAULT 0,   -- streak bonus given, so unchecking takes back exactly that
    bonus_gold INTEGER NOT NULL DEFAULT 0,
    caught_up  INTEGER NOT NULL DEFAULT 0,   -- 1 = made up for a missed date (game.catch_up_of): no date of its own
    PRIMARY KEY (quest_id, day)
);

-- How a project's checks (milestones, deadline) ended, one row per check day, written at the day change
-- (game.note_milestones). Kept, because moving the deadline moves all check days: the timeline must go on
-- saying what the chronicle says. goal = tasks due by then, missing = how many of them were open (0 = met).
CREATE TABLE IF NOT EXISTS project_checks (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    goal     INTEGER NOT NULL,
    missing  INTEGER NOT NULL,
    PRIMARY KEY (quest_id, day)
);

-- Missed dates of dailies with the option "catch up later if missed" (game.catch_up_of). day = the missed
-- game day. Doing it later is a row in completions. until = from this game day on it is gone without being
-- done (let go, or the option was switched off); empty = open until it is done or its next date comes.
CREATE TABLE IF NOT EXISTS catch_ups (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    until    TEXT,
    PRIMARY KEY (quest_id, day)
);

-- How often a habit was tapped on which game day (game.tap_habit). No row = not tapped.
CREATE TABLE IF NOT EXISTS habit_taps (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    taps     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (quest_id, day)
);

-- Balance of every settled day (used for the pet's care).
CREATE TABLE IF NOT EXISTS days (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    planned REAL NOT NULL,   -- sum of the weights that were due that day
    done    REAL NOT NULL,   -- how much of that was completed
    pause   INTEGER NOT NULL DEFAULT 0,
    gold    INTEGER,          -- the hero's gold when the day was settled (savings rate); NULL = before v0.10
    PRIMARY KEY (user_id, day)
);

CREATE TABLE IF NOT EXISTS pauses (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    spontaneous INTEGER NOT NULL DEFAULT 0,   -- 1 = set on the day itself, uses the quota (game/day.py)
    outage  INTEGER NOT NULL DEFAULT 0,       -- 1 = the server was off that day, 2 = marked by the admin (game/outage.py)
    PRIMARY KEY (user_id, day)
);

CREATE TABLE IF NOT EXISTS battles (
    user_id  INTEGER NOT NULL,
    day      TEXT NOT NULL,
    status   TEXT NOT NULL DEFAULT 'open',   -- 'open' or 'done'
    deadline TEXT NOT NULL,                  -- auto battle after this (ISO time)
    plan     TEXT NOT NULL,                  -- JSON: the boss's attacks, your turns
    state    TEXT NOT NULL,                  -- JSON: progress of the battle
    PRIMARY KEY (user_id, day)
);

CREATE TABLE IF NOT EXISTS bosses (
    id        INTEGER PRIMARY KEY,
    user_id   INTEGER NOT NULL DEFAULT 1,
    key       TEXT NOT NULL,                 -- key from BOSSES in items.py
    strength  REAL NOT NULL,
    hp_max    INTEGER NOT NULL,
    hp        INTEGER NOT NULL,
    start_day TEXT NOT NULL,
    end_day   TEXT NOT NULL,
    status    TEXT NOT NULL DEFAULT 'active', -- 'active', 'defeated', 'fled'
    quiet_until TEXT,                        -- beaten: no next boss through this game day (game.boss_now); a quest done ends it
    medal     TEXT                           -- beaten: 'gold', 'silver', 'bronze' (BOSS_MEDALS in knobs.py)
);

-- At most one pet per account.
CREATE TABLE IF NOT EXISTS pet (
    user_id   INTEGER PRIMARY KEY,
    name      TEXT,                          -- empty = the app shows the species name
    species   TEXT NOT NULL,                 -- key from PETS in items.py
    level     INTEGER NOT NULL DEFAULT 1,
    xp        INTEGER NOT NULL DEFAULT 0,
    sad_until TEXT,                          -- sad up to and including this game day
    alone     INTEGER NOT NULL DEFAULT 0,    -- days in a row with something planned and nothing done (game.settle_pet)
    lonely_since TEXT,                       -- the game day that made it lonely; stays after the return, see back_on
    back_on   TEXT,                          -- the first streak day after a loneliness: it ends, the joy begins. Older than lonely_since = lonely again
    fed_on    TEXT,                          -- the game day the player last fed it (once a day, game.feed_pet)
    met       INTEGER NOT NULL DEFAULT 1,    -- 0 = hatched, but the player hasn't opened the egg yet (hatch.js)
    age       TEXT NOT NULL DEFAULT 'grown'  -- baby, grown or old (PET_AGES): as the player knows it (game.grows_to)
);

CREATE TABLE IF NOT EXISTS inventory (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL DEFAULT 1,
    item       TEXT NOT NULL,                -- key from ITEMS in items.py
    durability INTEGER NOT NULL DEFAULT 100,
    equipped   INTEGER NOT NULL DEFAULT 0
);

-- Your own rewards for the shop ("one episode of a series", "order pizza").
CREATE TABLE IF NOT EXISTS rewards (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    title   TEXT NOT NULL,
    price   INTEGER NOT NULL,
    goal    INTEGER NOT NULL DEFAULT 0,  -- 1 = the reward the player saves for (at most one, game.set_goal)
    note    TEXT                         -- free text for the player, like a quest's note (empty = none)
);

-- The logbooks on the statistics page: the first time an item was found or a boss was met.
-- Kept apart from the inventory, because used potions disappear from there.
CREATE TABLE IF NOT EXISTS discoveries (
    user_id INTEGER NOT NULL,
    kind    TEXT NOT NULL CHECK (kind IN ('item', 'boss')),
    key     TEXT NOT NULL,                   -- key from ITEMS or BOSSES in items.py
    day     TEXT NOT NULL,                   -- game day of the first find
    PRIMARY KEY (user_id, kind, key)
);
-- Badges earned (game.check_achievements). One row per badge and step, e.g. ("bosses", 50).
-- Never taken back: not by dying, not by a lower level later.
CREATE TABLE IF NOT EXISTS achievements (
    user_id INTEGER NOT NULL,
    key     TEXT NOT NULL,                   -- key from ACHIEVEMENTS in items.py
    step    INTEGER NOT NULL,                -- the count it was earned for (10, 50, 100 …)
    day     TEXT NOT NULL,                   -- game day it was earned
    PRIMARY KEY (user_id, key, step)
);
-- The chronicle. The server stores a key plus values, not a finished sentence,
-- so the app can show each entry in the language the player picked.
CREATE TABLE IF NOT EXISTS events (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    time    TEXT NOT NULL,
    key     TEXT NOT NULL,
    params  TEXT NOT NULL DEFAULT '{}'       -- JSON
);

-- Random encounters (game/encounters.py): who turned up, how it ended, effects that run for days.
-- (Older databases get this table from here too: CREATE TABLE IF NOT EXISTS runs on every start.)
CREATE TABLE IF NOT EXISTS encounters (
    id       INTEGER PRIMARY KEY,
    user_id  INTEGER NOT NULL,
    key      TEXT NOT NULL,                  -- key from ENCOUNTERS in items.py
    day      TEXT NOT NULL,                  -- game day it turned up
    waited   INTEGER NOT NULL DEFAULT 0,     -- days it waited unanswered (pause days don't count)
    status   TEXT NOT NULL DEFAULT 'open',   -- 'open', 'done', 'declined', 'left', 'replaced'
    answered TEXT,                           -- game day it was answered
    until    TEXT,                           -- last game day its effect runs (bard, map, …), empty = none
    data     TEXT NOT NULL DEFAULT '{}'      -- JSON: skin tone, offers, progress
);

-- Calendar (game/calendar.py): one row per thing that happened on a calendar day. key = a festival
-- (visited: gift taken, goods bought), "resolution" (New Year's resolution, day 1 January, until 30
-- January), "anniversary", or a seasonal good that runs for days (harvest_basket, hot_water_bottle).
CREATE TABLE IF NOT EXISTS calendar (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    key     TEXT NOT NULL,
    day     TEXT NOT NULL,                   -- game day it started
    until   TEXT,                            -- last game day it runs, empty = that day only
    data    TEXT NOT NULL DEFAULT '{}'       -- JSON: gift taken, goods bought, resolution broken/result
);

-- Schonzeit ("rest") and Schwungzeit ("boost"), game/phases.py: one row per started phase. It runs from
-- `start` for knobs.PHASE_DAYS days; no end column, so an imported file can't make one last longer.
CREATE TABLE IF NOT EXISTS phases (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    kind    TEXT NOT NULL,     -- 'rest' or 'boost'
    start   TEXT NOT NULL      -- first game day
);

-- Mood logbook (game/mood.py): how a game day went, 1 = very bad … 6 = very good (no middle).
-- 0 = asked, but left out ("skip yesterday", or closed without a pick): not asked again, not counted.
-- Private: only the player's own page and own backup ever see it.
CREATE TABLE IF NOT EXISTS moods (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    level   INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);

-- The player's own labels (game/labels.py): order only, no game effect. color 1-8, the scheme draws it.
CREATE TABLE IF NOT EXISTS labels (
    id       INTEGER PRIMARY KEY,
    user_id  INTEGER NOT NULL,
    name     TEXT NOT NULL,
    color    INTEGER NOT NULL,
    position INTEGER NOT NULL DEFAULT 0
);
-- A project's tasks in named groups (game/sections.py): order only, no game effect.
CREATE TABLE IF NOT EXISTS sections (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    project_id INTEGER NOT NULL REFERENCES quests(id),
    name       TEXT NOT NULL,
    position   INTEGER NOT NULL DEFAULT 0,
    folded     INTEGER                           -- 1/0 = as the player left it, empty = open until all its tasks are done
);
-- Noted, but not promised yet: no effect on the game (game/ideas.py).
-- (Older databases get these two tables from here too: CREATE TABLE IF NOT EXISTS runs on every start.)
CREATE TABLE IF NOT EXISTS ideas (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL,
    project_id  INTEGER REFERENCES quests(id),   -- empty = without a project
    title       TEXT NOT NULL,
    weight      INTEGER NOT NULL DEFAULT 2 CHECK (weight BETWEEN 1 AND 3),
    note        TEXT,
    checklist   TEXT,                            -- of the to-do it once was, as JSON: comes back when it is planned
    created_day TEXT NOT NULL,
    gone        TEXT,                            -- game day it left the lists (empty = it is in one)
    along       INTEGER NOT NULL DEFAULT 0,      -- 1 = it went along with its project, no entry of its own
    trashed     TEXT                             -- as on quests: in the trash bin since this game day
);
CREATE TABLE IF NOT EXISTS idea_labels (
    idea_id  INTEGER NOT NULL REFERENCES ideas(id),
    label_id INTEGER NOT NULL REFERENCES labels(id),
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (idea_id, label_id)
);

-- Which labels a quest has (at most LABELS_PER_QUEST), in the order chosen.
CREATE TABLE IF NOT EXISTS quest_labels (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    label_id INTEGER NOT NULL REFERENCES labels(id),
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (quest_id, label_id)
);

-- Habit taps the Android app queued offline (game.tap_late), by the id the app gave each one: a tap
-- sent twice (the app retries when the answer got lost) counts once. Kept only while such a tap could
-- still count (LATE_CHECK_MAX_DAYS), not in backups: an imported game has no taps waiting.
CREATE TABLE IF NOT EXISTS queued_taps (
    user_id INTEGER NOT NULL,
    tap     TEXT NOT NULL,     -- the app's id for the tap
    day     TEXT NOT NULL,     -- the game day it counts for
    PRIMARY KEY (user_id, tap)
);

-- Answers to actions, by the id the page gave its request (once.py): sent again because the answer got lost, it
-- counts once. Kept for a day, not in backups.
CREATE TABLE IF NOT EXISTS answers (
    user_id INTEGER NOT NULL,
    once    TEXT NOT NULL,     -- the page's id for the request
    at      INTEGER NOT NULL,  -- Unix time
    answer  TEXT NOT NULL,     -- JSON
    PRIMARY KEY (user_id, once)
);

-- Numbers the server must remember for good. "last_account_id": the highest account id ever
-- given out. SQLite would give a deleted account's id to the next new one, and a backup file is
-- signed for an id (backup.py): the new account must never pass as the deleted one.
CREATE TABLE IF NOT EXISTS counters (
    name  TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);

-- Texts that belong to the server, not to a player: the imprint and the privacy notice (legal.py).
-- No account's backup file holds them. No row = no text = no link on the pages.
-- (Older databases get this table from here too: CREATE TABLE IF NOT EXISTS runs on every start.)
CREATE TABLE IF NOT EXISTS site (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Gaps in the server's heartbeat (outages.py): it was off or asleep from `start` to `end` (Unix time).
CREATE TABLE IF NOT EXISTS outages (
    id    INTEGER PRIMARY KEY,
    start INTEGER NOT NULL,
    end   INTEGER NOT NULL
);

-- Logins: one row per logged-in device (sessions.py). The cookie carries a random key, only its hash
-- is stored here. The browser only ever sees "id" (to log a device out). Not in the backup file:
-- a login belongs to this server. Times are Unix time (seconds), real time without time travel.
CREATE TABLE IF NOT EXISTS sessions (
    id        INTEGER PRIMARY KEY,
    user_id   INTEGER NOT NULL,
    key_hash  TEXT NOT NULL UNIQUE,
    device    TEXT NOT NULL DEFAULT '',   -- guessed from the browser: "Firefox · Linux"; '' = not known (yet)
    name      TEXT,                       -- the player's own name for it; NULL = show the guessed one
    created   INTEGER NOT NULL,
    last_seen INTEGER,                    -- written at most every sessions.SEEN_MINUTES
    expires   INTEGER NOT NULL
);
"""

# Before accounts existed there was only one player. Their data now belongs to account 1.
# These tables only need the new column:
GAINED_USER_ID = ["quests", "bosses", "inventory", "rewards", "events"]
# These had "id = 1" or "day" as their key; the key now includes the account, so they are rebuilt:
REBUILT_WITH_USER_ID = ["player", "pet", "days", "pauses", "battles"]


def connect(path):
    """Opens the database and creates missing tables."""
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row          # rows behave like dictionaries: row["title"]
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    # Deleted rows are overwritten with zeros instead of only being marked as free space.
    # Otherwise a deleted account could still be read from the file with the right tools.
    db.execute("PRAGMA secure_delete = ON")
    db.executescript(SCHEMA)
    upgrade(db)
    owner_only(path)
    return db


def owner_only(path):
    """A database made before v0.12 may be readable for other users of the machine (new files are
    not: os.umask in config.py). It holds password hashes and two-factor secrets, so: owner only."""
    if str(path) == ":memory:":
        return
    # Copies too (snapshots.py: nightly ones in backups/, the one kept from before an upgrade): made
    # before v0.12 they hold the same secrets with the old rights.
    folder = Path(path).parent
    copies = [*folder.glob("*.db"), *(folder / "backups").glob("*.db")]
    for name in (str(path), f"{path}-wal", f"{path}-shm"):
        try:
            os.chmod(name, 0o600)
        except FileNotFoundError:
            pass   # -shm/-wal exist only while the database is open in WAL mode
    for copy in copies:
        try:
            os.chmod(copy, 0o600)
        except OSError as error:
            # A copy that belongs to someone else (put there by hand, restored as root) must not
            # stop the start: the game runs without it. Say so, the admin can fix the rights.
            print(f"Rights of {copy.name} not changed: {error.strerror}", file=sys.stderr)


def columns(db, table):
    return [row["name"] for row in db.execute(f"PRAGMA table_info({table})")]


def add_column(db, table, definition):
    """ALTER TABLE … ADD COLUMN, but only if the column is missing: every step runs at every start."""
    if definition.split()[0] not in columns(db, table):
        db.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")


def upgrade(db):
    """Brings older databases up to date: every step in UPGRADES, then what every start needs.
    New databases already have everything from SCHEMA, so each step checks first and does nothing then.

    A new column goes into SCHEMA *and* into the step of the version it ships with, for example:

        def to_v0_12(db):
            add_column(db, "quests", "color TEXT")

    and to_v0_12 at the end of UPGRADES. The steps run in the order of the versions, so a step may
    rely on everything before it. tests/test_old_files.py opens a database of every older version.
    """
    for step in UPGRADES:
        step(db)
    every_start(db)
    db.commit()


def to_v0_1(db):
    """Before the first release: notes on quests. Empty (NULL) = no note, so old rows need nothing."""
    add_column(db, "quests", "note TEXT")


def to_v0_2(db):
    """v0.2.0: accounts, settings, editing quests, habits, Home Assistant token, statistics page."""
    # Accounts. Before there was only one player: old rows get user_id 1, the first account (accounts.py).
    for table in GAINED_USER_ID:
        add_column(db, table, "user_id INTEGER NOT NULL DEFAULT 1")
    for table in REBUILT_WITH_USER_ID:
        old = columns(db, table)
        if "user_id" in old:
            continue
        # SQLite cannot change a table's key, so: rename the old table, create the new one
        # from SCHEMA, copy the rows over, drop the old one.
        db.execute(f"ALTER TABLE {table} RENAME TO old_{table}")
        db.executescript(SCHEMA)
        copy = ", ".join(c for c in old if c != "id")   # player/pet had "id = 1", now user_id is the key
        db.execute(f"INSERT INTO {table} (user_id, {copy}) SELECT 1, {copy} FROM old_{table}")
        db.execute(f"DROP TABLE old_{table}")
    # Dev mode, then streaks per quest. All new columns are numbers starting at 0.
    for table, column in (("accounts", "test_account"), ("accounts", "time_offset"), ("quests", "streak"),
                          ("quests", "best_streak"), ("completions", "bonus_xp"), ("completions", "bonus_gold")):
        add_column(db, table, f"{column} INTEGER NOT NULL DEFAULT 0")
    # User management: every account had one random session key in every cookie. The column stays
    # (old databases have it), but since the session list (v0.5) it is always empty.
    add_column(db, "accounts", "session_key TEXT NOT NULL DEFAULT ''")
    # Clock settings. Old accounts keep the 4:00 day change and the server's clock.
    add_column(db, "accounts", "day_change_hour INTEGER NOT NULL DEFAULT 4")
    add_column(db, "accounts", "timezone TEXT NOT NULL DEFAULT ''")
    # Game settings. Old accounts keep the 12:00 deadline and play on "normal".
    add_column(db, "accounts", "battle_deadline_hour INTEGER NOT NULL DEFAULT 12")
    add_column(db, "accounts", "difficulty TEXT NOT NULL DEFAULT 'normal'")
    add_column(db, "accounts", "difficulty_next TEXT")
    add_column(db, "accounts", "difficulty_from TEXT")
    # Weeks may start on Sunday. Empty (NULL) = Monday, as before.
    add_column(db, "accounts", "week_starts TEXT")
    # Display settings move from the browser into the account. NULL = the browser's old ones are taken over.
    add_column(db, "accounts", "prefs TEXT")
    # A day change or time zone that would move today's game day waits for the next one. NULL = nothing waits.
    add_column(db, "accounts", "clock_next TEXT")
    # The player's own CSS. Free text does not fit the fixed choices in prefs, so it has its own column.
    add_column(db, "accounts", "custom_css TEXT")
    # Moving from another server: the leaderboard's mark (unused since v0.12, the leaderboard is gone).
    add_column(db, "accounts", "ranked_from TEXT")
    add_column(db, "accounts", "ranked_level INTEGER")
    add_column(db, "accounts", "ranked_best INTEGER NOT NULL DEFAULT 0")
    # Editing quests. Empty (NULL) = nothing planned, so old quests need nothing.
    add_column(db, "quests", "pending TEXT")
    # Habits (v0.2) and projects (v0.3): the old CHECK only allowed 'daily' and 'todo', and SQLite cannot
    # change a CHECK, so the quests table is built anew from SCHEMA and the rows are copied over. The
    # rebuild brings the CHECK with 'project' and every newer column, so the steps after it find them there.
    if "'project'" not in db.execute("SELECT sql FROM sqlite_master WHERE name = 'quests'").fetchone()["sql"]:
        rebuild_quests(db)
    # A daily can be the plan of a habit. Empty (NULL) = an ordinary daily, so old rows need nothing.
    add_column(db, "quests", "habit_id INTEGER REFERENCES quests(id)")
    # Statistics page: visible on the leaderboard (unused since v0.12, the leaderboard is gone).
    add_column(db, "accounts", "on_leaderboard INTEGER NOT NULL DEFAULT 1")
    # A Home Assistant token per account. Empty (NULL) = no token, so old rows need nothing.
    # (SQLite cannot add a UNIQUE column, so old databases get a unique index instead.)
    if "ha_token" not in columns(db, "accounts"):
        db.execute("ALTER TABLE accounts ADD COLUMN ha_token TEXT")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS accounts_ha_token ON accounts (ha_token)")
    add_column(db, "accounts", "ha_token_used TEXT")
    # Weekly goal of a good habit. Empty (NULL) = no goal, so old habits need nothing.
    add_column(db, "quests", "week_goal INTEGER")
    add_column(db, "quests", "goal_week TEXT")


def to_v0_3(db):
    """v0.3.0: project milestones. 1 = only the deadline, so old projects keep their rules.
    (The quests table with 'project' in its CHECK comes from the rebuild in to_v0_2.)"""
    add_column(db, "quests", "milestones INTEGER NOT NULL DEFAULT 1")
    add_column(db, "quests", "plan_start TEXT")


def to_v0_4(db):
    """v0.4.0: news after an update. Empty (NULL) = never seen any, which shows only the newest version once."""
    add_column(db, "accounts", "news_seen TEXT")


def to_v0_5(db):
    """v0.5.0: the session list."""
    take_over_session_keys(db)
    # "Last active" for the admin's account list. Filled once from the sessions there are;
    # accounts without one stay empty (NULL = unknown) until they are used again.
    if "last_active" not in columns(db, "accounts"):
        db.execute("ALTER TABLE accounts ADD COLUMN last_active INTEGER")
        db.execute("""UPDATE accounts SET last_active =
                      (SELECT MAX(last_seen) FROM sessions WHERE sessions.user_id = accounts.id)""")


def to_v0_7(db):
    """v0.7.0: two-factor login and erasing an archived quest for good. Empty (NULL) = off / never erased,
    which is how every account and quest starts."""
    for column in ("totp_secret TEXT", "totp_pending TEXT", "totp_step INTEGER", "totp_recovery TEXT"):
        add_column(db, "accounts", column)
    add_column(db, "quests", "purged TEXT")


def to_v0_8(db):
    """v0.8.0: reminders per quest (Android app) and achievements."""
    # Empty (NULL) and 0 = off, so old quests stay silent.
    add_column(db, "quests", "remind_time TEXT")
    add_column(db, "quests", "remind_on INTEGER NOT NULL DEFAULT 0")
    add_column(db, "quests", "remind_before INTEGER")
    # Empty (NULL) = an old project: nobody knows if it ever missed a milestone, so it never counts for the
    # on-time badges. Milestone badges need nothing here: the next day change finds them in the data there
    # is (game.check_achievements).
    add_column(db, "quests", "on_time INTEGER")
    # The secret "bullseye" badge counts gold hits over battles. 0 for old games: they start counting now.
    add_column(db, "player", "gold_row INTEGER NOT NULL DEFAULT 0")


def to_v0_9(db):
    """v0.9.0: spontaneous pause days and new badges as toast / notification."""
    # Older pauses were all planned ahead, so 0 is right for them.
    add_column(db, "pauses", "spontaneous INTEGER NOT NULL DEFAULT 0")
    # Badges from before count as shown: otherwise an old game would greet the player with a pile
    # of "new" badges right after the update.
    if "badges_seen" not in columns(db, "player"):
        db.execute("ALTER TABLE player ADD COLUMN badges_seen INTEGER NOT NULL DEFAULT 0")
        db.execute("UPDATE player SET badges_seen = (SELECT count(*) FROM achievements a WHERE a.user_id = player.user_id)")


def to_v0_10(db):
    """v0.10.0: reward goals and the savings rate."""
    add_column(db, "rewards", "goal INTEGER NOT NULL DEFAULT 0")   # no reward was a goal before
    add_column(db, "days", "gold INTEGER")   # gold per settled day. NULL = not known (older days)


def to_v0_11(db):
    """v0.11.0: mood logbook and an id per game."""
    # NULL = off and nothing held back, so old rows need nothing.
    add_column(db, "accounts", "mood_since TEXT")
    add_column(db, "accounts", "suggest_rest INTEGER NOT NULL DEFAULT 1")
    add_column(db, "accounts", "suggest_boost INTEGER NOT NULL DEFAULT 1")
    add_column(db, "player", "suggest_after TEXT")
    # So the app knows when a reset or an import replaced the game. NULL is filled on first use (game.game_id).
    add_column(db, "player", "game_id TEXT")


def to_v0_12(db):
    """v0.12.0: habit taps queued offline and labels (new tables: SCHEMA makes them in every database),
    and the trial day of a new game."""
    add_column(db, "player", "trial_day TEXT")   # NULL: a game from before has had its first day long ago


def to_v0_13(db):
    """v0.13.0: dailies that come back when missed (the table catch_ups comes from SCHEMA)."""
    add_column(db, "quests", "catch_up INTEGER NOT NULL DEFAULT 0")   # off: old dailies behave as before


def to_v0_14(db):
    """v0.14.0: the lonely pet and its joy when you come back, its food, a while without a boss after a win,
    a medal for every win, the pet's age, the calendar feed's link, which ticks made up for a missed date."""
    add_column(db, "pet", "alone INTEGER NOT NULL DEFAULT 0")   # starts counting now
    add_column(db, "pet", "lonely_since TEXT")   # NULL = never lonely, as every pet from before
    add_column(db, "pet", "back_on TEXT")
    add_column(db, "pet", "met INTEGER NOT NULL DEFAULT 1")   # every pet from before is known already
    add_column(db, "pet", "fed_on TEXT")
    add_column(db, "pet", "age TEXT NOT NULL DEFAULT 'grown'")   # pets from before looked grown from the start: no way back
    add_column(db, "completions", "caught_up INTEGER NOT NULL DEFAULT 0")   # known from now on
    add_column(db, "bosses", "quiet_until TEXT")   # NULL = the next boss comes at once, as before
    add_column(db, "bosses", "medal TEXT")   # NULL = beaten before there were medals: counts as bronze
    add_column(db, "accounts", "calendar_key TEXT")   # NULL = no link
    add_column(db, "accounts", "calendar_used TEXT")


def to_v0_15(db):
    """v0.15.0: archive and trash bin, ideas (their tables come from SCHEMA)."""
    before = columns(db, "quests")
    add_column(db, "quests", "trashed TEXT")
    add_column(db, "quests", "along INTEGER NOT NULL DEFAULT 0")
    sort_out_deleted(db, before)
    add_column(db, "quests", "moved_to INTEGER REFERENCES quests(id)")   # NULL: older moves can't be told from deleting
    add_column(db, "quests", "idea_id INTEGER REFERENCES ideas(id)")
    add_column(db, "quests", "working TEXT")
    add_column(db, "quests", "section_id INTEGER REFERENCES sections(id)")
    add_column(db, "quests", "checks_kept INTEGER NOT NULL DEFAULT 0")
    for column in ("follows_id INTEGER REFERENCES quests(id)", "went_well TEXT", "next_time TEXT",
                   "finish_seen INTEGER NOT NULL DEFAULT 0", "streak_from INTEGER REFERENCES quests(id)"):
        add_column(db, "quests", column)


def to_v0_16(db):
    """v0.16.0: deleted after the day was closed, outage days (the table outages comes from SCHEMA)."""
    add_column(db, "quests", "gone_late INTEGER NOT NULL DEFAULT 0")   # 0: what was deleted before the update stays free
    add_column(db, "pauses", "outage INTEGER NOT NULL DEFAULT 0")   # older pauses were all the player's own
    add_column(db, "player", "outage_news TEXT")


def to_v0_17(db):
    """v0.17.0: notes on rewards."""
    add_column(db, "rewards", "note TEXT")


def sort_out_deleted(db, before):
    """v0.15: where everything lies that was deleted before there was a trash bin. before = the columns the quests
    had until now, so it runs once. Also after rebuild_quests(), which brings both columns at once."""
    if "trashed" not in before:
        # Deleted to-dos, tasks and unfinished projects were shown nowhere: into the trash bin, with the full time
        # from the update on: on the game's own day, a test account may have travelled ahead of the real one.
        # Deleted dailies, habits and finished projects were in the archive and stay there.
        # The same rule for old backup files: backup.write_tables.
        db.execute("UPDATE quests SET trashed = max(deleted_from,"
                   " coalesce((SELECT date('now', a.time_offset || ' minutes') FROM accounts a WHERE a.id = quests.user_id), date('now')),"
                   " coalesce((SELECT date(p.settled_until, '+1 day') FROM player p WHERE p.user_id = quests.user_id), ''))"
                   " WHERE deleted_from IS NOT NULL AND (kind = 'todo' OR (kind = 'project' AND done_day IS NULL))")
    if "along" not in before:
        guess_along(db)


def guess_along(db, uid=None):
    """Which tasks were removed together with their project, for games from before the column `along`: those that left
    on the same day. An open task of a finished project did not, the project was only finished without it.
    uid = only this account's (an imported file, backup.write_tables)."""
    db.execute("UPDATE quests SET along = EXISTS (SELECT 1 FROM quests p WHERE p.id = quests.project_id"
               " AND p.deleted_from = quests.deleted_from AND (p.done_day IS NULL OR quests.done_day IS NOT NULL))"
               " WHERE kind = 'todo' AND project_id IS NOT NULL" + (" AND user_id = ?" if uid else ""), (uid,) if uid else ())


def replace_old_boss(db):
    """The Grumble Ghost is no boss any more (OLD_BOSSES in items.py). Where one still stands (a database or a backup
    from before v0.14), the Doomscroll Eye takes its place: as strong as it was, with the same HP and days.
    Beaten and fled ghosts stay as they are, they are part of your story."""
    db.execute("INSERT OR IGNORE INTO discoveries (user_id, kind, key, day)"
               " SELECT user_id, 'boss', 'doomscroll_eye', start_day FROM bosses WHERE key = 'grumble_ghost' AND status = 'active'")
    db.execute("UPDATE bosses SET key = 'doomscroll_eye' WHERE key = 'grumble_ghost' AND status = 'active'")


# In the order of the versions. Versions without a change to the tables have no step.
UPGRADES = [to_v0_1, to_v0_2, to_v0_3, to_v0_4, to_v0_5, to_v0_7, to_v0_8, to_v0_9, to_v0_10, to_v0_11, to_v0_12,
            to_v0_13, to_v0_14, to_v0_15, to_v0_16, to_v0_17]


def every_start(db):
    """What is checked at every start, whatever the version."""
    # Games from before the logbooks (v0.2) get them filled once from what there is.
    if not db.execute("SELECT 1 FROM discoveries LIMIT 1").fetchone():
        backfill_discoveries(db)
    replace_old_boss(db)   # after the logbooks: it adds to them
    # The archive goes back to the very first quest. An index lets SQLite jump to one account's quests
    # of one kind instead of reading the whole table. Here, after any rebuild_quests() (a rebuilt table
    # loses its indexes), so it is there after every start.
    db.execute("CREATE INDEX IF NOT EXISTS quests_user_kind ON quests (user_id, kind)")
    # v0.10: the same for the tables that grow every day and are asked "this account, this key"
    # on every page or tick: the chronicle (badges count it), bosses (the active one), encounters and
    # calendar (effects running today), and a quest's checklist. Small tables (rewards, inventory) need none.
    for name, table, cols in (("events_user_key", "events", "user_id, key"),
                              ("bosses_user_status", "bosses", "user_id, status"),
                              ("encounters_user_key", "encounters", "user_id, key"),
                              ("calendar_user_key", "calendar", "user_id, key"),
                              ("checklist_quest", "checklist", "quest_id")):
        db.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})")


def take_over_session_keys(db):
    """2026-12, session list: the old key of each account becomes its first session, so nobody is
    logged out by the update. The old cookies look exactly like the new ones ("id.key.expiry.signature"),
    so they simply find this session. Which device it is shows up with its next request (sessions.find).
    Runs once: afterwards the old keys are empty. Hash and lifetime as in sessions.py (key_hash,
    LIFETIME_DAYS); not imported from there, because sessions.py needs the game package, which needs this file."""
    now = int(time.time())
    for row in db.execute("SELECT id, session_key FROM accounts WHERE session_key != ''").fetchall():
        db.execute("INSERT OR IGNORE INTO sessions (user_id, key_hash, created, expires) VALUES (?, ?, ?, ?)",
                   (row["id"], hashlib.sha256(row["session_key"].encode()).hexdigest(), now, now + 90 * 24 * 3600))
    db.execute("UPDATE accounts SET session_key = '' WHERE session_key != ''")


def backfill_discoveries(db):
    """Games from before the logbooks: take what can still be seen. Finds from the chronicle
    (with their real day) first, then bosses, then what is in the inventory now (its day is
    unknown, so the game's first day is used). OR IGNORE: the earliest entry wins, nothing twice.
    Potions bought and used up before this update left no trace, they are missing for good."""
    db.execute("""INSERT OR IGNORE INTO discoveries (user_id, kind, key, day)
                  SELECT user_id, 'item', json_extract(params, '$.item'), min(substr(time, 1, 10)) FROM events
                  WHERE key IN ('event.found', 'event.dev_item') AND json_extract(params, '$.item') IS NOT NULL
                  GROUP BY user_id, json_extract(params, '$.item')""")
    db.execute("""INSERT OR IGNORE INTO discoveries (user_id, kind, key, day)
                  SELECT user_id, 'boss', key, min(start_day) FROM bosses GROUP BY user_id, key""")
    db.execute("""INSERT OR IGNORE INTO discoveries (user_id, kind, key, day)
                  SELECT i.user_id, 'item', i.item,
                         coalesce((SELECT min(substr(time, 1, 10)) FROM events e WHERE e.user_id = i.user_id),
                                  date('now'))
                  FROM inventory i""")


def rebuild_quests(db):
    """The way SQLite recommends: new table, copy, drop the old one, rename the new one.
    Foreign keys are switched off meanwhile, otherwise dropping the old table would fail
    because completions and checklist point at it. Ids stay the same, so they still fit."""
    start = SCHEMA.index("CREATE TABLE IF NOT EXISTS quests")
    create = SCHEMA[start:SCHEMA.index(");", start) + 2].replace("IF NOT EXISTS quests", "quests_new", 1)
    before = columns(db, "quests")
    copy = ", ".join(before)   # only the old columns: newer ones ("bad", "habit_id") start empty
    db.commit()   # PRAGMA foreign_keys only works outside a transaction
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute(create)
    db.execute(f"INSERT INTO quests_new ({copy}) SELECT {copy} FROM quests")
    db.execute("DROP TABLE quests")
    db.execute("ALTER TABLE quests_new RENAME TO quests")
    sort_out_deleted(db, before)   # to_v0_15 finds its columns there already
    db.commit()
    db.execute("PRAGMA foreign_keys = ON")


def delete_game(db, uid):
    """Deletes one account's whole game (dev mode reset, deleting an account). The account itself stays.
    completions, checklist and habit_taps first: they point at quests, so they must go before the quests do."""
    # Quests and ideas point at each other: cut that first, then the ideas can go before the quests
    db.execute("UPDATE quests SET idea_id = NULL, section_id = NULL WHERE user_id = ?", (uid,))
    db.execute("DELETE FROM sections WHERE user_id = ?", (uid,))   # the same for a project's sections
    db.execute("DELETE FROM idea_labels WHERE idea_id IN (SELECT id FROM ideas WHERE user_id = ?)", (uid,))
    db.execute("DELETE FROM ideas WHERE user_id = ?", (uid,))
    for table in ("completions", "catch_ups", "checklist", "habit_taps", "quest_labels", "wishes", "project_checks"):
        db.execute(f"DELETE FROM {table} WHERE quest_id IN (SELECT id FROM quests WHERE user_id = ?)", (uid,))
    for table in GAINED_USER_ID + REBUILT_WITH_USER_ID + ["discoveries", "achievements", "encounters", "calendar", "phases", "moods",
                                                         "queued_taps", "answers", "labels"]:
        db.execute(f"DELETE FROM {table} WHERE user_id = ?", (uid,))
