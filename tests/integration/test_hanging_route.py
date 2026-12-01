"""Follow the hanging-item branch of Game::playerMoveItem through stock messages."""
import os
import re

from tibia76 import Position


def test_carried_tapestry_walks_to_its_supporting_wall(connect, server_control):
    x, y = (116, 138) if os.environ.get("JAMERA_TEST_WORLD") == "small" else (32344, 32225)
    wall = Position(x, y, 7)
    start = Position(x + 4, y, 7)
    server_control.sql(f"UPDATE players SET posx={start.x}, posy={y}, posz=7 WHERE id=9833 AND account_id=7600")
    server_control.sql(f"UPDATE players SET posx={start.x}, posy={y + 1}, posz=7 WHERE id=9834 AND account_id=7601")
    actor = connect("Wall Walker")
    observer = connect("Wall Witness", account=7601)
    assert actor.position == start
    tapestry = actor.initial_state().inventory[10]
    assert tapestry.sprite_id == 2644
    stack = observer.initial_state().tiles[wall]
    assert any(getattr(thing, "sprite_id", None) == 1294 for thing in stack)
    assert all(getattr(thing, "sprite_id", None) != tapestry.sprite_id for thing in stack)

    actor.move_item(Position(0xFFFF, 10, 0), tapestry.sprite_id, 0, wall)
    previous = start
    for distance in (3, 2, 1):
        move = observer.wait_update("move", lambda event: event[0] == previous)
        previous = Position(x + distance, y, 7)
        assert move[2] == previous
    observer.wait_update("tile_add", lambda event: event[0] == wall and event[1].sprite_id == tapestry.sprite_id)

    if os.environ.get("JAMERA_ROUTE_PROFILE") == "1":
        logs = server_control.recent_logs()
        matches = re.findall(r"\[Rust route sample\] cells=1089 steps=3 snapshot_us=(\d+) search_us=(\d+)", logs)
        assert len(matches) == 1, logs
        assert "[Rust route difference]" not in logs and "[Rust route error]" not in logs
        print(f"[MEASURE] route snapshot/search microseconds: {matches[0]}")
