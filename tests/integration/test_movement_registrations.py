"""The shipped step and equipment bindings must resolve to one active handler."""

from pathlib import Path
from xml.etree import ElementTree

from conftest import TEST_ACCOUNT, TEST_PASSWORD
from tibia76 import fetch_character_list


def test_shipped_movement_handlers_are_unambiguous():
    path = Path(__file__).resolve().parents[2] / "data/movements/movements.xml"
    events = ElementTree.parse(path).getroot().findall("movevent")
    expected = {
        ("StepIn", "416", None): "tiles.lua",
        ("StepOut", "417", None): "tiles.lua",
        ("StepOut", "425", None): "tiles.lua",
        ("StepIn", "426", None): "tiles.lua",
        ("StepIn", "446", None): "tiles.lua",
        ("StepOut", "447", None): "tiles.lua",
        ("Equip", "2123", "ring"): "onEquipItem",
        ("DeEquip", "2123", "ring"): "onDeEquipItem",
        ("Equip", "2196", "necklace"): "onEquipItem",
        ("DeEquip", "2196", "necklace"): "onDeEquipItem",
    }
    for key, handler in expected.items():
        matches = [event.get("script") or event.get("function") for event in events
                   if (event.get("event"), event.get("itemid"), event.get("slot")) == key]
        assert matches == [handler], (key, matches)


def test_running_world_registers_movement_once(server, server_control):
    assert fetch_character_list(*server, TEST_ACCOUNT, TEST_PASSWORD).characters
    logs = server_control.logs()
    assert ":: Loading MoveEvents" in logs
    assert "Duplicate move event found:" not in logs
