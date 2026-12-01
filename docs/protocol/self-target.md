# Identity-addressed self use

The setting `allowBattleWindowSelfUse` defaults to `false`. When the operator enables it, the client can address an item use to its own logged-in character by sending the existing battle-window operation.

| Field | Wire encoding |
| --- | --- |
| Game opcode | `0x84` |
| Source position | `u16 x, u16 y, u8 z` |
| Source client sprite ID | `u16` |
| Source stack position | `u8` |
| Target creature ID | `u32`, the sender's current runtime creature ID from game login |

Integers use little-endian byte order. The server resolves the ID again if an action has to wait for its cooldown. A voluntary step can cancel a queued item use under the usual movement rules. A client can issue a fresh self-use after the step. Other players' IDs still receive the stock direct-player refusal. Monster targeting keeps its existing path.

Use the extension only on a server known to have enabled it. The stock positional operation and normal rune requirements, range, exhaustion and protection-zone rules still apply. No new opcode or login message is introduced.
