import time

from conftest import TEST_CHARACTERS
from tibia76 import Direction, StepRefused


def step_somewhere(conn, timeout=3.0):
    """Try each direction until one step is confirmed. The spawn tile's
    neighbours depend on the map and on other characters, so the test does
    not assume a particular one is free. A blocked step gets a cancel-walk
    instead of a 0x6D, and a late confirmation still matches because the
    search is anchored on the position we started from."""
    for direction in Direction:
        conn.move(direction)
        try:
            return direction, conn.wait_for_step(timeout)
        except (StepRefused, TimeoutError):
            continue
    raise AssertionError(f"no step from {tuple(conn.position)} was confirmed in any direction")


def test_single_step_moves_player(connect):
    conn = connect(TEST_CHARACTERS[1])
    start = conn.position
    direction, move = step_somewhere(conn)
    assert move.from_pos == start
    assert move.to_pos == start.moved(direction)
    assert conn.position == move.to_pos


def test_step_back_returns_to_start(connect):
    conn = connect(TEST_CHARACTERS[2])
    start = conn.position
    direction, _ = step_somewhere(conn)
    back = Direction((direction + 2) % 4)
    # The NPC Quentin spawns next to the temple (world-spawn.xml, radius 3)
    # and can walk onto `start` while we are away. The server then refuses
    # the step with a cancel-walk; wait for him to move on and try again.
    deadline = time.monotonic() + 30
    while True:
        conn.move(back)
        try:
            move = conn.wait_for_step(5.0)
            break
        except StepRefused:
            assert time.monotonic() < deadline, f"{tuple(start)} stayed blocked for 30 s"
            time.sleep(0.5)
    assert move.to_pos == start
