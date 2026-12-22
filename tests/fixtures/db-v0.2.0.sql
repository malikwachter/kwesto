BEGIN TRANSACTION;
CREATE TABLE accounts (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- "Anna" and "anna" are the same account
    password TEXT NOT NULL,
    role     TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'tester', 'admin')),
    language TEXT,                                 -- empty = the app follows the browser
    test_account INTEGER NOT NULL DEFAULT 0,       -- 1 = dev mode was switched on (for good)
    time_offset  INTEGER NOT NULL DEFAULT 0,       -- dev mode: minutes this account's clock runs ahead
    session_key  TEXT NOT NULL DEFAULT '',         -- random, part of every login cookie; new key = old cookies die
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
    clock_next      TEXT,                          -- JSON {"day_change_hour": 5, "timezone": "…"} waiting for the next game day (accounts.set_clock)
    ranked_from     TEXT,                          -- game day of an import this server couldn't check: the leaderboard counts from here (NULL = all)
    ranked_level    INTEGER,                       -- the level right after that import: the leaderboard shows only what came after
    ranked_best     INTEGER NOT NULL DEFAULT 0     -- best streak since that import
);
INSERT INTO "accounts" VALUES(1,'admin','6871ef1c85bc5993858fbd1bb4710a28$73406b83b156ee6c8f8ee3dff1354cdcbf8cf19d0968c66aacba0f3b0eacd252ed69e18feadb6c1d0a6b0f259078261e3ce42c2d66048a8e81b7a5d600bc8bcd','admin','en',0,0,'2bab96ed993b7207',1,NULL,NULL,4,'',12,'normal',NULL,NULL,NULL,'{"theme": "forest"}',NULL,NULL,NULL,NULL,0);
CREATE TABLE battles (
    user_id  INTEGER NOT NULL,
    day      TEXT NOT NULL,
    status   TEXT NOT NULL DEFAULT 'open',   -- 'open' or 'done'
    deadline TEXT NOT NULL,                  -- auto battle after this (ISO time)
    plan     TEXT NOT NULL,                  -- JSON: the boss's attacks, your turns
    state    TEXT NOT NULL,                  -- JSON: progress of the battle
    PRIMARY KEY (user_id, day)
);
INSERT INTO "battles" VALUES(1,'2026-03-02','done','2026-03-03T12:00:00','{"difficulty": "normal", "planned": 5, "turns": 1, "budget": 4, "attacks": [{"title": "Late snack", "weight": 1, "share": 0.2, "quest_id": 7, "streak": 0}], "done": ["Brush teeth", "Workout"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 7}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Late snack", "damage": 13}}, {"key": "battle.streak", "params": {"days": 1}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-03','done','2026-03-04T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 3, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 7}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-04','done','2026-03-05T12:00:00','{"difficulty": "normal", "planned": 4, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Workout", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 11}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "repair_kit", "rarity": "common"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-05','done','2026-03-06T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.streak", "params": {"days": 4}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-06','done','2026-03-07T12:00:00','{"difficulty": "normal", "planned": 5, "turns": 2, "budget": 2, "attacks": [{"title": "Workout", "weight": 3, "share": 0.6, "quest_id": 2, "streak": 2}, {"title": "Late snack", "weight": 1, "share": 0.2, "quest_id": 7, "streak": 3}], "done": ["Brush teeth", "Drink water"], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Workout", "damage": 38}}, {"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Late snack", "damage": 13}}, {"key": "battle.streak", "params": {"days": 5}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-07','done','2026-03-08T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 6, "attacks": [], "done": ["Brush teeth", "Water the plants", "Tax return", "Drink water"], "streak": {"done": 3, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 14}}, {"key": "battle.streak", "params": {"days": 6}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-08','done','2026-03-09T12:00:00','{"difficulty": "normal", "planned": 1, "turns": 1, "budget": 1, "attacks": [], "done": ["Brush teeth"], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.streak", "params": {"days": 7}}, {"key": "msg.found", "params": {"item": "wind_boots", "rarity": "epic"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-09','done','2026-03-10T12:00:00','{"difficulty": "normal", "planned": 4, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Workout", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 12}}, {"key": "battle.streak", "params": {"days": 8}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-10','done','2026-03-11T12:00:00','{"difficulty": "normal", "planned": 3, "turns": 1, "budget": 3, "attacks": [{"title": "Late snack", "weight": 1, "share": 0.3333333333333333, "quest_id": 7, "streak": 3}], "done": ["Brush teeth", "Water the plants", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 8}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Late snack", "damage": 19}}, {"key": "battle.streak", "params": {"days": 9}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-11','done','2026-03-12T12:00:00','{"difficulty": "normal", "planned": 4, "turns": 1, "budget": 1, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75, "quest_id": 2, "streak": 1}], "done": ["Brush teeth"], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Workout", "damage": 43}}, {"key": "battle.streak", "params": {"days": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-12','done','2026-03-13T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 3, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 9}}, {"key": "battle.streak", "params": {"days": 11}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-13','done','2026-03-14T12:00:00','{"difficulty": "normal", "planned": 4, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Workout", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 16}}, {"key": "battle.streak", "params": {"days": 12}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-15','done','2026-03-16T12:00:00','{"difficulty": "normal", "planned": 1, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Drink water"], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.streak", "params": {"days": 13}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-16','done','2026-03-17T12:00:00','{"difficulty": "normal", "planned": 4, "turns": 1, "budget": 2, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75, "quest_id": 2, "streak": 1}], "done": ["Brush teeth", "Drink water"], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Workout", "damage": 43}}, {"key": "battle.streak", "params": {"days": 14}}, {"key": "msg.found", "params": {"item": "crystal_blade", "rarity": "epic"}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-17','done','2026-03-18T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 5}}, {"key": "battle.streak", "params": {"days": 15}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-18','done','2026-03-19T12:00:00','{"difficulty": "normal", "planned": 5, "turns": 1, "budget": 5, "attacks": [{"title": "Late snack", "weight": 1, "share": 0.2, "quest_id": 7, "streak": 6}], "done": ["Brush teeth", "Workout", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 14}}, {"key": "battle.boss_hits", "params": {"boss": "laundry_golem", "quest": "Late snack", "damage": 12}}, {"key": "battle.streak", "params": {"days": 16}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-19','done','2026-03-20T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 3, "attacks": [], "done": ["Brush teeth", "Water the plants", "Drink water"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 11}}, {"key": "battle.streak", "params": {"days": 17}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-20','done','2026-03-21T12:00:00','{"difficulty": "normal", "planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"], "streak": {"done": 2, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 14}}, {"key": "battle.streak", "params": {"days": 18}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal", "hint": null}');
INSERT INTO "battles" VALUES(1,'2026-03-21','open','2026-03-22T12:00:00','{"difficulty": "normal", "planned": 2, "turns": 1, "budget": 2, "attacks": [{"title": "Water the plants", "weight": 1, "share": 0.5, "quest_id": 3, "streak": 7}], "done": ["Brush teeth", "Drink water"], "streak": {"done": 1, "needed": 1, "met": true, "percent": 35}}','{"attack_i": 0, "turn_i": 0, "shield": null, "blocked": 0, "was_hit": false, "log": [], "result": null}');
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
INSERT INTO "bosses" VALUES(1,1,'dust_dragon',1.1,172,122,'2026-03-02','2026-03-08','fled');
INSERT INTO "bosses" VALUES(2,1,'laundry_golem',1.0,257,204,'2026-03-09','2026-03-15','fled');
INSERT INTO "bosses" VALUES(3,1,'laundry_golem',1.0,300,250,'2026-03-16','2026-03-22','active');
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
INSERT INTO "completions" VALUES(1,'2026-03-14',5,2);
INSERT INTO "completions" VALUES(3,'2026-03-14',2,1);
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
    PRIMARY KEY (user_id, day)
);
INSERT INTO "days" VALUES(1,'2026-03-02',5.0,4.0,0);
INSERT INTO "days" VALUES(1,'2026-03-03',2.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-04',4.0,4.0,0);
INSERT INTO "days" VALUES(1,'2026-03-05',2.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-06',5.0,1.0,0);
INSERT INTO "days" VALUES(1,'2026-03-07',2.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-08',1.0,1.0,0);
INSERT INTO "days" VALUES(1,'2026-03-09',4.0,4.0,0);
INSERT INTO "days" VALUES(1,'2026-03-10',3.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-11',4.0,1.0,0);
INSERT INTO "days" VALUES(1,'2026-03-12',2.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-13',4.0,4.0,0);
INSERT INTO "days" VALUES(1,'2026-03-14',0.0,0.0,1);
INSERT INTO "days" VALUES(1,'2026-03-15',1.0,1.0,0);
INSERT INTO "days" VALUES(1,'2026-03-16',4.0,1.0,0);
INSERT INTO "days" VALUES(1,'2026-03-17',2.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-18',5.0,4.0,0);
INSERT INTO "days" VALUES(1,'2026-03-19',2.0,2.0,0);
INSERT INTO "days" VALUES(1,'2026-03-20',4.0,4.0,0);
INSERT INTO "days" VALUES(1,'2026-03-21',2.0,1.0,0);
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
INSERT INTO "discoveries" VALUES(1,'boss','dust_dragon','2026-03-02');
INSERT INTO "discoveries" VALUES(1,'item','potted_plant','2026-03-04');
INSERT INTO "discoveries" VALUES(1,'item','repair_kit','2026-03-06');
INSERT INTO "discoveries" VALUES(1,'item','jester','2026-03-07');
INSERT INTO "discoveries" VALUES(1,'item','wind_boots','2026-03-10');
INSERT INTO "discoveries" VALUES(1,'boss','laundry_golem','2026-03-09');
INSERT INTO "discoveries" VALUES(1,'item','iron_helmet','2026-03-13');
INSERT INTO "discoveries" VALUES(1,'item','crystal_blade','2026-03-18');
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
INSERT INTO "events" VALUES(5,1,'2026-03-04T10:00','event.found','{"item": "potted_plant"}');
INSERT INTO "events" VALUES(6,1,'2026-03-05T10:00','event.battle_over','{"day": "2026-03-03", "result": "normal"}');
INSERT INTO "events" VALUES(7,1,'2026-03-05T10:00','event.auto_battle','{"day": "2026-03-03"}');
INSERT INTO "events" VALUES(8,1,'2026-03-06T10:00','event.found','{"item": "repair_kit"}');
INSERT INTO "events" VALUES(9,1,'2026-03-06T10:00','event.battle_over','{"day": "2026-03-04", "result": "normal"}');
INSERT INTO "events" VALUES(10,1,'2026-03-06T10:00','event.auto_battle','{"day": "2026-03-04"}');
INSERT INTO "events" VALUES(11,1,'2026-03-07T10:00','event.battle_over','{"day": "2026-03-05", "result": "normal"}');
INSERT INTO "events" VALUES(12,1,'2026-03-07T10:00','event.auto_battle','{"day": "2026-03-05"}');
INSERT INTO "events" VALUES(13,1,'2026-03-07T10:00','event.level_up','{"level": 3}');
INSERT INTO "events" VALUES(14,1,'2026-03-07T10:00','event.found','{"item": "jester"}');
INSERT INTO "events" VALUES(15,1,'2026-03-08T10:00','event.battle_over','{"day": "2026-03-06", "result": "normal"}');
INSERT INTO "events" VALUES(16,1,'2026-03-08T10:00','event.auto_battle','{"day": "2026-03-06"}');
INSERT INTO "events" VALUES(17,1,'2026-03-09T10:00','event.battle_over','{"day": "2026-03-07", "result": "normal"}');
INSERT INTO "events" VALUES(18,1,'2026-03-09T10:00','event.auto_battle','{"day": "2026-03-07"}');
INSERT INTO "events" VALUES(19,1,'2026-03-10T10:00','event.found','{"item": "wind_boots"}');
INSERT INTO "events" VALUES(20,1,'2026-03-10T10:00','event.battle_over','{"day": "2026-03-08", "result": "normal"}');
INSERT INTO "events" VALUES(21,1,'2026-03-10T10:00','event.auto_battle','{"day": "2026-03-08"}');
INSERT INTO "events" VALUES(22,1,'2026-03-11T10:00','event.boss_fled','{"boss": "dust_dragon"}');
INSERT INTO "events" VALUES(23,1,'2026-03-11T10:00','event.battle_over','{"day": "2026-03-09", "result": "normal"}');
INSERT INTO "events" VALUES(24,1,'2026-03-11T10:00','event.auto_battle','{"day": "2026-03-09"}');
INSERT INTO "events" VALUES(25,1,'2026-03-12T10:00','event.battle_over','{"day": "2026-03-10", "result": "normal"}');
INSERT INTO "events" VALUES(26,1,'2026-03-12T10:00','event.auto_battle','{"day": "2026-03-10"}');
INSERT INTO "events" VALUES(27,1,'2026-03-13T10:00','event.battle_over','{"day": "2026-03-11", "result": "normal"}');
INSERT INTO "events" VALUES(28,1,'2026-03-13T10:00','event.auto_battle','{"day": "2026-03-11"}');
INSERT INTO "events" VALUES(29,1,'2026-03-13T10:00','event.level_up','{"level": 4}');
INSERT INTO "events" VALUES(30,1,'2026-03-13T10:00','event.found','{"item": "iron_helmet"}');
INSERT INTO "events" VALUES(31,1,'2026-03-14T10:00','event.battle_over','{"day": "2026-03-12", "result": "normal"}');
INSERT INTO "events" VALUES(32,1,'2026-03-14T10:00','event.auto_battle','{"day": "2026-03-12"}');
INSERT INTO "events" VALUES(33,1,'2026-03-14T10:00','event.reward_bought','{"title": "Cinema", "price": 60}');
INSERT INTO "events" VALUES(34,1,'2026-03-15T10:00','event.battle_over','{"day": "2026-03-13", "result": "normal"}');
INSERT INTO "events" VALUES(35,1,'2026-03-15T10:00','event.auto_battle','{"day": "2026-03-13"}');
INSERT INTO "events" VALUES(36,1,'2026-03-17T10:00','event.battle_over','{"day": "2026-03-15", "result": "normal"}');
INSERT INTO "events" VALUES(37,1,'2026-03-17T10:00','event.auto_battle','{"day": "2026-03-15"}');
INSERT INTO "events" VALUES(38,1,'2026-03-18T10:00','event.boss_fled','{"boss": "laundry_golem"}');
INSERT INTO "events" VALUES(39,1,'2026-03-18T10:00','event.found','{"item": "crystal_blade"}');
INSERT INTO "events" VALUES(40,1,'2026-03-18T10:00','event.battle_over','{"day": "2026-03-16", "result": "normal"}');
INSERT INTO "events" VALUES(41,1,'2026-03-18T10:00','event.auto_battle','{"day": "2026-03-16"}');
INSERT INTO "events" VALUES(42,1,'2026-03-19T10:00','event.battle_over','{"day": "2026-03-17", "result": "normal"}');
INSERT INTO "events" VALUES(43,1,'2026-03-19T10:00','event.auto_battle','{"day": "2026-03-17"}');
INSERT INTO "events" VALUES(44,1,'2026-03-20T10:00','event.battle_over','{"day": "2026-03-18", "result": "normal"}');
INSERT INTO "events" VALUES(45,1,'2026-03-20T10:00','event.auto_battle','{"day": "2026-03-18"}');
INSERT INTO "events" VALUES(46,1,'2026-03-20T10:00','event.level_up','{"level": 5}');
INSERT INTO "events" VALUES(47,1,'2026-03-20T10:00','event.found','{"item": "leather_vest"}');
INSERT INTO "events" VALUES(48,1,'2026-03-21T10:00','event.battle_over','{"day": "2026-03-19", "result": "normal"}');
INSERT INTO "events" VALUES(49,1,'2026-03-21T10:00','event.auto_battle','{"day": "2026-03-19"}');
INSERT INTO "events" VALUES(50,1,'2026-03-22T10:00','event.battle_over','{"day": "2026-03-20", "result": "normal"}');
INSERT INTO "events" VALUES(51,1,'2026-03-22T10:00','event.auto_battle','{"day": "2026-03-20"}');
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
INSERT INTO "inventory" VALUES(2,1,'leather_vest',9,1);
INSERT INTO "inventory" VALUES(3,1,'healing_potion',100,0);
INSERT INTO "inventory" VALUES(4,1,'potted_plant',100,0);
INSERT INTO "inventory" VALUES(5,1,'repair_kit',100,0);
INSERT INTO "inventory" VALUES(6,1,'jester',100,0);
INSERT INTO "inventory" VALUES(7,1,'wind_boots',100,0);
INSERT INTO "inventory" VALUES(8,1,'iron_helmet',100,0);
INSERT INTO "inventory" VALUES(9,1,'crystal_blade',100,0);
INSERT INTO "inventory" VALUES(10,1,'leather_vest',100,0);
CREATE TABLE pauses (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    PRIMARY KEY (user_id, day)
);
INSERT INTO "pauses" VALUES(1,'2026-03-14');
CREATE TABLE pet (
    user_id   INTEGER PRIMARY KEY,
    name      TEXT,                          -- empty = the app shows the species name
    species   TEXT NOT NULL,                 -- key from PETS in items.py
    level     INTEGER NOT NULL DEFAULT 1,
    xp        INTEGER NOT NULL DEFAULT 0,
    sad_until TEXT                           -- sad up to and including this game day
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
    died_on       TEXT                 -- game day of the last death (for Home Assistant)
);
INSERT INTO "player" VALUES(1,5,103,262,100,18,18,5,'2026-03-21',NULL);
CREATE TABLE quests (
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL DEFAULT 1,
    title        TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('daily', 'todo', 'habit')),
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
    goal_week    TEXT                                -- good habits only: Monday of the last week whose goal was settled
);
INSERT INTO "quests" VALUES(1,1,'Brush teeth','daily',1,'* * *','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',19,19,NULL,0,NULL,NULL,NULL);
INSERT INTO "quests" VALUES(2,1,'Workout','daily',3,'* * 1,3,5','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',2,2,NULL,0,NULL,NULL,NULL);
INSERT INTO "quests" VALUES(3,1,'Water the plants','daily',1,'* * 2,4,6','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',0,7,NULL,0,NULL,NULL,NULL);
INSERT INTO "quests" VALUES(4,1,'Tax return','todo',3,'* * *',NULL,'2026-03-10','2026-03-07','2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL);
INSERT INTO "quests" VALUES(5,1,'Build the bookshelf','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL);
INSERT INTO "quests" VALUES(6,1,'Drink water','habit',1,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',1,4,NULL,0,NULL,NULL,NULL);
INSERT INTO "quests" VALUES(7,1,'Late snack','habit',1,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',3,6,NULL,1,NULL,NULL,NULL);
CREATE TABLE rewards (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    title   TEXT NOT NULL,
    price   INTEGER NOT NULL
);
INSERT INTO "rewards" VALUES(1,1,'Cinema',60);
COMMIT;
