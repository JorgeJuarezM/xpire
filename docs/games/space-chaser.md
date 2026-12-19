# Space Chaser (Taito, 1979)

| | |
|---|---|
| Maker | Taito |
| MAME sets | `schaser`, `schasera`, `schaserb`, `schaserc` (driver `8080bw.cpp`, machine `schaser`) |
| Board | Space Invaders board with color RAM and a background PROM |
| xpire machine | `SCHASER` (`xpire/scenes/space_chaser.py`) |

A maze game: the player drives a ship around a maze of concentric tracks,
eating dots, while enemy ships chase it. The
player changes lane with a four-way joystick and can fire, and a fuel gauge
runs down while playing. Its board has **color RAM**: the program
paints the screen, instead of a PROM.

## Memory map

From MAME's `schaser_map`:

| Address | Size | Contents |
|---------|------|----------|
| `0x0000–0x1FFF` | 8 KB | ROM |
| `0x2000–0x23FF` | 1 KB | work RAM |
| `0x2400–0x3FFF` | 7 KB | video RAM |
| `0x4000–0x47FF` | 2 KB | ROM (the map allows up to `0x5FFF`) |
| `0xC000–0xDFFF` | 8 KB of addresses | color RAM: 2 KB with mirrors |

Unlike the Space Invaders board, the 16 address lines are decoded: the
RAM and the ROM have no mirrors, and nothing else is mapped (writes there
are lost). The only mirrors are those of the color RAM. Polaris, Lupin III
and Indian Battle use the same memory map.

### Color RAM

The color RAM has 2 KB, but it is decoded over 8 KB of addresses. The cell
of the address `0xC000 + offset` is

```
cell = (offset & 0x1F) | ((offset & 0x1F80) >> 2)
```

Bits 5 and 6 of the offset are not decoded, so the four addresses that
differ only in them are the **same cell**. The video reads the color of the
byte of video RAM at `0x2000 + offset` from the cell of `0xC000 + offset`:
since bits 5 and 6 are the low bits of the line number (a line is 32
bytes), one cell colors a block of **8 pixels × 4 lines**. The low 3 bits
are the color (red, blue, green).

## ROM chips

The program is the same in the four sets, split in different chips:

| Set | Lower ROM (`0x0000`) | Upper ROM (`0x4000`) |
|-----|----------------------|----------------------|
| `schaser` | `rt13.bin`–`rt20.bin`, 1 KB each | `rt21.bin`, `rt22.bin` |
| `schasera` | `rt13.bin`, `rt15.bin`, `rt17.bin`, `rt19.bin`, 2 KB each | `rt21.bin` (2 KB) |
| `schaserb` | `rt33.bin`–`rt36.bin`, 2 KB each | `rt37.bin` (2 KB) |
| `schaserc` | `45.ic30`, `46.ic36`, `rt15.bin`–`rt19.bin`, `47.ic39` | `rt21.bin`, `rt22.bin` |

All of them have the background PROM `rt06.ic2` (1 KB). The chips of
`schasera` have the names of the 1 KB chips of `schaser` but hold 2 KB.

## Input ports

All inputs are active high.

| Port | Bit | Meaning |
|------|-----|---------|
| 0 (`IN0`) | 0–3 | player 2 up, left, down, right (cocktail) |
| | 4 | player 2 fire |
| | 5–6 | DIP: starting level of the hard mode (3 to 6) |
| 1 (`IN1`) | 0 | up |
| | 1 | left |
| | 2 | down |
| | 3 | right |
| | 4 | fire |
| | 5 | start 2 players |
| | 6 | start 1 player |
| | 7 | coin |
| 2 (`IN2`) | 0–1 | DIP: lives (3, 4, 5, 6) |
| | 3 | DIP: difficulty, easy (0) or hard (1) |
| | 4 | *name reset*: erases a rude name of the best player |
| | 5 | tilt |
| | 6 | DIP: upright (0) or cocktail (1) cabinet |
| 3 | all | result of the shift register |

