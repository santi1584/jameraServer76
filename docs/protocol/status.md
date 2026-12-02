# Login-screen status

A gateway can read the current player count before game login by opening a fresh TCP connection to the ordinary game port and sending six bytes. The shipped Compose file publishes the port on `127.0.0.1:7171` on the Docker host. A gateway on another host needs a separately configured private route to the game.

```text
04 00  ff 01  08 00
```

The little-endian length is four. The first payload byte selects the status service, the next requests a binary response, and the final two bytes select player counts. No username or password is needed.

The complete response has a two-byte length of 13, a one-byte block ID of `20` (hexadecimal), and three little-endian unsigned 32-bit integers in this order.

| Field | Meaning |
| --- | --- |
| Online | Characters currently in the game world's player list. A character can outlive a disconnected game socket. |
| Maximum | Configured `MaxPlayers`. |
| Peak | Highest simultaneous player count since this server process started. |

Read the complete frame before closing the connection. For zero online, display the returned zero. For a closed connection with no response, keep availability unknown until a subsequent successful poll. A refused TCP connection does not yield a player count.

The server limits status requests by the TCP peer address. `StatusTimeout` defaults to 30000 milliseconds. Cache the last successful response at the browser gateway and space upstream polls accordingly, since browsers behind a gateway share that address. The count-only request returns no player names.
