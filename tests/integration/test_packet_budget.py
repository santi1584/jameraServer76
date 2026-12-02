"""Bound work on one socket without affecting a neighbor using the same address."""
import time


def heard(conn, message):
    conn.wait_update("speech", lambda event: event.text == message)


def test_packet_burst_is_local_to_one_connection(connect, server_control):
    # With the shipped unlimited default the same three stock frames are accepted.
    stock = connect("Packet Reader", account=7601)
    stock.ping()
    stock.ping()
    stock.say("ordinary stock traffic")
    heard(stock, "ordinary stock traffic")
    stock.logout()
    stock.wait_closed(5)

    with server_control.config({"maxPacketsPerSecond": 2}):
        limited = connect("Packet Reader", account=7601)
        neighbor = connect("Packet Witness", account=7601)
        time.sleep(1.1)  # Refill the login packet on both connections.
        limited.ping()
        limited.say("two allowed")
        heard(limited, "two allowed")
        time.sleep(0.65)  # One token is available again.
        limited.say("one refilled")
        heard(limited, "one refilled")
        heard(neighbor, "one refilled")  # The witness is in earshot.

        time.sleep(1.1)
        limited.ping()
        limited.ping()
        limited.say("over budget")
        limited.wait_closed(3)
        neighbor.say("neighbor still online")
        boundary = neighbor.wait_update(
            "speech", lambda event: event.text in ("over budget", "neighbor still online")
        )
        assert boundary.text == "neighbor still online"
        restored = connect("Packet Reader", account=7601)
        assert restored.initial_state().creatures[restored.player_id].name == "Packet Reader"
