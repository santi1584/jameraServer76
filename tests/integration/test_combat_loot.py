import time

from tibia76 import Position


def test_attack_loot_and_reload(connect, server_control):
    # Reset spawns for targeted repeats on a retained disposable stack.
    server_control.restart()
    server_control.sql("DELETE FROM player_items WHERE player_id=9530 AND pid=6 AND itemtype=2148")
    server_control.sql("UPDATE players SET mana=manamax WHERE id=9530 AND account_id=7600")
    player = connect("Rat Hunter")
    state = player.initial_state()
    assert state.inventory[5].sprite_id == 3073 and state.inventory[6] is None
    targets = [(cid, c) for cid, c in state.creatures.items() if c.name.lower() == "cave rat"]
    assert targets, "no Cave Rat visible at the hunting fixture"
    target, rat = min(targets, key=lambda elem: abs(elem[1].position.x - player.position.x)
                    + abs(elem[1].position.y - player.position.y))
    rat_position = rat.position
    deadline = time.monotonic() + 15
    while max(abs(rat_position.x - player.position.x), abs(rat_position.y - player.position.y)) > 1:
        _, _, rat_position = player.wait_update("move", lambda event: event[0] == rat_position,
                                                timeout=max(0, deadline - time.monotonic()))
    player.attack(target)
    player.wait_update("creature_health", lambda event: event == (target, 0), timeout=30)
    position, corpse = player.wait_update("tile_add", lambda event: event[1].sprite_id == 3994, timeout=30)
    player.wait_update("icons", lambda icons: icons & 128, timeout=5)
    # A stock takeover gives the exact post-combat tile stack that a client
    # clicks. Blood, ground and the corpse can all be present on that tile.
    player = connect(player.character)
    stack = player.initial_state().tiles[position].index(corpse)
    player.use_item(position, corpse.sprite_id, stack=stack, window=3)
    contents = player.wait_update("container_open", lambda container: container.window == 3)
    slot, coins = next((i, item) for i, item in enumerate(contents.items) if item.sprite_id == 3031)
    assert 1 <= coins.subtype <= 6
    player.move_item(Position(0xFFFF, 0x40 | contents.window, slot), coins.sprite_id,
                     slot, Position(0xFFFF, 6, 0), count=coins.subtype)
    assert player.wait_update("inventory", lambda event: event[0] == 6) == (6, coins)
    assert player.wait_update("container_remove") == (contents.window, slot)
    player.wait_update("icons", lambda icons: not icons & 128, timeout=70)
    player.logout()
    player.wait_closed(5)
    reloaded = connect(player.character)
    assert reloaded.player_id != player.player_id
    assert reloaded.initial_state().inventory[6] == coins
