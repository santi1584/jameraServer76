def test_quentin_recognizes_player_and_keyword(connect):
    player = connect("Temple Visitor")
    state = player.initial_state()
    quentin, = [creature for creature in state.creatures.values() if creature.name == "Quentin"]
    assert quentin.position.z == player.position.z
    assert max(abs(quentin.position.x - player.position.x),
               abs(quentin.position.y - player.position.y)) <= 5

    def reply():
        event = player.wait_update("speech", lambda speech: speech.name == "Quentin", timeout=10)
        assert event.position is not None and event.position.z == player.position.z
        return event.text

    player.say("hi")
    assert reply() == f"Welcome, adventurer {player.character}! If you are new in Tibia, ask me for help."
    player.say("name")
    assert reply() == "My name is Quentin."
