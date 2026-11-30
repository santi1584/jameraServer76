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
    step_somewhere(first)
    with pytest.raises(LoginError):
        GameConnection.login(*server, TEST_ACCOUNT, "incorrect", first.character)
    # Incorrect credentials must leave the active session playable.
    old_position = first.position
    _, moved = step_somewhere(first)
    assert moved.from_pos == old_position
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
        _, moved = step_somewhere(first)
        first.close(logout=False)
        started = time.monotonic()
        while online(server, first.character):
            assert time.monotonic() - started < 10, "closed character still online"
            time.sleep(0.1)
        measurements(f"TCP close to offline (100 ms polling): {time.monotonic() - started:.3f} s")
        saved = server_control.sql("SELECT posx,posy,posz FROM players WHERE id=9603 AND account_id=7600")
        assert tuple(map(int, saved.split())) == tuple(moved.to_pos)
        reloaded = connect(first.character)
        assert reloaded.position == moved.to_pos
        reloaded.close()

        silent = connect("Silent Test", keepalive=False)
        started = time.monotonic()
        silent.wait_closed(timeout=155)
        elapsed = time.monotonic() - started
        assert elapsed >= 115, f"silent socket was closed too early after {elapsed:.3f} s"
        assert not online(server, silent.character)
        measurements(f"open socket without ping replies to disconnect: {elapsed:.3f} s")
