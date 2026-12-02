"""Rebuild world.otbm beside this file using the format in iomapotbm.h."""

import struct
from pathlib import Path


def node(kind, properties=b"", children=()):
    # FD quotes literal FD, FE and FF inside properties. FE/FF delimit nodes.
    escaped = bytearray()
    for value in properties:
        if value >= 0xFD:
            escaped.append(0xFD)
        escaped.append(value)
    return bytes([0xFE, kind]) + escaped + b"".join(children) + b"\xff"


def string(value):
    encoded = value.encode("ascii")
    return struct.pack("<H", len(encoded)) + encoded


def world():
    # A single floor of white marble (server item 406), around town 3's temple.
    tiles = []
    for y in range(112, 145):
        for x in range(112, 145):
            if (x, y) == (112, 144):
                tiles.append(node(14, struct.pack("<BBIBH", x, y, 70420, 9, 406)))
            elif (x, y) == (116, 138):
                # Vertical wall for ordinary automatic walking to hang a tapestry.
                tiles.append(node(5, struct.pack("<BBBH", x, y, 9, 406), [node(6, struct.pack("<H", 1049))]))
            else:
                tiles.append(node(5, struct.pack("<BBBH", x, y, 9, 406)))
    area = node(4, struct.pack("<HHB", 0, 0, 7), tiles)
    town = node(13, struct.pack("<I", 3) + string("Test Town") + struct.pack("<HHB", 128, 128, 7))
    attributes = b"\x0b" + string("spawns.xml") + b"\x0d" + string("houses.xml")
    map_data = node(2, attributes, [area, node(12, children=[town])])
    # File identifier, then version, dimensions and item OTB major/minor.
    return bytes(4) + node(0, struct.pack("<IHHII", 0, 256, 256, 1, 3), [map_data])


if __name__ == "__main__":
    Path(__file__).with_name("world.otbm").write_bytes(world())
