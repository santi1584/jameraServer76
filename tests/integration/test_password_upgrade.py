import time

import pytest

from conftest import HOST, PORT
from tibia76 import ConnectionClosed, LoginError, fetch_character_list


# Synthetic accounts from the integration-only fixture. Their shared password
# lets the test show that independently upgraded accounts get independent salts.
SECRET = "synthetic-argon2-test"


def credential_checks(server_control):
    return server_control.sql("""
        SELECT id, (password = 'synthetic-argon2-test' AND password_scheme=0),
               (password LIKE '$argon2id$%' AND password_scheme=1)
        FROM accounts WHERE id IN (7602,7603) ORDER BY id
    """).splitlines()


def test_upgrade_only_after_valid_credentials_at_both_login_stages(connect, server_control, measurements):
    # The fixture initially has the legacy password. On a retained fixture
    # reset only these two synthetic accounts and their explicit format markers.
    server_control.sql("""
        UPDATE accounts SET password='synthetic-argon2-test', password_scheme=0 WHERE id IN (7602,7603)
    """)
    assert credential_checks(server_control) == ["7602\t1\t0", "7603\t1\t0"]
    fetch_character_list(HOST, PORT, 7602, SECRET)
    assert credential_checks(server_control) == ["7602\t1\t0", "7603\t1\t0"]
    with server_control.config({"upgradePasswordsToArgon2id": True}):
        with pytest.raises(LoginError):
            fetch_character_list(HOST, PORT, 7602, "wrong-synthetic-password")
        with pytest.raises((LoginError, ConnectionClosed)):
            connect("Salt Game", account=7603, password="wrong-synthetic-password")
        assert credential_checks(server_control) == ["7602\t1\t0", "7603\t1\t0"]
        start = time.monotonic()
        characters = fetch_character_list(HOST, PORT, 7602, SECRET)
        first = time.monotonic()
        assert "Salt Login" in characters.names
        world = connect("Salt Game", account=7603, password=SECRET)
        assert world.initial_state().stats.health > 0
        measurements(f"upgrade login list {(first-start)*1000:.1f} ms, direct world {(time.monotonic()-first)*1000:.1f} ms")
        assert credential_checks(server_control) == ["7602\t0\t1", "7603\t0\t1"]
        assert server_control.sql("SELECT COUNT(DISTINCT BINARY password) FROM accounts WHERE id IN (7602,7603)") == "2"
        world.close()
    # Disabling new upgrades must keep already-upgraded accounts usable.
    assert "Salt Login" in fetch_character_list(HOST, PORT, 7602, SECRET).names
    assert connect("Salt Game", account=7603, password=SECRET).player_id
