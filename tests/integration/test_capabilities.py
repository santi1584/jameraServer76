"""Each game connection must opt in before the server advertises extensions."""

MARKER = b"J76\x01"


def test_capability_advertisement_requires_both_opt_ins(connect, server_control):
    def login(trailer):
        client = connect("Test One", login_trailer=trailer)
        capabilities = client.initial_state().capabilities
        client.logout()
        client.wait_closed(10)
        return capabilities

    assert login(MARKER) is None
    with server_control.config({"enableProtocolCapabilities": True, "enableNpcShopWindow": False}):
        assert login(b"") is None
        assert login(b"J76\x02") is None
        assert login(MARKER + b"x") is None
        assert login(MARKER) == 0
    with server_control.config({"enableProtocolCapabilities": True, "enableNpcShopWindow": True}):
        opted_in = connect("Test One", login_trailer=MARKER)
        assert opted_in.initial_state().capabilities == 1
        stock = connect(opted_in.character)
        opted_in.wait_closed(5)
        assert stock.player_id == opted_in.player_id
        assert stock.initial_state().capabilities is None
        replacement = connect(stock.character, login_trailer=MARKER)
        stock.wait_closed(5)
        assert replacement.player_id == stock.player_id
        assert replacement.initial_state().capabilities == 1
        replacement.logout()
        replacement.wait_closed(10)
    with server_control.config({"enableProtocolCapabilities": True, "enableNpcShopWindow": False,
                                "allowBattleWindowSelfUse": True}):
        assert login(MARKER) == 2
    with server_control.config({"enableProtocolCapabilities": True, "enableNpcShopWindow": True,
                                "allowBattleWindowSelfUse": True}):
        assert login(MARKER) == 3
