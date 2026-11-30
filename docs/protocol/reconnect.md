# Reconnecting to a character

With the shipped `AllowClones = false`, send the ordinary 7.6 game login
on a fresh TCP connection with the account, character name and password.
The server checks the credentials before replacing the character's active
connection. A successful login returns the usual full game state, including
the current position. Rebuild the client's local view from that state.

An active old connection receives a disconnect. The server schedules the
replacement about one second later. If the previous transport has already
closed, the new login can complete immediately. Send one reconnect attempt
at a time. Overlapping attempts can receive the stock login-error message
“You are already logged in.” No new protocol message or option is required.

For a character eligible to log out, the server can remove it on a creature
tick after detecting TCP closure. An open socket that stops replying to pings
is logged out after more than 24 missed five-second pings. During combat or
on a no-logout tile the character stays in the world while logout is restricted.
The client can initiate a replacement
before the ping timeout.

In the full-map integration test an active takeover took 1.002 s and immediate
login after a TCP close took 0.001 s. The separate status probe first saw the
abandoned character offline at 0.101 s with 100 ms polling. A connection left
open without ping replies closed at 125.232 s. These measurements were made
on an ordinary temple character. [Integration run](https://github.com/santi1584/jameraServer76/actions/runs/46527614155)
