# Proposed gateway address attribution

The browser gateway opens the upstream TCP connection for both character-list and world login. The server currently uses that socket peer as the address for login attempts, bans and the player’s last address. Players using the same gateway consequently share an identity for these checks. This document describes a possible IPv4 deployment and awaits the owner’s decision on forwarding addresses. [Gateway request](https://github.com/davideluque/otclient-web/issues/597) · [Server design issue](https://github.com/santi1584/jameraServer76/issues/62)

## Proposed server contract

An operator would explicitly enable a second TCP listener on a private interface and specify its port and an allowlist of individual gateway peer addresses. Enablement with an empty list, an invalid address or a port collision would fail startup. The existing public game listener would continue to obtain its address from the socket. The two listeners would have distinct accept operations and share one shutdown drain.

For each connection to the private listener, compare its actual TCP peer with the configured allowlist before reading a forwarding header. The trusted gateway would derive a client's address from its accepted connection or its own separately authenticated ingress. A browser-supplied forwarding value provides no identity proof. Send the HAProxy PROXY v1 TCP4 header once, before the first length-prefixed Tibia packet on both login stages. This transport header uses no game opcode. [HAProxy protocol specification](https://github.com/haproxy/haproxy/blob/master/doc/proxy-protocol.txt)

The receiver would apply a bounded header read and a short deadline. Require the exact TCP4 form with valid IPv4 addresses, decimal ports and CRLF, including when a header arrives in pieces. Preserve game bytes that arrive in the same read. Close connections from unlisted peers and connections with absent, unsupported or invalid headers before admission. Freeze the accepted source address for the lifetime of the socket. Login throttling, bans, status throttling and the existing saved last-address field should all consult the same resolved address. Keep normal logs free of source addresses.

The current game and seed represent addresses as IPv4. An IPv6 browser needs a separate gateway policy or a future additive server design. Converting IPv6 clients to a single invented IPv4 identity would recreate the shared-lockout problem.

## Acceptance checks for an implementation

Use synthetic endpoints in a private test network. Prove that failed logins for one forwarded identity leave another playable through the same gateway and that a real successful game login stores the expected identity. Verify direct stock login, unauthorized peers, fragmented headers, coalesced game data, unsupported families and graceful shutdown with a header read pending. Exercise both character-list and world login. The proposed listener should be disabled on an ordinary rebuild.
