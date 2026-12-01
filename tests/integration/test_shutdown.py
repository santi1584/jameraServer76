import os
import re
from datetime import datetime, timezone
import subprocess
import time

import pytest

from conftest import HOST, PORT, STARTUP_TIMEOUT, wait_until_ready
from test_walk import step_somewhere


def lifecycle_time(logs, level, message, previous=0):
    timestamp = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)"
    pattern = rf"(?:^|\|\s*){timestamp} \[{level}\] {re.escape(message)}"
    matches = list(re.finditer(pattern, logs, flags=re.MULTILINE))
    assert len(matches) == previous + 1, f"expected one new timestamped {level} line for {message!r}"
    event = matches[-1]
    stamp = datetime.strptime(event.group(1), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return stamp, event.start()


@pytest.mark.parametrize("signal", ["TERM", "INT"])
def test_stopping_server_saves_online_player(connect, server_control, measurements, signal):
    compose = server_control._compose
    environment = server_control.baseline
    custom_rent = os.environ.get("JAMERA_TEST_WORLD") == "small"
    # Quentin respawns at (32370,32241,7) and can legally displace a login
    # at the temple. Use vacant marble tiles for the exact restart assertion.
    start = (128, 128, 7) if custom_rent else (32369, 32232, 7)
    compose("stop", "otserv", env_overrides=environment)
    server_control.sql(f"""
        UPDATE players SET posx={start[0]},posy={start[1]},posz={start[2]}
        WHERE id=9701 AND account_id=7600
    """)
    if custom_rent:
        # The shipped XML has zero rent. The small test world also exercises
        # an unpaid custom house that would be evicted by an ordinary rent pass.
        server_control.sql("""
            REPLACE INTO houses (id,owner,paid,warnings,lastwarning) VALUES (70420,9701,0,7,0);
            UPDATE players SET balance=0 WHERE id=9701 AND account_id=7600;
        """)
    compose("start", "otserv", env_overrides=environment)
    wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    player = connect("Shutdown Test")
    assert tuple(player.position) == start
    _, move = step_somewhere(player)
    position_query = "SELECT posx,posy,posz FROM players WHERE id=9701 AND account_id=7600"
    assert tuple(map(int, server_control.sql(position_query).split())) != tuple(move.to_pos)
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
        if custom_rent:
            amount = server_control.sql("SELECT owner,warnings,paid FROM houses WHERE id=70420")
            assert amount.split() == ["9701", "7", "0"], "OS shutdown ran a new rent/eviction cycle"

        marker = "[Shutdown] Received signal " + ("15" if signal == "TERM" else "2")
        logs = server_control.logs().rsplit(":: Starting Server...", 1)[-1]
        _, separator, current_stop = logs.rpartition(marker)
        assert separator and "[Server Save] Server has been saved" in current_stop
        moments = [
            lifecycle_time(logs, "INFO", ":: Tibia World RPG OldSchool Server Running..."),
            lifecycle_time(logs, "INFO", marker),
            lifecycle_time(logs, "INFO", "[Server Save] Server has been saved in"),
            lifecycle_time(logs, "INFO", "Shutting down server..."),
            lifecycle_time(logs, "INFO", "[Shutdown] Network stopped [done]"),
        ]
        times, offsets = zip(*moments)
        assert list(times) == sorted(times)
        assert list(offsets) == sorted(offsets)
        measurements(f"SIG{signal} save and process exit: {elapsed:.3f} s")
    finally:
        compose("start", "otserv", env_overrides=environment)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    assert connect(player.character).position == move.to_pos


def test_shutdown_reports_rejected_house_save(server_control):
    """A stopped process must tell the operator if storage rejected the save."""
    compose = server_control._compose
    environment = server_control.baseline
    cid = compose("ps", "-q", "otserv", env_overrides=environment, capture=True).strip()
    message = "[Server Save] Failed to save houses"
    previous_errors = server_control.logs().count("[ERROR] " + message)
    server_control.sql("INSERT INTO houses (id,owner,paid) VALUES (970001,0,17)")
    try:
        server_control.sql("""
            CREATE TRIGGER reject_test_house_delete BEFORE DELETE ON houses
            FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='injected test house failure'
        """)
        try:
            compose("stop", "--timeout", "60", "otserv", env_overrides=environment)
            result = subprocess.run(["docker", "wait", cid], text=True, capture_output=True,
                                    timeout=60, check=True)
            assert result.stdout.strip() == "1"
            assert server_control.sql("SELECT paid FROM houses WHERE id=970001") == "17"
            logs = server_control.logs()
            assert "[Server Save] Failed to save houses" in logs
            lifecycle_time(logs, "ERROR", message, previous_errors)
        finally:
            server_control.sql("DROP TRIGGER reject_test_house_delete")
    finally:
        server_control.sql("DELETE FROM houses WHERE id=970001")
        compose("start", "otserv", env_overrides=environment)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)


def test_shutdown_reports_rejected_player_save(connect, server_control):
    compose = server_control._compose
    environment = server_control.baseline
    message = "Error while saving player: Shutdown Test"
    previous_errors = server_control.logs().count("[ERROR] " + message)
    player = connect("Shutdown Test")
    previous = server_control.sql("SELECT posx,posy,posz FROM players WHERE id=9701")
    step_somewhere(player)
    assert tuple(map(int, previous.split())) != tuple(player.position)
    cid = compose("ps", "-q", "otserv", env_overrides=environment, capture=True).strip()
    server_control.sql("""DELIMITER //
CREATE TRIGGER reject_shutdown_move BEFORE UPDATE ON players FOR EACH ROW
IF OLD.id=9701 AND (OLD.posx<>NEW.posx OR OLD.posy<>NEW.posy OR OLD.posz<>NEW.posz)
THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='refused shutdown move'; END IF//
DELIMITER ;""")
    try:
        compose("stop", "--timeout", "60", "otserv", env_overrides=environment)
        result = subprocess.run(["docker", "wait", cid], text=True, capture_output=True, timeout=60, check=True)
        assert result.stdout.strip() == "1"
        assert server_control.sql("SELECT posx,posy,posz FROM players WHERE id=9701") == previous
        logs = server_control.logs()
        lifecycle_time(logs, "ERROR", message, previous_errors)
        assert "[Server Save] Server has been saved in" not in logs.rsplit(":: Starting Server...", 1)[-1]
    finally:
        server_control.sql("DROP TRIGGER reject_shutdown_move")
        compose("start", "otserv", env_overrides=environment)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
