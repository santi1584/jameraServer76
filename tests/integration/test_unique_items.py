"""A duplicate map UID must never unregister the item that owns it."""
import json
import os
from pathlib import Path
import struct
import subprocess

from conftest import HOST, PORT, STARTUP_TIMEOUT, wait_until_ready


def test_releasing_duplicate_preserves_registered_item(server_control, connect, tmp_path):
    small = os.environ.get("JAMERA_TEST_WORLD") == "small"
    house, tile = (70420, (112, 144, 7)) if small else (4, (32338, 32207, 7))
    # A backpack owns 62001. A platinum coin claims the same UID. The last
    # stack has its own UID and checks that taking just one coin keeps it live.
    blob = (struct.pack("<HHBI", *tile, 3)
            + struct.pack("<HBHB", 1988, 5, 62001, 0)
            + struct.pack("<HBHBBB", 2152, 5, 62001, 15, 1, 0)
            + struct.pack("<HBHBBB", 2148, 5, 62002, 15, 3, 0))
    probe = Path(__file__).parent / "fixtures" / "unique-items.lua"
    overlay = tmp_path / "uid-compose.json"
    overlay.write_text(json.dumps({"services": {"otserv": {"volumes": [
        f"{probe.resolve()}:/app/data/talkactions/scripts/status.lua:ro"]}}}))
    compose, env = server_control._compose, server_control.baseline
    sql = server_control.sql
    compose("stop", "otserv", env_overrides=env)
    sql("RENAME TABLE map_store TO uid_original_map_store")
    try:
        sql("CREATE TABLE map_store LIKE uid_original_map_store")
        sql(f"INSERT INTO map_store (house_id,data) VALUES ({house},UNHEX('{blob.hex()}'))")
        subprocess.run([*server_control.command, "-f", str(overlay), "up", "-d", "--no-deps",
                        "--no-build", "--force-recreate", "otserv"], check=True,
                       env=dict(os.environ, OTSERV_CONFIG_OVERRIDES=env))
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
        client = connect("Test Two")
        client.initial_state()

        def run(action):
            client.say('!status"' + action)
            return client.wait_update("text", lambda event: event[1].startswith("UID probe "))[1]

        assert run("count") == "UID probe 3"
        assert run("take one") == "UID probe 0"
        remaining = run("count")
        assert run("lookup") == "UID probe 1"
        assert run("duplicate") == "UID probe 0"
        owner = run("lookup")
        assert (remaining, owner) == ("UID probe 2", "UID probe 1")
        assert run("original") == "UID probe 0"
        assert run("lookup") == "UID probe 0"
        client.logout()
        client.wait_closed(10)
    finally:
        compose("stop", "otserv", env_overrides=env)
        sql("DROP TABLE IF EXISTS map_store")
        sql("RENAME TABLE uid_original_map_store TO map_store")
        compose("up", "-d", "--no-deps", "--no-build", "--force-recreate", "otserv",
                env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
