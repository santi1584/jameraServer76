"""Read a player's first view from the batched 7.6 login frame."""


def test_login_decodes_player_and_inventory(connect):
    conn = connect("Test One")
    state = conn.initial_state()
    assert state.creatures[conn.player_id].name == conn.character
    assert state.creatures[conn.player_id].position == conn.position
    assert conn.player_id in state.tiles[conn.position]
    assert state.creatures[conn.player_id].health_percent == 100
    assert set(state.inventory) == set(range(1, 11))
    assert state.stats.health == state.stats.max_health == 150
    assert state.stats.level == 1
    assert len(state.skills) == 7
