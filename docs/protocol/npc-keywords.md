# NPC conversation keywords

Set `enableNpcKeywordHints = true` and `enableProtocolCapabilities = true`, then restart the game server. A compatible client requests version 1 during game login, checks bit 2 of the returned mask, then sends a two-byte game payload `EA 01` to subscribe. Each new socket starts unsubscribed. A discovery-only client receives ordinary speech. Send `EA 00` to unsubscribe and discard local suggestions. These options default to false. The feature sends an outbound record only to a negotiated game connection. [Capability negotiation](capabilities.md)

| Field | Encoding |
| --- | --- |
| Opcode | u8, 0xEA |
| NPC | u32 little-endian runtime creature ID |
| Count | u8, 0 through 24 |
| Each word | u16 little-endian byte length followed by 1 through 48 bytes of 7.6 text |

Replace the current suggestions for that NPC on every record. Zero words clears its suggestions. Clear local suggestions when the NPC leaves view and when reconnecting. Selecting a word sends ordinary public NPC speech. The subscription is the only inbound use of 0xEA.

The NPC system suggests lowercase literal topics registered by the XML keyword module when those words appear in a greeting or focused reply. For example, Quentin greets a newcomer with `help`. His answer mentions `gold` and `equipment`, both registered topics. Registration order determines button order. Multiple required patterns, topics intercepted by earlier handlers, dynamic predicates and unspoken quest words do not generate buttons. Immediate scripted replies use the words actually spoken to the focused player. A reply with no eligible words clears previous suggestions. On a focus handover, the previous player's suggestions are cleared.

Opcode 0xEA was checked against both directions of the server game protocol and the pinned browser opcode, parser and skip tables. [Server baseline](https://github.com/santi1584/jameraServer76/blob/b84d78ccbf54342b93354d11e96bf17451798508/source%207.6/protocol76.cpp) · [Browser protocol](https://github.com/davideluque/otclient-web/tree/5d9b1c0153d32a8c1196e57f089e286725aecc00/src/lib/net/7.6)
