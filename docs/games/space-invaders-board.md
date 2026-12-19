# The Space Invaders board

Taito designed it for Space Invaders (1978) and Midway built it in the
United States. It was one of the first arcade boards with a microprocessor
and a framebuffer instead of hardwired logic, and many games of 1978–1980
reused it with small changes: more ROM, color, other sound. Every game in
this folder runs on it.

## Overview

| Part | What it is |
|------|------------|
| CPU | Intel 8080A at 1.9968 MHz |
| Master clock | 19.968 MHz crystal: CPU = ÷10, pixel clock = ÷4 (4.992 MHz) |
| ROM | 8 KB at `0x0000–0x1FFF` (4 × 2 KB or 8 × 1 KB chips) |
| RAM | 8 KB at `0x2000–0x3FFF`: 1 KB of work RAM, 7 KB of video RAM |
| Video | 1 bit per pixel, 256 × 224 visible, monitor rotated 90° |
| Interrupts | two per frame, `RST 1` and `RST 2`, from the video counters |
| Shift register | MB14241 (or 74xx logic): shifts 16 bits for the sprites |
| Sound | analog (discrete) circuits and an SN76477, switched by output ports |
| Watchdog | resets the CPU if the program stops writing to it |

## Timing

The video hardware counts pixels and lines; the CPU runs from the same
crystal, so a line always lasts the same number of CPU cycles.

There is no clock chip (the 8224 that many 8080 systems use divides its
crystal by 9, and this board needs 10). A 19.968 MHz oscillator is divided by
counters: by 10 for the CPU and by 4 for the pixel clock (the counter at C7
and the flip-flop at B5). The pixel clock drives the two sync chains:

- **Horizontal** (counters D5 and E5, 8 bits): when it overflows it toggles
  the HBLANK flip-flop (A5) and reloads 0 (HBLANK ends) or 192 (HBLANK
  begins): 256 + 64 = 320 pixels per line.
- **Vertical** (counters E6 and E7, 8 bits): it counts once per line, at the
  end of HBLANK. When it overflows it toggles VBLANK and reloads 32 or 218:
  224 + 38 = 262 lines. During the visible lines it counts `0x20`–`0xFF`, and
  during VBLANK `0xDA`–`0xFF`.

| | Value |
|---|---|
| Pixel clock | 19.968 MHz ÷ 4 = 4.992 MHz |
| Line | 320 pixel clocks (256 visible + 64 of horizontal blank) = **128 CPU cycles** |
| Frame | 262 lines (224 visible + 38 of vertical blank) = **33,536 CPU cycles** |
| Frame rate | 4.992 MHz ÷ 320 ÷ 262 = **59.54 Hz** |
| Horizontal | blank from H = 256, sync 272–288, total 320 |
| Vertical | blank from V = 224, total 262 |

Every instruction of the 8080 takes the cycles of the datasheet (4 to 18;
a conditional `CALL` takes 11 when it is not taken and 17 when it is), so the
program runs exactly as fast as on the board.

## Memory map

```
0x0000-0x1FFF  ROM      program (read only; writes are ignored)
0x2000-0x23FF  RAM      work RAM: variables and the stack
0x2400-0x3FFF  RAM      video RAM: 224 lines × 32 bytes
```

### Address decoding and mirrors

The board does not look at all 16 address lines: it decodes only what it
needs to tell its chips apart, which takes fewer logic chips. As a result,
the same RAM or ROM answers at several addresses, its *mirrors*.

MAME describes the decoding of the Midway board like this (15 bits, A15 is
not connected):

```
A14 A13 A12 ... A0
 x   0   x  ... x    ROM (A14 selects the first or the second 8 KB)
 -   1   x  ... x    RAM (A14 is ignored)
```

- **A15** is not decoded: `0x8000–0xFFFF` is a copy of `0x0000–0x7FFF`.
- **A13** chooses between ROM (0) and RAM (1).
- **A14** chooses the ROM area for ROM, and is ignored for RAM.

