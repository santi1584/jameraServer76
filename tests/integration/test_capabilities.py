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
        assert login(MARKER) == 1
