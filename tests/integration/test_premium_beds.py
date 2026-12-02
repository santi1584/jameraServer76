"""Use and inspect a saved house bed with the stock 7.6 protocol."""

import os
import struct
from contextlib import ExitStack

import pytest

from conftest import HOST, PORT, TEST_ACCOUNT, TEST_PASSWORD
from tibia76 import ConnectionClosed, Position, WireItem, fetch_character_list


@pytest.mark.parametrize("password_type", ["plain", "sha1"])
@pytest.mark.parametrize("premium_only", [True, False])
def test_nonpremium_owner_bed(server_control, connect, password_type, premium_only):
    if os.environ.get("JAMERA_TEST_WORLD") == "small":
        house, bed = 70421, Position(115, 142, 7)
        beside = entry = Position(114, 142, 7)
    else:
        house, bed = 4, Position(32341, 32205, 7)
        beside, entry = Position(32340, 32205, 7), Position(32336, 32210, 7)

    sql = server_control.sql

    def stop():
        server_control._compose("stop", "--timeout", "60", "otserv", env_overrides=server_control.baseline)

    with ExitStack() as cleanup:
        cleanup.callback(server_control.restart)
        stop()
        # Readiness and both characters use this synthetic account. Restore the
        # incoming verifier, including a possible earlier Argon2id conversion.
        verifier, scheme = sql(f"SELECT HEX(password),password_scheme FROM accounts WHERE id={TEST_ACCOUNT}").split()
        owner, paid, warnings, last_warning = sql(
            f"SELECT owner,paid,warnings,lastwarning FROM houses WHERE id={house}"
        ).split()
        saved = sql(f"SELECT CONCAT('x',HEX(data)) FROM map_store WHERE house_id={house}")
        # Seed fixtures are unowned. Leave the persisted items aside so this
        # run starts with the empty bed from the OTBM in both worlds.
        assert owner == "0"
        assert sql(f"SELECT COUNT(*) FROM house_lists WHERE house_id={house}") == "0"

        def restore():
            stop()
            restore_blob = ""
            if saved:
                restore_blob = f"INSERT INTO map_store (house_id,data) VALUES ({house},UNHEX('{saved[1:]}'));"
            sql(f"""
                START TRANSACTION;
                UPDATE accounts SET password=UNHEX('{verifier}'),password_scheme={scheme} WHERE id={TEST_ACCOUNT};
                UPDATE houses SET owner={owner},paid={paid},warnings={warnings},lastwarning={last_warning}
                WHERE id={house};
                DELETE FROM map_store WHERE house_id={house};
                {restore_blob}
                COMMIT
            """)

        cleanup.callback(restore)
        credential = "'test'" if password_type == "plain" else "SHA1('test')"
        sql(f"""
            START TRANSACTION;
            UPDATE accounts SET password={credential},password_scheme=0 WHERE id={TEST_ACCOUNT};
            UPDATE houses SET owner=9796 WHERE id={house};
            DELETE FROM map_store WHERE house_id={house};
            UPDATE players SET posx={beside.x},posy={beside.y},posz=7 WHERE id=9796;
            UPDATE players SET posx={entry.x},posy={entry.y},posz=7 WHERE id=9797;
            COMMIT
        """)
        settings = {"PasswordType": password_type, "PremOnlyBeds": premium_only,
                    "freePremium": False, "upgradePasswordsToArgon2id": False}
        server_control.restart(settings)
        assert "Bed Owner" in fetch_character_list(HOST, PORT, TEST_ACCOUNT, TEST_PASSWORD).names
        player = connect("Bed Owner")
        assert player.position == beside
        stack = player.initial_state().tiles[bed].index(WireItem(2487, None))
        player.use_item(bed, 2487, stack)
        try:
            player.wait_for(lambda frame: frame.contains_string("You can not use this object."), 5)
            refused = True
        except ConnectionClosed:
            refused = False
        assert refused == premium_only
        player.close()

        # A fresh process reads the house blob. Inspect before the owner logs
        # back in, since logging in normally wakes the sleeper.
        stop()
        server_control.restart(settings)
        witness = connect("Bed Witness")
        sprite = 2487 if premium_only else 2495
        stack = witness.initial_state().tiles[bed].index(WireItem(sprite, None))
        witness.send(b"\x8c" + bed.pack() + struct.pack("<HB", sprite, stack))
        sleeper = "Nobody" if premium_only else "Bed Owner"
        witness.wait_for(lambda frame: frame.contains_string(f"You see a bed.\n{sleeper} is sleeping there.\n"), 5)
        witness.close()
