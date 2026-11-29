"""Queued steps (#13).

A move that arrives while the previous step is still running is queued by
`Game::playerMove` as a scheduler task due when that step ends. These tests
check that stop-walk (0x69) cancels such a queued step, and that the queued
step fires when the step ends rather than being rounded up to the
scheduler's 50 ms minimum.
"""

import random
import statistics
import time

from tibia76 import STEP_REFUSED_TEXTS, Direction, StepRefused, find_self_move
from test_walk import step_somewhere


def opposite(direction: Direction) -> Direction:
    return Direction((direction + 2) % 4)


def test_stop_walk_cancels_queued_step(connect):
    conn = connect("Walk Test 1")
    start = conn.position
    direction, first = step_somewhere(conn)
    one_tile = start.moved(direction)
    assert first.to_pos == one_tile

    # The step back to `start` arrives while the first step is still running
    # (a level 1 character needs at least ~450 ms per orthogonal step), so the
    # server queues it. Stop-walk follows before the queued step is due.
    conn.move(opposite(direction))
    time.sleep(0.05)
    stop_sent = conn.stop_walk()
    assert stop_sent - first.received_at < 0.25, "test too slow: the queued step may already have run"

    # Wait well past any step duration: the queued step must not run. If it
    # runs while a creature stands on `start` (the NPC Quentin walks around
    # the temple) the server refuses it instead of moving us, which still
    # means it ran.
    frames = conn.drain(quiet_for=3.0, timeout=3.0)
    late = [f for f in frames if find_self_move(f.payload, one_tile)]
    assert not late, f"queued step ran after stop-walk: {len(late)} move(s) away from {tuple(one_tile)}"
    refused = [f for f in frames if any(f.contains_string(t) for t in STEP_REFUSED_TEXTS)]
    assert not refused, "queued step ran after stop-walk (and was refused: the tile was taken)"
    assert conn.position == one_tile

    # The server agrees on where we are: the next step starts from one_tile.
    deadline = time.monotonic() + 30
    while True:
        conn.move(opposite(direction))
        try:
            move = conn.wait_for_step(5.0)
            break
        except StepRefused:  # a creature on `start`; wait for it to move on
            assert time.monotonic() < deadline, f"{tuple(start)} stayed blocked for 30 s"
            time.sleep(0.5)
    assert move.from_pos == one_tile
    assert move.to_pos == start


def walk_back_and_forth(conn, tile_a, direction, steps, move_interval, flush_interval=0.003):
    """Walk between `tile_a` and its neighbour in `direction` until `steps`
    steps are confirmed, sending the next move every `move_interval` seconds
    (a callable returning it) regardless of confirmations, the way a client
    sends moves while a direction key is held.

    Between moves the client sends pings every `flush_interval` seconds. Each
    received packet runs a dispatcher task, and the server only flushes its
    output buffers at the end of a task (#14); without them a confirmation
    can sit in the buffer for up to 100 ms. The pings shorten that wait, but
    the arrival times still carry roughly +-30 ms of noise on a CI runner,
    which is why the assertion uses the median.

    Returns [(received_at, tile the step ended on)] for each confirmed step.
    """
    tile_b = tile_a.moved(direction)
    assert conn.position in (tile_a, tile_b)
    events = []
    now = time.monotonic()
    next_move = now
    next_flush = now + flush_interval
    deadline = now + 3.0 * steps + 15.0
    while len(events) < steps:
        now = time.monotonic()
        assert now < deadline, f"only {len(events)} of {steps} steps confirmed"
        if now >= next_move:
            conn.move(direction if conn.position == tile_a else opposite(direction))
            next_move = max(next_move + move_interval(), now)
        if now >= next_flush:
            conn.ping()
            next_flush = now + flush_interval
        wait = max(0.0005, min(next_move, next_flush) - time.monotonic())
        try:
            frame = conn.recv_frame(wait)
        except TimeoutError:
            continue
        hit = find_self_move(frame.payload, conn.position)
        if hit:
            _, to_pos = hit
            assert to_pos in (tile_a, tile_b), f"walked off the line to {tuple(to_pos)}"
            conn.position = to_pos
            events.append((frame.received_at, to_pos))
    return events


def intervals_by_tile(events):
    """{tile: [seconds spent on it between two steps]}. The step duration
    depends on the ground of the tile the player stands on."""
    out = {}
    for (t0, tile), (t1, _) in zip(events, events[1:]):
        out.setdefault(tile, []).append(t1 - t0)
    return out


def percentile(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))]


def test_held_direction_steps_at_step_duration(connect, capsys):
    """Steps follow each other at the step duration, not up to 50 ms later.

    The step duration is `1000 * groundSpeed / stepSpeed` ms
    (`Creature::getStepDuration`); the client does not know the ground speed,
    so it measures it. Reference: send a move every 3 ms. The last move sent
    before a step ends finds no remaining delay and steps at once, so the
    interval is the step duration plus at most 3 ms, with or without the
    50 ms rounding.

    Test: send a move every 51-57 ms, like a client repeating a held key.
    The last move before each step ends then arrives with a remaining delay
    d spread over [0, ~54) ms. With the 50 ms floor, the queued step runs
    at max(d, 50) instead of d, i.e. 50 - d ms late whenever d < 50: the
    median excess is ~24 ms (measured on CI before the fix: 31.7 ms). With
    the precise task it is ~0 (measured: -2.5 to 0.4 ms). The median is
    asserted; the 90th percentile is only reported, because the arrival
    times carry about +-30 ms of noise that the median cancels and the tail
    does not (see `walk_back_and_forth`). Steps the server refused because
    a creature (the NPC Quentin) stood on the other tile show up as gaps of
    a whole step and are left out.

    Back and forth between two tiles rather than along a line: the spawn
    is at the temple, and two walkable tiles are all this needs.
    """
    conn = connect("Walk Test 2")
    tile_a = conn.position
    direction, _ = step_somewhere(conn)
    conn.drain(quiet_for=1.0, timeout=2.0)

    reference = intervals_by_tile(walk_back_and_forth(conn, tile_a, direction, 25, lambda: 0.003))
    step_duration = {tile: statistics.median(v) for tile, v in reference.items()}
    for tile, duration in step_duration.items():
        assert 0.3 < duration < 3.0, f"implausible step duration {duration * 1000:.0f} ms on {tuple(tile)}"

    rng = random.Random(13)
    held = intervals_by_tile(walk_back_and_forth(conn, tile_a, direction, 41, lambda: rng.uniform(0.051, 0.057)))
    excess_ms = sorted(
        (interval - step_duration[tile]) * 1000
        for tile, intervals in held.items()
        for interval in intervals
        # A refused step shows up as a gap of a whole step or more; the
        # effect under test is at most 50 ms.
        if interval < step_duration[tile] + 0.2
    )
    assert len(excess_ms) >= 30, f"too few clean intervals: {len(excess_ms)}"
    median = statistics.median(excess_ms)
    p90 = percentile(excess_ms, 0.9)

    summary = (
        "step duration "
        + ", ".join(f"{d * 1000:.1f} ms" for d in step_duration.values())
        + f"; held-key excess over {len(excess_ms)} steps: median {median:.1f} ms, p90 {p90:.1f} ms, "
        + f"max {excess_ms[-1]:.1f} ms"
    )
    with capsys.disabled():
        print(f"\n[walk timing] {summary}")
    assert median < 12, summary
