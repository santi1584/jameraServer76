from tibia76 import Position


def test_closed_backpack_apple_is_found_only_for_its_owner(connect, server_control):
    server_control.sql("""
        UPDATE player_items SET count=3, attributes=0x0f03
        WHERE player_id=9510 AND itemtype=2674;
        UPDATE players SET conditions='' WHERE id=9510 AND account_id=7600;
    """)
    owner = connect("Action Test")
    backpack_sprite = owner.initial_state().inventory[3].sprite_id
    observer = connect("Spell Test")
    observer.initial_state()
    apple_sprite = 3585
    carried = Position(0xFFFF, 0, 0)

    def refused(conn):
        conn.wait_update("text", lambda event: event[1] == "Sorry, not possible.")

    # A closed window has no slot to address. The second player carries no apples.
    owner.use_item(Position(0xFFFF, 0x40, 0), apple_sprite)
    refused(owner)
    observer.use_item(carried, apple_sprite)
    refused(observer)

    owner.use_item(carried, apple_sprite)
    owner.use_item(Position(0xFFFF, 3, 0), backpack_sprite, window=2)
    opened = owner.wait_update("container_open")
    assert opened.window == 2 and opened.name == "backpack"
    assert [(item.sprite_id, item.subtype) for item in opened.items] == [(apple_sprite, 2)]
