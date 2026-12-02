"""An offline account update must preserve the owner's dormant conditions."""

from contextlib import contextmanager
import os

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD, HOST, PORT, STARTUP_TIMEOUT, wait_until_ready


@contextmanager
def rental(server):
    if os.environ.get("JAMERA_TEST_WORLD") != "small":
        try:
            yield False
        finally:
            server.restart()  # Remove the ephemeral NPC even if an assertion fails.
        return
    # The shipped full map has no rents. The fixture has one 20-gold rental.
    compose = server._compose
    env = server.baseline
    compose("stop", "otserv", env_overrides=env)
    saved = server.sql("SELECT id,owner,paid,warnings,lastwarning FROM houses WHERE id=70420")
    access = server.sql("SELECT CONCAT(listid, ':', HEX(list)) FROM house_lists WHERE house_id=70420")
    try:
        server.sql("REPLACE INTO houses (id,owner,paid,warnings,lastwarning) VALUES (70420,9810,0,0,0)")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)
        yield True
    finally:
        compose("stop", "otserv", env_overrides=env)
        server.sql("DELETE FROM houses WHERE id=70420")
        if saved:
            fields = ",".join(str(int(field)) for field in saved.split())
            server.sql(f"INSERT INTO houses (id,owner,paid,warnings,lastwarning) VALUES ({fields})")
            for row in access.splitlines():
                list_id, contents = row.split(":")
                server.sql(f"INSERT INTO house_lists VALUES (70420,{int(list_id)},UNHEX('{contents}'))")
        compose("start", "otserv", env_overrides=env)
        wait_until_ready(HOST, PORT, STARTUP_TIMEOUT)


def test_offline_updates_preserve_a_real_spell_condition(connect, server_control):
    sql = server_control.sql
    blob = "SELECT HEX(conditions) FROM players WHERE id=9810"
    balance = "SELECT balance FROM players WHERE id=9810"
    sql("UPDATE players SET balance=100, conditions='', mana=100 WHERE id IN (9810,9811)")
    with rental(server_control) as has_rent:
        owner = connect("Condition Owner", account=7601)
        owner.say("utevo lux")
        owner.wait_update("effect", lambda event: event == (owner.position, 13))
        owner.logout()
        owner.wait_closed(10)
        before = sql(blob)
        assert before, "the ordinary logout must persist the active spell"

        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
        expected = 100
        if has_rent:
            admin.say("/closeserver")
            admin.wait_for(lambda frame: frame.contains_string("Server is now closed."), 20)
            try:
                expected -= 20
                assert int(sql(balance)) == expected
                assert int(sql("SELECT paid FROM houses WHERE id=70420 AND owner=9810")) > 0
                assert sql(blob) == before
            finally:
                admin.say("/openserver")
                admin.wait_for(lambda frame: frame.contains_string("Server is now open."), 20)

        donor = connect("Condition Donor", account=7601)
        admin.say("/s ConditionProbe")
        admin.wait_update("creature_add", lambda entry: entry[1].name == "Condition Probe")

        def ask(message, answer):
            admin.say(message)
            reply = admin.wait_update("speech", lambda event: event.name == "Condition Probe", timeout=10)
            assert reply.text == answer

        ask("transfer one", "Transfer result 1")
        assert int(sql(balance)) == expected + 1
        assert sql(blob) == before

        restored = connect("Condition Owner", account=7601)
        ask("check light", "Light result 1")
        ask("transfer one", "Transfer result 1")
        ask("check light", "Light result 1")
        restored.logout()
        restored.wait_closed(10)

        assert int(sql(balance)) == expected + 2
        assert sql(blob)

        sql("UPDATE players SET conditions='' WHERE id=9810")
        ask("transfer one", "Transfer result 1")
        assert int(sql(balance)) == expected + 3
        assert sql(blob) == ""
        donor.logout()
        donor.wait_closed(10)
        assert sql("SELECT balance FROM players WHERE id=9811") == "97"