| Address | What answers |
|---------|--------------|
| `0x0000–0x1FFF` | ROM |
| `0x2000–0x3FFF` | RAM |
| `0x4000–0x5FFF` | second ROM area: empty on Space Invaders, used by the games with more ROM |
| `0x6000–0x7FFF` | the RAM again: `0x6400` is the same byte as `0x2400` |
| `0x8000–0xFFFF` | all of the above again |

A write to a mirror changes the real byte: writing to `0x6400` lights the
same pixels as writing to `0x2400`, and a stack that grew below `0x2000`
would land in the ROM area, where writes are lost. Writes to ROM are always
ignored.

The game does not need the mirrors: in 6000 frames of Space Invaders
(attract mode and a game), traced in xpire, the program never read or
wrote above `0x3FFF`, and the stack never went below `0x23FE`. A program
with a bug, or another game on the board, could use them, and an emulator
that maps them behaves as the board in that case.

Each game that changes the board changes this decoding: see its document.

There is no bank switching on these boards: the whole program is always
visible to the CPU.

## Video

- **Framebuffer.** The video RAM starts at `0x2400`. Each line of the
  picture is 32 bytes = 256 pixels; **bit 0 is the first pixel** of each
  byte. 224 lines × 32 bytes = 7 KB (`0x2400–0x3FFF`). The lines of the
  first 1 KB (`0x2000–0x23FF`) fall in the vertical blank and are never
  shown, so the program uses that memory as work RAM.
