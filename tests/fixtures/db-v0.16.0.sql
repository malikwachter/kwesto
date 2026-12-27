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
INSERT INTO "accounts" VALUES(1,'admin','scrypt$16$8$1$d28142d7c7388473c7e7172e52d00c9d$e1bf00c5dc88d7135cd0d77ec7b676cb9def67cc76b268fa04d5f6368dc2c5d81b2f48a133ae7493de98201144644d068cd7e727625038844aaade693697e492','admin','en',0,0,'',1,NULL,NULL,NULL,NULL,4,'',12,'normal',NULL,NULL,NULL,'{"tour": [], "theme": "forest"}',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,1,1);
CREATE TABLE achievements (
    user_id INTEGER NOT NULL,
    key     TEXT NOT NULL,                   -- key from ACHIEVEMENTS in items.py
    step    INTEGER NOT NULL,                -- the count it was earned for (10, 50, 100 …)
    day     TEXT NOT NULL,                   -- game day it was earned
    PRIMARY KEY (user_id, key, step)
);
INSERT INTO "achievements" VALUES(1,'close_call',1,'2026-03-09');
INSERT INTO "achievements" VALUES(1,'first_project',1,'2026-03-12');
INSERT INTO "achievements" VALUES(1,'rewarded',1,'2026-03-13');
CREATE TABLE answers (
    user_id INTEGER NOT NULL,
    once    TEXT NOT NULL,     -- the page's id for the request
    at      INTEGER NOT NULL,  -- Unix time
    answer  TEXT NOT NULL,     -- JSON
    PRIMARY KEY (user_id, once)
);
CREATE TABLE battles (
    user_id  INTEGER NOT NULL,
    day      TEXT NOT NULL,
    status   TEXT NOT NULL DEFAULT 'open',   -- 'open' or 'done'
    deadline TEXT NOT NULL,                  -- auto battle after this (ISO time)
    plan     TEXT NOT NULL,                  -- JSON: the boss's attacks, your turns
    state    TEXT NOT NULL,                  -- JSON: progress of the battle
    PRIMARY KEY (user_id, day)
);
INSERT INTO "battles" VALUES(1,'2026-03-03','done','2026-03-04T12:00:00','{"difficulty": "normal", "phase": null, "planned": 7, "turns": 2, "budget": 3, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2857142857142857, "quest_id": 16, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.42857142857142855, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 17}}, {"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Garden", "damage": 26}}, {"key": "battle.streak", "params": {"days": 1}}], "result": "normal", "dealt": 6, "taken": 43, "bitten": 0, "caught": 0, "best_hit": 3, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 208, "dealt": 6, "taken": 43, "hp": 57, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 43, "wear": {"2": 21}}}');
INSERT INTO "battles" VALUES(1,'2026-03-04','done','2026-03-05T12:00:00','{"difficulty": "normal", "phase": null, "planned": 9, "turns": 2, "budget": 5, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2222222222222222, "quest_id": 16, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.3333333333333333, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 13}}, {"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Garden", "damage": 20}}, {"key": "battle.streak", "params": {"days": 2}}], "result": "normal", "dealt": 8, "taken": 33, "bitten": 0, "caught": 0, "best_hit": 4, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 200, "dealt": 8, "taken": 33, "hp": 24, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 33, "wear": {"2": 16}}}');
INSERT INTO "battles" VALUES(1,'2026-03-05','done','2026-03-06T12:00:00','{"difficulty": "normal", "phase": null, "planned": 7, "turns": 1, "budget": 5, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2857142857142857, "quest_id": 16, "streak": 0}], "done": ["Brush teeth", "Water the plants", "Garden"], "crits": [], "streak": {"done": 3, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 8}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 17}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "wooden_sword", "rarity": "common"}}], "result": "normal", "dealt": 8, "taken": 17, "bitten": 0, "caught": 0, "best_hit": 8, "crits_done": true, "hits": [0.15], "catch": 0, "hint": null, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 192, "dealt": 8, "taken": 17, "hp": 7, "xp": 0, "gold": 0, "items": 1, "level": null, "death": null}, "took": {"hp": 17, "wear": {"2": 8}}}');
INSERT INTO "battles" VALUES(1,'2026-03-06','done','2026-03-07T12:00:00','{"difficulty": "normal", "phase": null, "planned": 10, "turns": 4, "budget": 2, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2, "quest_id": 16, "streak": 0}, {"title": "Late snack", "weight": 1, "share": 0.1, "quest_id": 7, "streak": 3}, {"title": "Workout", "weight": 3, "share": 0.3, "quest_id": 2, "streak": 2}, {"title": "Garden", "weight": 3, "share": 0.3, "quest_id": 13, "streak": 1}], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 2, "met": false, "percent": 35}}','{"attack_i": 4, "turn_i": 4, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 12}}, {"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Late snack", "damage": 6}}, {"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Workout", "damage": 18}}, {"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Garden", "damage": 18}}, {"key": "battle.streak_broken", "params": {"days": 3}}], "result": "normal", "dealt": 4, "taken": 54, "bitten": 0, "caught": 0, "best_hit": 1, "crits_done": true, "hits": [0.15, 0.15, 0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 188, "dealt": 4, "taken": 54, "hp": 46, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 54, "streak": 3, "wear": {"2": 27}}}');
INSERT INTO "battles" VALUES(1,'2026-03-07','done','2026-03-08T12:00:00','{"difficulty": "normal", "phase": null, "planned": 7, "turns": 2, "budget": 6, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2857142857142857, "quest_id": 16, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.42857142857142855, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Water the plants", "Drink water", "Tax return"], "crits": [], "streak": {"done": 3, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 17}}, {"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Garden", "damage": 26}}, {"key": "battle.streak", "params": {"days": 1}}, {"key": "battle.achievement", "params": {"badge": "close_call", "step": 1}}], "result": "normal", "dealt": 12, "taken": 43, "bitten": 0, "caught": 0, "best_hit": 6, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 176, "dealt": 12, "taken": 43, "hp": 3, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 43, "wear": {"2": 21}}}');
INSERT INTO "battles" VALUES(1,'2026-03-08','done','2026-03-09T12:00:00','{"difficulty": "normal", "phase": null, "planned": 6, "turns": 2, "budget": 1, "attacks": [{"title": "Fence", "weight": 2, "share": 0.3333333333333333, "quest_id": 16, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.5, "quest_id": 13, "streak": 0}], "done": ["Brush teeth"], "crits": [], "streak": {"done": 1, "needed": 2, "met": false, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 20}}, {"key": "battle.broken", "params": {"item": "leather_vest"}}, {"key": "battle.you_died", "params": {"level": 2}}], "result": "death", "dealt": 1, "taken": 20, "bitten": 0, "caught": 0, "best_hit": 1, "crits_done": true, "hits": [0.15], "catch": 0, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 175, "dealt": 1, "taken": 20, "hp": 100, "xp": 0, "gold": 0, "items": 0, "level": null, "death": {"level_before": 3, "level": 2, "gold_lost": 65}}, "took": {"xp": 227, "gold": 65, "streak": 1, "wear": {"2": 7}}}');
INSERT INTO "battles" VALUES(1,'2026-03-09','done','2026-03-10T12:00:00','{"difficulty": "normal", "phase": null, "planned": 9, "turns": 2, "budget": 5, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2222222222222222, "quest_id": 16, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.3333333333333333, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 5}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Fence", "damage": 14}}, {"key": "battle.you_hit", "params": {"damage": 5}}, {"key": "battle.boss_hits", "params": {"boss": "dish_kraken", "quest": "Garden", "damage": 21}}, {"key": "battle.streak", "params": {"days": 1}}], "result": "normal", "dealt": 10, "taken": 35, "bitten": 0, "caught": 0, "best_hit": 5, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "dish_kraken", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 165, "dealt": 10, "taken": 35, "hp": 65, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 35}}');
INSERT INTO "battles" VALUES(1,'2026-03-10','done','2026-03-11T12:00:00','{"difficulty": "normal", "phase": null, "planned": 8, "turns": 3, "budget": 3, "attacks": [{"title": "Fence", "weight": 2, "share": 0.25, "quest_id": 16, "streak": 0}, {"title": "Late snack", "weight": 1, "share": 0.125, "quest_id": 7, "streak": 3}, {"title": "Garden", "weight": 3, "share": 0.375, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 3, "turn_i": 3, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence", "damage": 15}}, {"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Late snack", "damage": 8}}, {"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 22}}, {"key": "battle.streak", "params": {"days": 2}}], "result": "normal", "dealt": 6, "taken": 45, "bitten": 0, "caught": 0, "best_hit": 2, "crits_done": true, "hits": [0.15, 0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 223, "boss_hp": 217, "dealt": 6, "taken": 45, "hp": 20, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 45}}');
INSERT INTO "battles" VALUES(1,'2026-03-11','done','2026-03-12T12:00:00','{"difficulty": "normal", "phase": null, "planned": 9, "turns": 3, "budget": 1, "attacks": [{"title": "Fence", "weight": 2, "share": 0.2222222222222222, "quest_id": 16, "streak": 0}, {"title": "Workout", "weight": 3, "share": 0.3333333333333333, "quest_id": 2, "streak": 1}, {"title": "Garden", "weight": 3, "share": 0.3333333333333333, "quest_id": 13, "streak": 0}], "done": ["Brush teeth"], "crits": [], "streak": {"done": 1, "needed": 2, "met": false, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence", "damage": 13}}, {"key": "battle.you_hit", "params": {"damage": 0}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Workout", "damage": 20}}, {"key": "battle.you_died", "params": {"level": 1}}], "result": "death", "dealt": 1, "taken": 33, "bitten": 0, "caught": 0, "best_hit": 1, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 223, "boss_hp": 216, "dealt": 1, "taken": 33, "hp": 100, "xp": 0, "gold": 0, "items": 0, "level": null, "death": {"level_before": 2, "level": 1, "gold_lost": 59}}, "took": {"xp": 227, "gold": 59, "streak": 2}}');
INSERT INTO "battles" VALUES(1,'2026-03-12','done','2026-03-13T12:00:00','{"difficulty": "normal", "phase": null, "planned": 7, "turns": 1, "budget": 5, "attacks": [{"title": "Garden", "weight": 3, "share": 0.42857142857142855, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Water the plants", "Fence", "Drink water"], "crits": [], "streak": {"done": 3, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 8}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 26}}, {"key": "battle.streak", "params": {"days": 1}}], "result": "normal", "dealt": 8, "taken": 26, "bitten": 0, "caught": 0, "best_hit": 8, "crits_done": true, "hits": [0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 223, "boss_hp": 208, "dealt": 8, "taken": 26, "hp": 74, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 26}}');
INSERT INTO "battles" VALUES(1,'2026-03-13','done','2026-03-14T12:00:00','{"difficulty": "normal", "phase": null, "planned": 9, "turns": 2, "budget": 5, "attacks": [{"title": "Garden", "weight": 3, "share": 0.3333333333333333, "quest_id": 13, "streak": 0}, {"title": "Fence 2", "weight": 2, "share": 0.2222222222222222, "quest_id": 22, "streak": 1}], "done": ["Brush teeth", "Workout", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 20}}, {"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence 2", "damage": 13}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.achievement", "params": {"badge": "rewarded", "step": 1}}], "result": "normal", "dealt": 7, "taken": 33, "bitten": 0, "caught": 0, "best_hit": 4, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 223, "boss_hp": 201, "dealt": 7, "taken": 33, "hp": 41, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 33}}');
INSERT INTO "battles" VALUES(1,'2026-03-15','done','2026-03-16T12:00:00','{"difficulty": "normal", "phase": null, "planned": 6, "turns": 2, "budget": 2, "attacks": [{"title": "Fence 2", "weight": 2, "share": 0.3333333333333333, "quest_id": 22, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.5, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 2, "met": false, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence 2", "damage": 20}}, {"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 30}}, {"key": "battle.streak_broken", "params": {"days": 2}}], "result": "normal", "dealt": 4, "taken": 50, "bitten": 0, "caught": 0, "best_hit": 2, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 223, "boss_hp": 197, "dealt": 4, "taken": 50, "hp": 50, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 50, "streak": 2}}');
INSERT INTO "battles" VALUES(1,'2026-03-16','done','2026-03-17T12:00:00','{"difficulty": "normal", "phase": null, "planned": 9, "turns": 3, "budget": 2, "attacks": [{"title": "Fence 2", "weight": 2, "share": 0.2222222222222222, "quest_id": 22, "streak": 0}, {"title": "Workout", "weight": 3, "share": 0.3333333333333333, "quest_id": 2, "streak": 1}, {"title": "Garden", "weight": 3, "share": 0.3333333333333333, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Drink water"], "crits": [], "streak": {"done": 1, "needed": 2, "met": false, "percent": 35}}','{"attack_i": 3, "turn_i": 3, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence 2", "damage": 13}}, {"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Workout", "damage": 20}}, {"key": "battle.you_hit", "params": {"damage": 1}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 20}}, {"key": "battle.you_died", "params": {"level": 1}}, {"key": "battle.item_lost", "params": {"item": "wooden_sword"}}], "result": "death", "dealt": 3, "taken": 53, "bitten": 0, "caught": 0, "best_hit": 1, "crits_done": true, "hits": [0.15, 0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 223, "boss_hp": 194, "dealt": 3, "taken": 53, "hp": 100, "xp": 0, "gold": 0, "items": 0, "level": null, "death": {"level_before": 2, "level": 1, "gold_lost": 30}}, "took": {"xp": 152, "gold": 30, "items": [{"item": "wooden_sword", "durability": 100, "worn": 0}]}}');
INSERT INTO "battles" VALUES(1,'2026-03-17','done','2026-03-20T12:00:00','{"difficulty": "normal", "phase": null, "planned": 7, "turns": 2, "budget": 2, "attacks": [{"title": "Fence 2", "weight": 2, "share": 0.2857142857142857, "quest_id": 22, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.42857142857142855, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Water the plants"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence 2", "damage": 17}}, {"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 26}}, {"key": "battle.streak", "params": {"days": 1}}], "result": "normal", "dealt": 4, "taken": 43, "bitten": 0, "caught": 0, "best_hit": 2, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 210, "dealt": 4, "taken": 43, "hp": 57, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 43}}');
INSERT INTO "battles" VALUES(1,'2026-03-19','done','2026-03-20T12:00:00','{"difficulty": "normal", "phase": null, "planned": 7, "turns": 2, "budget": 3, "attacks": [{"title": "Fence 2", "weight": 2, "share": 0.2857142857142857, "quest_id": 22, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.42857142857142855, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Water the plants", "Drink water"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence 2", "damage": 17}}, {"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 26}}, {"key": "battle.streak", "params": {"days": 2}}], "result": "normal", "dealt": 6, "taken": 43, "bitten": 0, "caught": 0, "best_hit": 3, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 204, "dealt": 6, "taken": 43, "hp": 14, "xp": 0, "gold": 0, "items": 0, "level": null, "death": null}, "took": {"hp": 43}}');
INSERT INTO "battles" VALUES(1,'2026-03-20','done','2026-03-21T12:00:00','{"difficulty": "normal", "phase": null, "planned": 9, "turns": 2, "budget": 4, "attacks": [{"title": "Fence 2", "weight": 2, "share": 0.2222222222222222, "quest_id": 22, "streak": 0}, {"title": "Garden", "weight": 3, "share": 0.3333333333333333, "quest_id": 13, "streak": 0}], "done": ["Brush teeth", "Workout"], "crits": [], "streak": {"done": 2, "needed": 2, "met": true, "percent": 35}}','{"attack_i": 2, "turn_i": 2, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Fence 2", "damage": 13}}, {"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "sock_hydra", "quest": "Garden", "damage": 20}}, {"key": "battle.you_died", "params": {"level": 1}}, {"key": "battle.item_lost", "params": {"item": "wooden_sword"}}], "result": "death", "dealt": 6, "taken": 33, "bitten": 0, "caught": 0, "best_hit": 3, "crits_done": true, "hits": [0.15, 0.15], "catch": 0, "hint": null, "report": {"boss": "sock_hydra", "defeated": false, "lucky": false, "boss_hp_max": 214, "boss_hp": 198, "dealt": 6, "taken": 33, "hp": 100, "xp": 0, "gold": 0, "items": 0, "level": null, "death": {"level_before": 2, "level": 1, "gold_lost": 50}}, "took": {"xp": 175, "gold": 50, "streak": 2, "items": [{"item": "wooden_sword", "durability": 100, "worn": 1}]}, "given": true}');
CREATE TABLE bosses (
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
INSERT INTO "bosses" VALUES(1,1,'dish_kraken',1.05,214,165,'2026-03-03','2026-03-09','fled',NULL,NULL);
INSERT INTO "bosses" VALUES(2,1,'sock_hydra',1.0,223,194,'2026-03-10','2026-03-16','fled',NULL,NULL);
INSERT INTO "bosses" VALUES(3,1,'sock_hydra',1.0,214,198,'2026-03-17','2026-03-24','active',NULL,NULL);
CREATE TABLE calendar (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    key     TEXT NOT NULL,
    day     TEXT NOT NULL,                   -- game day it started
    until   TEXT,                            -- last game day it runs, empty = that day only
    data    TEXT NOT NULL DEFAULT '{}'       -- JSON: gift taken, goods bought, resolution broken/result
);
CREATE TABLE catch_ups (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    until    TEXT,
    PRIMARY KEY (quest_id, day)
);
CREATE TABLE checklist (
    id        INTEGER PRIMARY KEY,
    quest_id  INTEGER NOT NULL REFERENCES quests(id),
    text      TEXT NOT NULL,
    position  INTEGER NOT NULL DEFAULT 0,
    done_day  TEXT
);
INSERT INTO "checklist" VALUES(1,1,'Top',0,'2026-03-22');
INSERT INTO "checklist" VALUES(2,1,'Bottom',1,'2026-03-22');
INSERT INTO "checklist" VALUES(3,10,'Boards',0,NULL);
INSERT INTO "checklist" VALUES(4,10,'Screws',1,NULL);
CREATE TABLE completions (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    bonus_xp   INTEGER NOT NULL DEFAULT 0,   -- streak bonus given, so unchecking takes back exactly that
    bonus_gold INTEGER NOT NULL DEFAULT 0,
    caught_up  INTEGER NOT NULL DEFAULT 0,   -- 1 = made up for a missed date (game.catch_up_of): no date of its own
    PRIMARY KEY (quest_id, day)
);
INSERT INTO "completions" VALUES(1,'2026-03-02',0,0,0);
INSERT INTO "completions" VALUES(2,'2026-03-02',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-03',0,0,0);
INSERT INTO "completions" VALUES(3,'2026-03-03',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-04',1,0,0);
INSERT INTO "completions" VALUES(2,'2026-03-04',2,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-05',2,1,0);
INSERT INTO "completions" VALUES(3,'2026-03-05',0,0,0);
INSERT INTO "completions" VALUES(13,'2026-03-05',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-06',2,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-07',2,1,0);
INSERT INTO "completions" VALUES(3,'2026-03-07',1,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-08',3,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-09',4,1,0);
INSERT INTO "completions" VALUES(2,'2026-03-09',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-10',4,2,0);
INSERT INTO "completions" VALUES(3,'2026-03-10',2,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-11',4,2,0);
INSERT INTO "completions" VALUES(1,'2026-03-12',5,2,0);
INSERT INTO "completions" VALUES(3,'2026-03-12',2,1,0);
INSERT INTO "completions" VALUES(16,'2026-03-12',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-13',5,2,0);
INSERT INTO "completions" VALUES(2,'2026-03-13',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-14',0,0,0);
INSERT INTO "completions" VALUES(3,'2026-03-14',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-15',5,2,0);
INSERT INTO "completions" VALUES(1,'2026-03-16',5,2,0);
INSERT INTO "completions" VALUES(1,'2026-03-17',5,2,0);
INSERT INTO "completions" VALUES(3,'2026-03-17',2,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-18',5,2,0);
INSERT INTO "completions" VALUES(2,'2026-03-18',0,0,0);
INSERT INTO "completions" VALUES(1,'2026-03-19',5,2,0);
INSERT INTO "completions" VALUES(3,'2026-03-19',3,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-20',5,2,0);
INSERT INTO "completions" VALUES(2,'2026-03-20',2,1,0);
INSERT INTO "completions" VALUES(1,'2026-03-21',5,2,0);
INSERT INTO "completions" VALUES(1,'2026-03-22',5,2,0);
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
INSERT INTO "days" VALUES(1,'2026-03-02',10.0,4.0,0,16);
INSERT INTO "days" VALUES(1,'2026-03-03',7.0,2.0,0,28);
INSERT INTO "days" VALUES(1,'2026-03-04',9.0,4.0,0,53);
INSERT INTO "days" VALUES(1,'2026-03-05',7.0,5.0,0,66);
INSERT INTO "days" VALUES(1,'2026-03-06',10.0,1.0,0,75);
INSERT INTO "days" VALUES(1,'2026-03-07',7.0,2.0,0,104);
INSERT INTO "days" VALUES(1,'2026-03-08',6.0,1.0,0,109);
INSERT INTO "days" VALUES(1,'2026-03-09',9.0,4.0,0,130);
INSERT INTO "days" VALUES(1,'2026-03-10',8.0,2.0,0,84);
INSERT INTO "days" VALUES(1,'2026-03-11',9.0,1.0,0,90);
INSERT INTO "days" VALUES(1,'2026-03-12',7.0,4.0,0,117);
INSERT INTO "days" VALUES(1,'2026-03-13',9.0,4.0,0,84);
INSERT INTO "days" VALUES(1,'2026-03-14',0.0,0.0,1,24);
INSERT INTO "days" VALUES(1,'2026-03-15',6.0,1.0,0,34);
INSERT INTO "days" VALUES(1,'2026-03-16',9.0,1.0,0,48);
INSERT INTO "days" VALUES(1,'2026-03-17',7.0,2.0,0,59);
INSERT INTO "days" VALUES(1,'2026-03-18',0.0,0.0,1,51);
INSERT INTO "days" VALUES(1,'2026-03-19',7.0,2.0,0,70);
INSERT INTO "days" VALUES(1,'2026-03-20',9.0,4.0,0,89);
INSERT INTO "days" VALUES(1,'2026-03-21',0.0,0.0,1,99);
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
INSERT INTO "discoveries" VALUES(1,'boss','dish_kraken','2026-03-03');
INSERT INTO "discoveries" VALUES(1,'item','wind_boots','2026-03-07');
INSERT INTO "discoveries" VALUES(1,'boss','sock_hydra','2026-03-10');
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
INSERT INTO "encounters" VALUES(1,1,'trader','2026-03-21',1,'open',NULL,NULL,'{"skin": 4, "offers": {"healing_potion": [20, 3], "joker": [180, 1], "spring_herbs": [35, 1]}}');
CREATE TABLE events (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    time    TEXT NOT NULL,
    key     TEXT NOT NULL,
    params  TEXT NOT NULL DEFAULT '{}'       -- JSON
);
INSERT INTO "events" VALUES(1,1,'2026-03-02T09:00','event.welcome','{}');
INSERT INTO "events" VALUES(2,1,'2026-03-04T10:00','event.level_up','{"level": 2}');
INSERT INTO "events" VALUES(3,1,'2026-03-04T10:00','event.found','{"item": "healing_potion"}');
INSERT INTO "events" VALUES(4,1,'2026-03-05T10:00','event.battle_over','{"day": "2026-03-03", "result": "normal"}');
INSERT INTO "events" VALUES(5,1,'2026-03-05T10:00','event.auto_battle','{"day": "2026-03-03"}');
INSERT INTO "events" VALUES(6,1,'2026-03-06T10:00','event.battle_over','{"day": "2026-03-04", "result": "normal"}');
INSERT INTO "events" VALUES(7,1,'2026-03-06T10:00','event.auto_battle','{"day": "2026-03-04"}');
INSERT INTO "events" VALUES(8,1,'2026-03-07T10:00','event.found','{"item": "wooden_sword"}');
INSERT INTO "events" VALUES(9,1,'2026-03-07T10:00','event.battle_over','{"day": "2026-03-05", "result": "normal"}');
INSERT INTO "events" VALUES(10,1,'2026-03-07T10:00','event.auto_battle','{"day": "2026-03-05"}');
INSERT INTO "events" VALUES(11,1,'2026-03-07T10:00','event.level_up','{"level": 3}');
INSERT INTO "events" VALUES(12,1,'2026-03-07T10:00','event.found','{"item": "wind_boots"}');
INSERT INTO "events" VALUES(13,1,'2026-03-08T10:00','event.streak_broken','{"days": 3, "day": "2026-03-06"}');
INSERT INTO "events" VALUES(14,1,'2026-03-08T10:00','event.battle_over','{"day": "2026-03-06", "result": "normal"}');
INSERT INTO "events" VALUES(15,1,'2026-03-08T10:00','event.auto_battle','{"day": "2026-03-06"}');
INSERT INTO "events" VALUES(16,1,'2026-03-09T10:00','event.achievement','{"badge": "close_call", "step": 1}');
INSERT INTO "events" VALUES(17,1,'2026-03-09T10:00','event.battle_over','{"day": "2026-03-07", "result": "normal"}');
INSERT INTO "events" VALUES(18,1,'2026-03-09T10:00','event.auto_battle','{"day": "2026-03-07"}');
INSERT INTO "events" VALUES(19,1,'2026-03-10T10:00','event.broken','{"item": "leather_vest"}');
INSERT INTO "events" VALUES(20,1,'2026-03-10T10:00','event.died','{"gold": 65, "day": "2026-03-08"}');
INSERT INTO "events" VALUES(21,1,'2026-03-10T10:00','event.battle_over','{"day": "2026-03-08", "result": "death"}');
INSERT INTO "events" VALUES(22,1,'2026-03-10T10:00','event.auto_battle','{"day": "2026-03-08"}');
INSERT INTO "events" VALUES(23,1,'2026-03-11T10:00','event.battle_over','{"day": "2026-03-09", "result": "normal"}');
INSERT INTO "events" VALUES(24,1,'2026-03-11T10:00','event.auto_battle','{"day": "2026-03-09"}');
INSERT INTO "events" VALUES(25,1,'2026-03-12T10:00','event.boss_fled','{"boss": "dish_kraken"}');
INSERT INTO "events" VALUES(26,1,'2026-03-12T10:00','event.battle_over','{"day": "2026-03-10", "result": "normal"}');
INSERT INTO "events" VALUES(27,1,'2026-03-12T10:00','event.auto_battle','{"day": "2026-03-10"}');
INSERT INTO "events" VALUES(28,1,'2026-03-12T10:00','event.project_done','{"id": 14, "title": "Fence", "xp": 10, "gold": 4}');
INSERT INTO "events" VALUES(29,1,'2026-03-13T10:00','event.achievement','{"badge": "first_project", "step": 1}');
INSERT INTO "events" VALUES(30,1,'2026-03-13T10:00','event.died','{"gold": 59, "day": "2026-03-11"}');
INSERT INTO "events" VALUES(31,1,'2026-03-13T10:00','event.battle_over','{"day": "2026-03-11", "result": "death"}');
INSERT INTO "events" VALUES(32,1,'2026-03-13T10:00','event.auto_battle','{"day": "2026-03-11"}');
INSERT INTO "events" VALUES(33,1,'2026-03-14T10:00','event.battle_over','{"day": "2026-03-12", "result": "normal"}');
INSERT INTO "events" VALUES(34,1,'2026-03-14T10:00','event.auto_battle','{"day": "2026-03-12"}');
INSERT INTO "events" VALUES(35,1,'2026-03-14T10:00','event.reward_bought','{"title": "Cinema", "price": 60}');
INSERT INTO "events" VALUES(36,1,'2026-03-15T10:00','event.achievement','{"badge": "rewarded", "step": 1}');
INSERT INTO "events" VALUES(37,1,'2026-03-15T10:00','event.battle_over','{"day": "2026-03-13", "result": "normal"}');
INSERT INTO "events" VALUES(38,1,'2026-03-15T10:00','event.auto_battle','{"day": "2026-03-13"}');
INSERT INTO "events" VALUES(39,1,'2026-03-16T10:00','event.level_up','{"level": 2}');
INSERT INTO "events" VALUES(40,1,'2026-03-17T10:00','event.streak_broken','{"days": 2, "day": "2026-03-15"}');
INSERT INTO "events" VALUES(41,1,'2026-03-17T10:00','event.battle_over','{"day": "2026-03-15", "result": "normal"}');
INSERT INTO "events" VALUES(42,1,'2026-03-17T10:00','event.auto_battle','{"day": "2026-03-15"}');
INSERT INTO "events" VALUES(43,1,'2026-03-18T10:00','event.died','{"gold": 30, "day": "2026-03-16"}');
INSERT INTO "events" VALUES(44,1,'2026-03-18T10:00','event.battle_over','{"day": "2026-03-16", "result": "death"}');
INSERT INTO "events" VALUES(45,1,'2026-03-18T10:00','event.auto_battle','{"day": "2026-03-16"}');
INSERT INTO "events" VALUES(46,1,'2026-03-19T10:00','event.outage','{"day": "2026-03-18"}');
INSERT INTO "events" VALUES(47,1,'2026-03-19T10:00','event.level_up','{"level": 2}');
INSERT INTO "events" VALUES(48,1,'2026-03-21T10:00','event.boss_fled','{"boss": "sock_hydra"}');
INSERT INTO "events" VALUES(49,1,'2026-03-21T10:00','event.battle_over','{"day": "2026-03-17", "result": "normal"}');
INSERT INTO "events" VALUES(50,1,'2026-03-21T10:00','event.auto_battle','{"day": "2026-03-17"}');
INSERT INTO "events" VALUES(51,1,'2026-03-21T10:00','event.battle_over','{"day": "2026-03-19", "result": "normal"}');
INSERT INTO "events" VALUES(52,1,'2026-03-21T10:00','event.auto_battle','{"day": "2026-03-19"}');
INSERT INTO "events" VALUES(53,1,'2026-03-22T10:00','event.milestone_met','{"title": "Garden", "k": 1, "n": 3}');
INSERT INTO "events" VALUES(54,1,'2026-03-22T10:00','event.died_back','{"gold": 50, "day": "2026-03-20"}');
INSERT INTO "events" VALUES(55,1,'2026-03-22T10:00','event.battle_over','{"day": "2026-03-20", "result": "death"}');
INSERT INTO "events" VALUES(56,1,'2026-03-22T10:00','event.auto_battle','{"day": "2026-03-20"}');
INSERT INTO "events" VALUES(57,1,'2026-03-22T10:00','event.level_up','{"level": 2}');
INSERT INTO "events" VALUES(58,1,'2026-03-22T10:00','event.outage','{"day": "2026-03-21"}');
INSERT INTO "events" VALUES(59,1,'2026-03-22T10:00','event.outage_back','{"xp": 175, "gold": 50}');
INSERT INTO "events" VALUES(60,1,'2026-03-22T10:00','event.outage_streak','{"days": 2}');
INSERT INTO "events" VALUES(61,1,'2026-03-22T10:00','event.outage_item','{"item": "wooden_sword"}');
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
CREATE TABLE idea_labels (
    idea_id  INTEGER NOT NULL REFERENCES ideas(id),
    label_id INTEGER NOT NULL REFERENCES labels(id),
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (idea_id, label_id)
);
INSERT INTO "idea_labels" VALUES(1,1,0);
CREATE TABLE ideas (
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
INSERT INTO "ideas" VALUES(1,1,21,'A gate',2,'Second hand?',NULL,'2026-03-02',NULL,0,NULL);
INSERT INTO "ideas" VALUES(2,1,NULL,'Fix the lamp',2,NULL,NULL,'2026-03-09',NULL,0,NULL);
CREATE TABLE inventory (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL DEFAULT 1,
    item       TEXT NOT NULL,                -- key from ITEMS in items.py
    durability INTEGER NOT NULL DEFAULT 100,
    equipped   INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "inventory" VALUES(2,1,'leather_vest',0,1);
INSERT INTO "inventory" VALUES(3,1,'healing_potion',100,0);
INSERT INTO "inventory" VALUES(4,1,'healing_potion',100,0);
INSERT INTO "inventory" VALUES(6,1,'wind_boots',100,0);
INSERT INTO "inventory" VALUES(7,1,'wooden_sword',100,1);
CREATE TABLE labels (
    id       INTEGER PRIMARY KEY,
    user_id  INTEGER NOT NULL,
    name     TEXT NOT NULL,
    color    INTEGER NOT NULL,
    position INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "labels" VALUES(1,1,'Outside',3,1);
CREATE TABLE moods (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    level   INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE outages (
    id    INTEGER PRIMARY KEY,
    start INTEGER NOT NULL,
    end   INTEGER NOT NULL
);
INSERT INTO "outages" VALUES(1,1773828000,1773914400);
CREATE TABLE pauses (
    user_id INTEGER NOT NULL,
    day     TEXT NOT NULL,
    spontaneous INTEGER NOT NULL DEFAULT 0,   -- 1 = set on the day itself, uses the quota (game/day.py)
    outage  INTEGER NOT NULL DEFAULT 0,       -- 1 = the server was off that day, 2 = marked by the admin (game/outage.py)
    PRIMARY KEY (user_id, day)
);
INSERT INTO "pauses" VALUES(1,'2026-03-14',0,0);
INSERT INTO "pauses" VALUES(1,'2026-03-18',0,1);
INSERT INTO "pauses" VALUES(1,'2026-03-21',0,2);
CREATE TABLE pet (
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
    game_id       TEXT,                -- random, new for each game (game.game_id); never in a backup file, NULL = not made yet
    trial_day     TEXT,                -- first game day of a new game: no battle that night (game/day.py); never in a backup file
    outage_news   TEXT                 -- JSON: outage days the page hasn't told about yet (game.outage_news); never in a backup file
);
INSERT INTO "player" VALUES(1,2,110,113,100,2,3,3,'2026-03-21','2026-03-18',0,0,NULL,'077e0a3df245005d','2026-03-02','{"days": ["2026-03-18", "2026-03-21"], "marked": true, "back": {"xp": 175, "gold": 50, "streak": 2, "levels": 1, "items": ["wooden_sword"]}}');
CREATE TABLE project_checks (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    goal     INTEGER NOT NULL,
    missing  INTEGER NOT NULL,
    PRIMARY KEY (quest_id, day)
);
INSERT INTO "project_checks" VALUES(8,'2026-03-21',1,0);
CREATE TABLE quest_labels (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    label_id INTEGER NOT NULL REFERENCES labels(id),
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (quest_id, label_id)
);
INSERT INTO "quest_labels" VALUES(9,1,0);
INSERT INTO "quest_labels" VALUES(10,1,0);
INSERT INTO "quest_labels" VALUES(11,1,0);
INSERT INTO "quest_labels" VALUES(12,1,0);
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
INSERT INTO "quests" VALUES(1,1,'Brush teeth','daily',1,'* * *','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',19,19,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(2,1,'Workout','daily',3,'* * 1,3,5','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',2,2,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(3,1,'Water the plants','daily',1,'* * 2,4,6','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',7,7,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(4,1,'Tax return','todo',3,'* * *',NULL,'2026-03-10','2026-03-07','2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(5,1,'Build the bookshelf','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(6,1,'Drink water','habit',1,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',1,4,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(7,1,'Late snack','habit',1,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',9,9,NULL,1,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(8,1,'Garden','project',3,'* * *',NULL,'2026-04-30',NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,'2026-04-30',0,NULL,0,3,NULL,'**Goal:** herbs by summer',NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,1,NULL,0,1);
INSERT INTO "quests" VALUES(9,1,'Buy soil','todo',1,'* * *',NULL,NULL,'2026-03-05','2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,8,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(10,1,'Build a raised bed','todo',3,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,8,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(11,1,'Sow herbs','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,8,NULL,0,NULL,0,1,NULL,'Basil, chives',NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,'2026-03-06',NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(12,1,'Paint the gnome','todo',1,'* * *',NULL,NULL,NULL,'2026-03-02','2026-03-09','app',0,0,NULL,0,NULL,NULL,NULL,8,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,'2026-03-09',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(13,1,'Garden','daily',3,'* * *','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',0,1,NULL,0,NULL,NULL,NULL,8,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(14,1,'Fence','project',2,'* * *',NULL,'2026-03-20','2026-03-12','2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,'2026-03-20',0,NULL,1,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,'Dry weather','Buy more paint',1,NULL,1,NULL,0,1);
INSERT INTO "quests" VALUES(15,1,'Paint the fence','todo',2,'* * *',NULL,NULL,'2026-03-12','2026-03-02',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,14,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,1,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(16,1,'Fence','daily',2,'* * *','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app',1,1,NULL,0,NULL,NULL,NULL,14,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(17,1,'Fix the lamp','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02','2026-03-10','app',0,0,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,'2026-03-10',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,2,0,NULL);
INSERT INTO "quests" VALUES(18,1,'Shed','project',2,'* * *',NULL,'2026-03-27',NULL,'2026-03-02','2026-03-16','app',0,0,NULL,0,NULL,NULL,NULL,NULL,'2026-03-27',0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,'2026-03-16',NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,1,NULL,1,1);
INSERT INTO "quests" VALUES(19,1,'Sort the tools','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02','2026-03-16','app',0,0,NULL,0,NULL,NULL,NULL,18,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(20,1,'A small pond','todo',2,'* * *',NULL,NULL,NULL,'2026-03-06',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,NULL,0,NULL,0,NULL);
INSERT INTO "quests" VALUES(21,1,'Fence 2','project',2,'* * *',NULL,'2026-04-20',NULL,'2026-03-12',NULL,'app',0,0,NULL,0,NULL,NULL,NULL,NULL,'2026-04-20',0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,14,NULL,NULL,0,NULL,1,NULL,0,1);
INSERT INTO "quests" VALUES(22,1,'Fence 2','daily',2,'* * *','2026-03-13',NULL,NULL,'2026-03-12',NULL,'app',0,1,NULL,0,NULL,NULL,NULL,21,NULL,0,NULL,0,1,NULL,NULL,NULL,NULL,0,NULL,0,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,0,16,0,NULL,0,NULL);
CREATE TABLE queued_taps (
    user_id INTEGER NOT NULL,
    tap     TEXT NOT NULL,     -- the app's id for the tap
    day     TEXT NOT NULL,     -- the game day it counts for
    PRIMARY KEY (user_id, tap)
);
CREATE TABLE rewards (
    id      INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 1,
    title   TEXT NOT NULL,
    price   INTEGER NOT NULL,
    goal    INTEGER NOT NULL DEFAULT 0   -- 1 = the reward the player saves for (at most one, game.set_goal)
);
INSERT INTO "rewards" VALUES(1,1,'Cinema',60,0);
CREATE TABLE sections (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    project_id INTEGER NOT NULL REFERENCES quests(id),
    name       TEXT NOT NULL,
    position   INTEGER NOT NULL DEFAULT 0,
    folded     INTEGER                           -- 1/0 = as the player left it, empty = open until all its tasks are done
);
INSERT INTO "sections" VALUES(1,1,14,'Front',1,NULL);
INSERT INTO "sections" VALUES(2,1,21,'Front',1,NULL);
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
INSERT INTO "site" VALUES('heartbeat','1773914400');
CREATE TABLE wishes (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    PRIMARY KEY (quest_id, day)
);
CREATE INDEX quests_user_kind ON quests (user_id, kind);
CREATE INDEX events_user_key ON events (user_id, key);
CREATE INDEX bosses_user_status ON bosses (user_id, status);
CREATE INDEX encounters_user_key ON encounters (user_id, key);
CREATE INDEX calendar_user_key ON calendar (user_id, key);
CREATE INDEX checklist_quest ON checklist (quest_id);
COMMIT;
