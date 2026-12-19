# Ozma Wars (SNK, 1979)

| | |
|---|---|
| Maker | SNK (Shin Nihon Kikaku), its first video game |
| MAME sets | `ozmawars`, `ozmawars2`, `ozmawars3` (machine `ozmawars`); `ozmawarsmr` (machine `invnomb`) |
| Board | Taito's color Space Invaders board (the one of *Space Invaders Part II*) |
| xpire machine | `OZMAWARS` (`xpire/scenes/ozma_wars.py`, on `xpire/scenes/color_board.py`) |

A shooter in stages: the player's ship crosses a fleet, a meteor shower and
other waves, and docks with a mother ship to refuel. Instead of lives the
player has **energy**, which goes down with time and with each hit. It
runs on the color version of the Space Invaders board, with 4 KB more ROM
and color PROMs.

## Memory map

| Address | Size | Contents |
|---------|------|----------|
| `0x0000–0x1FFF` | 8 KB | ROM |
| `0x2000–0x23FF` | 1 KB | work RAM |
| `0x2400–0x3FFF` | 7 KB | video RAM |
| `0x4000–0x4FFF` | 4 KB | ROM (the board has room for 8 KB, `0x4000–0x5FFF`) |

The decoding is that of the Space Invaders board (see
[address decoding and mirrors](space-invaders-board.md#address-decoding-and-mirrors)):
A15 is not decoded, so `0x8000–0xFFFF` mirror `0x0000–0x7FFF`, and the RAM
also answers at `0x6000–0x7FFF`. The extra ROM uses the second ROM area,
`0x4000–0x5FFF`, which is empty on Space Invaders.

The program builds an `OUT` instruction in RAM at `0x2001` and calls it,
to write to a port computed at run time. The `ozmawars2` set uses it with
port 0, which the board does not decode.

## ROM chips

| Set | Lower ROM (`0x0000`) | Upper ROM (`0x4000`) | Color PROMs |
|-----|----------------------|----------------------|-------------|
| `ozmawars` | `mw01`–`mw04`, 2 KB each | `mw05`, `mw06` | `01.1`, `02.2` |
| `ozmawars2` | `oz1`–`oz8`, 1 KB each | `oz9`–`oz12` | `01.1`, `02.2` |
| `ozmawars3` | `u36`, `u35`, `u34`, `u33`, `u32`, `u31`, `u42`, `u41` | `u40`, `u39`, `u38`, `u37` | `82s137.u1`, `82s137.u2` |
| `ozmawarsmr` | `73.1s`, `74.1pr`, `75.1n`, `76.1m`, `77.1l`, `78.1kj`, `79.1h`, `80.1g` | `81.1ef`, `82.1d`, `83.1c`, `84.1b` | none |

`ozmawars2` is the same program as `ozmawars` in 1 KB chips (6 bytes
differ). The PROMs are 1 KB 82S137s.

The dumps that xpire was tested with are older than MAME's current sets:
the `ozmawars3` dump has only the six chips that differ (`u32`–`u36`,
`u38`), completed with `oz6`–`oz10` and `oz12` of `ozmawars2`; the
`ozmawarsmr` dump has five (`77.1l`–`80.1g`, `84.1b`), completed with
`oz1`–`oz4` and `oz9`–`oz11`. xpire loads them that way.

## Input ports

| Port | Bit | Meaning |
|------|-----|---------|
| 0 (`IN0`) | all | not used (pulled high on the board) |
| 1 (`IN1`) | 0 | coin (active high, unlike Space Invaders) |
| | 1 | start 2 players |
| | 2 | start 1 player |
| | 4 | player 1 fire |
| | 5 | player 1 left |
| | 6 | player 1 right |
| 2 (`IN2`) | 0–1 | DIP: energy at start (15000, 20000, 25000, 35000) |
| | 3 | DIP: bonus energy 15000 (0) or 10000 (1) |
| | 4–6 | player 2 fire, left, right (cocktail) |
| | 7 | DIP: 1 coin 1 credit (0) or 1 coin 2 credits (1) |

## Output ports

There is no shift register: the game draws its sprites in software, and
port 4 is a sound port.

| Port | Bit | Meaning |
|------|-----|---------|
| 3 | 0 | the globe after the comet (sound) |
| | 1 | fire |
| | 2 | player dies; also turns the whole screen red |
| | 3 | enemy hit |
| | 4 | refuel |
| | 5 | sound enable |
| 4 | all | music of the stage: `0x01` wheels, `0x15` invaders, `0x17` meteor hit, `0x1F` meteors, `0x00` stops it |
| 5 | 0–3 | docking sounds, four steps |
| | 4 | comet |
| | 5 | second color map (player 2 in a cocktail cabinet) |
| 6 | all | watchdog |

MAME plays recorded samples for these effects: no schematic of the sound
board has been found. MAME notes that it has an SN76477 for the enemies'
movement, another for their death, and analog circuits for the shots and
explosions.

## Sound

The recordings MAME plays (its `ozmawars` sample set, `ow0` to `ow14`)
show the circuits behind each sound:

| Sound | What it is |
|-------|------------|
| shot | a 2.4 kHz pulse with noise, through a very short coupling |
| death, comet | filtered noise that holds, then dies away |
| docking 1–4 | fixed pulses of 1.54, 1.77, 1.87 and 2.04 ms (duty 36–28 %), like dividers' |
| refuel | a 980 Hz square that a 555 cuts 34.5 ms every 143.7 ms; its first cycle is longer (1.1 RC against 0.693 RC) |
| invader hit | a capacitor's ramps falling in pitch, again every 0.178 s, fading |
| meteor hit | a pulse whose period follows an RC charge from 3.27 to 0.41 ms, with a 7.7 Hz vibrato |
| stages (invaders, globe, wheels) | a square swept by a slow triangle of about 7 Hz: an SN76477's VCO and SLF |
| meteor stage, `ow12` | the period down along an RC curve, then up to a low buzz: a VCO following its SLF capacitor |

## Video and color

The color board keeps the 1-bit framebuffer of Space Invaders and colors
it by blocks: a 1 KB PROM gives each **8 × 8 block** one of 8 colors
(3 bits: red, blue, green). The byte of video RAM at `0x2000 + n` takes the
color at PROM address `(n >> 8 << 5) | (n & 0x1F)`: 32 rows of 32 blocks.

- `01.1` is the map for player 1 and `02.2` for player 2; bit 5 of port 5
  selects the second.
- Bit 2 of port 3 paints every lit pixel red, when the player is hit.
- Without the PROMs (as `ozmawarsmr`) the game is black and white.

## Special

- **Energy instead of lives:** the DIP switches set the starting energy and
  the bonus.
- **Docking:** between stages the ship docks with a mother ship and the
  energy is refilled, with its own four-step sound.
- **`ozmawarsmr`** is a Model Racing bootleg on a black and white Space
  Invaders board without shift register (MAME's `invnomb`): its sound ports
  are those of Space Invaders.

## In xpire

- **Emulated:** the CPU and its timing, the memory map (with the 4 KB
  upper ROM and A15 not decoded), the interrupts, the inputs of player 1,
  the color PROMs, the second map and the red screen.
- **Ports:** port 0 reads 0 and its writes are ignored. Port 4 still feeds
  the shift register, which the game never reads.
- **Sound:** the board's sounds, modelled from those recordings
  (`xpire/devices/ozma_audio.py`): each one an oscillator whose period
  follows RC curves, noise, an envelope and the output coupling, with the
  values measured from its recording (periods cycle by cycle, duty cycle,
  envelope and spectrum). The ports start and stop them on five channels
  as MAME starts its samples. No recording is played. Replaying 90
  seconds of MAME play, the envelope follows MAME's (correlation 0.992)
  and the level is within 2 %. The `ozmawarsmr` bootleg keeps the Space
  Invaders board, as in MAME.
- **Memory map:** decoded as on the board, with its mirrors (the RAM also
  at `0x6000–0x7FFF`, everything again from `0x8000`).
- **Not emulated:** the DIP switches (all off), player 2, the cocktail
  flip and the watchdog.
