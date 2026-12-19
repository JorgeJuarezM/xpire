# Space Phantoms (Zilec, 1979)

| | |
|---|---|
| Maker | Zilec Games; MAME lists it as a bootleg of Ozma Wars |
| MAME set | `spaceph` (driver `8080bw.cpp`, machine `invnomb`, parent `ozmawars`) |
| Board | black and white Space Invaders board without shift register |
| xpire machine | `SPACEPH` (`xpire/scenes/space_phantoms.py`) |

The program of [Ozma Wars](ozma-wars.md) with other graphics and texts:
the same stages, energy and docking. Read that document for the game; this
one has what differs.

## Memory map

The one of Ozma Wars: ROM at `0x0000–0x1FFF` and `0x4000–0x4FFF`, RAM at
`0x2000–0x3FFF` (video RAM from `0x2400`).

## ROM chips

Twelve 1 KB chips, as the `ozmawars2` set:

| Address | Chips |
|---------|-------|
| `0x0000–0x1FFF` | `sv01.bin`–`sv08.bin` |
| `0x4000–0x4FFF` | `sv09.bin`–`sv12.bin` |

There are no color PROMs. Older dumps only had the chips that differ from
Ozma Wars: `sv02`, `sv04`, `sv10` and `sv11` are `oz2`, `oz4`, `oz10` and
`oz11` of `ozmawars2`.

## Ports

MAME runs it on `invnomb`, the Space Invaders board without the MB14241
(the game draws its sprites in software):

| Port | Read | Write |
|------|------|-------|
| 0 | `IN0` | – |
| 1 | `IN1`: coin (bit 0, active high), starts, player 1 | – |
| 2 | `IN2`: DIP switches of Ozma Wars, player 2 | – |
| 3 | – | sound 1 (Space Invaders sound board) |
| 5 | – | sound 2 |
| 6 | – | watchdog |

Bit 7 of port 1 is active low and its use is unknown. The DIP switches
are those of Ozma Wars (energy, bonus energy, coinage).

## Video

Black and white, 1 bit per pixel: no color hardware.

## In xpire

`SPACEPH` is the Ozma Wars machine without PROMs, so the game is black and
white; the rest is as in [Ozma Wars](ozma-wars.md#in-xpire), including the
Space Invaders sounds on ports 3 and 5, which here are the right board.
