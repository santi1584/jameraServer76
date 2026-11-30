"""Client sprite IDs and wire subtype widths from the effective items.otb."""

import functools
import struct
from pathlib import Path


def item_nodes(data):
    # OTB starts with a four-byte identifier. Only root children are items.
    cursor = iter(data[4:])
    nodes = []
    for byte in cursor:
        if byte == 0xFE:
            nodes.append(bytearray())
        elif byte == 0xFF:
            properties = nodes.pop()
            if len(nodes) == 1:
                yield properties
        else:
            nodes[-1].append(next(cursor) if byte == 0xFD else byte)
    if nodes:
        raise ValueError("unfinished OTB node")


@functools.lru_cache(maxsize=1)
def item_widths():
    root = Path(__file__).resolve().parents[2]
    path = Path("data/items/items.otb")
    overlay = root / "overrides" / path
    data = (overlay if overlay.is_file() else root / path).read_bytes()
    widths = {}
    for properties in item_nodes(data):
        group, flags = struct.unpack_from("<BI", properties)
        # NetworkMessage::AddItem writes a byte for stacks, splashes and fluids.
        has_subtype = bool(flags & 128) or group in (11, 12)
        offset = 5
        while offset < len(properties):
            attribute, size = struct.unpack_from("<BH", properties, offset)
            offset += 3
            if attribute == 0x11:
                sprite_id, = struct.unpack_from("<H", properties, offset)
                if widths.setdefault(sprite_id, has_subtype) != has_subtype:
                    raise ValueError(f"ambiguous wire subtype for sprite {sprite_id}")
            offset += size
    return widths
