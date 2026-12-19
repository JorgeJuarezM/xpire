# Space Invaders (Taito, 1978)

| | |
|---|---|
| Maker | Taito; built under license by Midway in the United States |
| MAME set | `invaders` (driver `mw8080bw.cpp`, machine `invaders`) |
| Board | [the Space Invaders board](space-invaders-board.md), as designed |
| xpire machine | `SI` (`xpire/scenes/space_invaders.py`) |

The game the board was made for. It uses the board as described in
[space-invaders-board.md](space-invaders-board.md): 8 KB of ROM, 8 KB of
RAM, the shift register, the two screen interrupts and a discrete sound
board.

## Memory map

| Address | Size | Contents |
|---------|------|----------|
| `0x0000–0x1FFF` | 8 KB | ROM: the program and the graphics |
| `0x2000–0x23FF` | 1 KB | work RAM (variables, stack from `0x2400` down) |
| `0x2400–0x3FFF` | 7 KB | video RAM |
| `0x4000–0x5FFF` | 8 KB | second ROM area, empty |
| `0x6000–0x7FFF` | 8 KB | mirror of the RAM (`0x2000–0x3FFF`) |
| `0x8000–0xFFFF` | 32 KB | mirror of `0x0000–0x7FFF` |

The board decodes the addresses partially, so the RAM also answers at
`0x6000–0x7FFF` and everything repeats from `0x8000` (see
[address decoding and mirrors](space-invaders-board.md#address-decoding-and-mirrors)).
The game does not use the mirrors: traced in xpire for 6000 frames, it
never read or wrote above `0x3FFF`. The stack starts at `0x2400` (the
program sets it with `LXI SP,2400h`) and grows down into the work RAM.

The interrupt routines are at `0x0008` (`RST 1`, mid screen) and `0x0010`
(`RST 2`, end of screen); the program starts at `0x0000`.

## ROM chips

Four 2 KB chips (2316/9316 masked ROMs), in address order:

| Address | MAME 0.260 and older | Current MAME |
|---------|----------------------|--------------|
| `0x0000` | `invaders.h` | `9316b-0869_m739h.h1` |
| `0x0800` | `invaders.g` | `9316b-0856_m739g.g1` |
| `0x1000` | `invaders.f` | `9316b-0855_m739f.f1` |
| `0x1800` | `invaders.e` | `9316b-0854_m739e.e1` |

The letter is the position of the chip on the board (H1, G1, F1, E1).

## Input ports

| Port | Bit | Meaning |
|------|-----|---------|
| 0 (`IN0`) | all | DIP switch 8 and wiring; the game does not need it |
| 1 (`IN1`) | 0 | coin (active low) |
| | 1 | start 2 players |
| | 2 | start 1 player |
| | 3 | always 1 |
| | 4 | player 1 fire |
| | 5 | player 1 left |
| | 6 | player 1 right |
| 2 (`IN2`) | 0–1 | DIP: lives (0 = 3, 1 = 4, 2 = 5, 3 = 6) |
| | 2 | tilt (read by the program; not wired on the Midway board) |
| | 3 | DIP: extra base at 1500 points (0) or 1000 (1) |
| | 4 | player 2 fire |
| | 5 | player 2 left |
| | 6 | player 2 right |
| | 7 | DIP: show the coin information in the attract mode (0) |
| 3 | all | result of the shift register |

The coin is counted on a transition: the routine at `0x0020` reads port 1,
remembers when bit 0 is 1, and adds a credit when it goes back to 0. It
also explains why a coin inserted while the game boots is not counted.

## Output ports

| Port | Bit | Meaning |
|------|-----|---------|
| 2 | 0–2 | shift amount |
| 3 | 0 | UFO (saucer) sound, repeating (SN76477) |
| | 1 | shot |
| | 2 | player dies |
| | 3 | invader dies |
| | 4 | extended play (extra base) |
| | 5 | amplifier on (sound enable) |
| 4 | all | shift data |
| 5 | 0–3 | fleet movement: four notes, one per step of the invaders |
| | 4 | UFO hit |
| | 5 | flip the screen (cocktail cabinet, player 2) |
| 6 | all | watchdog |

The sound board turns each bit into an effect with discrete circuits: the
program writes a bit at 1 to start an effect.

## Video and color

1 bit per pixel, 224 × 256 on the rotated monitor. The color comes from
the cabinet, not the board: strips of colored cellophane on the screen
paint the band of the saucer red and the band of the player's bases and
the shields green. The rest is white on black; some cabinets show it over a
painted backdrop.

## Special

- The shift register draws the invaders, the shots and the player at any
  horizontal position.
- The program draws the top half of the screen after `RST 1` and the
  bottom half after `RST 2`, so that it never draws where the beam is.
- On the cocktail cabinet, bit 5 of port 5 flips the picture for the
  second player, and player 2's controls are read from port 2.

## In xpire

- **Emulated:** the CPU and its timing, the memory map, the interrupts, the
  shift register, the inputs of player 1 and the sound: waveforms
  computed to imitate the analog circuits (`xpire/audio.py`), switched by
  the bits of ports 3 and 5 (`xpire/devices/sound.py`).
- **Input polarity:** xpire keeps bit 0 of port 1 at 1 while `C` is held,
  so the credit is counted when the key is released.
- **ROM:** xpire runs a single `invaders.rom`, the four chips joined in
  order H, G, F, E (8 KB).
- **Not emulated:** the cellophane colors, the backdrop, the second
  player's controls, the cocktail flip and the watchdog.
