"""Stock client strings and the shipped SQL text columns use single-byte Latin-1."""

from uuid import uuid4

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD, HOST, PORT
from tibia76 import fetch_character_list


def test_latin1_character_name_reaches_stock_client(connect, server_control):
    name = "Café Visitor"
    encoded = name.encode("latin-1").hex()
    original = server_control.sql("SELECT HEX(name) FROM players WHERE id=9403 AND account_id=7601")
    assert original
    try:
        server_control.sql(f"UPDATE players SET name=UNHEX('{encoded}') WHERE id=9403 AND account_id=7601")
        assert name in fetch_character_list(HOST, PORT, 7601, "test").names
        visitor = connect(name, account=7601, password="test")
        try:
            admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
            admin.say("/info " + name.upper())
            reply = admin.wait_for(lambda frame: b"name:   " in frame.payload or
                                   b"Player not found." in frame.payload, 10)
            assert b"name:   " + name.encode("latin-1") in reply.payload
        finally:
            visitor.logout()
            visitor.wait_closed(10)
    finally:
        server_control.sql(f"UPDATE players SET name=UNHEX('{original}') WHERE id=9403 AND account_id=7601")


def test_latin1_waypoint_preserves_wire_bytes(connect, server_control):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
    prefix = "ci-encoding-" + uuid4().hex[:8]
    name = prefix + "é"
    where = f"name LIKE '{prefix}%'"
    try:
        admin.say("/sw " + name)
        admin.wait_for(lambda frame: b"was sucessfully created." in frame.payload or
                       b"please choose another name!" in frame.payload, 10)
        assert server_control.sql(f"SELECT HEX(name) FROM waypoints WHERE {where}") == name.encode("latin-1").hex().upper()
    finally:
        server_control.sql(f"DELETE FROM waypoints WHERE {where}")


def test_lua_numeric_variant_preserves_live_npc_id(connect):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
    admin.say("/s CIProbe")
    npc_id, _ = admin.wait_update("creature_add", lambda entry: entry[1].name == "CI Probe", timeout=10)
    assert npc_id >= 0x80000000
    admin.say("check numeric variant")
    reply = admin.wait_update("speech", lambda event: event.name == "CI Probe", timeout=10)
    assert reply.text == str(npc_id)
