"""An idle player is kicked: the server closes the connection (so the client
returns to its login screen) and the character leaves the world."""

from tibia76 import Direction


def test_idle_player_is_disconnected(connect, server_control):
    # The kick fires at MaxIdleTime * 60000 + 60000 ms: about 60 s here. The
    # client answers pings (they do not reset the idle timer) but sends
    # nothing else.
    with server_control.config({"MaxIdleTime": 0}):
        conn = connect("Idle Test 1")
        conn.wait_closed(timeout=150)
        assert conn.closed

        # The character left the world, so it can log in again, and the
        # new session is playable.
        again = connect("Idle Test 1")
        again.move(Direction.NORTH)
        again.wait_for_self_move(10)
