import struct

from tibia76 import Position


DIRECT_PLAYER_REFUSAL = "You are not allowed to shoot directly on players."


def prepare_healer(connect, server_control):
    server_control.sql("""
        UPDATE players SET health=30, conditions='' WHERE id=9730 AND account_id=7601;
        DELETE FROM player_items WHERE player_id=9730;
        INSERT INTO player_items (player_id, sid, pid, itemtype, count, attributes)
        VALUES (9730, 101, 5, 2265, 1, '');
    """)
    healer = connect("Rune Test", account=7601)
    state = healer.initial_state()
    assert state.stats.health == 30 and state.inventory[5].sprite_id == 3152
    return healer


def use_rune(healer, creature_id):
    source = Position(0xFFFF, 5, 0)
    healer.send(b"\x84" + source.pack() + struct.pack("<HBI", 3152, 0, creature_id))


def expect_refusal(healer):
    healer.wait_update("text", lambda event: event[1] == DIRECT_PLAYER_REFUSAL)


def test_default_refuses_battle_window_self_use(connect, server_control):
    healer = prepare_healer(connect, server_control)
    use_rune(healer, healer.player_id)
    expect_refusal(healer)


def test_opt_in_heals_self_and_refuses_other_player(connect, server_control):
    with server_control.config({"allowBattleWindowSelfUse": True}):
        healer = prepare_healer(connect, server_control)
        other = connect("Test Two")
        use_rune(healer, other.player_id)
        expect_refusal(healer)
        use_rune(healer, healer.player_id)
        # The threshold distinguishes rune healing from passive recovery.
        stats = healer.wait_update("stats", lambda update: update.health > 45)
        assert 45 < stats.health <= stats.max_health
        healer.close()
        other.close()
