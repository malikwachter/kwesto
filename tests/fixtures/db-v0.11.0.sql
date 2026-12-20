BEGIN TRANSACTION;
CREATE TABLE accounts (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Anna" and "anna" are the same account
    password TEXT NOT NULL,
    role     TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'tester', 'admin')),
    language TEXT,                                 -- empty = the app follows the browser
    test_account INTEGER NOT NULL DEFAULT 0,       -- 1 = dev mode was switched on (for good)
    time_offset  INTEGER NOT NULL DEFAULT 0,       -- dev mode: minutes this account's clock runs ahead
    session_key  TEXT NOT NULL DEFAULT '',         -- no longer used (always ''): logins live in "sessions"
    on_leaderboard INTEGER NOT NULL DEFAULT 1,     -- 0 = hidden from the other players' leaderboard
    ha_token      TEXT UNIQUE,                     -- sha256 of the account's Home Assistant token, NULL = none
    ha_token_used TEXT,                            -- when Home Assistant last used it ("2026-12-10 20:00")
    day_change_hour INTEGER NOT NULL DEFAULT 4,    -- the game day ends at this hour (0-6)
    timezone TEXT NOT NULL DEFAULT '',             -- e.g. "Europe/Berlin"; empty = the server's clock
    battle_deadline_hour INTEGER NOT NULL DEFAULT 12,   -- fight yourself until this hour the next day (8-23)
    difficulty      TEXT NOT NULL DEFAULT 'normal',     -- easy, normal, hard, hardcore
    difficulty_next TEXT,                          -- a change waiting for its day (NULL = none) …
    difficulty_from TEXT,                          -- … which is this game day
    week_starts     TEXT,                          -- JSON [[first day, weekday], …] of week-start changes, NULL = Monday
    prefs           TEXT,                          -- JSON {"font": "large", …} display settings (accounts.PREFS), NULL = never saved
    custom_css      TEXT,                          -- the player's own CSS (accounts.set_custom_css), NULL = none
    news_seen       TEXT,                          -- last version whose news the player closed ("0.4.0", changes.py), NULL = none yet
    last_active     INTEGER,                       -- unix time of the last use of any login (sessions.py), NULL = unknown
    clock_next      TEXT,                          -- JSON {"day_change_hour": 5, "timezone": "…"} waiting for the next game day (accounts.set_clock)
    ranked_from     TEXT,                          -- game day of an import this server couldn't check: the leaderboard counts from here (NULL = all)
    ranked_level    INTEGER,                       -- the level right after that import: the leaderboard shows only what came after
    ranked_best     INTEGER NOT NULL DEFAULT 0,    -- best streak since that import
    totp_secret     TEXT,                          -- two-factor login (totp.py): the shared secret, NULL = off
    totp_pending    TEXT,                          -- a secret being set up, until its first code was right
    totp_step       INTEGER,                       -- the last time step whose code was used (each works once)
    totp_recovery   TEXT,                          -- JSON list of the sha256 hashes of the unused recovery codes
    mood_since      TEXT,                          -- mood logbook (game/mood.py) on since this game day, NULL = off
    suggest_rest    INTEGER NOT NULL DEFAULT 1,    -- 0 = "don't suggest Schonzeit again"
    suggest_boost   INTEGER NOT NULL DEFAULT 1     -- 0 = "don't suggest Schwungzeit again"
);
INSERT INTO "accounts" VALUES(1,'admin','7b029efceddf232faedbd1d12e2835bc$3349657736c923b2e2283ee6fd3582875190a2c2a37e6b91b95693d20a92d5d2a41bd59d3648206414cd75c0d5f79e393961f60fd036bb198f18a035bc6e2cb3','admin','en',0,0,'',1,NULL,NULL,4,'',12,'normal',NULL,NULL,NULL,'{"theme": "forest"}',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,1,1);
CREATE TABLE achievements (
    user_id INTEGER NOT NULL,
    key     TEXT NOT NULL,                   -- key from ACHIEVEMENTS in items.py
    step    INTEGER NOT NULL,                -- the count it was earned for (10, 50, 100 …)
    day     TEXT NOT NULL,                   -- game day it was earned
    PRIMARY KEY (user_id, key, step)
);
INSERT INTO "achievements" VALUES(1,'weekend_warrior',1,'2026-03-08');
INSERT INTO "achievements" VALUES(1,'rewarded',1,'2026-03-13');
CREATE TABLE battles (
    user_id  INTEGER NOT NULL,
    day      TEXT NOT NULL,
    status   TEXT NOT NULL DEFAULT 'open',   -- 'open' or 'done'
    deadline TEXT NOT NULL,                  -- auto battle after this (ISO time)
    plan     TEXT NOT NULL,                  -- JSON: the boss's attacks, your turns
    state    TEXT NOT NULL,                  -- JSON: progress of the battle
    PRIMARY KEY (user_id, day)
);
INSERT INTO "battles" VALUES(1,'2026-03-02','done','2026-03-03T12:00:00','{"difficulty": "normal", "phase": null, "planned": 5, "turns": 1, "budget": 4, "attacks": [{"title": "Late snack", "weight": 1, "share": 0.2, "quest_id": 7, "streak": 0}], "done": ["Brush teeth", "Workout"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Late snack", "damage": 12}}, {"key": "battle.streak", "params": {"days": 1}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-03','done','2026-03-04T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 3, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-04','done','2026-03-05T12:00:00','{"difficulty": "normal", "phase": null, "planned": 4, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 10}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "iron_sword", "rarity": "rare"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-05','done','2026-03-06T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.streak", "params": {"days": 4}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-06','done','2026-03-07T12:00:00','{"difficulty": "normal", "phase": null, "planned": 5, "turns": 2, "budget": 2, "attacks": [{"title": "Workout", "weight": 3, "share": 0.6, "quest_id": 2, "streak": 2}, {"title": "Late snack", "weight": 1, "share": 0.2, "quest_id": 7, "streak": 3}], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Workout", "damage": 35}}, {"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Late snack", "damage": 12}}, {"key": "battle.streak", "params": {"days": 5}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-07','done','2026-03-08T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 6, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water", "Tax return"], "crits": [], "streak": {"done": 3, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 13}}, {"key": "battle.streak", "params": {"days": 6}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-08','done','2026-03-09T12:00:00','{"difficulty": "normal", "phase": null, "planned": 1, "turns": 1, "budget": 1, "attacks": [], "done": ["Brush teeth"], "crits": [], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.streak", "params": {"days": 7}}, {"key": "msg.found", "params": {"item": "potted_plant", "rarity": "common"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-09','done','2026-03-10T12:00:00','{"difficulty": "normal", "phase": null, "planned": 4, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 12}}, {"key": "battle.streak", "params": {"days": 8}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-10','done','2026-03-11T12:00:00','{"difficulty": "normal", "phase": null, "planned": 3, "turns": 1, "budget": 3, "attacks": [{"title": "Late snack", "weight": 1, "share": 0.3333333333333333, "quest_id": 7, "streak": 3}], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 7}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Late snack", "damage": 19}}, {"key": "battle.streak", "params": {"days": 9}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-11','done','2026-03-12T12:00:00','{"difficulty": "normal", "phase": null, "planned": 4, "turns": 1, "budget": 1, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75, "quest_id": 2, "streak": 1}], "done": ["Brush teeth"], "crits": [], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Workout", "damage": 43}}, {"key": "battle.streak", "params": {"days": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-12','done','2026-03-13T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 3, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 9}}, {"key": "battle.streak", "params": {"days": 11}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-13','done','2026-03-14T12:00:00','{"difficulty": "normal", "phase": null, "planned": 4, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 15}}, {"key": "battle.streak", "params": {"days": 12}}, {"key": "battle.good_day", "params": {"hp": 10}}, {"key": "battle.achievement", "params": {"badge": "rewarded", "step": 1}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-15','done','2026-03-16T12:00:00','{"difficulty": "normal", "phase": null, "planned": 1, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.streak", "params": {"days": 13}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-16','done','2026-03-17T12:00:00','{"difficulty": "normal", "phase": null, "planned": 4, "turns": 1, "budget": 2, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75, "quest_id": 2, "streak": 1}], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Workout", "damage": 48}}, {"key": "battle.streak", "params": {"days": 14}}, {"key": "msg.found", "params": {"item": "iron_sword", "rarity": "rare"}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-17','done','2026-03-18T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 5}}, {"key": "battle.streak", "params": {"days": 15}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-18','done','2026-03-19T12:00:00','{"difficulty": "normal", "phase": null, "planned": 5, "turns": 1, "budget": 5, "attacks": [{"title": "Late snack", "weight": 1, "share": 0.2, "quest_id": 7, "streak": 6}], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 17}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Late snack", "damage": 13}}, {"key": "battle.streak", "params": {"days": 16}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-19','done','2026-03-20T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 3, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 10}}, {"key": "battle.streak", "params": {"days": 17}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-20','done','2026-03-21T12:00:00','{"difficulty": "normal", "phase": null, "planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"], "crits": [], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 14}}, {"key": "battle.streak", "params": {"days": 18}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "crits_done": true, "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-21','open','2026-03-22T12:00:00','{"difficulty": "normal", "phase": null, "planned": 2, "turns": 1, "budget": 2, "attacks": [{"title": "Water the plants", "weight": 1, "share": 0.5, "quest_id": 3, "streak": 7}], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 0, "shield": null, "blocked": 0, "was_hit": false, "log": [], "result": null}');
CREATE TABLE bosses (
    id        INTEGER PRIMARY KEY,
    user_id   INTEGER NOT NULL DEFAULT 1,
    key       TEXT NOT NULL,                 -- key from BOSSES in items.py
    strength  REAL NOT NULL,
    hp_max    INTEGER NOT NULL,
    hp        INTEGER NOT NULL,
    start_day TEXT NOT NULL,
    end_day   TEXT NOT NULL,
    status    TEXT NOT NULL DEFAULT 'active' -- 'active', 'defeated', 'fled'
);
INSERT INTO "bosses" VALUES(1,1,'laundry_golem',1.0,172,126,'2026-03-02','2026-03-08','fled');
INSERT INTO "bosses" VALUES(2,1,'laundry_golem',1.0,257,206,'2026-03-09','2026-03-15','fled');
INSERT INTO "bosses" VALUES(3,1,'dust_dragon',1.1,300,248,'2026-03-16','2026-03-22','active');
CREATE TABLE calendar (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    key     TEXT NOT NULL,
    day     TEXT NOT NULL,                   -- game day it started
    until   TEXT,                            -- last game day it runs, empty = that day only
    data    TEXT NOT NULL DEFAULT '{}'       -- JSON: gift taken, goods bought, resolution broken/result
);
CREATE TABLE checklist (
    id        INTEGER PRIMARY KEY,
    quest_id  INTEGER NOT NULL REFERENCES quests(id),
    text      TEXT NOT NULL,
    position  INTEGER NOT NULL DEFAULT 0,
    done_day  TEXT
);
CREATE TABLE completions (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    bonus_xp   INTEGER NOT NULL DEFAULT 0,   -- streak bonus given, so unchecking takes back exactly that
    bonus_gold INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (quest_id, day)
);
INSERT INTO "completions" VALUES(1,'2026-03-02',0,0);
INSERT INTO "completions" VALUES(2,'2026-03-02',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-03',0,0);
INSERT INTO "completions" VALUES(3,'2026-03-03',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-04',1,0);
INSERT INTO "completions" VALUES(2,'2026-03-04',2,1);
INSERT INTO "completions" VALUES(1,'2026-03-05',2,1);
INSERT INTO "completions" VALUES(3,'2026-03-05',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-06',2,1);
INSERT INTO "completions" VALUES(1,'2026-03-07',2,1);
INSERT INTO "completions" VALUES(3,'2026-03-07',1,0);
INSERT INTO "completions" VALUES(1,'2026-03-08',3,1);
INSERT INTO "completions" VALUES(1,'2026-03-09',4,1);
INSERT INTO "completions" VALUES(2,'2026-03-09',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-10',4,2);
INSERT INTO "completions" VALUES(3,'2026-03-10',2,1);
INSERT INTO "completions" VALUES(1,'2026-03-11',4,2);
INSERT INTO "completions" VALUES(1,'2026-03-12',5,2);
INSERT INTO "completions" VALUES(3,'2026-03-12',2,1);
INSERT INTO "completions" VALUES(1,'2026-03-13',5,2);
INSERT INTO "completions" VALUES(2,'2026-03-13',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-14',0,0);
INSERT INTO "completions" VALUES(3,'2026-03-14',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-15',5,2);
INSERT INTO "completions" VALUES(1,'2026-03-16',5,2);
INSERT INTO "completions" VALUES(1,'2026-03-17',5,2);
INSERT INTO "completions" VALUES(3,'2026-03-17',2,1);
INSERT INTO "completions" VALUES(1,'2026-03-18',5,2);
INSERT INTO "completions" VALUES(2,'2026-03-18',0,0);
INSERT INTO "completions" VALUES(1,'2026-03-19',5,2);
INSERT INTO "completions" VALUES(3,'2026-03-19',3,1);
INSERT INTO "completions" VALUES(1,'2026-03-20',5,2);
INSERT INTO "completions" VALUES(2,'2026-03-20',2,1);
INSERT INTO "completions" VALUES(1,'2026-03-21',5,2);
INSERT INTO "completions" VALUES(1,'2026-03-22',5,2);
CREATE TABLE counters (
    name  TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
INSERT INTO "counters" VALUES('last_account_id',1);
CREATE TABLE days (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    planned REAL NOT NULL,   -- sum of the weights that were due that day
    done    REAL NOT NULL,   -- how much of that was completed
    pause   INTEGER NOT NULL DEFAULT 0,
    gold    INTEGER,          -- the hero's gold when the day was settled (savings rate); NULL = before v0.10
    PRIMARY KEY (user_id, day)
);
INSERT INTO "days" VALUES(1,'2026-03-02',5.0,4.0,0,16);
INSERT INTO "days" VALUES(1,'2026-03-03',2.0,2.0,0,28);
INSERT INTO "days" VALUES(1,'2026-03-04',4.0,4.0,0,53);
INSERT INTO "days" VALUES(1,'2026-03-05',2.0,2.0,0,62);
INSERT INTO "days" VALUES(1,'2026-03-06',5.0,1.0,0,71);
INSERT INTO "days" VALUES(1,'2026-03-07',2.0,2.0,0,100);
INSERT INTO "days" VALUES(1,'2026-03-08',1.0,1.0,0,105);
INSERT INTO "days" VALUES(1,'2026-03-09',4.0,4.0,0,126);
INSERT INTO "days" VALUES(1,'2026-03-10',3.0,2.0,0,145);
INSERT INTO "days" VALUES(1,'2026-03-11',4.0,1.0,0,151);
INSERT INTO "days" VALUES(1,'2026-03-12',2.0,2.0,0,166);
INSERT INTO "days" VALUES(1,'2026-03-13',4.0,4.0,0,192);
INSERT INTO "days" VALUES(1,'2026-03-14',0.0,0.0,1,132);
INSERT INTO "days" VALUES(1,'2026-03-15',1.0,1.0,0,142);
INSERT INTO "days" VALUES(1,'2026-03-16',4.0,1.0,0,156);
INSERT INTO "days" VALUES(1,'2026-03-17',2.0,2.0,0,167);
INSERT INTO "days" VALUES(1,'2026-03-18',5.0,4.0,0,189);
INSERT INTO "days" VALUES(1,'2026-03-19',2.0,2.0,0,208);
INSERT INTO "days" VALUES(1,'2026-03-20',4.0,4.0,0,227);
INSERT INTO "days" VALUES(1,'2026-03-21',2.0,1.0,0,237);
CREATE TABLE discoveries (
    user_id INTEGER NOT NULL,
    kind    TEXT NOT NULL CHECK (kind IN ('item', 'boss')),
    key     TEXT NOT NULL,                   -- key from ITEMS or BOSSES in items.py
    day     TEXT NOT NULL,                   -- game day of the first find
    PRIMARY KEY (user_id, kind, key)
);
INSERT INTO "discoveries" VALUES(1,'item','wooden_sword','2026-03-02');
INSERT INTO "discoveries" VALUES(1,'item','leather_vest','2026-03-02');
INSERT INTO "discoveries" VALUES(1,'item','healing_potion','2026-03-02');
INSERT INTO "discoveries" VALUES(1,'boss','laundry_golem','2026-03-02');
INSERT INTO "discoveries" VALUES(1,'item','xray_glasses','2026-03-04');
INSERT INTO "discoveries" VALUES(1,'item','iron_sword','2026-03-06');
INSERT INTO "discoveries" VALUES(1,'item','chainmail','2026-03-07');
INSERT INTO "discoveries" VALUES(1,'item','potted_plant','2026-03-10');
INSERT INTO "discoveries" VALUES(1,'item','leather_cap','2026-03-13');
INSERT INTO "discoveries" VALUES(1,'boss','dust_dragon','2026-03-16');
CREATE TABLE encounters (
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
INSERT INTO "encounters" VALUES(1,1,'map','2026-03-18',4,'left',NULL,NULL,'{}');
CREATE TABLE events (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    time    TEXT NOT NULL,
    key     TEXT NOT NULL,
    params  TEXT NOT NULL DEFAULT '{}'       -- JSON
);
INSERT INTO "events" VALUES(1,1,'2026-03-02T09:00','event.welcome','{}');
INSERT INTO "events" VALUES(2,1,'2026-03-04T10:00','event.battle_over','{"day": "2026-03-02", "result": "normal"}');
INSERT INTO "events" VALUES(3,1,'2026-03-04T10:00','event.auto_battle','{"day": "2026-03-02"}');
INSERT INTO "events" VALUES(4,1,'2026-03-04T10:00','event.level_up','{"level": 2}');
INSERT INTO "events" VALUES(5,1,'2026-03-04T10:00','event.found','{"item": "xray_glasses"}');
INSERT INTO "events" VALUES(6,1,'2026-03-05T10:00','event.battle_over','{"day": "2026-03-03", "result": "normal"}');
INSERT INTO "events" VALUES(7,1,'2026-03-05T10:00','event.auto_battle','{"day": "2026-03-03"}');
INSERT INTO "events" VALUES(8,1,'2026-03-06T10:00','event.found','{"item": "iron_sword"}');
INSERT INTO "events" VALUES(9,1,'2026-03-06T10:00','event.battle_over','{"day": "2026-03-04", "result": "normal"}');
INSERT INTO "events" VALUES(10,1,'2026-03-06T10:00','event.auto_battle','{"day": "2026-03-04"}');
INSERT INTO "events" VALUES(11,1,'2026-03-07T10:00','event.battle_over','{"day": "2026-03-05", "result": "normal"}');
INSERT INTO "events" VALUES(12,1,'2026-03-07T10:00','event.auto_battle','{"day": "2026-03-05"}');
INSERT INTO "events" VALUES(13,1,'2026-03-07T10:00','event.level_up','{"level": 3}');
INSERT INTO "events" VALUES(14,1,'2026-03-07T10:00','event.found','{"item": "chainmail"}');
INSERT INTO "events" VALUES(15,1,'2026-03-08T10:00','event.battle_over','{"day": "2026-03-06", "result": "normal"}');
INSERT INTO "events" VALUES(16,1,'2026-03-08T10:00','event.auto_battle','{"day": "2026-03-06"}');
INSERT INTO "events" VALUES(17,1,'2026-03-09T10:00','event.achievement','{"badge": "weekend_warrior", "step": 1}');
INSERT INTO "events" VALUES(18,1,'2026-03-09T10:00','event.battle_over','{"day": "2026-03-07", "result": "normal"}');
INSERT INTO "events" VALUES(19,1,'2026-03-09T10:00','event.auto_battle','{"day": "2026-03-07"}');
INSERT INTO "events" VALUES(20,1,'2026-03-10T10:00','event.found','{"item": "potted_plant"}');
INSERT INTO "events" VALUES(21,1,'2026-03-10T10:00','event.battle_over','{"day": "2026-03-08", "result": "normal"}');
INSERT INTO "events" VALUES(22,1,'2026-03-10T10:00','event.auto_battle','{"day": "2026-03-08"}');
INSERT INTO "events" VALUES(23,1,'2026-03-11T10:00','event.boss_fled','{"boss": "laundry_golem"}');
INSERT INTO "events" VALUES(24,1,'2026-03-11T10:00','event.battle_over','{"day": "2026-03-09", "result": "normal"}');
INSERT INTO "events" VALUES(25,1,'2026-03-11T10:00','event.auto_battle','{"day": "2026-03-09"}');
INSERT INTO "events" VALUES(26,1,'2026-03-12T10:00','event.battle_over','{"day": "2026-03-10", "result": "normal"}');
INSERT INTO "events" VALUES(27,1,'2026-03-12T10:00','event.auto_battle','{"day": "2026-03-10"}');
INSERT INTO "events" VALUES(28,1,'2026-03-13T10:00','event.battle_over','{"day": "2026-03-11", "result": "normal"}');
INSERT INTO "events" VALUES(29,1,'2026-03-13T10:00','event.auto_battle','{"day": "2026-03-11"}');
INSERT INTO "events" VALUES(30,1,'2026-03-13T10:00','event.level_up','{"level": 4}');
INSERT INTO "events" VALUES(31,1,'2026-03-13T10:00','event.found','{"item": "leather_cap"}');
INSERT INTO "events" VALUES(32,1,'2026-03-14T10:00','event.battle_over','{"day": "2026-03-12", "result": "normal"}');
INSERT INTO "events" VALUES(33,1,'2026-03-14T10:00','event.auto_battle','{"day": "2026-03-12"}');
INSERT INTO "events" VALUES(34,1,'2026-03-14T10:00','event.reward_bought','{"title": "Cinema", "price": 60}');
INSERT INTO "events" VALUES(35,1,'2026-03-15T10:00','event.achievement','{"badge": "rewarded", "step": 1}');
INSERT INTO "events" VALUES(36,1,'2026-03-15T10:00','event.battle_over','{"day": "2026-03-13", "result": "normal"}');
INSERT INTO "events" VALUES(37,1,'2026-03-15T10:00','event.auto_battle','{"day": "2026-03-13"}');
INSERT INTO "events" VALUES(38,1,'2026-03-17T10:00','event.battle_over','{"day": "2026-03-15", "result": "normal"}');
INSERT INTO "events" VALUES(39,1,'2026-03-17T10:00','event.auto_battle','{"day": "2026-03-15"}');
INSERT INTO "events" VALUES(40,1,'2026-03-18T10:00','event.boss_fled','{"boss": "laundry_golem"}');
INSERT INTO "events" VALUES(41,1,'2026-03-18T10:00','event.found','{"item": "iron_sword"}');
INSERT INTO "events" VALUES(42,1,'2026-03-18T10:00','event.battle_over','{"day": "2026-03-16", "result": "normal"}');
INSERT INTO "events" VALUES(43,1,'2026-03-18T10:00','event.auto_battle','{"day": "2026-03-16"}');
INSERT INTO "events" VALUES(44,1,'2026-03-19T10:00','event.battle_over','{"day": "2026-03-17", "result": "normal"}');
INSERT INTO "events" VALUES(45,1,'2026-03-19T10:00','event.auto_battle','{"day": "2026-03-17"}');
INSERT INTO "events" VALUES(46,1,'2026-03-19T10:00','event.level_up','{"level": 5}');
INSERT INTO "events" VALUES(47,1,'2026-03-19T10:00','event.found','{"item": "potted_plant"}');
INSERT INTO "events" VALUES(48,1,'2026-03-20T10:00','event.battle_over','{"day": "2026-03-18", "result": "normal"}');
INSERT INTO "events" VALUES(49,1,'2026-03-20T10:00','event.auto_battle','{"day": "2026-03-18"}');
INSERT INTO "events" VALUES(50,1,'2026-03-21T10:00','event.battle_over','{"day": "2026-03-19", "result": "normal"}');
INSERT INTO "events" VALUES(51,1,'2026-03-21T10:00','event.auto_battle','{"day": "2026-03-19"}');
INSERT INTO "events" VALUES(52,1,'2026-03-22T10:00','event.enc_left','{"encounter": "map"}');
INSERT INTO "events" VALUES(53,1,'2026-03-22T10:00','event.battle_over','{"day": "2026-03-20", "result": "normal"}');
INSERT INTO "events" VALUES(54,1,'2026-03-22T10:00','event.auto_battle','{"day": "2026-03-20"}');
CREATE TABLE habit_taps (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    taps     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (quest_id, day)
);
INSERT INTO "habit_taps" VALUES(7,'2026-03-02',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-03',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-04',2);
INSERT INTO "habit_taps" VALUES(6,'2026-03-06',1);
INSERT INTO "habit_taps" VALUES(7,'2026-03-06',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-07',2);
INSERT INTO "habit_taps" VALUES(6,'2026-03-09',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-10',2);
INSERT INTO "habit_taps" VALUES(7,'2026-03-10',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-12',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-13',2);
INSERT INTO "habit_taps" VALUES(7,'2026-03-14',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-15',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-16',2);
INSERT INTO "habit_taps" VALUES(6,'2026-03-18',1);
INSERT INTO "habit_taps" VALUES(7,'2026-03-18',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-19',2);
INSERT INTO "habit_taps" VALUES(6,'2026-03-21',1);
INSERT INTO "habit_taps" VALUES(6,'2026-03-22',2);
INSERT INTO "habit_taps" VALUES(7,'2026-03-22',1);
CREATE TABLE inventory (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL DEFAULT 1,
    item       TEXT NOT NULL,                -- key from ITEMS in items.py
    durability INTEGER NOT NULL DEFAULT 100,
    equipped   INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "inventory" VALUES(1,1,'wooden_sword',100,1);
INSERT INTO "inventory" VALUES(2,1,'leather_vest',8,1);
INSERT INTO "inventory" VALUES(3,1,'healing_potion',100,0);
INSERT INTO "inventory" VALUES(4,1,'xray_glasses',100,0);
INSERT INTO "inventory" VALUES(5,1,'iron_sword',100,0);
INSERT INTO "inventory" VALUES(6,1,'chainmail',100,0);
INSERT INTO "inventory" VALUES(7,1,'potted_plant',100,0);
INSERT INTO "inventory" VALUES(8,1,'leather_cap',100,0);
INSERT INTO "inventory" VALUES(9,1,'iron_sword',100,0);
INSERT INTO "inventory" VALUES(10,1,'potted_plant',100,0);
CREATE TABLE moods (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    level   INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE pauses (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    spontaneous INTEGER NOT NULL DEFAULT 0,   -- 1 = set on the day itself, uses the quota (game/day.py)
    PRIMARY KEY (user_id, day)
);
INSERT INTO "pauses" VALUES(1,'2026-03-14',0);
CREATE TABLE pet (
    user_id   INTEGER PRIMARY KEY,
    name      TEXT,                          -- empty = the app shows the species name
    species   TEXT NOT NULL,                 -- key from PETS in items.py
    level     INTEGER NOT NULL DEFAULT 1,
    xp        INTEGER NOT NULL DEFAULT 0,
    sad_until TEXT                           -- sad up to and including this game day
);
CREATE TABLE phases (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    kind    TEXT NOT NULL,     -- 'rest' or 'boost'
    start   TEXT NOT NULL      -- first game day
);
CREATE TABLE player (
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
    game_id       TEXT                 -- random, new for each game (game.game_id); never in a backup file, NULL = not made yet
);
INSERT INTO "player" VALUES(1,5,136,251,100,18,18,5,'2026-03-21',NULL,0,0,NULL,'3931adb8c165c1ec');
CREATE TABLE quests (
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
    purged       TEXT,                               -- day its texts were erased for good, see game.purge_quest (title is "" then)
    remind_time  TEXT,                               -- dailies only: reminder time "HH:MM" on the account's clock (empty = none)
    remind_on    INTEGER NOT NULL DEFAULT 0,         -- dailies only: 1 = the Android app reminds at remind_time
    remind_before INTEGER,                           -- to-dos and projects only: reminder hours before the evening hour of the due day (empty = none)
    on_time      INTEGER                             -- projects only: 1 = no milestone missed so far, 0 = one was; empty = from before achievements (never counts)
);
INSERT INTO "quests" VALUES(1,1,'Brush teeth','daily',1,'* * *','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',19,19,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(2,1,'Workout','daily',3,'* * 1,3,5','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',2,2,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(3,1,'Water the plants','daily',1,'* * 2,4,6','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',0,7,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(4,1,'Tax return','todo',3,'* * *',NULL,'2026-03-10','2026-03-07','2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(5,1,'Build the bookshelf','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(6,1,'Drink water','habit',1,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',1,4,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(7,1,'Late snack','habit',1,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',3,6,NULL,1,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,NULL);
INSERT INTO "quests" VALUES(8,1,'Garden','project',3,'* * *',NULL,'2026-04-30',NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,'2026-04-30',0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,1);
CREATE TABLE rewards (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    title   TEXT NOT NULL,
    price   INTEGER NOT NULL,
    goal    INTEGER NOT NULL DEFAULT 0   -- 1 = the reward the player saves for (at most one, game.set_goal)
);
INSERT INTO "rewards" VALUES(1,1,'Cinema',60,0);
CREATE TABLE sessions (
    id        INTEGER PRIMARY KEY,
    user_id   INTEGER NOT NULL,
    key_hash  TEXT NOT NULL UNIQUE,
    device    TEXT NOT NULL DEFAULT '',   -- guessed from the browser: "Firefox · Linux"; '' = not known (yet)
    name      TEXT,                       -- the player's own name for it; NULL = show the guessed one
    created   INTEGER NOT NULL,
    last_seen INTEGER,                    -- written at most every sessions.SEEN_MINUTES
    expires   INTEGER NOT NULL
);
CREATE TABLE site (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX quests_user_kind ON quests (user_id, kind);
CREATE INDEX events_user_key ON events (user_id, key);
CREATE INDEX bosses_user_status ON bosses (user_id, status);
CREATE INDEX encounters_user_key ON encounters (user_id, key);
CREATE INDEX calendar_user_key ON calendar (user_id, key);
CREATE INDEX checklist_quest ON checklist (quest_id);
COMMIT;
