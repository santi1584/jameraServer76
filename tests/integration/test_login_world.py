"""Read a player's first view from the batched 7.6 login frame."""


import os


def test_login_decodes_player_and_inventory(connect, server_control):
    conn = connect("Wire Test")
    state = conn.initial_state()
    assert state.creatures[conn.player_id].name == conn.character
    assert state.creatures[conn.player_id].position == conn.position
    assert conn.player_id in state.tiles[conn.position]
    assert state.creatures[conn.player_id].health_percent == 100
    assert set(state.inventory) == set(range(1, 11))
    assert state.inventory[10] == (3031, 37)
    assert all(state.inventory[slot] is None for slot in range(1, 10))
    assert state.stats.health == state.stats.max_health == 150
    assert state.stats.level == 1
    assert state.skills == [(10, 0)] * 7
    assert state.effects == [(conn.position, 11)]
    # Both builds admit the stock client. Only the opt-in binary verifies the FFI ABI.
    expected = os.environ.get("JAMERA_EXPECT_ROUTE_ABI", "0") == "1"
    assert ("[Route shadow] verified ABI 1" in server_control.logs()) == expected
