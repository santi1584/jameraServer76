import struct
import time

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD
from test_walk import step_somewhere
from tibia76 import Position


DIRECT_PLAYER_REFUSAL = "You are not allowed to shoot directly on players."


def prepare_healer(connect, server_control):
    server_control.sql("""
        UPDATE players SET health=30, conditions='' WHERE id=9730 AND account_id=7601;
        DELETE FROM player_items WHERE player_id=9730;
        INSERT INTO player_items (player_id, sid, pid, itemtype, count, attributes)
        VALUES (9730, 101, 5, 2265, 1, ''), (9730, 102, 3, 1988, 1, ''),
               (9730, 103, 6, 2268, 1, ''), (9730, 104, 4, 2291, 1, ''),
               (9730, 105, 10, 2674, 1, 0x0f01);
    """)
    healer = connect("Rune Test", account=7601)
    state = healer.initial_state()
    assert state.stats.health == 30 and state.inventory[5].sprite_id == 3152
    return healer


def use_rune(healer, creature_id, slot=5, sprite=3152):
    source = Position(0xFFFF, slot, 0)
    healer.send(b"\x84" + source.pack() + struct.pack("<HBI", sprite, 0, creature_id))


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
        inventory = healer.initial_state().inventory
        apple = inventory[10].sprite_id
        healer.send(b"\x78" + Position(0xFFFF, 10, 0).pack() + struct.pack("<HB", apple, 0)
                    + healer.position.pack() + b"\x01")
        healer.wait_update("tile_add", lambda event: event[0] == healer.position and event[1].sprite_id == apple)
        # A self ID cannot designate the movable object under the caster.
        use_rune(healer, healer.player_id, slot=4, sprite=inventory[4].sprite_id)
        healer.wait_update("text", lambda event: event[1] == "Sorry, not possible.")
        use_rune(healer, healer.player_id, slot=6, sprite=3155)
        healer.wait_update("text", lambda event: event[1] in {
            "This action is not permitted in a protection zone.",
            "You do not have enough magic level.",
        })
        use_rune(healer, healer.player_id)
        # The threshold distinguishes rune healing from passive recovery.
        stats = healer.wait_update("stats", lambda update: update.health > 45)
        assert 45 < stats.health <= stats.max_health
        healer.close()
        other.close()


def test_delayed_rune_follows_its_owner_after_forced_movement(connect, server_control):
    with server_control.config({"allowBattleWindowSelfUse": True, "MinActionInterval": 12000}):
        healer = prepare_healer(connect, server_control)
        backpack_sprite = healer.initial_state().inventory[3].sprite_id
        destination = healer.position
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)

        def admin_command(text):
            admin.say(text)
            admin.wait_for(lambda frame: frame.contains_string(text), 5)

        admin_command("/goto Rune Test")
        _, moved = step_somewhere(healer)
        old_tile = moved.to_pos
        assert old_tile != destination
        server_control.sql(f"""
            UPDATE players SET posx={old_tile.x}, posy={old_tile.y}, posz={old_tile.z},
                health=30, conditions='' WHERE id=9731 AND account_id=7601
        """)

        healer.use_item(Position(0xFFFF, 3, 0), backpack_sprite)
        healer.wait_for(lambda frame: frame.contains_string("backpack"), 5)
        use_rune(healer, healer.player_id)
        # Speech is a barrier on the same connection, after the queued request.
        healer.say("Ready to move")
        healer.wait_for(lambda frame: frame.contains_string("Ready to move"), 5)
        admin_command("/c Rune Test")
        witness = connect("Rune Witness", account=7601)
        initial = witness.initial_state()
        assert witness.position == old_tile
        owner = initial.creatures[healer.player_id]
        assert owner.position == destination and owner.health_percent <= 20
        assert initial.stats.health == 30
        witness.wait_update("effect", lambda event: event == (destination, 13), timeout=15)
        healer.logout()
        healer.wait_closed(10)
        witness.logout()
        witness.wait_closed(10)
        saved = server_control.sql("SELECT health FROM players WHERE id IN (9730,9731) ORDER BY id")
        healer_hp, witness_hp = map(int, saved.splitlines())
        assert healer_hp > 45 and witness_hp == 30
        admin.close()


def test_qualified_offensive_rune_preserves_self_and_monster_rules(connect, server_control):
    with server_control.config({"allowBattleWindowSelfUse": True}):
        # A separate caster starts beside the stock Cave Rat on either map.
        server_control.sql("""
            UPDATE players caster JOIN players hunter ON hunter.id=9530
            SET caster.posx=hunter.posx, caster.posy=hunter.posy, caster.posz=hunter.posz,
                caster.health=300, caster.conditions='' WHERE caster.id=9732 AND caster.account_id=7601;
            DELETE FROM player_items WHERE player_id=9732;
            INSERT INTO player_items (player_id, sid, pid, itemtype, count, attributes)
            VALUES (9732,101,5,2268,1,''),(9732,102,6,2268,1,'');
        """)
        caster = connect("Rune Hunter", account=7601)
        view = caster.initial_state()
        rat = next(cid for cid, c in view.creatures.items() if c.name.lower() == "cave rat")
        assert view.stats.health == 300
        assert view.inventory[5].sprite_id == view.inventory[6].sprite_id == 3155
        use_rune(caster, caster.player_id, slot=5, sprite=3155)
        caster.wait_update("inventory", lambda event: event == (5, None))
        # The rat can land a small melee hit. This caster's rune deals at
        # least 162 HP before mitigation; the stock aggressive self guard skips it.
        caster = connect("Rune Hunter", account=7601)
        assert caster.initial_state().stats.health > 280
        time.sleep(2)  # The stock offensive spell exhaustion lasts 1.8 s.
        use_rune(caster, rat, slot=6, sprite=3155)
        caster.wait_update("creature_health", lambda event: event == (rat, 0), timeout=10)
        caster.wait_update("inventory", lambda event: event == (6, None))
