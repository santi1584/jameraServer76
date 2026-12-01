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