The hard mode is buggy on the known ROMs: the score starts at 9000 and
the first level has two missiles. The manual says not to use the switch,
and owners of real boards confirmed the bugs. MAME notes that a one-byte
patch fixes it (`0xC3` at `0x47E5`).

## Output ports

| Port | Bit | Meaning |
|------|-----|---------|
| 2 | 0–2 | shift amount |
| 3 | 0 | dot sound on |
| | 1 | dot sound pitch |
| | 2–4 | effect: selects the rate of a 555 timer (0 = off) |
| | 5 | explosion |
| 4 | all | shift data |
| 5 | 0 | music: a 1-bit DAC |
| | 1 | sound enable |
| | 2 | coin lockout |
| | 3 | background off |
| | 4 | background field select |
| | 5 | flip the screen (cocktail cabinet) |
| 6 | all | watchdog |

The sound board has an SN76477 and discrete circuits. The schematic swaps
the effect bits 2 and 4 by mistake; MAME follows the board.

## Sound

Everything goes to one adder, the amplifier's input, through a volume
control each (VR1 to VR3); bit 1 of port 5 turns it on.

- **Dots:** the 4V or 8V line of the video counters (2294 or 1147 Hz), a
  square wave through two RC filters.
- **Music:** bit 0 of port 5, a 1-bit DAC the program toggles, through a
  capacitor.
- **Effects:** an SN76477 whose VCO is swept by its SLF, with a one-shot
  envelope. A 555 enables it during its low phase (13.86 ms): each time, a
  chirp. Its high phase lasts 0.8873 R C, with R from a diode array the
  three effect bits select, so they set how often it chirps; while they
  are 0 the 555 stops. While the chip is off its one-shot capacitor is
  held at 0 V.
- **Explosion:** bit 5 of port 3 enables the chip, selects its noise
  (mixer pin B) and lowers its amplitude resistor from 200k to 200k in
  parallel with 68k: a loud noise that decays through 2.2 M and 1 µF.

The chip's output goes through two RC filters and a capacitor too.

## Video and color

Each pixel has three possible colors: its **ink**, from the color RAM, if
the pixel is lit; otherwise the **background**, from the PROM:

- The background PROM `rt06.ic2` has one byte per 8 × 8 block, as the
  color PROMs of Ozma Wars: address `(offset >> 8 << 5) | (offset & 0x1F)`.
- The block is **blue**, or **green** where bits 2 and 3 of its byte are
  both set and bit 4 of port 5 selects the field.
- Bit 3 of port 5 turns the background off (black).

The palette is 3 bits per color (MAME's `RBG_3BIT`): bit 0 red, bit 1 blue,
bit 2 green. MAME notes that the equations derived from the schematics do
not give the right background colors, and uses this rule, which does.

## Special

- **Color RAM with mirrors:** writing to any of the four addresses of a cell
  changes it, and reading any of them returns it.
- **Coin lockout:** bit 2 of port 5 drives a solenoid in the coin door,
  which rejects coins when the game cannot take them.
- **Name reset:** an operator button erases the name of the high score.

## In xpire

- **Emulated:** the CPU and its timing, the memory map, the color RAM with
  its mirrors (a chip on the memory bus that ignores bits 5 and 6, as the
  board does), the background PROM with its field and its off bit, the
  interrupts, the shift register and the inputs of player 1.
- **Keys:** arrows, `Space`, `C`, `Enter` and `2`.
- **Sound:** the sound board (`xpire/devices/chaser_audio.py`): the dots,
  the music, the effects and the explosion, with the values of their
  components as in MAME, and its SN76477 (`xpire/devices/sn76477.py`).
  Where MAME's code departs from its own comment, the 555 follows the
  board: each high phase uses the effect bits as they are when it starts,
  so an effect turned off during a chirp stops at its end.
- **Not emulated:** the DIP switches (all off: 3 lives, easy), player 2, the
  coin lockout, the cocktail flip and the watchdog.
