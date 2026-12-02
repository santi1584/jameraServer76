"""Stock player stats and config reload must use a supported experience formula."""
import pytest

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD


def test_rejected_formula_reload_preserves_previous_configuration(connect, server_control):
    with server_control.config({"ExpFormulaType": "tibianic"}):
        server_control.sql("UPDATE players SET experience=0 WHERE id=9828 AND account_id=7600")
        admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)

        def reload(assignment):
            server_control._compose(
                "exec", "-T", "otserv", "sh", "-c",
                """printf '\n%s\n' "$1" >> /tmp/otserv/config.lua""", "fixture", assignment,
                env_overrides=server_control.baseline,
            )
            admin.say("/reload config")
            replies = {"Reloaded config.", "Config reload failed."}
            return admin.wait_update("text", lambda event: event[1] in replies)[1]

        try:
            for value in ('"origina1"', 'false', '{}', '37'):
                assert reload('ExpFormulaType = ' + value) == "Config reload failed."
            actor = connect("Formula Fixture")
            assert actor.initial_state().stats.experience == 238
        finally:
            assert reload('ExpFormulaType = "original"') == "Reloaded config."


@pytest.mark.parametrize(("formula", "minimum"), [("original", 4200), ("tibianic", 238), ("mastercores", 250)])
def test_supported_level_eight_thresholds(connect, server_control, formula, minimum):
    with server_control.config({"ExpFormulaType": formula}):
        server_control.sql("UPDATE players SET experience=0 WHERE id=9828 AND account_id=7600")
        actor = connect("Formula Fixture")
        stats = actor.initial_state().stats
        assert (stats.level, stats.experience, stats.level_percent) == (8, minimum, 0)


def test_invalid_formula_exits_before_loading_player_state(server_control):
    before = server_control.sql("SELECT experience,level FROM players WHERE id=9828")
    try:
        with pytest.raises(RuntimeError, match="otserv exited during restart"):
            server_control.restart({"ExpFormulaType": "origina1"})
        assert "Invalid ExpFormulaType" in server_control.recent_logs()
        assert server_control.sql("SELECT experience,level FROM players WHERE id=9828") == before
    finally:
        server_control.restart()


def test_invalid_primary_configuration_takes_precedence_over_home(server_control):
    # Both files deliberately fail before a database connection. Their separate
    # diagnostics prove which file the real startup path opened.
    output = server_control._compose(
        "exec", "-T", "otserv", "sh", "-ec",
        """
        work=$(mktemp -d)
        cd "$work"
        mkdir .otserv
        echo 'ExpFormulaType = "bad-secondary"' > .otserv/selected.lua
        echo 'this is invalid Lua' > selected.lua
        env HOME="$work" /app/otserv -r selected.pid -c selected.lua </dev/null 2>&1 && exit 2 || test "$?" -eq 1
        test -f selected.pid && test ! -s selected.pid
        echo SYMLINK_CONTROL
        mv selected.lua rejected.lua
        ln -s missing-target selected.lua
        env HOME="$work" /app/otserv -r selected.pid -c selected.lua </dev/null 2>&1 && exit 2 || test "$?" -eq 1
        test -f selected.pid && test ! -s selected.pid
        echo FALLBACK_CONTROL
        mv selected.lua dangling-link
        env HOME="$work" /app/otserv -r selected.pid -c selected.lua </dev/null 2>&1 && exit 2 || test "$?" -eq 1
        test -f selected.pid && test ! -s selected.pid
        """,
        env_overrides=server_control.baseline, capture=True,
    )
    primary_cases, fallback = output.split("FALLBACK_CONTROL")
    for primary in primary_cases.split("SYMLINK_CONTROL"):
        assert "Unable to load selected.lua" in primary
        assert "Invalid ExpFormulaType" not in primary
    assert "Invalid ExpFormulaType" in fallback
    assert "/.otserv/selected.lua" in fallback
