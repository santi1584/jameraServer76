"""Ordinary punctuation in a staff waypoint survives creation, lookup and deletion."""

from uuid import uuid4

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD
from test_walk import step_somewhere


def test_quoted_waypoint_roundtrip(connect, server_control):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
    position = admin.position
    name = 'dock "west" ' + uuid4().hex[:8]
    encoded = name.encode("ascii").hex()
    where = f"name=UNHEX('{encoded}')"
    try:
        admin.say("/sw " + name)
        _, acknowledgement = admin.wait_update("text", lambda event: name in event[1])
        assert "was sucessfully created." in acknowledgement
        saved = server_control.sql(f"SELECT HEX(name),x,y,z FROM waypoints WHERE {where}")
        assert saved.split() == [encoded.upper(), *map(str, position)]
        _, departure = step_somewhere(admin)
        assert departure.to_pos != position
        admin.say("/gw " + name)
        admin.say("/dw " + name)
        deleted = f'The Waypoint: "{name}" was deleted sucessfully!'
        admin.wait_for(lambda frame: frame.contains_string(deleted), 10)
        admin.logout()
        admin.wait_closed(10)
        returned = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
        assert returned.position == position
        assert server_control.sql(f"SELECT COUNT(*) FROM waypoints WHERE {where}") == "0"
    finally:
        server_control.sql(f"DELETE FROM waypoints WHERE {where}")


def test_missing_waypoint_read_keeps_staff_text_out_of_process_logs(connect, server_control):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
    marker = "private-read-canary"
    diagnostic = "MySQL read failed (1146, SQLSTATE 42S02)"
    previous = server_control.logs().count(diagnostic)
    server_control.sql("RENAME TABLE waypoints TO private_test_waypoints")
    try:
        admin.say("/gw " + marker)
        admin.wait_update("text", lambda event: marker in event[1] and "does not exist" in event[1], 10)
        logs = server_control.logs()
        assert marker not in logs, "a refused result read exposed the staff member's text"
        assert logs.count(diagnostic) == previous + 1
    finally:
        server_control.sql("RENAME TABLE private_test_waypoints TO waypoints")
