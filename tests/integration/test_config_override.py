"""Checks the harness itself: per-test config.lua overrides reach the server."""

from conftest import TEST_ACCOUNT, TEST_PASSWORD
from tibia76 import fetch_character_list


def test_config_override_reaches_server(server, server_control):
    motd = "integration override check"
    with server_control.config({"MOTD": motd}):
        chars = fetch_character_list(*server, TEST_ACCOUNT, TEST_PASSWORD)
        assert chars.motd.endswith(motd)
        assert "config.lua overrides applied" in server_control.logs()
    chars = fetch_character_list(*server, TEST_ACCOUNT, TEST_PASSWORD)
    assert not chars.motd.endswith(motd)
