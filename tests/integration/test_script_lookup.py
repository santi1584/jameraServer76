"""Profile real player lookups across separate Lua callback environments."""
import json
import os
from pathlib import Path
import re
import struct
import subprocess

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD, HOST, PORT, STARTUP_TIMEOUT, wait_until_ready


def test_delayed_player_lookup_leaves_no_global_item_entry(server_control, connect, tmp_path, measurements):
    script = Path(__file__).parent / "fixtures" / "delayed-player.lua"
    overlay = tmp_path / "profile.json"
    overlay.write_text(json.dumps({"services": {"otserv": {
        "volumes": [f"{script.resolve()}:/app/data/talkactions/scripts/status.lua:ro"],
        "environment": {"JAMERA_PROFILE_SCRIPT_UIDS": "1"}}}}))
    start = ["up", "-d", "--no-deps", "--no-build", "--force-recreate", "otserv"]
    compose, env = server_control._compose, server_control.baseline
    small = os.environ.get("JAMERA_TEST_WORLD") == "small"
    house, tile = (70420, (112, 144, 7)) if small else (4, (32338, 32207, 7))
    backpack = struct.pack("<HHBIHBHB", *tile, 1, 1988, 5, 62009, 0)
    saved_table = False
    try:
        compose("stop", "otserv", env_overrides=env)
        server_control.sql("RENAME TABLE map_store TO lookup_original_map_store")
        saved_table = True
        server_control.sql("CREATE TABLE map_store LIKE lookup_original_map_store")
        server_control.sql(f"INSERT INTO map_store (house_id,data) VALUES ({house},UNHEX('{backpack.hex()}'))")
        subprocess.run([*server_control.command, "-f", str(overlay), *start], check=True,
                       env=dict(os.environ, OTSERV_CONFIG_OVERRIDES=server_control.baseline))
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)

        profile = re.compile(r"\[Script UID profile\] entries=(\d+) empty=(\d+)")

        def sample():
            admin.say('!status"item')
            admin.wait_update("text", lambda event: event[1] == "Registered item 62009 1988")
            prior = len(profile.findall(server_control.logs()))
            admin.say("/closeserver")
            admin.wait_for(lambda frame: frame.contains_string("Server is now closed."), 10)
            admin.say("/openserver")
            admin.wait_for(lambda frame: frame.contains_string("Server is now open."), 10)
            entries = profile.findall(server_control.logs())
            assert len(entries) > prior, "this save did not record a fresh registry profile"
            return tuple(map(int, entries[-1]))

        before = sample()
        identities = set()
        for name in ("Test One", "Test Two", "Test Three") * 2:
            client = connect(name)
            client.initial_state()
            identities.add(client.player_id)
            client.say("!status")
            client.wait_update("text", lambda event: event[1] == "Player lookup " + name)
            client.logout()
            client.wait_closed(10)
        after = sample()
        measurements(f"{len(identities)} unique live players, global entries {before[0]} -> {after[0]}, "
                     f"empty entries {before[1]} -> {after[1]}")
        assert len(identities) == 6
        assert after[0] == before[0], f"registry changed from {before} to {after}"
        assert after[1] == 0, f"{after[1]} empty entries survived after the six clients logged out"
    finally:
        try:
            if saved_table:
                compose("stop", "otserv", env_overrides=env)
                server_control.sql("DROP TABLE IF EXISTS map_store")
                server_control.sql("RENAME TABLE lookup_original_map_store TO map_store")
        finally:
            compose(*start, env_overrides=env)
            wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
