import statistics
import time

from test_walk import step_somewhere
from test_walk_queue import opposite
from tibia76 import Position, StepRefused


def test_stopped_early_inputs_do_not_extend_item_use(connect, measurements):
    player = connect("Action Test")
    backpack = player.initial_state().inventory[3].sprite_id
    source = Position(0xFFFF, 3, 0)
    origin = player.position

    def open_backpack():
        player.use_item(source, backpack, window=2)
        player.wait_update("container_open", lambda container: container.window == 2)
        opened = time.monotonic()
        player.close_container(2)
        player.wait_update("container_close", lambda window: window == 2)
        return opened

    def move_and_confirm(direction):
        deadline = time.monotonic() + 30
        while True:
            player.move(direction)
            try:
                return player.wait_for_step(3)
            except StepRefused:
                assert time.monotonic() < deadline, "test route stayed occupied"
                time.sleep(0.5)

    started = time.monotonic()
    stationary = open_backpack() - started
    direction, first = step_somewhere(player)
    outward = first.to_pos
    move_and_confirm(opposite(direction))
    timings = {False: [], True: []}
    for early in (False, True, True, False, False, True):
        # All six runs begin on the same origin tile, clear of the last cooldown.
        time.sleep(0.8)
        move = move_and_confirm(direction)
        assert move.from_pos == origin and move.to_pos == outward
        time.sleep(0.08)
        if early:
            player.move(opposite(direction))
        time.sleep(0.12)
        if early:
            player.move(opposite(direction))
        # Isolate action timing from a subsequent voluntary step cancelling use.
        player.stop_walk()
        timings[early].append(open_backpack() - move.received_at)
        assert move_and_confirm(opposite(direction)).to_pos == origin
    extra = statistics.median(timings[True]) - statistics.median(timings[False])
    measurements(f"backpack open in ms: stationary={1000*stationary:.1f}, "
                 f"ordinary={[round(t*1000) for t in timings[False]]}, "
                 f"two early inputs={[round(t*1000) for t in timings[True]]}, "
                 f"extra median={1000*extra:.1f}")
    # The stock ground on this route imposes an ordinary step near 450 ms.
    for values in timings.values():
        assert statistics.median(values) >= 0.35, "movement cooldown disappeared"
    assert extra < 0.095, f"early movement extended the item deadline by {extra:.3f}s"


def test_early_movement_keeps_longer_item_cooldown(connect, server_control):
    with server_control.config({"MinActionInterval": 1200}):
        player = connect("Action Test")
        backpack = player.initial_state().inventory[3].sprite_id
        source = Position(0xFFFF, 3, 0)
        direction, _ = step_somewhere(player)
        time.sleep(0.8)
        player.use_item(source, backpack, window=2)
        player.wait_update("container_open", lambda container: container.window == 2)
        started = time.monotonic()
        player.close_container(2)
        player.wait_update("container_close", lambda window: window == 2)
        player.move(opposite(direction))
        player.wait_for_step(2)
        player.move(direction)
        player.stop_walk()
        player.use_item(source, backpack, window=2)
        assert time.monotonic() - started < 0.55, "second use was outside the test window"
        player.wait_update("container_open", lambda container: container.window == 2)
        assert time.monotonic() - started >= 1.15


def test_held_walk_cancels_pending_use_on_next_executed_step(connect, server_control, measurements):
    with server_control.config({"MinActionInterval": 1600}):
        player = connect("Action Test")
        backpack = player.initial_state().inventory[3].sprite_id
        source = Position(0xFFFF, 3, 0)
        direction, _ = step_somewhere(player)
        time.sleep(0.8)
        player.use_item(source, backpack, window=2)
        player.wait_update("container_open", lambda event: event.window == 2)
        started = time.monotonic()
        player.close_container(2)
        player.wait_update("container_close", lambda event: event == 2)
        player.move(opposite(direction))
        first = player.wait_for_step(2)
        player.move(direction)
        time.sleep(0.08)
        player.move(direction)
        player.use_item(source, backpack, window=2)
        requested = time.monotonic()
        second = player.wait_for_step(2)
        assert second.to_pos == first.from_pos and second.received_at - started < 1.2
        # The next actual voluntary step cancelled the pending window-2 use.
        # A speech packet after the 1.6 s item cooldown provides a wire barrier.
        time.sleep(max(0, started + 1.75 - time.monotonic()))
        player.say("Finished walking")
        while True:
            kind, event = player.wait_update(timeout=4)
            assert kind != "container_open", "the cancelled item use still opened its backpack"
            if kind == "speech" and event.name == player.character and event.text == "Finished walking":
                break
        player.use_item(source, backpack, window=3)
        player.wait_update("container_open", lambda event: event.window == 3)
        measurements(f"held walk: next step {(second.received_at-requested)*1000:.1f} ms after pending use, "
                     f"cancelled window stayed closed, fresh use opened window 3")
