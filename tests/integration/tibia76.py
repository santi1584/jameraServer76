"""Minimal Tibia 7.6 client for the integration tests (stdlib only).

Wire format, as implemented by this server (source 7.6/connection.cpp,
protocol.cpp, outputmessage.h, protocollogin.cpp, protocol76.cpp):

* Every packet in both directions is a frame: a little-endian u16 body
  length followed by the body. There is no checksum and no encryption
  (no RSA, no XTEA) in 7.6.
* Login server and game server share one port (7171 in the container). The
  first byte of the first frame on a connection picks the protocol: 0x01
  login, 0x0A game, 0xFF status.
* Login request (0x01): u16 client OS, u16 version (761), 12 bytes of
  dat/spr/pic signatures (ignored), u32 account, string password. The reply
  is 0x14 MOTD string, 0x64 character list, u16 premium days, or 0x0A error
  string. The server closes the connection after replying.
* Game request (0x0A): u16 client OS, u16 version (761), u8 GM flag, u32
  account, string character name, string password. A wrong password closes
  the connection without a reply; other refusals send 0x14 (or 0x16 for the
  waiting list) with a message.
* Strings are a u16 length followed by Latin-1 bytes. Positions are u16 x,
  u16 y, u8 z.

The server batches output: one server frame can hold several messages
(opcodes) back to back. initial_state() decodes the initial map, inventory,
stats and skills using the same items.otb as the server. Subsequent frames
are timestamped, and movement helpers search for known positions and IDs.
"""

from __future__ import annotations

import enum
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Callable, List, NamedTuple, Optional

from otb import item_widths

CLIENT_VERSION = 761
CLIENT_OS = 2  # Windows client

# Client -> server game opcodes (Protocol76::parsePacket).
OP_LOGOUT = 0x14
OP_PING = 0x1E
OP_STOP_WALK = 0x69
OP_TURN_NORTH = 0x6F  # 0x6F-0x72: turn north, east, south, west

# Server -> client game opcodes used here.
OP_SELF_INFO = 0x0A
OP_GM_ACTIONS = 0x0B
OP_LOGIN_ERROR = 0x14
OP_WAITING_LIST = 0x16
OP_MAP_DESCRIPTION = 0x64
OP_CREATURE_TURN = 0x6B
OP_MOVE_CREATURE = 0x6D
OP_TEXT_MESSAGE = 0xB4
OP_CANCEL_WALK = 0xB5


class Direction(enum.IntEnum):
    NORTH = 0
    EAST = 1
    SOUTH = 2
    WEST = 3

    @property
    def move_opcode(self) -> int:
        """0x65 north, 0x66 east, 0x67 south, 0x68 west."""
        return 0x65 + int(self)

    @property
    def turn_opcode(self) -> int:
        """0x6F north, 0x70 east, 0x71 south, 0x72 west."""
        return OP_TURN_NORTH + int(self)

    @property
    def opposite(self) -> "Direction":
        return Direction((int(self) + 2) % 4)

    @property
    def delta(self):
        return {
            Direction.NORTH: (0, -1),
            Direction.EAST: (1, 0),
            Direction.SOUTH: (0, 1),
            Direction.WEST: (-1, 0),
        }[self]


class Position(NamedTuple):
    x: int
    y: int
    z: int

    def moved(self, direction: Direction) -> "Position":
        dx, dy = direction.delta
        return Position(self.x + dx, self.y + dy, self.z)

    def pack(self) -> bytes:
        return struct.pack("<HHB", self.x, self.y, self.z)


# Player::sendCancelMessage texts that come with the cancel-walk (0xB5) when
# the server refuses a step: the tile is taken by a creature or not walkable.
STEP_REFUSED_TEXTS = ("There is not enough room.", "Sorry, not possible.")


class StepRefused(Exception):
    """The server refused a step (cancel-walk) instead of moving us."""

    def __init__(self, frame: "Frame", position: "Position"):
        super().__init__(f"step from {tuple(position)} refused")
        self.frame = frame
        self.position = position


class ProtocolError(Exception):
    """The server sent something this client cannot make sense of."""


