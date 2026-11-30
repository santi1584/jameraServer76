"""Use stock game logins to distinguish takeover, TCP closure and missed pings."""

import time

import pytest

from conftest import TEST_ACCOUNT
from tibia76 import FramedSocket, GameConnection, LoginError, encode_string
from test_walk import step_somewhere


def online(server, character):
    sock = FramedSocket(*server)
    try:
        # ProtocolStatus: binary request, REQUEST_PLAYER_STATUS_INFO, name.
        sock.send(b"\xff\x01\x40\x00" + encode_string(character))
        reply = sock.recv_frame(5).payload
        assert reply in (b"\x22\x01", b"\x22\x00")
        return reply[-1] == 1
    finally:
        sock.close()


def test_authenticated_takeover_keeps_character(connect, server, measurements):
    first = connect("Takeover Test")
    _, moved = step_somewhere(first)
    with pytest.raises(LoginError):
        GameConnection.login(*server, TEST_ACCOUNT, "incorrect", first.character)
    # Incorrect credentials must leave the active session playable.
    direction = first.position
    _, moved = step_somewhere(first)
    assert moved.from_pos == direction
    started = time.monotonic()
    replacement = connect(first.character)
    measurements(f"takeover of an active socket: {time.monotonic() - started:.3f} s")
    first.wait_closed(timeout=5)
    assert replacement.player_id == first.player_id
    assert replacement.position == moved.to_pos
    step_somewhere(replacement)


def test_reconnect_after_transport_close(connect, measurements):
    first = connect("Reconnect Test")
    _, moved = step_somewhere(first)
    first.close(logout=False)
    started = time.monotonic()
    replacement = connect(first.character)
    measurements(f"login after TCP close: {time.monotonic() - started:.3f} s")
    assert replacement.position == moved.to_pos
    step_somewhere(replacement)


def test_abandoned_character_leaves_world(connect, server, server_control, measurements):
    with server_control.config({"StatusTimeout": 0}):
        first = connect("Abandon Test")
        assert online(server, first.character)
        first.close(logout=False)
        started = time.monotonic()
        while online(server, first.character):
            assert time.monotonic() - started < 10, "closed character still online"
            time.sleep(0.1)
        measurements(f"TCP close to offline (100 ms polling): {time.monotonic() - started:.3f} s")

        silent = connect("Silent Test", keepalive=False)
        started = time.monotonic()
        silent.wait_closed(timeout=155)
        elapsed = time.monotonic() - started
        assert not online(server, silent.character)
        measurements(f"open socket without ping replies to disconnect: {elapsed:.3f} s")
