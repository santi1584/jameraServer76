"""An idle player is kicked: the server closes the connection (so the client
returns to its login screen) and the character leaves the world."""

import os

from test_walk import step_somewhere
from tibia76 import Direction


def test_idle_player_is_disconnected(connect, server_control):
    # The kick fires at MaxIdleTime * 60000 + 60000 ms: about 60 s here. The
    # client answers pings (they do not reset the idle timer) but sends
    # nothing else.
    with server_control.config({"MaxIdleTime": 0}):
        # A known walkable marble square with no NPC spawn on either map.
        x, y = (128, 128) if os.environ.get("JAMERA_TEST_WORLD") == "small" else (32369, 32232)
        server_control.sql(f"""
            UPDATE players SET posx={x}, posy={y}, posz=7 WHERE id=9101 AND account_id=7600;
            UPDATE players SET posx={x}, posy={y - 1}, posz=7 WHERE id=9798 AND account_id=7600;
        """)
        conn = connect("Idle Test 1")
        assert tuple(conn.position) == (x, y, 7)
        conn.wait_closed(timeout=150)
        assert conn.closed

        # The character left the world, so it can log in again, and the
        # new session is playable.
        again = connect("Idle Test 1")
        blocker = connect("Idle North Guard")
        assert blocker.position == again.position.moved(Direction.NORTH)
        start = again.position
        direction, step = step_somewhere(again)
        assert direction != Direction.NORTH
        assert step.from_pos == start and step.to_pos == start.moved(direction)
