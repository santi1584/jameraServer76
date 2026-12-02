# Game login capabilities

Set `enableProtocolCapabilities = true` to let a compatible client discover the enabled game extensions. Its default is `false`. Each new connection negotiates independently, including a reconnect to a character already in the world.

## Client request

Append the four raw bytes `4a 37 36 01` to the ordinary game login request after the final password string. The first three bytes spell `J76` and the fourth requests version 1. Update the outer Tibia packet length. The login server character-list request keeps its stock format. A stock game login, a different trailer, or a disabled server option receives the ordinary login stream.

## Server response

After successful game authentication, the version 1 record follows the seven initial skill values and precedes world light. Integers are little-endian. The server sends it once in the initial character description. Treat the absence of the record as unknown support and use the normal client fallback.

| Field | Wire type | Version 1 value |
| --- | --- | --- |
| Opcode | u8 | 0xE9 |
| Format version | u8 | 1 |
| Mask length in bytes | u16 | 4 |
| Enabled extensions | u32 | Bit mask |

| Bit | Meaning |
| --- | --- |
| 0 | The structured NPC shop window is enabled. Its existing buy, sell and close messages use 0x7A–0x7C. |
| 1 | Identity-addressed self-use is enabled by `allowBattleWindowSelfUse`. Use the stock battle-window operation with the player’s runtime ID. [Self-use format](self-target.md) |
| 2 | Focused NPC dialogue hints are enabled by `enableNpcKeywordHints`. [NPC keyword format](npc-keywords.md) |

For a shop-enabled server the record is `e9 01 04 00 01 00 00 00`. A zero mask is a valid response. Ignore unknown set bits and skip an unrecognized record version using the byte length. Negotiate again on reconnect or server switch.

The opcode was checked against both directions of the server game protocol and the browser’s 7.6 opcode, parser and skip tables. The current unextended server reads the stock login fields and ignores the trailing request. [Server protocol](https://github.com/santi1584/jameraServer76/blob/770f4253454fe83526c2ad37ef1a8efee967d3b3/source%207.6/protocol76.cpp) · [Browser protocol](https://github.com/davideluque/otclient-web/tree/5d9b1c0153d32a8c1196e57f089e286725aecc00/src/lib/net/7.6) · [NPC shop wire format](npc-shop.md)
