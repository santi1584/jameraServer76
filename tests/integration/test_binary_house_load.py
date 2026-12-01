"""Refuse a blank in-memory house inventory when its persistent table is unreadable."""

import os
import struct
import subprocess
import time

from conftest import HOST, PORT, STARTUP_TIMEOUT, wait_until_ready
from tibia76 import ConnectionClosed, LoginError, Position, WireItem, fetch_character_list


def test_binary_house_read_failure_exits_and_recovers(server_control, connect):
    small = os.environ.get("JAMERA_TEST_WORLD") == "small"
    house, tile, entry = ((70420, Position(112, 144, 7), Position(113, 144, 7)) if small else
                          (4, Position(32338, 32207, 7), Position(32336, 32210, 7)))
    blob = struct.pack("<HHBIHBBB", *tile, 1, 2148, 15, 73, 0)
    compose = server_control._compose
    env = server_control.baseline
    sql = server_control.sql
    position = sql("SELECT posx,posy,posz FROM players WHERE id=9403").split()
    compose("stop", "otserv", env_overrides=env)
    sql("RENAME TABLE map_store TO test_original_map_store")
    try:
        # Keep every original blob in the renamed table throughout this test.
        sql("CREATE TABLE map_store LIKE test_original_map_store")
        sql(f"INSERT INTO map_store (house_id,data) VALUES ({house},UNHEX('{blob.hex()}'))")
        sql(f"UPDATE players SET posx={entry.x},posy={entry.y},posz={entry.z} WHERE id=9403")
        sql("RENAME TABLE map_store TO test_held_map_store")
        try:
            before = server_control.logs()
            compose("start", "otserv", env_overrides=env)
            cid = compose("ps", "-aq", "otserv", env_overrides=env, capture=True).strip()
            deadline = time.monotonic() + STARTUP_TIMEOUT
            while subprocess.check_output(["docker", "inspect", "-f", "{{.State.Running}}", cid],
                                          text=True).strip() == "true":
                assert time.monotonic() < deadline, "server did not stop after the house read failure"
                try:
                    fetch_character_list(HOST, PORT, 7600, "test", timeout=1)
                except (OSError, ConnectionClosed, LoginError, TimeoutError):
                    time.sleep(0.1)
                else:
                    raise AssertionError("world admitted a login with unreadable binary house items")
            assert int(subprocess.check_output(["docker", "wait", cid], text=True)) != 0
            startup = server_control.logs().removeprefix(before)
            assert "Unable to load persisted map items" in startup
            assert "[Server Save]" not in startup
        finally:
            compose("stop", "otserv", env_overrides=env)
            sql("RENAME TABLE test_held_map_store TO map_store")
        assert sql(f"SELECT HEX(data) FROM map_store WHERE house_id={house}") == blob.hex().upper()
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
        viewer = connect("Save Test 3", account=7601)
        assert viewer.initial_state().tiles[tile].count(WireItem(3031, 73)) == 1
        viewer.logout()
        viewer.wait_closed(10)
        compose("stop", "otserv", env_overrides=env)
        sql("DELETE FROM map_store")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    finally:
        compose("stop", "otserv", env_overrides=env)
        sql("DROP TABLE IF EXISTS map_store")
        sql("RENAME TABLE test_original_map_store TO map_store")
        sql(f"UPDATE players SET posx={position[0]},posy={position[1]},posz={position[2]} WHERE id=9403")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
