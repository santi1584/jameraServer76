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
