"""Decode the same saved house item before and after the normal binary map save."""

import os
import struct

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD, HOST, PORT, STARTUP_TIMEOUT, wait_until_ready
from tibia76 import Position, WireItem


def test_saved_house_stack_survives_restart(server_control, connect):
    if os.environ.get("JAMERA_TEST_WORLD") == "small":
        house, tile, entry = 70420, Position(112, 144, 7), Position(113, 144, 7)
    else:
        house, tile, entry = 4, Position(32338, 32207, 7), Position(32336, 32210, 7)
    # Binary map_store tile header and a single gold stack with ATTR_COUNT.
    blob = struct.pack("<HHBIHBBB", *tile, 1, 2148, 15, 73, 0)
    compose = server_control._compose

    def stop():
        compose("stop", "otserv", env_overrides=server_control.baseline)

    def start():
        compose("start", "otserv", env_overrides=server_control.baseline)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)

    def read_stack():
        viewer = connect("House Viewer")
        assert viewer.initial_state().tiles[tile].count(WireItem(3031, 73)) == 1

    stop()
    saved = server_control.sql(f"SELECT CONCAT('x',HEX(data)) FROM map_store WHERE house_id={house}")
    try:
        server_control.sql(f"""
            REPLACE INTO map_store (house_id,data) VALUES ({house},UNHEX('{blob.hex()}'));
            UPDATE players SET posx={entry.x},posy={entry.y},posz={entry.z}
            WHERE id=9799 AND account_id=7600
        """)
        start()
        read_stack()

        # Only the loaded game now contains the marker. Confirm an ordinary
        # save serializes it before using the stored copy for a fresh login.
        server_control.sql(f"UPDATE map_store SET data='' WHERE house_id={house}")
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
        admin.say("/closeserver")
        admin.wait_for(lambda frame: frame.contains_string("Server is now closed."), 15)
        assert int(server_control.sql(f"SELECT LENGTH(data) FROM map_store WHERE house_id={house}")) > 0
        stop()
        start()
        read_stack()
    finally:
        stop()
        if saved:
            server_control.sql(f"REPLACE INTO map_store (house_id,data) VALUES ({house},UNHEX('{saved[1:]}'))")
        else:
            server_control.sql(f"DELETE FROM map_store WHERE house_id={house}")
        start()
