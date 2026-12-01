import time


def test_quentin_recognizes_player_and_keyword(connect):
    player = connect("Temple Visitor")
    state = player.initial_state()
    quentin, = [creature for creature in state.creatures.values() if creature.name == "Quentin"]
    assert quentin.position.z == player.position.z
    position = quentin.position
    assert (position.x - player.position.x) ** 2 + (position.y - player.position.y) ** 2 <= 25

    def reply():
        nonlocal position
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            kind, event = player.wait_update(timeout=deadline - time.monotonic())
            if kind == "move" and event[0] == position:
                position = event[2]
            if kind == "speech" and event.name == quentin.name:
                assert event.position == position
                return event.text
        raise AssertionError("Quentin did not reply")

    player.say("hi")
    assert reply() == f"Welcome, adventurer {player.character}! If you are new in Tibia, ask me for help."
    player.say("name")
    assert reply() == "My name is Quentin."