- **Rotated monitor.** The monitor is mounted turned 90° (MAME's `ROT270`):
  each line of video RAM is a column of the screen, drawn from bottom to
  top, and the first line is the left column. The player sees a vertical
  screen of 224 × 256.
- **Black and white.** The board only knows lit and dark pixels. Space
  Invaders gets its colors from strips of colored cellophane stuck on the
  screen; the color boards of other games add PROMs or RAM (see each game).

## Interrupts

Two interrupts per frame tell the program where the beam is, so that it
can redraw the half of the screen that is not being drawn at that moment.

A D flip-flop (E3) raises the CPU's INT line. It is clocked by
`!(64V | !128V) | VBLANK`, decoded from the vertical chain: the signal rises
when the counter reaches `0x80` (128V set, 64V clear) and when VBLANK begins
(`0xDA`). The interrupt vector (the instruction the CPU executes) comes from
bit 6 of that counter: `0xC7 | (64V << 4) | (!64V << 3)`.

| When | Vertical counter | Line | Vector |
|------|------------------|------|--------|
| middle of the screen | `0x80`, not in blank | 96 | `RST 1` (`0xCF`, calls `0x0008`) |
| end of the screen | `0xDA`, in vertical blank | 224 | `RST 2` (`0xD7`, calls `0x0010`) |

So the interrupts come 128 lines (16,384 cycles) and 134 lines (17,152
cycles) apart.

The flip-flop holds INT until the CPU takes the interrupt. The 8080 samples
INT at the end of each instruction, but only takes it with interrupts
enabled (`EI`, which takes effect after the next instruction): an interrupt
raised while they are disabled waits for them. When it takes it, the CPU
acknowledges; that clears the flip-flop, and the board puts the vector on
the data bus, from the vertical counter at that moment. Taking it costs
11 cycles and disables interrupts again. MAME models it so
(`interrupt_trigger` and `interrupt_vector` in `mw8080bw.cpp`).

## Shift register

To draw a sprite at any horizontal position, its bytes have to be shifted
by 0 to 7 bits, which is slow on an 8080. The board does it in hardware
with a Fujitsu MB14241 (on the Midway boards, 74xx logic that does the
same):

| Port | Direction | Effect |
|------|-----------|--------|
| 2 | write | shift amount (bits 0–2) |
| 4 | write | data: the register becomes `(data << 8) \| (register >> 8)` |
| 3 | read | result: `(register << amount) >> 8`, 8 bits |

Writing two bytes to port 4 loads 16 bits; reading port 3 returns the
upper byte shifted left by the amount. Some games, and some bootleg boards,
do not use it.

## Inputs and outputs

The 8080 addresses 256 I/O ports, but the board decodes only the low
3 bits of the port number. Typically:

| Port | Read | Write |
|------|------|-------|
| 0 | `IN0`: DIP switches or unused | – |
| 1 | `IN1`: coin, starts, player 1 | – |
| 2 | `IN2`: DIP switches, player 2 | shift amount |
| 3 | shift result | sound 1 |
| 4 | – | shift data |
| 5 | – | sound 2 |
| 6 | – | watchdog |

The meaning of each bit changes from game to game: see each document.

## Sound

There is no sound processor: each effect is an analog circuit (discrete
components, and an SN76477 sound chip for the saucer of Space Invaders),
and the program switches them on and off with the bits of output ports 3
and 5. Each game has its own sound board.

## Watchdog

A counter clocked by the vertical blank resets the CPU after 255 frames
(about 4.3 seconds) unless the program writes to the watchdog port. A
program that hangs restarts by itself.

## In xpire

- `xpire/scenes/space_invaders.py` emulates the board on a timeline of
  master clock ticks (`xpire/devices/scheduler.py`, `Scheduler`), as MAME
  does with its timers. The clocks are devices (`xpire/devices/clock.py`:
  `Oscillator`, `ClockDivider`), and so are the sync chains
  (`xpire/devices/sync_chain.py`: `CounterChain`, `SyncChain`), which
  schedule an event at each overflow of the horizontal chain:
  - when HBLANK begins, the video circuit reads the line the beam has
    just drawn from video memory and sends its pixels to the monitor (in
    the vertical blank there are none, but the monitor still sees the
    line go by);
  - when a line begins, the INT flip-flop (`xpire/devices/interrupt.py`,
    `InterruptFlipFlop`) sees its clock signal, decoded from the vertical
    chain, and holds the CPU's INT line until the CPU takes the interrupt
    and reads the vector.

  The CPU runs between those events, and sees them between instructions.
  The scene also emulates the shift register (`xpire/devices/device.py`,
  `Shifter`).
- The monitor is a device of its own (`xpire/devices/screen.py`,
  `Screen`), as in the cabinet it is a separate unit: it receives each
  line from the board and knows nothing of its memory or CPU. It turns the
  picture, since the monitor was mounted rotated, and draws what xpire
  adds to fit the window: a border with the window's proportions, a frame
  around the game and the scanlines.
- The window shows the frames at 59.54 Hz (`xpire/engine.py`, `FramePacer`),
  as the monitor renders them at its size.
- The CPU has no memory of its own: it reads and writes through a memory
  bus (`xpire/devices/memory.py`, `MemoryBus`), where each machine maps its
  chips (`RAM`, `ROM`) with the address lines its decoding ignores. The
  video reads the video RAM chip directly, as the video circuit does.
- The address decoding is the board's, as in the table above
  (`xpire/scenes/space_invaders.py`, `map_memory`): the ROM ignores A15,
  the RAM ignores A14 and A15, and the empty second ROM area reads as 0.
  Writes to the ROM and to the empty area are lost.
- The sound is rendered on the board's timeline (`xpire/devices/speaker.py`,
  `Speaker`), at 24 kHz, 832 master ticks per sample: before a write to port
  3 or 5 changes an effect, the speaker renders the sound up to that tick, so
  each effect starts at the sample of its write. At the end of each frame
  the frame's samples go to the sound card as one continuous stream
  (`xpire/audio.py`, `AudioStream`).
- The effects come from the board's circuits (`xpire/devices/invaders_audio.py`,
  `InvadersAudio`), built from blocks with the values of the schematic's
  components (`xpire/devices/discrete.py`), as MAME's discrete sound system
  models them: the noise generator, the missile, the explosion, the invader
  hit, the bonus base, the fleet's four notes, the saucer hit and the
  mixer. Every circuit runs all the time, as on the board: where an
  effect's oscillators and capacitors are when it is switched on shapes
  how it starts. The flying
  saucer comes from its SN76477 chip (`xpire/devices/sn76477.py`), set up
  by its resistors and capacitors as in MAME: its SLF sweeps its VCO about
  seven times a second.
- The watchdog is not emulated: writes to port 6 are ignored.
