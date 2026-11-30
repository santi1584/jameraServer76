import socket
import struct
import time

import pytest

from tibia76 import ConnectionClosed, FramedSocket


def query_counts(server):
    sock = FramedSocket(*server)
    try:
        sock.send(bytes.fromhex("ff 01 08 00"))
        payload = sock.recv_frame(5).payload
        opcode, online, maximum, peak = struct.unpack("<BIII", payload)
        assert opcode == 0x20
        return online, maximum, peak
    finally:
        sock.close()


def test_unavailable_status_listener_has_no_count():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as unavailable:
        unavailable.bind(("127.0.0.1", 0))
        with pytest.raises(ConnectionRefusedError):
            query_counts(unavailable.getsockname())


def test_status_counts_and_throttle(server, server_control, connect):
    # Recreating the test world starts the process-local peak at zero.
    with server_control.config({"StatusTimeout": 2000, "MaxPlayers": 43}):
        assert query_counts(server) == (0, 43, 0)
        with pytest.raises(ConnectionClosed):
            query_counts(server)
        player = connect("Test Three")
        time.sleep(2.1)
        assert query_counts(server) == (1, 43, 1)
        player.logout()
        player.wait_closed(10)
        time.sleep(2.1)
        assert query_counts(server) == (0, 43, 1)
