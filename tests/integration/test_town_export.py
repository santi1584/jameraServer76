import json
import runpy
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
fixture = runpy.run_path(str(Path(__file__).parent / "fixtures/small-world/generate.py"))
node = fixture["node"]


@pytest.mark.parametrize("data", [b"", bytes(4), bytes(4) + node(0, bytes(16))])
def test_missing_map_structure_fails_without_emitting_json(tmp_path, data):
    path = tmp_path / "incomplete.otbm"
    path.write_bytes(data)
    result = subprocess.run([sys.executable, str(ROOT / "tools/export-town-areas.py"), str(path)],
                            capture_output=True)
    assert result.returncode != 0
    assert result.stdout == b""


def test_valid_map_without_towns_exports_empty_array(tmp_path):
    path = tmp_path / "empty-world.otbm"
    path.write_bytes(bytes(4) + node(0, bytes(16), [node(2)]))
    result = subprocess.run([sys.executable, str(ROOT / "tools/export-town-areas.py"), str(path)],
                            check=True, capture_output=True)
    assert json.loads(result.stdout) == {"towns": []}


def town(number, name, x):
    encoded = name.encode("latin-1")
    return node(13, struct.pack("<IH", number, len(encoded)) + encoded + struct.pack("<HHB", x, 20, 7))


def test_export_town_areas(tmp_path):
    protected = struct.pack("<BI", 3, 1)
    tiles = [node(5, bytes([x, y]) + protected) for x in (253, 254) for y in (20, 21)]
    tiles += [node(5, bytes([255, 22]) + protected), node(5, bytes([253, 22]))]
    tiles += [node(14, struct.pack("<BBI", 252, 22, 42))]
    area = node(4, struct.pack("<HHB", 0, 0, 7), tiles)
    below = node(4, struct.pack("<HHB", 0, 0, 8), [node(5, bytes([252, 22]) + protected)])
    towns = node(12, children=[town(2, "West", 10), town(1, "Café", 254)])
    house_file = b"fixture-houses.xml"
    map_data = node(2, struct.pack("<BH", 13, len(house_file)) + house_file, [area, below, towns])
    path = tmp_path / "fixture.otbm"
    path.write_bytes(bytes(4) + node(0, struct.pack("<IHHII", 0, 256, 256, 1, 3), [map_data]))
    (tmp_path / house_file.decode()).write_text('<houses><house houseid="42" townid="2"/></houses>')
    result = subprocess.run([sys.executable, str(ROOT / "tools/export-town-areas.py"), str(path)],
                            check=True, capture_output=True, text=True)
    east, west = json.loads(result.stdout)["towns"]
    assert (east["id"], east["name"], east["temple"]) == (1, "Café", {"x": 254, "y": 20, "z": 7})
    assert east["areas"] == [
        {"x1": 253, "y1": 20, "x2": 254, "y2": 21, "z": 7},
        {"x1": 255, "y1": 22, "x2": 255, "y2": 22, "z": 7},
    ]
    assert west["id"] == 2 and west["areas"] == [{"x1": 252, "y1": 22, "x2": 252, "y2": 22, "z": 7}]
    client = subprocess.run([*result.args, "--client-zones"], check=True, capture_output=True, text=True)
    zones = json.loads(client.stdout)
    assert len(zones) == 3
    assert zones[0] == dict(name="Café", mood="town", x1=253, x2=254, y1=20, y2=21, z1=7, z2=7)
    assert zones[-1]["name"] == "West"
