"""Bound work on one socket without affecting a neighbor using the same address."""
import time


def heard(conn, message):
    conn.wait_update("speech", lambda event: event.text == message)


def test_packet_burst_is_local_to_one_connection(connect, server_control):
    # With the shipped unlimited default the same three stock frames are accepted.
    stock = connect("Test One")
    stock.ping()
    stock.ping()
    stock.say("ordinary stock traffic")
    heard(stock, "ordinary stock traffic")
    stock.logout()
    stock.wait_closed(5)

    with server_control.config({"maxPacketsPerSecond": 2}):
        limited = connect("Test One")
        neighbor = connect("Test Two")
        time.sleep(1.1)  # Refill the login packet on both connections.
        limited.ping()
        limited.say("two allowed")
        heard(limited, "two allowed")
        time.sleep(0.65)  # One token is available again.
        limited.say("one refilled")
        heard(limited, "one refilled")

        time.sleep(1.1)
        limited.ping()
        limited.ping()
        limited.say("over budget")
        limited.wait_closed(3)
        neighbor.say("neighbor still online")
        heard(neighbor, "neighbor still online")
        restored = connect("Test One")
        assert restored.initial_state().creatures[restored.player_id].name == "Test One"
