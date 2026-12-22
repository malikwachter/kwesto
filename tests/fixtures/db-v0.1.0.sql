BEGIN TRANSACTION;
CREATE TABLE battles (
    day      TEXT PRIMARY KEY,
    status   TEXT NOT NULL DEFAULT 'open',   -- 'open' or 'done'
    deadline TEXT NOT NULL,                  -- auto battle after this (ISO time)
    plan     TEXT NOT NULL,                  -- JSON: the boss's attacks, your turns
    state    TEXT NOT NULL                   -- JSON: progress of the battle
);
INSERT INTO "battles" VALUES('2026-03-02','done','2026-03-03T12:00:00','{"planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 7}}, {"key": "battle.streak", "params": {"days": 1}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-03','done','2026-03-04T12:00:00','{"planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-04','done','2026-03-05T12:00:00','{"planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 9}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "cloth_shoes", "rarity": "common"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-05','done','2026-03-06T12:00:00','{"planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.streak", "params": {"days": 4}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-06','done','2026-03-07T12:00:00','{"planned": 4, "turns": 1, "budget": 1, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75}], "done": ["Brush teeth"]}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.boss_hits", "params": {"boss": "grumble_ghost", "quest": "Workout", "damage": 50}}, {"key": "battle.streak_broken", "params": {"days": 4}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-07','done','2026-03-08T12:00:00','{"planned": 2, "turns": 1, "budget": 5, "attacks": [], "done": ["Brush teeth", "Water the plants", "Tax return"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 10}}, {"key": "battle.streak", "params": {"days": 1}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-08','done','2026-03-09T12:00:00','{"planned": 1, "turns": 1, "budget": 1, "attacks": [], "done": ["Brush teeth"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-09','done','2026-03-10T12:00:00','{"planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 11}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "healing_potion", "rarity": "common"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-10','done','2026-03-11T12:00:00','{"planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 5}}, {"key": "battle.streak", "params": {"days": 4}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-11','done','2026-03-12T12:00:00','{"planned": 4, "turns": 1, "budget": 1, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75}], "done": ["Brush teeth"]}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Workout", "damage": 48}}, {"key": "battle.streak_broken", "params": {"days": 4}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-12','done','2026-03-13T12:00:00','{"planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 5}}, {"key": "battle.streak", "params": {"days": 1}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-13','done','2026-03-14T12:00:00','{"planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 10}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-15','done','2026-03-16T12:00:00','{"planned": 1, "turns": 1, "budget": 1, "attacks": [], "done": ["Brush teeth"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 2}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "dragon_helmet", "rarity": "epic"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-16','done','2026-03-17T12:00:00','{"planned": 4, "turns": 1, "budget": 1, "attacks": [{"title": "Workout", "weight": 3, "share": 0.75}], "done": ["Brush teeth"]}','{"attack_i": 1, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": true, "log": [{"key": "battle.you_hit", "params": {"damage": 3}}, {"key": "battle.boss_hits", "params": {"boss": "dust_dragon", "quest": "Workout", "damage": 48}}, {"key": "battle.streak_broken", "params": {"days": 3}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-17','done','2026-03-18T12:00:00','{"planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 4}}, {"key": "battle.streak", "params": {"days": 1}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-18','done','2026-03-19T12:00:00','{"planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 9}}, {"key": "battle.streak", "params": {"days": 2}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-19','done','2026-03-20T12:00:00','{"planned": 2, "turns": 1, "budget": 2, "attacks": [], "done": ["Brush teeth", "Water the plants"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 6}}, {"key": "battle.streak", "params": {"days": 3}}, {"key": "msg.found", "params": {"item": "repair_kit", "rarity": "common"}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-20','done','2026-03-21T12:00:00','{"planned": 4, "turns": 1, "budget": 4, "attacks": [], "done": ["Brush teeth", "Workout"]}','{"attack_i": 0, "turn_i": 1, "shield": null, "blocked": 0, "was_hit": false, "log": [{"key": "battle.you_hit", "params": {"damage": 13}}, {"key": "battle.streak", "params": {"days": 4}}, {"key": "battle.good_day", "params": {"hp": 10}}], "result": "normal"}');
INSERT INTO "battles" VALUES('2026-03-21','open','2026-03-22T12:00:00','{"planned": 2, "turns": 1, "budget": 1, "attacks": [{"title": "Water the plants", "weight": 1, "share": 0.5}], "done": ["Brush teeth"]}','{"attack_i": 0, "turn_i": 0, "shield": null, "blocked": 0, "was_hit": false, "log": [], "result": null}');
CREATE TABLE bosses (
    id        INTEGER PRIMARY KEY,
    key       TEXT NOT NULL,                 -- key from BOSSES in items.py
    strength  REAL NOT NULL,
    hp_max    INTEGER NOT NULL,
    hp        INTEGER NOT NULL,
    start_day TEXT NOT NULL,
    end_day   TEXT NOT NULL,
    status    TEXT NOT NULL DEFAULT 'active' -- 'active', 'defeated', 'fled'
);
INSERT INTO "bosses" VALUES(1,'grumble_ghost',1.15,172,134,'2026-03-02','2026-03-08','fled');
INSERT INTO "bosses" VALUES(2,'dust_dragon',1.1,257,221,'2026-03-09','2026-03-15','fled');
INSERT INTO "bosses" VALUES(3,'dust_dragon',1.1,257,222,'2026-03-16','2026-03-22','active');
CREATE TABLE completions (
    quest_id INTEGER NOT NULL REFERENCES quests(id),
    day      TEXT NOT NULL,
    PRIMARY KEY (quest_id, day)
);
INSERT INTO "completions" VALUES(1,'2026-03-02');
INSERT INTO "completions" VALUES(2,'2026-03-02');
INSERT INTO "completions" VALUES(1,'2026-03-03');
INSERT INTO "completions" VALUES(3,'2026-03-03');
INSERT INTO "completions" VALUES(1,'2026-03-04');
INSERT INTO "completions" VALUES(2,'2026-03-04');
INSERT INTO "completions" VALUES(1,'2026-03-05');
INSERT INTO "completions" VALUES(3,'2026-03-05');
INSERT INTO "completions" VALUES(1,'2026-03-06');
INSERT INTO "completions" VALUES(1,'2026-03-07');
INSERT INTO "completions" VALUES(3,'2026-03-07');
INSERT INTO "completions" VALUES(1,'2026-03-08');
INSERT INTO "completions" VALUES(1,'2026-03-09');
INSERT INTO "completions" VALUES(2,'2026-03-09');
INSERT INTO "completions" VALUES(1,'2026-03-10');
INSERT INTO "completions" VALUES(3,'2026-03-10');
INSERT INTO "completions" VALUES(1,'2026-03-11');
INSERT INTO "completions" VALUES(1,'2026-03-12');
INSERT INTO "completions" VALUES(3,'2026-03-12');
INSERT INTO "completions" VALUES(1,'2026-03-13');
INSERT INTO "completions" VALUES(2,'2026-03-13');
INSERT INTO "completions" VALUES(1,'2026-03-14');
INSERT INTO "completions" VALUES(3,'2026-03-14');
INSERT INTO "completions" VALUES(1,'2026-03-15');
INSERT INTO "completions" VALUES(1,'2026-03-16');
INSERT INTO "completions" VALUES(1,'2026-03-17');
INSERT INTO "completions" VALUES(3,'2026-03-17');
INSERT INTO "completions" VALUES(1,'2026-03-18');
INSERT INTO "completions" VALUES(2,'2026-03-18');
INSERT INTO "completions" VALUES(1,'2026-03-19');
INSERT INTO "completions" VALUES(3,'2026-03-19');
INSERT INTO "completions" VALUES(1,'2026-03-20');
INSERT INTO "completions" VALUES(2,'2026-03-20');
INSERT INTO "completions" VALUES(1,'2026-03-21');
INSERT INTO "completions" VALUES(1,'2026-03-22');
CREATE TABLE days (
    day     TEXT PRIMARY KEY,
    planned REAL NOT NULL,   -- sum of the weights that were due that day
    done    REAL NOT NULL,   -- how much of that was completed
    pause   INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "days" VALUES('2026-03-02',4.0,4.0,0);
INSERT INTO "days" VALUES('2026-03-03',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-04',4.0,4.0,0);
INSERT INTO "days" VALUES('2026-03-05',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-06',4.0,1.0,0);
INSERT INTO "days" VALUES('2026-03-07',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-08',1.0,1.0,0);
INSERT INTO "days" VALUES('2026-03-09',4.0,4.0,0);
INSERT INTO "days" VALUES('2026-03-10',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-11',4.0,1.0,0);
INSERT INTO "days" VALUES('2026-03-12',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-13',4.0,4.0,0);
INSERT INTO "days" VALUES('2026-03-14',0.0,0.0,1);
INSERT INTO "days" VALUES('2026-03-15',1.0,1.0,0);
INSERT INTO "days" VALUES('2026-03-16',4.0,1.0,0);
INSERT INTO "days" VALUES('2026-03-17',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-18',4.0,4.0,0);
INSERT INTO "days" VALUES('2026-03-19',2.0,2.0,0);
INSERT INTO "days" VALUES('2026-03-20',4.0,4.0,0);
INSERT INTO "days" VALUES('2026-03-21',2.0,1.0,0);
CREATE TABLE events (
    id     INTEGER PRIMARY KEY,
    time   TEXT NOT NULL,
    key    TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}'        -- JSON
);
INSERT INTO "events" VALUES(1,'2026-03-02T09:00','event.welcome','{}');
INSERT INTO "events" VALUES(2,'2026-03-04T10:00','event.battle_over','{"day": "2026-03-02", "result": "normal"}');
INSERT INTO "events" VALUES(3,'2026-03-04T10:00','event.auto_battle','{"day": "2026-03-02"}');
INSERT INTO "events" VALUES(4,'2026-03-04T10:00','event.level_up','{"level": 2}');
INSERT INTO "events" VALUES(5,'2026-03-04T10:00','event.found','{"item": "dragon_helmet"}');
INSERT INTO "events" VALUES(6,'2026-03-05T10:00','event.battle_over','{"day": "2026-03-03", "result": "normal"}');
INSERT INTO "events" VALUES(7,'2026-03-05T10:00','event.auto_battle','{"day": "2026-03-03"}');
INSERT INTO "events" VALUES(8,'2026-03-06T10:00','event.found','{"item": "cloth_shoes"}');
INSERT INTO "events" VALUES(9,'2026-03-06T10:00','event.battle_over','{"day": "2026-03-04", "result": "normal"}');
INSERT INTO "events" VALUES(10,'2026-03-06T10:00','event.auto_battle','{"day": "2026-03-04"}');
INSERT INTO "events" VALUES(11,'2026-03-07T10:00','event.battle_over','{"day": "2026-03-05", "result": "normal"}');
INSERT INTO "events" VALUES(12,'2026-03-07T10:00','event.auto_battle','{"day": "2026-03-05"}');
INSERT INTO "events" VALUES(13,'2026-03-08T10:00','event.battle_over','{"day": "2026-03-06", "result": "normal"}');
INSERT INTO "events" VALUES(14,'2026-03-08T10:00','event.auto_battle','{"day": "2026-03-06"}');
INSERT INTO "events" VALUES(15,'2026-03-09T10:00','event.battle_over','{"day": "2026-03-07", "result": "normal"}');
INSERT INTO "events" VALUES(16,'2026-03-09T10:00','event.auto_battle','{"day": "2026-03-07"}');
INSERT INTO "events" VALUES(17,'2026-03-10T10:00','event.battle_over','{"day": "2026-03-08", "result": "normal"}');
INSERT INTO "events" VALUES(18,'2026-03-10T10:00','event.auto_battle','{"day": "2026-03-08"}');
INSERT INTO "events" VALUES(19,'2026-03-10T10:00','event.level_up','{"level": 3}');
INSERT INTO "events" VALUES(20,'2026-03-10T10:00','event.found','{"item": "cloth_shoes"}');
INSERT INTO "events" VALUES(21,'2026-12-20T21:39','event.boss_fled','{"boss": "grumble_ghost"}');
INSERT INTO "events" VALUES(22,'2026-03-11T10:00','event.found','{"item": "healing_potion"}');
INSERT INTO "events" VALUES(23,'2026-03-11T10:00','event.battle_over','{"day": "2026-03-09", "result": "normal"}');
INSERT INTO "events" VALUES(24,'2026-03-11T10:00','event.auto_battle','{"day": "2026-03-09"}');
INSERT INTO "events" VALUES(25,'2026-03-12T10:00','event.battle_over','{"day": "2026-03-10", "result": "normal"}');
INSERT INTO "events" VALUES(26,'2026-03-12T10:00','event.auto_battle','{"day": "2026-03-10"}');
INSERT INTO "events" VALUES(27,'2026-03-13T10:00','event.battle_over','{"day": "2026-03-11", "result": "normal"}');
INSERT INTO "events" VALUES(28,'2026-03-13T10:00','event.auto_battle','{"day": "2026-03-11"}');
INSERT INTO "events" VALUES(29,'2026-03-14T10:00','event.battle_over','{"day": "2026-03-12", "result": "normal"}');
INSERT INTO "events" VALUES(30,'2026-03-14T10:00','event.auto_battle','{"day": "2026-03-12"}');
INSERT INTO "events" VALUES(31,'2026-03-14T10:00','event.reward_bought','{"title": "Cinema", "price": 60}');
INSERT INTO "events" VALUES(32,'2026-03-15T10:00','event.battle_over','{"day": "2026-03-13", "result": "normal"}');
INSERT INTO "events" VALUES(33,'2026-03-15T10:00','event.auto_battle','{"day": "2026-03-13"}');
INSERT INTO "events" VALUES(34,'2026-03-17T10:00','event.found','{"item": "dragon_helmet"}');
INSERT INTO "events" VALUES(35,'2026-03-17T10:00','event.battle_over','{"day": "2026-03-15", "result": "normal"}');
INSERT INTO "events" VALUES(36,'2026-03-17T10:00','event.auto_battle','{"day": "2026-03-15"}');
INSERT INTO "events" VALUES(37,'2026-12-20T21:39','event.boss_fled','{"boss": "dust_dragon"}');
INSERT INTO "events" VALUES(38,'2026-03-18T10:00','event.battle_over','{"day": "2026-03-16", "result": "normal"}');
INSERT INTO "events" VALUES(39,'2026-03-18T10:00','event.auto_battle','{"day": "2026-03-16"}');
INSERT INTO "events" VALUES(40,'2026-03-19T10:00','event.battle_over','{"day": "2026-03-17", "result": "normal"}');
INSERT INTO "events" VALUES(41,'2026-03-19T10:00','event.auto_battle','{"day": "2026-03-17"}');
INSERT INTO "events" VALUES(42,'2026-03-20T10:00','event.battle_over','{"day": "2026-03-18", "result": "normal"}');
INSERT INTO "events" VALUES(43,'2026-03-20T10:00','event.auto_battle','{"day": "2026-03-18"}');
INSERT INTO "events" VALUES(44,'2026-03-20T10:00','event.level_up','{"level": 4}');
INSERT INTO "events" VALUES(45,'2026-03-20T10:00','event.found','{"item": "repair_kit"}');
INSERT INTO "events" VALUES(46,'2026-03-21T10:00','event.found','{"item": "repair_kit"}');
INSERT INTO "events" VALUES(47,'2026-03-21T10:00','event.battle_over','{"day": "2026-03-19", "result": "normal"}');
INSERT INTO "events" VALUES(48,'2026-03-21T10:00','event.auto_battle','{"day": "2026-03-19"}');
INSERT INTO "events" VALUES(49,'2026-03-22T10:00','event.battle_over','{"day": "2026-03-20", "result": "normal"}');
INSERT INTO "events" VALUES(50,'2026-03-22T10:00','event.auto_battle','{"day": "2026-03-20"}');
CREATE TABLE inventory (
    id         INTEGER PRIMARY KEY,
    item       TEXT NOT NULL,                -- key from ITEMS in items.py
    durability INTEGER NOT NULL DEFAULT 100,
    equipped   INTEGER NOT NULL DEFAULT 0
);
INSERT INTO "inventory" VALUES(1,'wooden_sword',100,1);
INSERT INTO "inventory" VALUES(2,'leather_vest',27,1);
INSERT INTO "inventory" VALUES(3,'healing_potion',100,0);
INSERT INTO "inventory" VALUES(4,'dragon_helmet',100,0);
INSERT INTO "inventory" VALUES(5,'cloth_shoes',100,0);
INSERT INTO "inventory" VALUES(6,'cloth_shoes',100,0);
INSERT INTO "inventory" VALUES(7,'healing_potion',100,0);
INSERT INTO "inventory" VALUES(8,'dragon_helmet',100,0);
INSERT INTO "inventory" VALUES(9,'repair_kit',100,0);
INSERT INTO "inventory" VALUES(10,'repair_kit',100,0);
CREATE TABLE pauses (day TEXT PRIMARY KEY);
INSERT INTO "pauses" VALUES('2026-03-14');
CREATE TABLE pet (
    id        INTEGER PRIMARY KEY CHECK (id = 1),
    name      TEXT,                          -- empty = the app shows the species name
    species   TEXT NOT NULL,                 -- key from PETS in items.py
    level     INTEGER NOT NULL DEFAULT 1,
    xp        INTEGER NOT NULL DEFAULT 0,
    sad_until TEXT                           -- sad up to and including this game day
);
CREATE TABLE player (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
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
INSERT INTO "player" VALUES(1,4,50,140,100,4,4,4,'2026-03-21',NULL);
CREATE TABLE quests (
    id           INTEGER PRIMARY KEY,
    title        TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('daily', 'todo')),
    weight       INTEGER NOT NULL DEFAULT 2 CHECK (weight BETWEEN 1 AND 3),
    rhythm       TEXT NOT NULL DEFAULT '* * *',     -- dailies only: "day month weekday" like cron (rhythm.py)
    start_day    TEXT,                               -- dailies only: counts (and punishes) from this game day
    due          TEXT,                               -- to-dos only: game day YYYY-MM-DD or empty
    done_day     TEXT,                               -- to-dos only: game day it was completed
    created_day  TEXT NOT NULL,
    deleted_from TEXT,                               -- from this game day on the quest no longer counts
    source       TEXT NOT NULL DEFAULT 'app'         -- 'app' or 'ha'
);
INSERT INTO "quests" VALUES(1,'Brush teeth','daily',1,'* * *','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app');
INSERT INTO "quests" VALUES(2,'Workout','daily',3,'* * 1,3,5','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app');
INSERT INTO "quests" VALUES(3,'Water the plants','daily',1,'* * 2,4,6','2026-03-02',NULL,NULL,'2026-03-02',NULL,'app');
INSERT INTO "quests" VALUES(4,'Tax return','todo',3,'* * *',NULL,'2026-03-10','2026-03-07','2026-03-02',NULL,'app');
INSERT INTO "quests" VALUES(5,'Build the shelf','todo',2,'* * *',NULL,NULL,NULL,'2026-03-02',NULL,'app');
CREATE TABLE rewards (
    id    INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    price INTEGER NOT NULL
);
INSERT INTO "rewards" VALUES(1,'Cinema',60);
COMMIT;
