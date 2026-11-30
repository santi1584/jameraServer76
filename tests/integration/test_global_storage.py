from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD
from tibia76 import encode_string


def test_failed_global_storage_save_preserves_previous_keys(connect, server_control):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)

    def command(text, acknowledgement):
        admin.send(b"\x96\x01" + encode_string(text))
        admin.wait_for(lambda frame: frame.contains_string(acknowledgement), 15)

    select_keys = "SELECT `key`, `value` FROM global_storage ORDER BY `key`"
    previous = server_control.sql(select_keys)
    assert "760051\t19" in previous.splitlines() and "760052\t-31" in previous.splitlines()
    server_control.sql("""
        CREATE TRIGGER reject_test_storage_write BEFORE INSERT ON global_storage
        FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='injected test storage failure'
    """)
    try:
        command("/closeserver", "Server is now closed.")
        after_failure = server_control.sql(select_keys)
    finally:
        server_control.sql("DROP TRIGGER reject_test_storage_write")
        command("/openserver", "Server is now open.")
    try:
        command("/closeserver", "Server is now closed.")
        assert server_control.sql(select_keys) == previous
    finally:
        command("/openserver", "Server is now open.")
    assert after_failure == previous
