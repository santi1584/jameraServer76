from tibia76 import Position


def test_backpack_food_and_speech(connect, server_control):
    # A retained test stack saves both the consumed apple and the food condition.
    server_control.sql("""
        UPDATE player_items SET count=3, attributes=0x0f03
        WHERE player_id=9510 AND itemtype=2674;
        UPDATE players SET conditions='' WHERE id=9510 AND account_id=7600;
    """)
    conn = connect("Action Test")
    state = conn.initial_state()
    visitor = connect("Spell Test")
    cid, creature = conn.wait_update("creature_add", lambda event: event[0] == visitor.player_id)
    assert creature.name == visitor.character and creature.position == visitor.position
    backpack_slot = Position(0xFFFF, 3, 0)
    conn.use_item(backpack_slot, state.inventory[3].sprite_id, window=2)
    opened = conn.wait_update("container_open")
    assert opened.window == 2 and opened.name == "backpack"
    assert not opened.has_parent and len(opened.items) == 1
    apple = opened.items[0]
    assert apple.subtype == 3
    conn.use_item(Position(0xFFFF, 0x40 | opened.window, 0), apple.sprite_id)
    updated = conn.wait_update("container_update")
    assert updated == (2, 0, (apple.sprite_id, 2))
    conn.close_container(opened.window)
    assert conn.wait_update("container_close") == 2
    conn.say("Copper lantern")
    speech = conn.wait_update("speech", lambda event: event.text == "Copper lantern")
    assert (speech.name, speech.kind, speech.position) == (conn.character, 1, conn.position)


def test_light_spell_reports_effect_and_mana(connect, server_control):
    server_control.sql("UPDATE players SET mana=manamax WHERE id=9511 AND account_id=7600")
    conn = connect("Spell Test")
    initial = conn.initial_state()
    conn.say("utevo lux")
    speech = conn.wait_update("speech", lambda event: event.text.lower() == "utevo lux")
    assert (speech.name, speech.kind, speech.position) == (conn.character, 1, conn.position)
    effect = conn.wait_update("effect", lambda event: event == (conn.position, 13))
    assert effect[0] == conn.position
    stats = conn.wait_update("stats", lambda event: event.mana < initial.stats.mana)
    assert stats.mana == initial.stats.mana - 20
