"""Follow Quentin's actual words and the focused player across a handover."""
from test_capabilities import MARKER


def quentin_id(player):
    creatures = player.initial_state().creatures
    return next(cid for cid, creature in creatures.items() if creature.name == "Quentin")


def hints(player, npc, words):
    assert player.wait_update("npc_keywords", timeout=10) == (npc, words)


def no_hints_before_own_speech(player, text):
    player.say(text)
    while True:
        kind, event = player.wait_update(timeout=10)
        assert kind != "npc_keywords"
        if kind == "speech" and event.name == player.character and event.text == text:
            return


def test_quentin_hints_follow_public_replies_and_focus(connect, server_control):
    with server_control.config({"enableProtocolCapabilities": True, "enableNpcKeywordHints": True,
                                "enableNpcShopWindow": False}):
        first = connect("Temple Visitor", login_trailer=MARKER)
        npc = quentin_id(first)
        assert first.initial_state().capabilities == 4
        first.send(b"\xea\x01")
        first.say("hi")
        hints(first, npc, ["help"])

        queued = connect("Topic Visitor", account=7601, login_trailer=MARKER)
        assert quentin_id(queued) == npc
        queued.send(b"\xea\x01")
        queued.say("hi")
        queued.wait_update("speech", lambda event: event.name == "Quentin", timeout=10)
        no_hints_before_own_speech(queued, "waiting for my turn")
        first.say("help")
        hints(first, npc, ["gold", "equipment"])
        first.say("heal")
        hints(first, npc, ["help"])
        first.say("gold")
        hints(first, npc, ["gold", "spiders", "rats", "monsters", "money"])
        first.say("bye")
        hints(first, npc, [])
        hints(queued, npc, ["help"])
        queued.say("bye")
        hints(queued, npc, [])

        stock = connect("Topic Witness", account=7601)
        assert quentin_id(stock) == npc
        stock.say("hi")
        stock.wait_update("speech", lambda event: event.name == "Quentin", timeout=10)
        no_hints_before_own_speech(stock, "ordinary stock chat")
        stock.say("bye")
        stock.wait_update("speech", lambda event: event.name == "Quentin", timeout=10)
        # A client that understands only capability discovery also remains compatible.
        legacy = connect("Topic Witness", account=7601, login_trailer=MARKER)
        assert legacy.initial_state().capabilities == 4
        legacy.say("hi")
        legacy.wait_update("speech", lambda event: event.name == "Quentin", timeout=10)
        no_hints_before_own_speech(legacy, "older negotiated client")
