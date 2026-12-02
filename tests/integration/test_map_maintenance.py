"""A completed manual map clean returns control to the game dispatcher."""

import re

from conftest import DEV_ACCOUNT, DEV_CHARACTER, DEV_PASSWORD


def test_clean_map_reports_its_count_and_keeps_serving(connect, server_control):
    admin = connect(DEV_CHARACTER, account=DEV_ACCOUNT, password=DEV_PASSWORD)
    admin.say("/clean")
    _, message = admin.wait_update("text", lambda event: re.fullmatch(
        r"Cleaned [0-9]+ items from the map", event[1]), timeout=30)
    assert ":: " + message in server_control.logs()
    admin.say("Maintenance complete")
    speech = admin.wait_update("speech", lambda event: event.text == "Maintenance complete")
    assert speech.name == admin.character
    player = connect("Test Three")
    assert player.initial_state().stats.health > 0
