#!/usr/bin/env python3
"""Export surface protection and house tiles from a 7.6 OTBM as town rectangles."""

import argparse
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from itertools import groupby
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(b"[\xfd-\xff]")


def nodes(path, wanted=None):
    """Yield node headers and their unescaped properties without retaining a tree."""
    data = path.read_bytes()
    cursor = 4
    parents = []
    while cursor < len(data):
        byte = data[cursor]
        cursor += 1
        if byte == 0xFF and parents:
            parents.pop()
            continue
        if byte != 0xFE or cursor == len(data):
            raise ValueError(f"{path}: invalid node at byte {cursor - 1}")
        kind = data[cursor]
        cursor += 1
        keep = wanted is None or kind in wanted
        pieces = []
        while True:
            marker = MARKER.search(data, cursor)
            if marker is None:
                raise ValueError(f"{path}: unfinished node")
            end = marker.start()
            if keep:
                pieces.append(data[cursor:end])
            cursor = end
            if data[end] != 0xFD:
                break
            if end + 1 == len(data):
                raise ValueError(f"{path}: unfinished escape")
            if keep:
                pieces.append(data[end + 1:end + 2])
            cursor += 2
        if keep:
            yield len(parents), parents[-1] if parents else None, kind, b"".join(pieces)
        parents.append(kind)
    if parents:
        raise ValueError(f"{path}: unfinished tree")


def subtyped_items(path):
    result = set()
    for depth, _, group, props in nodes(path):
        if depth != 1:
            continue
        flags, = struct.unpack_from("<I", props)
        if not (flags & 128 or group in (11, 12)):
            continue
        offset = 4
        while offset < len(props):
            tag, size = struct.unpack_from("<BH", props, offset)
            offset += 3
            if tag == 0x10:
                result.add(struct.unpack_from("<H", props, offset)[0])
            offset += size
    return result


def house_filename(props):
    offset = 0
    filename = None
    while offset < len(props):
        tag, size = struct.unpack_from("<BH", props, offset)
        offset += 3
        if tag not in (1, 11, 13) or offset + size > len(props):
            raise ValueError("invalid map-data attribute")
        if tag == 13:
            filename = props[offset:offset + size].decode("latin-1")
        offset += size
    return filename


def is_protected(props, offset, subtypes):
    protected = False
    while offset < len(props):
        tag = props[offset]
        offset += 1
        if tag == 3:
            flags, = struct.unpack_from("<I", props, offset)
            protected |= bool(flags & 1)
            offset += 4
        elif tag == 9:
            item, = struct.unpack_from("<H", props, offset)
            offset += 2 + (item in subtypes)
        else:
            raise ValueError(f"unknown tile attribute {tag}")
    if offset != len(props):
        raise ValueError("truncated inline item")
    return protected


def rectangles(points):
    """Merge matching horizontal runs on consecutive rows of the same floor."""
    active = {}
    result = []
    previous_row = None
    for (z, y), row in groupby(sorted(points), key=lambda point: point[:2]):
        if previous_row != (z, y - 1):
            active = {}
        next_active = {}
        for _, run in groupby(enumerate(row), key=lambda entry: entry[1][2] - entry[0]):
            xs = [point[2] for _, point in run]
            span = xs[0], xs[-1]
            rect = active.get(span)
            if rect is None:
                rect = dict(x1=span[0], y1=y, x2=span[1], y2=y, z=z)
                result.append(rect)
            else:
                rect["y2"] = y
            next_active[span] = rect
        active = next_active
        previous_row = z, y
    return result


def export(map_path, houses_path, item_path):
    subtypes = subtyped_items(item_path)
    towns = {}
    tiles = {}
    filename = None
    root = False
    map_data = False
    for depth, parent, kind, props in nodes(map_path, {0, 1, 2, 4, 5, 13, 14}):
        if depth == 0:
            if root or kind not in (0, 1):
                raise ValueError("invalid OTBM root")
            version, _, _, _, _ = struct.unpack("<IHHII", props)
            if version > 2:
                raise ValueError(f"unsupported OTBM version {version}")
            root = True
        elif depth == 1 and kind == 2 and parent in (0, 1):
            if map_data:
                raise ValueError("duplicate OTBM map-data node")
            map_data = True
            filename = house_filename(props)
        elif kind == 4 and parent == 2:
            area_x, area_y, z = struct.unpack("<HHB", props)
        elif kind in (5, 14) and parent == 4 and z <= 7:
            dx, dy = struct.unpack_from("<BB", props)
            point = z, area_y + dy, area_x + dx
            if kind == 14:
                house, = struct.unpack_from("<I", props, 2)
                tiles[point] = house
            elif is_protected(props, 2, subtypes):
                tiles[point] = None
        elif kind == 13 and parent == 12:
            tid, size = struct.unpack_from("<IH", props)
            x, y, floor = struct.unpack("<HHB", props[6 + size:])
            towns[tid] = dict(id=tid, name=props[6:6 + size].decode("latin-1"), temple=dict(x=x, y=y, z=floor))

    if not root or not map_data:
        raise ValueError("missing OTBM root or map-data node")

    house_towns = {}
    if any(house is not None for house in tiles.values()):
        if houses_path is None:
            if not filename:
                raise ValueError("map has houses but no house file; supply --houses")
            houses_path = map_path.parent / filename
        for house in ET.parse(houses_path).getroot().findall("house"):
            house_towns[int(house.attrib["houseid"])] = int(house.attrib["townid"])

    areas = defaultdict(set)
    for point, house in tiles.items():
        _, y, x = point
        if house is not None:
            tid = house_towns.get(house)
            if tid not in towns:
                raise ValueError(f"house {house} has no matching map town")
        else:
            if not towns:
                raise ValueError("protected tiles found without a map town")
            tid = min(towns, key=lambda n: ((towns[n]["temple"]["x"] - x)**2 +
                                           (towns[n]["temple"]["y"] - y)**2, n))
        areas[tid].add(point)
    for tid, town in towns.items():
        town["areas"] = rectangles(areas[tid])
    return {"towns": [towns[tid] for tid in sorted(towns)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path, nargs="?", default=ROOT / "data/world/world.otbm")
    parser.add_argument("--client-zones", action="store_true",
                        help="emit the flat zones array used by otclient-web music")
    parser.add_argument("--houses", type=Path, help="override the house XML filename in the map")
    overlay = ROOT / "overrides/data/items/items.otb"
    parser.add_argument("--items", type=Path, default=overlay if overlay.exists() else ROOT / "data/items/items.otb")
    args = parser.parse_args()
    try:
        result = export(args.map, args.houses, args.items)
    except (OSError, ValueError, struct.error, ET.ParseError, KeyError) as error:
        parser.exit(1, f"Could not export town areas: {error}\n")
    if args.client_zones:
        result = [dict(name=town["name"], mood="town", x1=a["x1"], x2=a["x2"],
                       y1=a["y1"], y2=a["y2"], z1=a["z"], z2=a["z"])
                  for town in result["towns"] for a in town["areas"]]
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    main()
