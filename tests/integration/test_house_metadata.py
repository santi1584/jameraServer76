"""Refuse incomplete saved house metadata and restore the stock invitation window."""
import os
import time

import pytest

from tibia76 import Position


def test_house_ownership_and_guest_list_recover_after_read_failure(connect, server_control):
    sql = server_control.sql
    env = server_control.baseline

    def stop():
        server_control._compose("stop", "otserv", env_overrides=env)

    small = os.environ.get("JAMERA_TEST_WORLD") == "small"
    house, tile = (70420, Position(112, 144, 7)) if small else (4, Position(32338, 32207, 7))
    owner = 9701
    paid_until = int(time.time()) + 30 * 86400
    guest = "Save Test 3"
    subowner = "Wire Test"
    stop()
    old_position = list(map(int, sql(f"SELECT posx,posy,posz FROM players WHERE id={owner}").split()))
    sql("CREATE TABLE test_meta_owners AS SELECT * FROM houses")
    sql("CREATE TABLE test_meta_lists AS SELECT * FROM house_lists")
    try:
        # Keep the actual seed table constraints, including cascading guest lists.
        sql(f"REPLACE INTO houses (id,owner,paid,warnings,lastwarning) VALUES ({house},{owner},{paid_until},2,1700000000)")
        sql(f"INSERT INTO house_lists (house_id,listid,list) VALUES ({house},256,'{guest}'),({house},257,'{subowner}')")
        sql(f"UPDATE players SET posx={tile.x},posy={tile.y},posz=7 WHERE id={owner}")
        for table in ("houses", "house_lists"):
            sql(f"RENAME TABLE {table} TO test_meta_hidden")
            try:
                with pytest.raises(RuntimeError, match="otserv exited during restart"):
                    server_control.restart()
                logs = server_control.recent_logs()
                assert "Unable to load persisted house ownership or access lists" in logs
                assert "[Server Save]" not in logs
            finally:
                stop()
                sql(f"RENAME TABLE test_meta_hidden TO {table}")

        server_control.restart()
        landlord = connect("Shutdown Test")
        assert landlord.position == tile
        landlord.say("aleta sio")
        window = landlord.wait_update("house_window")
        assert window[0] == 0 and window[1] > 0 and window[2] == guest
        # A successful stop must write the in-memory values loaded on recovery.
        sql(f"UPDATE houses SET paid=17,warnings=0,lastwarning=1 WHERE id={house}")
        sql(f"UPDATE house_lists SET list='temporary' WHERE house_id={house}")
        stop()
        assert sql(f"SELECT owner,paid,warnings,lastwarning FROM houses WHERE id={house}").split() == [
            str(owner), str(paid_until), "2", "1700000000"]
        assert sql(f"SELECT list FROM house_lists WHERE house_id={house} ORDER BY listid").splitlines() == [guest, subowner]

        sql("DELETE FROM houses")
        assert sql("SELECT COUNT(*) FROM house_lists") == "0"
        server_control.restart()
        assert connect("Test Two").player_id
    finally:
        stop()
        sql("DELETE FROM house_lists")
        sql("DELETE FROM houses")
        sql("INSERT INTO houses SELECT * FROM test_meta_owners")
        sql("INSERT INTO house_lists SELECT * FROM test_meta_lists")
        sql("DROP TABLE test_meta_lists,test_meta_owners")
        sql(f"UPDATE players SET posx={old_position[0]},posy={old_position[1]},posz={old_position[2]} WHERE id={owner}")
        server_control.restart()
