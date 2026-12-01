# Using an item from a closed carried backpack

The existing game connection accepts a carried-item lookup as the source of an ordinary item use. A client binding an apple to a controller button can retain its client sprite ID after the backpack window closes.

| Field | Bytes | Value for one ordinary apple use |
| --- | --- | --- |
| Game opcode | 1 | `82` |
| Source X, Y, Z | 2, 2, 1 | `ff ff 00 00 00` |
| Client sprite ID | 2 | `01 0e` (3585, little-endian) |
| Source stack position | 1 | `00` |
| Container window to open, if applicable | 1 | `00` |

This table starts at the game opcode, inside the ordinary length-prefixed game message. The server searches the character's equipped items and carried containers for the first matching item. The sprite identifies a type, so two stacks of the same type share the binding. A missing item produces the stock refusal. The server's existing action timing and food rules still apply. The lookup is available without a configuration option.

The source stack byte also selects a subtype for fluid containers through the server's `reverseFluidMap`. The table above describes nonfluid food. A client that needs to distinguish vials should use the existing concrete source slot until it has verified the particular subtype mapping.
