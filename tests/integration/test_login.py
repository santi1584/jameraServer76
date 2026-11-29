import pytest

from conftest import (
    DEV_ACCOUNT,
    DEV_CHARACTER,
    DEV_PASSWORD,
    TEST_ACCOUNT,
    TEST_CHARACTERS,
    TEST_PASSWORD,
)
from tibia76 import GameConnection, LoginError, fetch_character_list


def test_login_lists_test_characters(server):
    chars = fetch_character_list(*server, TEST_ACCOUNT, TEST_PASSWORD)
    # other tests add their own characters to the account
    assert set(TEST_CHARACTERS) <= set(chars.names)
    assert chars.motd  # "<MOTD_Num>\n<MOTD>"
    for c in chars.characters:
        assert c.world == "Tibia World"
        assert c.port == 7171  # the port inside the container, from config.lua


def test_login_lists_dev_character(server):
    chars = fetch_character_list(*server, DEV_ACCOUNT, DEV_PASSWORD)
    assert DEV_CHARACTER in chars.names


def test_login_rejects_wrong_password(server):
    with pytest.raises(LoginError, match="valid account number and password"):
        fetch_character_list(*server, TEST_ACCOUNT, "wrong")


def test_enter_game(connect):
    conn = connect(TEST_CHARACTERS[0])
    assert conn.player_id != 0
    assert conn.position.x > 0 and conn.position.y > 0
    assert 0 <= conn.position.z <= 15
    # The first frame carries the whole 18x14 map view, inventory and stats.
    assert len(conn.login_frame.payload) > 100
    assert not conn.closed


def test_enter_game_rejects_wrong_password(server):
    with pytest.raises(LoginError):
        GameConnection.login(*server, TEST_ACCOUNT, "wrong", TEST_CHARACTERS[0], timeout=10)
