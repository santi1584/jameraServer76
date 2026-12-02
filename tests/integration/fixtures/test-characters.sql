-- Test-only fixtures for the integration stack (docker/docker-compose.test.yml).
-- Loaded by MariaDB after ot_teste3.sql. Never loaded by the dev stack.
--
-- Account 7600 / password "test" owns four ordinary characters (group 1,
-- access 0), so tests are not exempt from player-only rules such as the idle
-- kick (`getAccessLevel() < 2`), unlike GOD Bruno on account 1.
-- posx/posy/posz = 0 makes the server place them at the temple of town 3.
-- The oncreate_players trigger adds their skill rows.

INSERT INTO `accounts` (`id`, `password`, `email`, `premend`, `blocked`, `deleted`, `warned`, `warnings`) VALUES
(7600, 'test', 'integration-tests@local', 0, 0, 0, 0, 0);

INSERT INTO `players` (`id`, `name`, `account_id`, `group_id`, `sex`, `vocation`, `level`, `health`, `healthmax`, `cap`, `posx`, `posy`, `posz`, `conditions`, `rank_id`, `town_id`) VALUES
(9001, 'Test One',   7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9002, 'Test Two',   7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9003, 'Test Three', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9004, 'Test Four',  7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9101, 'Idle Test 1', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9201, 'Walk Test 1', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9202, 'Walk Test 2', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

-- Ordinary characters on logout-eligible tiles for the reconnect controls.
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9601, 'Takeover Test',  7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
       (9602, 'Reconnect Test', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
       (9603, 'Abandon Test',   7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
       (9604, 'Silent Test',    7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

-- Output latency tests (test_output_latency.py), one character per test.
INSERT INTO `players` (`id`, `name`, `account_id`, `group_id`, `sex`, `vocation`, `level`, `health`, `healthmax`, `cap`, `posx`, `posy`, `posz`, `conditions`, `rank_id`, `town_id`) VALUES
(9301, 'Latency Test 1', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9302, 'Latency Test 2', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9303, 'Latency Test 3', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

-- Save tests (test_save*.py): their own account so test_login's list of
-- account 7600 characters is unchanged.
INSERT INTO `accounts` (`id`, `password`, `email`, `premend`, `blocked`, `deleted`, `warned`, `warnings`) VALUES
(7601, 'test', 'integration-tests@local', 0, 0, 0, 0, 0);

INSERT INTO `players` (`id`, `name`, `account_id`, `group_id`, `sex`, `vocation`, `level`, `health`, `healthmax`, `cap`, `posx`, `posy`, `posz`, `conditions`, `rank_id`, `town_id`) VALUES
(9401, 'Save Test 1', 7601, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9402, 'Save Test 2', 7601, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3),
(9403, 'Save Test 3', 7601, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9760, 'Storage Test', 7601, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9799, 'House Viewer', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

-- Sentinel keys for atomic global-storage saves, confined to the test database.
INSERT INTO global_storage (`key`, `value`) VALUES (760051, 19), (760052, -31);

-- Local-only authentication fixtures, deliberately sharing the same input.
INSERT INTO accounts (id,password,email,premend,blocked,deleted,warned,warnings)
VALUES (7602,'synthetic-argon2-test','',0,0,0,0,0),(7603,'synthetic-argon2-test','',0,0,0,0,0);
INSERT INTO players (id,name,account_id,group_id,sex,vocation,level,health,healthmax,cap,posx,posy,posz,conditions,rank_id,town_id)
VALUES (9781,'Salt Login',7602,1,1,0,1,150,150,400,0,0,0,'',0,3),
       (9782,'Salt Game',7603,1,1,0,1,150,150,400,0,0,0,'',0,3);

-- A dedicated character with a stack of 37 gold coins in the ammo slot.
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9501, 'Wire Test', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);
INSERT INTO player_items (player_id, sid, pid, itemtype, count, attributes)
VALUES (9501, 101, 10, 2148, 37, 0x0f25);

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9701, 'Shutdown Test', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, experience, health, healthmax, mana, manamax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9510, 'Action Test', 7600, 1, 1, 0, 1, 0, 150, 150, 100, 100, 400, 0, 0, 0, '', 0, 3),
       (9512, 'Held Walker', 7600, 1, 1, 0, 1, 0, 150, 150, 100, 100, 400, 0, 0, 0, '', 0, 3),
       (9511, 'Spell Test', 7600, 1, 1, 1, 8, 4200, 150, 150, 100, 100, 400, 0, 0, 0, '', 0, 3);
INSERT INTO player_items (player_id, sid, pid, itemtype, count, attributes)
VALUES (9510, 101, 3, 1988, 1, ''), (9510, 102, 101, 2674, 3, 0x0f03),
       (9512, 101, 3, 1988, 1, '');

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9520, 'Temple Visitor', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
SELECT 9822, 'Topic Visitor', 7601, 1, 1, 0, 1, 150, 150, 400, posx,posy,posz,'',0,3 FROM players WHERE id=9520;
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
SELECT 9823, 'Topic Witness', 7601, 1, 1, 0, 1, 150, 150, 400, posx,posy,posz,'',0,3 FROM players WHERE id=9520;

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, experience, health, healthmax, mana, manamax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9530, 'Rat Hunter', 7600, 1, 1, 1, 26, 232500, 300, 300, 400, 400, 800, 32208, 32100, 7, '', 0, 3);
INSERT INTO player_items (player_id, sid, pid, itemtype, count, attributes)
VALUES (9530, 101, 5, 2189, 1, '');

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, maglevel, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9730, 'Rune Test', 7601, 1, 1, 2, 20, 7, 30, 200, 400, 0, 0, 0, '', 0, 3),
       (9731, 'Rune Witness', 7601, 1, 1, 0, 1, 0, 30, 200, 400, 0, 0, 0, '', 0, 3);

INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, experience, maglevel,
                     health, healthmax, mana, manamax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9732, 'Rune Hunter', 7601, 1, 1, 1, 26, 232500, 20, 300, 300, 400, 400, 800, 0, 0, 0, '', 0, 3);

-- Keep one walkable neighbour occupied during the idle reconnect test.
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9798, 'Idle North Guard', 7600, 1, 1, 0, 1, 150, 150, 400, 0, 0, 0, '', 0, 3);

-- Ordinary characters used only for offline save/condition checks.
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, experience, mana, manamax,
                     health, healthmax, balance, cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9810, 'Condition Owner', 7601, 1, 1, 1, 8, 4200, 100, 100, 150, 150, 100, 400, 0, 0, 0, '', 0, 3),
       (9811, 'Condition Donor', 7601, 1, 1, 1, 8, 4200, 100, 100, 150, 150, 100, 400, 0, 0, 0, '', 0, 3);

-- Visitor at the shipped druid teacher's spawn.
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax,
                     cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9540, 'Druid Visitor', 7601, 1, 1, 2, 1, 150, 150, 400, 32445, 32213, 8, '', 0, 3);

-- Visitor next to Seymour at the Rookgaard academy.
INSERT INTO players (id, name, account_id, group_id, sex, vocation, level, health, healthmax,
                     cap, posx, posy, posz, conditions, rank_id, town_id)
VALUES (9824, 'School Visitor', 7601, 1, 1, 0, 5, 150, 150, 400, 32104, 32193, 7, '', 0, 3);
