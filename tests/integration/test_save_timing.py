"""Measures the periodic save (issue #16): how long `Game::saveGameState`
takes, and how much it delays a connected client.

The numbers are printed (not asserted) so they show up in CI logs as
`[MEASURE] ...` lines.
"""

import re
import statistics
import time

from tibia76 import Direction
from test_walk import step_somewhere

SAVE_RE = re.compile(r"\[Server Save\] Server has been saved in (\d+) ms\.")
MAP_RE = re.compile(r"Notice: Map save \((\w+)\) took : ([\d.]+) s")


def report(capsys, message):
    with capsys.disabled():
        print(f"\n[MEASURE] {message}", flush=True)


def test_periodic_save_duration(connect, server_control, capsys):
    # simpleSaveFrequence = 1 schedules the first save about a minute after boot.
    with server_control.config({"simpleSaveFrequence": 1}):
        conn = connect("Save Test 1", account=7601)
        direction, _ = step_somewhere(conn)
        back = Direction((direction + 2) % 4)
        latencies = []  # seconds from step request to its reply
        forward = False
        saves = []
        next_log_check = 0.0
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline and not saves:
            sent = conn.move(direction if forward else back)
            try:
                move = conn.wait_for_self_move(10)
                latencies.append(move.received_at - sent)
                forward = not forward
            except TimeoutError:
                # blocked tile (no reply at all): not a latency sample
                forward = not forward
            time.sleep(0.1)
            if time.monotonic() >= next_log_check:
                saves = SAVE_RE.findall(server_control.logs())
                next_log_check = time.monotonic() + 3
        assert saves, "no '[Server Save]' line within 180 s of boot"
        logs = server_control.logs()

    ms = [int(n) for n in SAVE_RE.findall(logs)]
    maps = MAP_RE.findall(logs)
    report(capsys, f"[Server Save] ms per save: {ms}")
    report(capsys, f"map saves in the log: {[(t, float(s) * 1000) for t, s in maps]} (type, ms)")
    # default mapSaveFrequence = 0: the periodic save still writes the map
    assert maps, "with mapSaveFrequence = 0 the periodic save must write the map"
    report(
        capsys,
        f"step reply latency over {len(latencies)} steps: median {statistics.median(latencies) * 1000:.0f} ms, "
        f"max {max(latencies) * 1000:.0f} ms",
    )
