"""How quickly the server's output reaches the client (issues #14 and #15).

The server collects a player's output in a buffer during a dispatcher task
and sends it from OutputMessagePool::sendAll after the task. These tests
time that path from outside: the time from sending a packet to receiving
the server's reply, on an otherwise idle server.

Each sample is taken after the previous reply plus the step cooldown, so the
server never delays the move itself (Game::playerMove reschedules a step
that arrives before the cooldown is over). What remains is network and
output-buffer latency. The client sets TCP_NODELAY on its own socket.
"""

import statistics
import time

from test_walk import step_somewhere
from tibia76 import ConnectionClosed, Direction, LoginError, find_creature_turn, find_self_move

SAMPLES = 25
# A level 1 character's step takes well under a second on any ground.
STEP_COOLDOWN = 1.0
# Loose enough for a shared CI runner, tight enough that the 10-100 ms
# buffering of #14 cannot pass.
MEDIAN_LIMIT_MS = 10.0
P90_LIMIT_MS = 30.0


def summarize(samples_ms):
    ordered = sorted(samples_ms)
    p90 = ordered[min(len(ordered) - 1, int(round(0.9 * (len(ordered) - 1))))]
    return {
        "median": statistics.median(ordered),
        "p90": p90,
        "min": ordered[0],
        "max": ordered[-1],
    }


def describe(samples_ms):
    s = summarize(samples_ms)
    return "n={} median={:.1f} ms p90={:.1f} ms min={:.1f} ms max={:.1f} ms; samples: {}".format(
        len(samples_ms), s["median"], s["p90"], s["min"], s["max"],
        " ".join("%.1f" % v for v in samples_ms),
    )


def perpendicular(direction):
    """A direction the player is not facing after stepping `direction`."""
    return Direction.EAST if direction in (Direction.NORTH, Direction.SOUTH) else Direction.NORTH


def walk_back_and_forth(conn, samples, on_step):
    """Find a free step from the spawn, then step back and forth along it
    `samples` times, calling on_step(direction) for each step."""
    direction, _ = step_somewhere(conn)
    conn.drain(quiet_for=0.3)
    for i in range(samples):
        time.sleep(STEP_COOLDOWN)
        on_step(direction.opposite if i % 2 == 0 else direction)


def test_step_confirmation_latency(connect, measurements):
    """A single step from standstill is confirmed (our own 0x6D) within a
    few milliseconds, not after the next 100 ms creature tick."""
    conn = connect("Latency Test 1")
    samples = []
    frames_before = len(conn.frames)

    def step(direction):
        sent = conn.move(direction)
        move = conn.wait_for_self_move(5.0)
        samples.append((move.received_at - sent) * 1000.0)

    walk_back_and_forth(conn, SAMPLES, step)

    measurements("step confirmation latency " + describe(samples))
    measurements("frames received per step: %.2f" % ((len(conn.frames) - frames_before) / float(SAMPLES + 1)))
    s = summarize(samples)
    assert s["median"] < MEDIAN_LIMIT_MS, describe(samples)
    assert s["p90"] < P90_LIMIT_MS, describe(samples)


def test_reply_after_back_to_back_packets_latency(connect, measurements):
    """A move and a turn sent back to back are handled by two consecutive
    dispatcher tasks. The second task's output often finds the first write
    still in flight (Connection::send then re-queues it); it must still go
    out promptly, and after the move."""
    conn = connect("Latency Test 2")
    samples = []

    def step_and_turn(direction):
        facing = perpendicular(direction)
        start = len(conn.frames)
        conn.move(direction)
        sent = conn.turn(facing)
        origin = conn.position
        conn.wait_for_self_move(5.0)

        def turn_in(frame):
            return find_creature_turn(frame.payload, conn.player_id, facing) is not None

        if not any(turn_in(f) for f in conn.frames[start:]):
            conn.wait_for(turn_in, 5.0, what="turn to %s" % facing.name)
        frames = conn.frames[start:]
        move_at = next(i for i, f in enumerate(frames) if find_self_move(f.payload, origin))
        turn_at = next(i for i, f in enumerate(frames) if turn_in(f))
        assert turn_at >= move_at, "turn arrived before the move it followed"
        if turn_at == move_at:
            payload = frames[move_at].payload
            move_offset = payload.find(bytes([0x6D]) + origin.pack())
            assert find_creature_turn(payload, conn.player_id, facing) > move_offset, \
                "turn precedes the move inside one frame"
        samples.append((frames[turn_at].received_at - sent) * 1000.0)

    walk_back_and_forth(conn, SAMPLES, step_and_turn)

    measurements("turn-after-move latency " + describe(samples))
    s = summarize(samples)
    assert s["median"] < MEDIAN_LIMIT_MS, describe(samples)
    assert s["p90"] < P90_LIMIT_MS, describe(samples)


def test_session_output_complete_and_in_order(connect):
    """Login, a few steps and logout: every step is confirmed exactly once,
    in order, the server closes the connection on logout, and a new login
    finds the character where the last confirmed step left it."""
    conn = connect("Latency Test 3")
    start = conn.position
    expected = []

    def step(direction):
        before = conn.position
        conn.move(direction)
        conn.wait_for_self_move(5.0)
        expected.append((before, before.moved(direction)))

    walk_back_and_forth(conn, 6, step)

    # Re-read every 0x6D for our creature from all frames, in arrival order.
    seen = []
    cur = start
    for frame in conn.frames:
        offset = 0
        while True:
            hit = find_self_move(frame.payload[offset:], cur)
            if hit is None:
                break
            offset = frame.payload.index(bytes([0x6D]) + cur.pack(), offset) + 1
            seen.append((cur, hit[1]))
            cur = hit[1]
    # step_somewhere's first step is not in `expected`; it starts the chain.
    assert len(seen) == len(expected) + 1, seen
    assert seen[1:] == expected
    final = conn.position
    assert cur == final

    conn.logout()
    conn.keepalive = False
    conn.wait_closed(10.0)

    # The player is saved on logout; retry while the old session winds down.
    deadline = time.monotonic() + 30.0
    while True:
        try:
            again = connect("Latency Test 3")
            break
        except (LoginError, ConnectionClosed, OSError):
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)
    assert again.position == final
