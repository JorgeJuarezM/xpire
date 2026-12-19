# Solar Fight (bootleg of Ozma Wars, 1979)

| | |
|---|---|
| Maker | unknown (bootleg) |
| MAME set | `solfight` (driver `8080bw.cpp`, machine `invnomb`, parent `ozmawars`) |
| Board | black and white Space Invaders board without shift register |
| xpire machine | `SOLFIGHT` (`xpire/scenes/solar_fight.py`) |

A bootleg of [Ozma Wars](ozma-wars.md) with its own title and texts. Read
that document for the game; this one has what differs.

## Memory map

The one of Ozma Wars: ROM at `0x0000–0x1FFF` and `0x4000–0x4FFF`, RAM at
`0x2000–0x3FFF` (video RAM from `0x2400`).

## ROM chips

Six 2 KB chips, as the `ozmawars` set:

| Address | Chip |
|---------|------|
| `0x0000` | `solfight.m` |
| `0x0800` | `solfight.n` |
| `0x1000` | `solfight.p` |
| `0x1800` | `solfight.r` |
| `0x4000` | `mw05`, the same chip as Ozma Wars |
| `0x4800` | `solfight.t` |

There are no color PROMs: `mw05` comes from the `ozmawars` set.

## Ports

Those of Space Phantoms: the Space Invaders board without shift register
(MAME's `invnomb`), with the inputs and DIP switches of Ozma Wars; see
[space-phantoms.md](space-phantoms.md#ports).

## Video

Black and white, 1 bit per pixel.

## In xpire

`SOLFIGHT` is the Ozma Wars machine without PROMs: black and white, with
the Space Invaders sounds on ports 3 and 5. See
[Ozma Wars](ozma-wars.md#in-xpire).
