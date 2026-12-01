import time

import pytest


@pytest.mark.parametrize("count", [1, 457, 913])
def test_logout_saves_every_storage_row(connect, server_control, count):
    # Each tuple is 17 bytes. With commas, 456 tuples cross the 8192-byte
    # threshold. The next tuple starts a new batch and must also be written.
    # Include the ordinary login script's storage key in each fixture.
    rows = [(30009, -1)] + [(100000 + i, 1) for i in range(count - 1)]
    tuples = ",".join(f"(9760,{key},{value})" for key, value in rows)
    server_control.sql(f"""
        DELETE FROM player_storage WHERE player_id=9760;
        INSERT INTO player_storage (player_id, `key`, value) VALUES {tuples};
    """)
    conn = connect("Storage Test", account=7601)
    server_control.sql("UPDATE player_storage SET value=9 WHERE player_id=9760 AND `key`=30009")
    conn.logout()
    conn.wait_closed(10)

    # The socket may close before the final save commits. Wait for the loaded
    # value to reappear to distinguish a completed save from the seed rows.
    deadline = time.monotonic() + 10
    lookup = "SELECT value FROM player_storage WHERE player_id=9760 AND `key`=30009"
    while (observed := server_control.sql(lookup)) != "-1":
        assert time.monotonic() < deadline, f"logout stored {observed!r} for key 30009 instead of -1"
        time.sleep(0.1)
    saved = server_control.sql("SELECT `key`, value FROM player_storage WHERE player_id=9760 ORDER BY `key`")
    assert saved.splitlines() == [f"{key}\t{value}" for key, value in rows]
