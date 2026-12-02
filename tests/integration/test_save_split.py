"""Issue #16: the periodic save writes players, global storage and the house
table, but not the items inside houses, when `mapSaveFrequence` > 0; those are
then saved on their own interval, on the daily server save and on shutdown.
With the default `mapSaveFrequence = 0` the periodic save writes the map as
before (checked in test_save_timing)."""

import time

from test_walk import step_somewhere

SERVER_SAVE = "[Server Save] Server has been saved in"
MAP_SAVE_NOTICE = "Notice: Map save ("
MAP_INTERVAL_SAVE = "[Map Save] Map has been saved in"


def wait_for_log(server_control, text, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        logs = server_control.logs()
        if text in logs:
            return logs
        time.sleep(3)
    raise AssertionError(f"{text!r} not in the server log after {timeout}s")


def test_periodic_save_persists_player_but_not_map(connect, server_control):
    with server_control.config({"simpleSaveFrequence": 1, "mapSaveFrequence": 60}):
        conn = connect("Save Test 2", account=7601)
        step_somewhere(conn)
        pos = conn.position
        logs = wait_for_log(server_control, SERVER_SAVE)
        assert MAP_SAVE_NOTICE not in logs, "the periodic save must not write the map"
        assert MAP_INTERVAL_SAVE not in logs
        row = server_control.sql("SELECT posx, posy, posz FROM players WHERE name = 'Save Test 2'")
        assert row.split("\t") == [str(pos.x), str(pos.y), str(pos.z)]


def test_map_interval_saves_map_without_periodic_save(connect, server_control):
    with server_control.config({"simpleSaveFrequence": 0, "mapSaveFrequence": 1}):
        connect("Save Test 3", account=7601)
        logs = wait_for_log(server_control, MAP_INTERVAL_SAVE)
        assert MAP_SAVE_NOTICE in logs
        assert SERVER_SAVE not in logs


def test_periodic_failures_preserve_other_players_and_retry(connect, server_control):
    store = server_control.sql
    refused = "[Server Save] Failed to save players (1)"
    map_failed = "[Map Save] Failed to save map"

    def position(player_id):
        row = store(f"SELECT posx,posy,posz FROM players WHERE id={player_id} AND account_id=7601")
        return tuple(map(int, row.split()))

    with server_control.config({"simpleSaveFrequence": 1, "mapSaveFrequence": 1}):
        first = connect("Save Test 2", account=7601)
        second = connect("Save Test 3", account=7601)
        old_position = position(9402)
        step_somewhere(first)
        step_somewhere(second)
        assert tuple(first.position) != old_position
        store("""DELIMITER //
CREATE TRIGGER reject_periodic_player BEFORE UPDATE ON players FOR EACH ROW
IF OLD.id=9402 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='refused periodic player'; END IF//
DELIMITER ;""")
        try:
            store("RENAME TABLE map_store TO periodic_test_map_store")
            try:
                deadline = time.monotonic() + 150
                while time.monotonic() < deadline:
                    logs = server_control.logs()
                    player_finished = refused in logs or SERVER_SAVE in logs
                    map_finished = map_failed in logs or MAP_INTERVAL_SAVE in logs
                    if player_finished and map_finished:
                        break
                    time.sleep(1)
                else:
                    raise AssertionError("both periodic timers did not report their first result")
                assert position(9402) == old_position
                assert position(9403) == tuple(second.position)
                assert refused in logs, "the periodic save must count the refused player write"
                assert map_failed in logs, "the independent map timer must report the refused write"
                assert SERVER_SAVE not in logs and MAP_INTERVAL_SAVE not in logs
            finally:
                store("RENAME TABLE periodic_test_map_store TO map_store")
        finally:
            store("DROP TRIGGER reject_periodic_player")
        # The next scheduled pass must recover without logging out either actor.
        wait_for_log(server_control, SERVER_SAVE, 100)
        wait_for_log(server_control, MAP_INTERVAL_SAVE, 100)
        assert position(9402) == tuple(first.position)
        assert position(9403) == tuple(second.position)
