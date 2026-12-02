import time

import pytest

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD, HOST, PORT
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


def test_hash_looking_legacy_concurrent_login_and_failed_update(server_control):
    from concurrent.futures import ThreadPoolExecutor

    literal = "$argon2id$synthetic-literal"
    server_control.sql("""
        UPDATE accounts SET password='$argon2id$synthetic-literal', password_scheme=0 WHERE id=7602
    """)
    with server_control.config({"upgradePasswordsToArgon2id": True}):
        server_control.sql("""
            CREATE TRIGGER reject_test_conversion BEFORE UPDATE ON accounts
            FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='injected credential update failure'
        """)
        try:
            with pytest.raises(LoginError):
                fetch_character_list(HOST, PORT, 7602, literal)
            assert server_control.sql("""
                SELECT password_scheme=0 AND BINARY password='$argon2id$synthetic-literal'
                FROM accounts WHERE id=7602
            """) == "1"
            logs = server_control.logs()
            assert literal not in logs and "UPDATE accounts SET password=" not in logs
        finally:
            server_control.sql("DROP TRIGGER reject_test_conversion")

        def login():
            return fetch_character_list(HOST, PORT, 7602, literal).names

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(login) for _ in range(2)]
            assert all("Salt Login" in f.result(timeout=15) for f in attempts)
        assert server_control.sql("SELECT password_scheme FROM accounts WHERE id=7602") == "1"
        with pytest.raises(LoginError):
            fetch_character_list(HOST, PORT, 7602, "wrong-synthetic-password")
        # A corrupt encoded value must be rejected in full, even if its prefix
        # through a NUL would otherwise verify.
        server_control.sql("UPDATE accounts SET password=CONCAT(password,0x00,'suffix') WHERE id=7602")
        with pytest.raises(LoginError):
            fetch_character_list(HOST, PORT, 7602, literal)


@pytest.mark.parametrize("legacy", ["md5", "sha1"])
def test_legacy_digest_accounts_can_upgrade(connect, server_control, legacy):
    import hashlib

    # Readiness uses a different, synthetic account. Convert that one first so
    # readiness works under either legacy policy, then exercise the old digest.
    with server_control.config({"upgradePasswordsToArgon2id": True}):
        fetch_character_list(HOST, PORT, DEV_ACCOUNT, DEV_PASSWORD)
    digest = hashlib.new(legacy, SECRET.encode()).hexdigest().lower()
    server_control.sql(f"UPDATE accounts SET password='{digest}',password_scheme=0 WHERE id=7602")
    with server_control.config({"PasswordType": legacy, "upgradePasswordsToArgon2id": True}):
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
        admin.say("/reload config")
        admin.wait_for(lambda frame: frame.contains_string("Reloaded config."), 15)
        with pytest.raises(LoginError):
            fetch_character_list(HOST, PORT, 7602, digest)
        with pytest.raises(LoginError):
            fetch_character_list(HOST, PORT, 7602, "wrong-synthetic-password")
        assert "Salt Login" in fetch_character_list(HOST, PORT, 7602, SECRET).names
        assert server_control.sql("SELECT password_scheme FROM accounts WHERE id=7602") == "1"


def test_locked_password_reset_leaves_game_responsive(connect, server_control, measurements):
    from concurrent.futures import ThreadPoolExecutor

    with server_control.config({"upgradePasswordsToArgon2id": True}):
        witness = connect("Wire Test")
        server_control.sql("UPDATE accounts SET password='synthetic-argon2-test',password_scheme=0 WHERE id=7602")
        with ThreadPoolExecutor(max_workers=1) as pool:
            locked = pool.submit(server_control.sql, """
                START TRANSACTION;
                SELECT id FROM accounts WHERE id=7602 FOR UPDATE;
                SELECT GET_LOCK('test_password_row_held',0);
                SELECT SLEEP(8);
                ROLLBACK
            """)
            deadline = time.monotonic() + 5
            while server_control.sql("SELECT IS_USED_LOCK('test_password_row_held') IS NOT NULL") != "1":
                assert time.monotonic() < deadline
                time.sleep(0.05)
            started = time.monotonic()
            with pytest.raises(LoginError, match="busy"):
                fetch_character_list(HOST, PORT, 7602, SECRET, timeout=4)
            witness.say("password row lock witness")
            witness.wait_for(lambda frame: frame.contains_string("password row lock witness"), 2)
            elapsed = time.monotonic() - started
            assert not locked.done()
            measurements(f"locked account retry and unrelated game reply in {elapsed:.3f} s")
            locked.result(timeout=10)
        assert server_control.sql("SELECT password_scheme FROM accounts WHERE id=7602") == "0"
        assert "Salt Login" in fetch_character_list(HOST, PORT, 7602, SECRET).names
