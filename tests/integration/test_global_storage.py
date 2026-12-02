from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD
from tibia76 import encode_string


def test_failed_global_storage_save_preserves_previous_keys(connect, server_control):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)

    def command(text, acknowledgement):
        admin.send(b"\x96\x01" + encode_string(text))
        admin.wait_for(lambda frame: frame.contains_string(acknowledgement), 15)

    select_keys = "SELECT `key`, `value` FROM global_storage ORDER BY `key`"
    loaded = server_control.sql(select_keys)
    assert "760051\t19" in loaded.splitlines() and "760052\t-31" in loaded.splitlines()
    server_control.sql("UPDATE global_storage SET value=27 WHERE `key`=760051")
    previous = server_control.sql(select_keys)
    assert previous != loaded
    log_message = "MySQL execute failed (30971, SQLSTATE 45019)"
    previous_errors = server_control.logs().count(log_message)
    server_control.sql("""
        CREATE TRIGGER reject_test_storage_write BEFORE INSERT ON global_storage
        FOR EACH ROW SIGNAL SQLSTATE '45019' SET MYSQL_ERRNO=30971, MESSAGE_TEXT='private-trigger-canary'
    """)
    try:
        command("/closeserver", "Server is now closed.")
        after_failure = server_control.sql(select_keys)
    finally:
        server_control.sql("DROP TRIGGER reject_test_storage_write")
        command("/openserver", "Server is now open.")
    try:
        command("/closeserver", "Server is now closed.")
        assert server_control.sql(select_keys) == loaded
    finally:
        command("/openserver", "Server is now open.")
    assert after_failure == previous
    logs = server_control.logs()
    assert "private-trigger-canary" not in logs, "the database returned a private diagnostic value"
    assert "INSERT INTO `global_storage`" not in logs, "the failed statement exposed its saved values"
    assert logs.count(log_message) > previous_errors


def test_unreadable_global_storage_refuses_startup_and_recovers(connect, server_control):
    import subprocess
    import time

    from conftest import HOST, PORT, STARTUP_TIMEOUT, wait_until_ready
    from tibia76 import ConnectionClosed, LoginError, fetch_character_list

    compose = server_control._compose
    env = server_control.baseline
    original = server_control.sql("SELECT * FROM global_storage ORDER BY `key`")
    assert original
    compose("stop", "otserv", env_overrides=env)
    server_control.sql("RENAME TABLE global_storage TO test_previous_global_storage")
    try:
        compose("up", "-d", "--no-deps", "--no-build", "--force-recreate", "otserv", env_overrides=env)
        cid = compose("ps", "-aq", "otserv", env_overrides=env, capture=True).strip()
        deadline = time.monotonic() + STARTUP_TIMEOUT
        while time.monotonic() < deadline:
            running = subprocess.check_output(
                ["docker", "inspect", "-f", "{{.State.Running}}", cid], text=True).strip()
            if running == "false":
                break
            try:
                fetch_character_list(HOST, PORT, 7600, "test", timeout=1)
            except (OSError, ConnectionClosed, LoginError, TimeoutError):
                time.sleep(0.25)
            else:
                raise AssertionError("world admitted a login with unreadable global storage")
        else:
            raise AssertionError("world did not exit after a global-storage read error")
        assert int(subprocess.check_output(["docker", "wait", cid], text=True)) != 0
        new_logs = server_control.logs()
        assert "Unable to load global script storage" in new_logs
        assert "[Server Save]" not in new_logs
        assert "DELETE FROM `global_storage`" not in new_logs
    finally:
        compose("stop", "otserv", env_overrides=env)
        server_control.sql("RENAME TABLE test_previous_global_storage TO global_storage")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    # Force serialization of the recovered in-memory snapshot.
    assert "760051\t19" in original.splitlines()
    server_control.sql("UPDATE global_storage SET value=27 WHERE `key`=760051")
    assert server_control.sql("SELECT * FROM global_storage ORDER BY `key`") != original
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
    try:
        admin.say("/closeserver")
        admin.wait_for(lambda frame: frame.contains_string("Server is now closed."), 15)
    finally:
        admin.say("/openserver")
        admin.wait_for(lambda frame: frame.contains_string("Server is now open."), 15)
    assert server_control.sql("SELECT * FROM global_storage ORDER BY `key`") == original


def test_empty_global_storage_can_open_world(connect, server_control):
    from conftest import HOST, PORT, STARTUP_TIMEOUT, wait_until_ready

    compose = server_control._compose
    env = server_control.baseline
    original = server_control.sql("SELECT * FROM global_storage ORDER BY `key`")
    compose("stop", "otserv", env_overrides=env)
    server_control.sql("RENAME TABLE global_storage TO test_previous_global_storage")
    try:
        server_control.sql("CREATE TABLE global_storage LIKE test_previous_global_storage")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
        assert connect("Test Two").player_id
    finally:
        compose("stop", "otserv", env_overrides=env)
        server_control.sql("DROP TABLE IF EXISTS global_storage")
        server_control.sql("RENAME TABLE test_previous_global_storage TO global_storage")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
    assert server_control.sql("SELECT * FROM global_storage ORDER BY `key`") == original
