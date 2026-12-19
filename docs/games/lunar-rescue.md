# Lunar Rescue (Taito, 1979)

| | |
|---|---|
| Maker | Taito |
| MAME set | `lrescue` (driver `8080bw.cpp`, machine `lrescue`) |
| Board | Taito's color Space Invaders board, with 4 KB more ROM |
| xpire machine | `LRESCUE` (`xpire/scenes/lunar_rescue.py`, on `xpire/scenes/color_board.py`) |

The player lands a capsule from a mother ship on the platforms of a moon,
picks up stranded astronauts and flies them back up to the ship through
the aliens, shooting them on the way. It runs on the same color board as
[Ozma Wars](ozma-wars.md), but keeps the shift register and has its own
sound board.

## Memory map

| Address | Size | Contents |
|---------|------|----------|
| `0x0000–0x1FFF` | 8 KB | ROM |
| `0x2000–0x23FF` | 1 KB | work RAM |
| `0x2400–0x3FFF` | 7 KB | video RAM |
| `0x4000–0x4FFF` | 4 KB | ROM |

The decoding is that of the Space Invaders board (see
[address decoding and mirrors](space-invaders-board.md#address-decoding-and-mirrors)):
A15 is not decoded, so `0x8000–0xFFFF` mirror `0x0000–0x7FFF`, and the RAM
also answers at `0x6000–0x7FFF`. The extra ROM uses the second ROM area,
`0x4000–0x5FFF`, which is empty on Space Invaders.

## ROM chips

| Address | Chip | Size |
|---------|------|------|
| `0x0000` | `lrescue.1` | 2 KB |
| `0x0800` | `lrescue.2` | 2 KB |
| `0x1000` | `lrescue.3` | 2 KB |
| `0x1800` | `lrescue.4` | 2 KB |
| `0x4000` | `lrescue.5` | 2 KB |
| `0x4800` | `lrescue.6` | 2 KB |
| color PROM | `7643-1.cpu` | 1 KB |

## Input ports

| Port | Bit | Meaning |
|------|-----|---------|
| 0 (`IN0`) | all | not used (pulled high on the board) |
| 1 (`IN1`) | 0 | coin (active low, as Space Invaders) |
| | 1 | start 2 players |
| | 2 | start 1 player |
| | 4 | player 1 fire |
| | 5 | player 1 left |
| | 6 | player 1 right |
| 2 (`IN2`) | 0–1 | DIP: lives (3, 4, 5, 6) |
| | 2 | tilt |
| | 4–6 | player 2 fire, left, right (cocktail) |
| | 3, 7 | DIP: unused ("factory adjustments" in the manual) |
| 3 | all | result of the shift register |

## Output ports

| Port | Bit | Meaning |
|------|-----|---------|
| 2 | 0–2 | shift amount |
| 3 | 0 | thrust |
| | 1 | shot |
| | 2 | death; also turns the whole screen red |
| | 3 | alien hit |
| | 4 | bonus ship |
| | 5 | sound enable |
| 4 | all | shift data |
| 5 | 0 | footstep, high tone |
| | 1 | footstep, low tone |
| | 2 | bonus, while counting the astronauts saved |
| | 3 | 1-bit music to a speaker (end of level, bonus) |
| | 4 | shooting star and rescue ship (on while the bit is 1) |
| | 5 | flip the screen (cocktail cabinet) |
| 6 | all | unknown (noise or a LED) |

Bit 3 of port 5 drives a speaker directly: the program plays its tunes by
toggling the bit at the right rate, a *bitstream*.

## Video and color

As on Ozma Wars, a 1 KB PROM gives each 8 × 8 block of the framebuffer one
of 8 colors (3 bits: red, blue, green): the byte at `0x2000 + n` takes the
color at PROM address `(n >> 8 << 5) | (n & 0x1F)`. There is only one PROM:
the board uses the same map for both players. Bit 2 of port 3 paints every
lit pixel red.

## In xpire

- **Emulated:** the CPU and its timing, the memory map, the interrupts, the
  shift register, the inputs of player 1, the color PROM (for both maps)
  and the red screen.
- **Sound:** xpire plays the Space Invaders effects on ports 3 and 5, not
  Lunar Rescue's own sounds or its 1-bit music.
- **Mirrors:** xpire ignores A15 as the board does, but keeps
  `0x6000–0x7FFF` as separate memory instead of a mirror of the RAM. The
  game does not use it.
- **Not emulated:** the DIP switches (all off: 3 lives), player 2, the
  cocktail flip and port 6.
