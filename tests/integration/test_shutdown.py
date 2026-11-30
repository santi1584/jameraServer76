import subprocess
import time

import pytest

from conftest import HOST, PORT, STARTUP_TIMEOUT, wait_until_ready
from test_walk import step_somewhere


@pytest.mark.parametrize("signal", ["TERM", "INT"])
def test_stopping_server_saves_online_player(connect, server_control, measurements, signal):
    player = connect("Shutdown Test")
    _, move = step_somewhere(player)
    position_query = "SELECT posx,posy,posz FROM players WHERE id=9701 AND account_id=7600"
    assert tuple(map(int, server_control.sql(position_query).split())) != tuple(move.to_pos)
    compose = server_control._compose
    environment = server_control.baseline
    cid = compose("ps", "-q", "otserv", env_overrides=environment, capture=True).strip()
    assert cid
    try:
        started = time.monotonic()
        if signal == "TERM":
            compose("stop", "--timeout", "60", "otserv", env_overrides=environment)
        else:
            compose("kill", "-s", "SIGINT", "otserv", env_overrides=environment)
        result = subprocess.run(["docker", "wait", cid], text=True, capture_output=True,
                                timeout=60, check=True)
        elapsed = time.monotonic() - started
        player.wait_closed(5)
        saved = tuple(map(int, server_control.sql(position_query).split()))
        assert saved == tuple(move.to_pos), f"SIG{signal} lost position: expected {move.to_pos}, found {saved}"
        assert result.stdout.strip() == "0", f"SIG{signal} exit: {result.stdout.strip()}"
        marker = "[Shutdown] Received signal " + ("15" if signal == "TERM" else "2")
        _, separator, current_stop = server_control.logs().rpartition(marker)
        assert separator and "[Server Save] Server has been saved" in current_stop
        measurements(f"SIG{signal} save and process exit: {elapsed:.3f} s")
    finally:
        compose("start", "otserv", env_overrides=environment)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    assert connect(player.character).position == move.to_pos