class LoginError(Exception):
    """The server refused a login. `message` is the server's text, if any."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ConnectionClosed(Exception):
    """The server closed the connection. `closed_at` is a monotonic time."""

    def __init__(self, closed_at: float, reason: str = "connection closed by server"):
        super().__init__(reason)
        self.closed_at = closed_at


@dataclass(frozen=True)
class Frame:
    """One server frame (body without the length header)."""

    payload: bytes
    received_at: float  # time.monotonic() when the whole frame had arrived

    @property
    def opcode(self) -> Optional[int]:
        """First opcode in the frame. Later messages may follow it."""
        return self.payload[0] if self.payload else None

    def contains_string(self, text: str) -> bool:
        """True if `text` appears as a protocol string (u16 length + bytes)."""
        raw = text.encode("latin-1")
        return struct.pack("<H", len(raw)) + raw in self.payload


@dataclass(frozen=True)
class Character:
    name: str
    world: str
    ip: str
    port: int


@dataclass(frozen=True)
class CharacterList:
    motd: Optional[str]
    characters: List[Character]
    premium_days: int

    @property
    def names(self) -> List[str]:
        return [c.name for c in self.characters]


@dataclass(frozen=True)
class MoveEvent:
    """The server reported that our own creature moved (0x6D)."""

    frame: Frame
    from_pos: Position
    to_pos: Position
    stackpos: int

    @property
    def received_at(self) -> float:
        return self.frame.received_at


# --------------------------------------------------------------------------
# Encoding / decoding helpers
# --------------------------------------------------------------------------


def encode_string(value: str) -> bytes:
    raw = value.encode("latin-1")
    return struct.pack("<H", len(raw)) + raw


def frame_bytes(payload: bytes) -> bytes:
    return struct.pack("<H", len(payload)) + payload


class Reader:
    """Little-endian cursor over a frame body."""

    def __init__(self, data: bytes, pos: int = 0):
        self.data = data
        self.pos = pos

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def _take(self, n: int) -> bytes:
        if self.remaining() < n:
            raise ProtocolError(
                f"truncated frame: wanted {n} bytes at offset {self.pos}, "
                f"have {self.remaining()}"
            )
        chunk = self.data[self.pos : self.pos + n]
        self.pos += n
        return chunk

    def u8(self) -> int:
        return self._take(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self._take(2))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self._take(4))[0]

    def string(self) -> str:
        return self._take(self.u16()).decode("latin-1")

    def position(self) -> Position:
        return Position(*struct.unpack("<HHB", self._take(5)))

    def skip(self, n: int) -> None:
        self._take(n)


class WireItem(NamedTuple):
    sprite_id: int
    subtype: Optional[int]


class VisibleCreature(NamedTuple):
    name: str
    position: Position
    health_percent: int
    direction: int


class PlayerStats(NamedTuple):
    health: int
    max_health: int
    free_capacity: int
    experience: int
    level: int
    level_percent: int
    mana: int
    max_mana: int
    magic_level: int
    magic_percent: int
    soul: int

    @classmethod
    def read(cls, reader):
        return cls(reader.u16(), reader.u16(), reader.u16(), reader.u32(),
                   reader.u16(), reader.u8(), reader.u16(), reader.u16(),
                   reader.u8(), reader.u8(), reader.u8())


class OpenContainer(NamedTuple):
    window: int
    sprite_id: int
    name: str
    capacity: int
    has_parent: bool
    items: list[WireItem]


class Speech(NamedTuple):
    name: str
    kind: int
    position: Optional[Position]
    channel: Optional[int]
    text: str


def read_creature(reader, marker, position, known_names):
    if marker == 0x61:
        known_names.pop(reader.u32(), None)
        creature_id, name = reader.u32(), reader.string()
        known_names[creature_id] = name
    else:
        creature_id = reader.u32()
        if creature_id not in known_names:
            raise ProtocolError(f"unknown creature reference {creature_id}")
        name = known_names[creature_id]
    health, direction = reader.u8(), reader.u8()
    reader.skip(4 if reader.u8() else 2)  # outfit colors or item sprite
    reader.skip(6)  # light, speed, skull, party shield
    return creature_id, VisibleCreature(name, position, health, direction)


def interaction_updates(frame, known_names):
    """Decode ordinary post-login actions from message boundaries."""
    reader = Reader(frame.payload)
    while reader.remaining():
        opcode = reader.u8()
        if opcode == 0xEA:
            npc, count = reader.u32(), reader.u8()
            if count > 24:
                raise ProtocolError("too many NPC keyword hints")
            yield "npc_keywords", (npc, [reader.string() for _ in range(count)])
        elif opcode == 0x6E:
            window, sprite, name = reader.u8(), reader.u16(), reader.string()
            capacity, parent, size = reader.u8(), reader.u8(), reader.u8()
            contents = [read_item(reader, reader.u16()) for _ in range(size)]
            yield "container_open", OpenContainer(window, sprite, name, capacity, bool(parent), contents)
        elif opcode == 0x6F:
            yield "container_close", reader.u8()
        elif opcode == 0x70:
            yield "container_add", (reader.u8(), read_item(reader, reader.u16()))
        elif opcode == 0x71:
            yield "container_update", (reader.u8(), reader.u8(), read_item(reader, reader.u16()))
        elif opcode == 0x72:
            yield "container_remove", (reader.u8(), reader.u8())
        elif opcode in (0x78, 0x79):
            slot = reader.u8()
            yield "inventory", (slot, read_item(reader, reader.u16()) if opcode == 0x78 else None)
        elif opcode == 0xAA:
            name, kind = reader.string(), reader.u8()
            position = reader.position() if kind in (1, 2, 3, 0x10, 0x11) else None
            channel = reader.u16() if kind in (5, 0x0A, 0x0C, 0x0E) else None
            if kind == 6:
                reader.u32()  # elapsed time on the rule violations channel
            yield "speech", Speech(name, kind, position, channel, reader.string())
        elif opcode == 0x83:
            yield "effect", (reader.position(), reader.u8())
        elif opcode == 0x84:
            yield "animated_text", (reader.position(), reader.u8(), reader.string())
        elif opcode == 0x85:
            yield "distance_effect", (reader.position(), reader.position(), reader.u8())
        elif opcode == 0x86:
            yield "creature_square", (reader.u32(), reader.u8())
        elif opcode == 0x8C:
            yield "creature_health", (reader.u32(), reader.u8())
        elif opcode == 0x8F:
            yield "creature_speed", (reader.u32(), reader.u16())
        elif opcode == 0x90:
            yield "creature_skull", (reader.u32(), reader.u8())
        elif opcode == 0x91:
            yield "creature_shield", (reader.u32(), reader.u8())
        elif opcode == 0x97:
            yield "house_window", (reader.u8(), reader.u32(), reader.string())
        elif opcode == 0xA3:
            yield "target_cleared", None
        elif opcode == 0xA0:
            yield "stats", PlayerStats.read(reader)
        elif opcode == 0xA1:
            yield "skills", [(reader.u8(), reader.u8()) for _ in range(7)]
        elif opcode == 0xB4:
            yield "text", (reader.u8(), reader.string())
        elif opcode == 0x6D:
            yield "move", (reader.position(), reader.u8(), reader.position())
        elif opcode == 0x6A:
            position, marker = reader.position(), reader.u16()
            if marker in (0x61, 0x62):
                yield "creature_add", read_creature(reader, marker, position, known_names)
            else:
                yield "tile_add", (position, read_item(reader, marker))
        elif opcode == 0x6B:
            position, stack, thing = reader.position(), reader.u8(), reader.u16()
            if thing == 0x63:
                yield "turn", (position, stack, reader.u32(), reader.u8())
            else:
                yield "tile_update", (position, stack, read_item(reader, thing))
        elif opcode == 0x6C:
            yield "tile_remove", (reader.position(), reader.u8())
        elif opcode == 0x1E:
            yield "ping", None
        elif opcode == 0x82:
            yield "world_light", (reader.u8(), reader.u8())
        elif opcode == 0x8D:
            yield "creature_light", (reader.u32(), reader.u8(), reader.u8())
        elif opcode == 0xA2:
            yield "icons", reader.u8()
        else:
            raise ProtocolError(f"unsupported interaction opcode 0x{opcode:02x} at {reader.pos - 1}")


@dataclass
class InitialState:
    # Tile stack order is significant. Integers identify creatures in the table.
    tiles: dict[Position, list]
    creatures: dict[int, VisibleCreature]
    inventory: dict[int, Optional[WireItem]]
    stats: PlayerStats
    skills: list[tuple[int, int]]
    effects: list[tuple[Position, int]]
    capabilities: Optional[int] = None


def read_item(reader, sprite_id):
    widths = item_widths()
    if sprite_id not in widths:
        raise ProtocolError(f"unknown sprite {sprite_id} at offset {reader.pos - 2}")
    return WireItem(sprite_id, reader.u8() if widths[sprite_id] else None)


def read_map(reader, center):
    if center.z > 15:
        raise ProtocolError(f"invalid map floor {center.z}")
    tiles = {}
    creatures = {}
    known_names = {}
    floors = range(7, -1, -1) if center.z <= 7 else range(center.z - 2, min(15, center.z + 2) + 1)
    skip = 0
    for z in floors:
        offset = center.z - z
        for x in range(center.x - 8 + offset, center.x + 10 + offset):
            for y in range(center.y - 6 + offset, center.y + 8 + offset):
                if skip:
                    skip -= 1
                    continue
                pos = Position(x & 0xFFFF, y & 0xFFFF, z)
                stack = []
                marker = reader.u16()
                while marker < 0xFF00:
                    if len(stack) == 10:
                        raise ProtocolError(f"more than ten things at {pos}")
                    if marker in (0x61, 0x62):
                        creature_id, creature = read_creature(reader, marker, pos, known_names)
                        creatures[creature_id] = creature
                        stack.append(creature_id)
                    else:
                        stack.append(read_item(reader, marker))
                    marker = reader.u16()
                if stack:
                    tiles[pos] = stack
                skip = marker & 0xFF
    if skip:
        raise ProtocolError("empty tile run extends past the map description")
    return tiles, creatures


def find_self_move(payload: bytes, from_pos: Position):
    """Find a 0x6D move-creature message whose origin is `from_pos`.

    Layout: 0x6D, old position, u8 old stackpos, new position. Anchoring on
    the known origin makes a false match in unrelated bytes (map data,
    other messages) very unlikely; the destination must also be adjacent.
    Returns (stackpos, to_pos) or None.
    """
    needle = bytes([OP_MOVE_CREATURE]) + from_pos.pack()
    start = 0
    while True:
        idx = payload.find(needle, start)
        if idx < 0:
            return None
        end = idx + len(needle) + 1 + 5
        if end <= len(payload):
            stackpos = payload[idx + len(needle)]
            to_pos = Position(*struct.unpack("<HHB", payload[idx + len(needle) + 1 : end]))
            if (
                to_pos != from_pos
                and abs(to_pos.x - from_pos.x) <= 1
                and abs(to_pos.y - from_pos.y) <= 1
                and abs(to_pos.z - from_pos.z) <= 1
            ):
                return stackpos, to_pos
        start = idx + 1


def find_creature_turn(payload: bytes, creature_id: int, direction: "Direction") -> Optional[int]:
    """Find a 0x6B creature-turn message for `creature_id` facing
    `direction`. Returns its offset in `payload`, or None.

    Layout (Protocol76::sendCreatureTurn): 0x6B, position, u8 stackpos,
    u16 0x63, u32 creature id, u8 direction.
    """
    needle = struct.pack("<HIB", 0x63, creature_id, int(direction))
    start = 0
    while True:
        idx = payload.find(needle, start)
        if idx < 0:
            return None
        if idx >= 7 and payload[idx - 7] == OP_CREATURE_TURN:
            return idx - 7
        start = idx + 1


def parse_character_list(payload: bytes) -> CharacterList:
    r = Reader(payload)
    motd = None
    while r.remaining():
        op = r.u8()
        if op == 0x0A:
            raise LoginError(r.string())
        if op == 0x14:
            motd = r.string()
        elif op == 0x64:
            count = r.u8()
            chars = []
            for _ in range(count):
                name = r.string()
                world = r.string()
                ip = socket.inet_ntoa(struct.pack("<I", r.u32()))
                port = r.u16()
                chars.append(Character(name, world, ip, port))
            premium = r.u16()
            return CharacterList(motd, chars, premium)
        else:
            raise ProtocolError(f"unexpected login opcode 0x{op:02X}")
    raise ProtocolError("login reply had no character list")


# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------


class FramedSocket:
    """A TCP connection that sends and receives length-prefixed frames.

    Received bytes are buffered across timeouts, so a timeout never loses
    part of a frame.
    """

    def __init__(self, host: str, port: int, connect_timeout: float = 10.0):
        self.sock = socket.create_connection((host, port), timeout=connect_timeout)
        # Send our small packets immediately; the tests time server replies.
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._buf = bytearray()
        self.closed_at: Optional[float] = None

    def send(self, payload: bytes) -> float:
        """Send one frame. Returns time.monotonic() just before sending."""
        if self.closed_at is not None:
            raise ConnectionClosed(self.closed_at)
        sent_at = time.monotonic()
        try:
            self.sock.sendall(frame_bytes(payload))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.closed_at = self.closed_at or time.monotonic()
            raise ConnectionClosed(self.closed_at)
        return sent_at

    def _pop_frame(self, now: float) -> Optional[Frame]:
        if len(self._buf) < 2:
            return None
        size = struct.unpack_from("<H", self._buf)[0]
        if len(self._buf) < 2 + size:
            return None
        payload = bytes(self._buf[2 : 2 + size])
        del self._buf[: 2 + size]
        return Frame(payload, now)

    def recv_frame(self, timeout: float) -> Frame:
        """Return the next frame, or raise TimeoutError / ConnectionClosed."""
        frame = self._pop_frame(time.monotonic())
        if frame:
            return frame
        if self.closed_at is not None:
            raise ConnectionClosed(self.closed_at)
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("no complete frame within %.2fs" % timeout)
            self.sock.settimeout(remaining)
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                raise TimeoutError("no complete frame within %.2fs" % timeout)
            except (ConnectionResetError, ConnectionAbortedError):
                chunk = b""
            now = time.monotonic()
            if not chunk:
                self.closed_at = now
                raise ConnectionClosed(now)
            self._buf += chunk
            frame = self._pop_frame(now)
            if frame:
                return frame

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def fetch_character_list(
    host: str, port: int, account: int, password: str, timeout: float = 10.0
) -> CharacterList:
    """Log in to the login server and return the character list."""
    conn = FramedSocket(host, port, connect_timeout=timeout)
    try:
        payload = (
            struct.pack("<BHH", 0x01, CLIENT_OS, CLIENT_VERSION)
            + b"\x00" * 12
            + struct.pack("<I", account)
            + encode_string(password)
        )
        conn.send(payload)
        try:
            frame = conn.recv_frame(timeout)
        except ConnectionClosed:
            raise LoginError("server closed the connection without a reply")
        return parse_character_list(frame.payload)
    finally:
        conn.close()


@dataclass
class GameConnection:
    """A logged-in game session.

    Use `GameConnection.login(...)`. Every received frame is kept in
    `frames` with its arrival time, so tests can inspect timing afterwards.
    With `keepalive` on, the client answers the server's 5-second pings
    while it waits (otherwise the server logs the player out after ~2 min
    of unanswered pings). Pings do not reset the server's idle timer.
    """

    sock: FramedSocket
    character: str
    player_id: int
    position: Position
    login_frame: Frame
    frames: List[Frame] = field(default_factory=list)
    keepalive: bool = True
    keepalive_interval: float = 4.0
    _last_ping: float = 0.0
    _pending_updates: list = field(default_factory=list)
    _known_names: Optional[dict] = None

    # -- connecting -------------------------------------------------------

    @classmethod
    def login(
        cls,
        host: str,
        port: int,
        account: int,
        password: str,
        character: str,
        timeout: float = 15.0,
        keepalive: bool = True,
        login_trailer: bytes = b"",
    ) -> "GameConnection":
        sock = FramedSocket(host, port, connect_timeout=timeout)
        try:
            payload = (
                struct.pack("<BHHBI", 0x0A, CLIENT_OS, CLIENT_VERSION, 0, account)
                + encode_string(character)
                + encode_string(password)
                + login_trailer
            )
            sock.send(payload)
            try:
                frame = sock.recv_frame(timeout)
            except ConnectionClosed:
                raise LoginError("server closed the connection (wrong account, password or character?)")
            reader = Reader(frame.payload)
            player_id, position = cls._read_login_header(reader)
        except BaseException:
            sock.close()
            raise
        conn = cls(sock, character, player_id, position, frame, frames=[frame], keepalive=keepalive)
        conn._last_ping = time.monotonic()
        return conn

    @staticmethod
    def _read_login_header(r: Reader):
        op = r.u8()
        if op == OP_LOGIN_ERROR:
            raise LoginError(r.string())
        if op == OP_WAITING_LIST:
            raise LoginError("waiting list: " + r.string())
        if op != OP_SELF_INFO:
            raise ProtocolError(f"expected self info (0x0A) first, got 0x{op:02X}")
        # Protocol76::sendAddCreature: 0x0A, u32 id, u16 beat (0x32 0x00),
        # u8 can-report-bugs, [0x0B + 32 bytes for GMs], 0x64 + position.
        player_id = r.u32()
        r.skip(2)
        r.u8()
        op = r.u8()
        if op == OP_GM_ACTIONS:
            r.skip(32)
            op = r.u8()
        if op != OP_MAP_DESCRIPTION:
            raise ProtocolError(f"expected map description (0x64), got 0x{op:02X}")
        return player_id, r.position()

    def initial_state(self) -> InitialState:
        """Decode the initial view through skills, independently of later moves."""
        reader = Reader(self.login_frame.payload)
        _, position = self._read_login_header(reader)
        tiles, creatures = read_map(reader, position)
        if self._known_names is None:
            self._known_names = {cid: creature.name for cid, creature in creatures.items()}
        effects = []
        opcode = reader.u8()
        if opcode == 0x83:
            effects.append((reader.position(), reader.u8()))
            opcode = reader.u8()
        inventory = {}
        while opcode in (0x78, 0x79):
            slot = reader.u8()
            if not 1 <= slot <= 10 or slot in inventory:
                raise ProtocolError(f"invalid initial inventory slot {slot}")
            inventory[slot] = read_item(reader, reader.u16()) if opcode == 0x78 else None
            opcode = reader.u8()
        if len(inventory) != 10:
            raise ProtocolError("incomplete initial inventory")
        if opcode != 0xA0:
            raise ProtocolError(f"expected player stats, got 0x{opcode:02x}")
        stats = PlayerStats.read(reader)
        if reader.u8() != 0xA1:
            raise ProtocolError("missing player skills after stats")
        skills = [(reader.u8(), reader.u8()) for _ in range(7)]
        capabilities = None
        opcode = reader.u8()
        if opcode == 0xE9:
            version, length = reader.u8(), reader.u16()
            if version == 1:
                if length != 4:
                    raise ProtocolError(f"unexpected version 1 capability length {length}")
                capabilities = reader.u32()
            else:
                reader.skip(length)
            opcode = reader.u8()
        if opcode != 0x82:
            raise ProtocolError(f"expected world light after login skills, got 0x{opcode:02x}")
        return InitialState(tiles, creatures, inventory, stats, skills, effects, capabilities)

    # -- sending ----------------------------------------------------------

    def send(self, payload: bytes) -> float:
        """Send a raw game packet. Returns the monotonic send time."""
        return self.sock.send(payload)

    def move(self, direction: Direction) -> float:
        """Send a single step (0x65-0x68). Returns the monotonic send time."""
        return self.send(bytes([Direction(direction).move_opcode]))

    def use_item(self, position: Position, sprite_id: int, stack: int = 0, window: int = 0):
        return self.send(b"\x82" + position.pack() + struct.pack("<HBB", sprite_id, stack, window))

    def attack(self, creature_id: int):
        return self.send(b"\xa1" + struct.pack("<I", creature_id))

    def move_item(self, source: Position, sprite_id: int, stack: int, destination: Position, count=1):
        return self.send(b"\x78" + source.pack() + struct.pack("<HB", sprite_id, stack)
                         + destination.pack() + bytes([count]))

    def close_container(self, window: int):
        return self.send(bytes((0x87, window)))

    def say(self, text: str):
        return self.send(b"\x96\x01" + encode_string(text))

    def wait_update(self, kind=None, predicate=None, timeout=5.0):
        """Return a matching update, or the next (kind, event) pair in wire order."""
        deadline = time.monotonic() + timeout
        if self._known_names is None:
            self.initial_state()
        while True:
            if kind is None and self._pending_updates:
                return self._pending_updates.pop(0)
            for index, (event_kind, event) in enumerate(self._pending_updates):
                if event_kind == kind and (predicate is None or predicate(event)):
                    self._pending_updates.pop(index)
                    return event
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"no {kind} update within {timeout}s")
            self._pending_updates.extend(interaction_updates(self.recv_frame(remaining), self._known_names))

    def turn(self, direction: Direction) -> float:
        """Send a turn (0x6F-0x72). Returns the monotonic send time."""
        return self.send(bytes([Direction(direction).turn_opcode]))

    def stop_walk(self) -> float:
        """Send stop-autowalk (0x69). Returns the monotonic send time."""
        return self.send(bytes([OP_STOP_WALK]))

    def ping(self) -> float:
        """Answer the server's ping (0x1E)."""
        self._last_ping = time.monotonic()
        return self.send(bytes([OP_PING]))

    def logout(self) -> float:
        return self.send(bytes([OP_LOGOUT]))

    # -- receiving --------------------------------------------------------

    @property
    def closed(self) -> bool:
        return self.sock.closed_at is not None

    @property
    def closed_at(self) -> Optional[float]:
        return self.sock.closed_at

    def recv_frame(self, timeout: float) -> Frame:
        """Next frame, answering pings meanwhile. Raises TimeoutError or
        ConnectionClosed."""
        deadline = time.monotonic() + timeout
        while True:
            now = time.monotonic()
            if self.keepalive and now - self._last_ping >= self.keepalive_interval:
                try:
                    self.ping()
                except ConnectionClosed:
                    pass  # surfaced by the read below
            remaining = deadline - now
            if remaining <= 0:
                raise TimeoutError("no frame within %.2fs" % timeout)
            slice_ = remaining
            if self.keepalive:
                slice_ = min(slice_, max(0.05, self._last_ping + self.keepalive_interval - now))
            try:
                frame = self.sock.recv_frame(slice_)
            except TimeoutError:
                continue
            self.frames.append(frame)
            return frame

    def wait_for(
        self,
        predicate: Callable[[Frame], bool],
        timeout: float,
        what: str = "matching frame",
    ) -> Frame:
        """Read frames until `predicate(frame)` is true. Raises TimeoutError
        (with `what` in the message) or ConnectionClosed."""
        deadline = time.monotonic() + timeout
        seen = 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"no {what} within {timeout:.1f}s ({seen} other frames received)")
            try:
                frame = self.recv_frame(remaining)
            except TimeoutError:
                continue
            if predicate(frame):
                return frame
            seen += 1

    def wait_for_self_move(self, timeout: float = 5.0) -> MoveEvent:
        """Wait until the server reports our creature moving away from
        `self.position`; updates `self.position`."""
        origin = self.position
        found = {}

        def pred(frame: Frame) -> bool:
            hit = find_self_move(frame.payload, origin)
            if hit:
                found["hit"] = hit
            return hit is not None

        frame = self.wait_for(pred, timeout, what=f"move from {tuple(origin)}")
        stackpos, to_pos = found["hit"]
        self.position = to_pos
        return MoveEvent(frame, origin, to_pos, stackpos)

    def wait_for_step(self, timeout: float = 5.0) -> MoveEvent:
        """Like `wait_for_self_move`, but raise `StepRefused` as soon as the
        server refuses the step instead of waiting out the timeout. Only
        meaningful while the test is walking: the refusal is recognised by
        its cancel text and the cancel-walk opcode."""
        origin = self.position
        found = {}

        def pred(frame: Frame) -> bool:
            hit = find_self_move(frame.payload, origin)
            if hit:
                found["hit"] = hit
                return True
            if bytes([OP_CANCEL_WALK]) in frame.payload and any(
                frame.contains_string(t) for t in STEP_REFUSED_TEXTS
            ):
                found["refused"] = frame
                return True
            return False

        frame = self.wait_for(pred, timeout, what=f"move from {tuple(origin)}")
        if "hit" not in found:
            raise StepRefused(found["refused"], origin)
        stackpos, to_pos = found["hit"]
        self.position = to_pos
        return MoveEvent(frame, origin, to_pos, stackpos)

    def drain(self, quiet_for: float = 0.3, timeout: float = 5.0) -> List[Frame]:
        """Read until no frame arrives for `quiet_for` seconds (or `timeout`
        passes). Returns the frames read."""
        out = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                out.append(self.recv_frame(min(quiet_for, deadline - time.monotonic())))
            except TimeoutError:
                break
        return out

    def wait_closed(self, timeout: float) -> float:
        """Wait for the server to close the connection, recording frames on
        the way. Returns the monotonic close time; raises TimeoutError if it
        is still open after `timeout`."""
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"server kept the connection open for {timeout:.1f}s")
            try:
                self.recv_frame(remaining)
            except TimeoutError:
                continue
            except ConnectionClosed as exc:
                return exc.closed_at

    # -- teardown ---------------------------------------------------------

    def close(self, logout: bool = True) -> None:
        """Log out (best effort) and close the socket."""
        if logout and not self.closed:
            try:
                self.logout()
                self.keepalive = False
                self.wait_closed(2.0)
            except (ConnectionClosed, TimeoutError, OSError):
                pass
        self.sock.close()

    def __enter__(self) -> "GameConnection":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
