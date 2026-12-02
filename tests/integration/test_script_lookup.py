"""Profile real player lookups across separate Lua callback environments."""
import json
import os
from pathlib import Path
import re
import subprocess

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD, HOST, PORT, STARTUP_TIMEOUT, wait_until_ready


def test_delayed_player_lookup_leaves_no_global_item_entry(server_control, connect, tmp_path, measurements):
    script = Path(__file__).parent / "fixtures" / "delayed-player.lua"
    overlay = tmp_path / "profile.json"
    overlay.write_text(json.dumps({"services": {"otserv": {
        "volumes": [f"{script.resolve()}:/app/data/talkactions/scripts/status.lua:ro"],
        "environment": {"JAMERA_PROFILE_SCRIPT_UIDS": "1"}}}}))
    start = ["up", "-d", "--no-deps", "--no-build", "--force-recreate", "otserv"]
    try:
        subprocess.run([*server_control.command, "-f", str(overlay), *start], check=True,
                       env=dict(os.environ, OTSERV_CONFIG_OVERRIDES=server_control.baseline))
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)

        def sample():
            admin.say("/closeserver")
            admin.wait_for(lambda frame: frame.contains_string("Server is now closed."), 10)
            admin.say("/openserver")
            admin.wait_for(lambda frame: frame.contains_string("Server is now open."), 10)
            entries = re.findall(r"\[Script UID profile\] entries=(\d+) empty=(\d+)", server_control.logs())
            assert entries, "save did not record the registry profile"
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
        assert after[1] == 0, f"{after[1]} empty entries survived after the six clients logged out"
    finally:
        server_control._compose(*start, env_overrides=server_control.baseline)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
