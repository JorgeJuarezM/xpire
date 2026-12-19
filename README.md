[![codecov](https://codecov.io/gh/JorgeJuarezM/xpire/graph/badge.svg?token=ZL54DIVD0M)](https://codecov.io/gh/JorgeJuarezM/xpire)

# XPIRE – eXtended PYthon Interpreter for Retro Emulation

## Basic implementation of an Intel 8080 Emulator

Right now, the emulator is able to run simple 8080 binary programs. I will work on more complex features later.

For future releases, i expect to emulate another CPU / Machines and make this project extensible enough to handle this.

## Usage

```
pip install .                 # or: pip install xpire
xpire                         # open the frontend (the games in ./ROMS)
xpire frontend --roms DIR     # the frontend, with the games in another folder
xpire machines                # list the available machines
xpire run path/to/rom         # run a ROM (default machine: SI)
xpire run -m MACHINE path     # e.g. xpire run -m OZMAWARS ROMS/ozmawars
xpire run --fullscreen path   # start in full screen
xpire run --scale 2 path      # open the window at twice the real size
```

`python -m xpire ...` works as well.

### Frontend

`xpire` without a command opens a window that lists the games found in the
`ROMS` folder of the current directory (or `--roms DIR`, or the `XPIRE_ROMS`
environment variable). Each subfolder is recognized by its files, whatever its
name; see [Supported games](#supported-games). Select a game and press `Enter`
(or double-click, or `Play`) to run it in its own window. The options
choose whether it runs with sound, in full screen and with the debugger, and
`Size` sets the size of the game window: `x1` (the real size, the default),
`x2` or `x4`; the frontend remembers
it in `~/.config/xpire/settings.json` (`%APPDATA%\xpire` on Windows, or the
`XPIRE_CONFIG` folder). `F5` reads the folder again.

<img src="docs/screenshots/frontend.png" width="700" alt="The frontend">

Like the debugger, the frontend uses Tk and needs Tk 8.6 or newer (see
[Debugger](#debugger)); the games run in their own process.

### Controls

| Key            | Action                          |
|----------------|---------------------------------|
| `C`            | insert a coin                   |
| `Enter`        | start (1 player)                |
| `←` / `→`      | move                            |
| `Space`        | fire                            |
| `D`            | open the [debugger](#debugger)  |
| `S`            | scanlines on / off              |
| `F` / `F11`    | full screen on / off            |
| `Esc`          | leave full screen               |

The game is drawn on a canvas with the proportions of your screen: a border
around the 224×256 pixels of the board fills the rest, with a thin gray
frame drawn on it next to the game. The border is drawn by the beam too,
which goes over each row of the canvas at the same moment of every frame,
and its color changes every 16 rows through the 8 colors of a TV's color
bars: all the stripes have the same width, and each row always has the
same color. The order of the colors is chosen at random when the game
loads, so it changes from one run to the next.

With `--scanlines` (or the `Scanlines` option of the frontend, or `S` while
playing) a thin dark gap separates the lines of the beam, as on a CRT: a
third of a line's thickness in the window, so every line of the game is
still seen, however large the window. Lines too thin for a gap darken one
in two instead. The monitor is rotated, so the lines are vertical.

The window opens at the real size of that canvas, one pixel per pixel of the
board (or `--scale` times it), and it can be resized: the canvas takes the
proportions of the window, so the game keeps its own and the border fills
the rest. In full screen it fills the screen. The frontend has a
`Full screen` option.

Insert the coin once the attract mode is on screen: a coin inserted while a
game boots is not counted.

## Supported games

ROMs are not included. Keep yours in `ROMS/`, one directory per game (the
directory is ignored by git), and run them like this:

| Game                                   | Machine    | Command                                        | Color |
|----------------------------------------|------------|------------------------------------------------|-------|
| Space Invaders (Taito, 1978)           | `SI`       | `xpire run ROMS/invaders/invaders.rom`         | no    |
| Ozma Wars (SNK, 1979)                  | `OZMAWARS` | `xpire run -m OZMAWARS ROMS/ozmawars`          | yes   |
| Ozma Wars, set 2                       | `OZMAWARS` | `xpire run -m OZMAWARS ROMS/ozmawars2`         | no    |
| Ozma Wars, set 3                       | `OZMAWARS` | `xpire run -m OZMAWARS ROMS/ozmawars3`         | no    |
| Ozma Wars, "mr" bootleg                | `OZMAWARS` | `xpire run -m OZMAWARS ROMS/ozmawarsmr`        | no    |
| Lunar Rescue (Taito, 1979)             | `LRESCUE`  | `xpire run -m LRESCUE ROMS/lrescue`            | yes   |
| Space Phantoms (Zilec, 1979)           | `SPACEPH`  | `xpire run -m SPACEPH ROMS/spaceph`            | no    |
| Solar Fight (Ozma Wars bootleg)        | `SOLFIGHT` | `xpire run -m SOLFIGHT ROMS/solfight`          | no    |
| Space Chaser (Taito, 1979)             | `SCHASER`  | `xpire run -m SCHASER ROMS/schaser`            | yes   |
| Space Chaser, sets 2, 3 and 4          | `SCHASER`  | `xpire run -m SCHASER ROMS/schasera`           | yes   |

<table>
  <tr>
    <th>Space Invaders</th><th>Ozma Wars</th><th>Lunar Rescue</th><th>Space Phantoms</th>
  </tr>
  <tr>
    <td><img src="docs/screenshots/invaders-attract.png" width="224" alt="Space Invaders, attract mode"></td>
    <td><img src="docs/screenshots/ozmawars-attract.png" width="224" alt="Ozma Wars, attract mode"></td>
    <td><img src="docs/screenshots/lrescue-attract.png" width="224" alt="Lunar Rescue, attract mode"></td>
    <td><img src="docs/screenshots/spaceph-attract.png" width="224" alt="Space Phantoms, attract mode"></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/invaders-game.png" width="224" alt="Space Invaders, a game"></td>
    <td><img src="docs/screenshots/ozmawars-game.png" width="224" alt="Ozma Wars, a game"></td>
    <td><img src="docs/screenshots/lrescue-game.png" width="224" alt="Lunar Rescue, a game"></td>
    <td><img src="docs/screenshots/spaceph-game.png" width="224" alt="Space Phantoms, a game"></td>
  </tr>
  <tr>
    <th>Ozma Wars, set 2</th><th>Ozma Wars, set 3</th><th>Ozma Wars, "mr" bootleg</th><th>Solar Fight</th>
  </tr>
  <tr>
    <td><img src="docs/screenshots/ozmawars2-attract.png" width="224" alt="Ozma Wars set 2, attract mode"></td>
    <td><img src="docs/screenshots/ozmawars3-attract.png" width="224" alt="Ozma Wars set 3, attract mode"></td>
    <td><img src="docs/screenshots/ozmawarsmr-attract.png" width="224" alt="Ozma Wars mr bootleg, attract mode"></td>
    <td><img src="docs/screenshots/solfight-attract.png" width="224" alt="Solar Fight, attract mode"></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/ozmawars2-game.png" width="224" alt="Ozma Wars set 2, a game"></td>
    <td><img src="docs/screenshots/ozmawars3-game.png" width="224" alt="Ozma Wars set 3, a game"></td>
    <td><img src="docs/screenshots/ozmawarsmr-game.png" width="224" alt="Ozma Wars mr bootleg, a game"></td>
    <td><img src="docs/screenshots/solfight-game.png" width="224" alt="Solar Fight, a game"></td>
  </tr>
  <tr>
    <th>Space Chaser</th><th></th><th></th><th></th>
  </tr>
  <tr>
    <td><img src="docs/screenshots/schaser-attract.png" width="224" alt="Space Chaser, attract mode"></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/schaser-game.png" width="224" alt="Space Chaser, a game"></td>
  </tr>
</table>

Space Chaser has color RAM: the game paints each block of 8×4 pixels, on a
blue background from a PROM (`rt06.ic2`). Its joystick moves in four
directions (`↑` `↓` `←` `→`) and `2` starts a game for two players. The sets 2, 3 and 4 are in `ROMS/schasera`, `ROMS/schaserb` and
`ROMS/schaserc`.

The screenshots are rendered by `make screenshots` from the ROMs in `ROMS/`.

### How the machines work

[docs/games](docs/games/README.md) documents the original machines: the
Space Invaders board (CPU, timing, interrupts, shift register, video) and,
for each game, its memory map, ROM chips, input and output ports, DIP
switches, color hardware, sound and what xpire emulates of it.

### More games

[docs/ARCADE_GAMES.md](docs/ARCADE_GAMES.md) lists the 168 games of MAME
built on this hardware, by how hard it is to add them to xpire, from tier 0
(supported) to tier 5 (the horizontal Midway games). Unpack a game's MAME zip
into `ROMS/<name>/`: once xpire supports it, the frontend finds it there.

### ROM files

Each directory holds the files of a MAME dump, with MAME's names:

```
ROMS/
├── invaders/     invaders.rom (or invaders.h, .g, .f, .e joined in that order)
├── ozmawars/     mw01-mw06, color PROMs 01.1 and 02.2
├── ozmawars2/    oz1-oz12
├── ozmawars3/    u32-u36, u38 + oz6-oz10, oz12 (*)
├── ozmawarsmr/   77.1l, 78.1kj, 79.1h, 80.1g, 84.1b + oz1-oz4, oz9-oz11 (*)
├── lrescue/      lrescue.1-lrescue.6, color PROM 7643-1.cpu
├── spaceph/      sv01.bin-sv12.bin (*)
└── solfight/     solfight.m, .n, .p, .r, .t + mw05 (*)
```

(*) Some MAME dumps only have the chips that differ from Ozma Wars; copy the
missing ones from the other Ozma Wars directories:

- ozmawars3: `oz6`-`oz10` and `oz12` of ozmawars2.
- ozmawarsmr: `oz1`-`oz4` and `oz9`-`oz11` of ozmawars2.
- spaceph: `oz2`, `oz4`, `oz10` and `oz11` of ozmawars2, renamed `sv02.bin`,
  `sv04.bin`, `sv10.bin` and `sv11.bin`.
- solfight: `mw05` of ozmawars.

The `OZMAWARS`, `LRESCUE`, `SPACEPH` and `SOLFIGHT` machines also take a
single file: its first 8 KB go to `0x0000` and the rest to `0x4000`. A game
with color PROMs is drawn in black and white without them.

### Machines

All the machines run at the speed of the Space Invaders board. Its 19.968 MHz
crystal drives the CPU at 1.9968 MHz and the video at 4.992 MHz: a line lasts
128 CPU cycles and a frame has 262 lines, 224 visible and 38 of vertical blank,
so 33,536 cycles at 59.54 frames per second. Each instruction takes the cycles
of the Intel 8080 datasheet (e.g. a conditional `CALL` takes 11 or 17), cycles
past the end of a line count for the next one, and the screen interrupts come
when the beam starts line 96 (`RST 1`) and line 224 (`RST 2`, vertical blank).
The window shows the frames at that rate.

`SI` and `XPIRE` use the Space Invaders memory map: 8 KB of read-only ROM at
`0x0000-0x1FFF`, 8 KB of RAM at `0x2000-0x3FFF` (video memory from `0x2400`),
and `0x4000-0xFFFF` mirroring `0x0000-0x3FFF`. Writes to the ROM are ignored.

On `XPIRE`, a program selects the background color with `OUT 07h`
(0 black, 1 red, 2 green, 3 blue).

`OZMAWARS`, `LRESCUE`, `SPACEPH` and `SOLFIGHT` run on the same board with
4 KB more ROM at `0x4000-0x4FFF` (`0x4000-0x5FFF` is read-only, and only
`0x8000-0xFFFF` mirror `0x0000-0x7FFF`). With color PROMs, each 8x8 block of
video RAM takes its color from the PROM; bit 5 of port 5 selects the second
map and bit 2 of port 3 turns the screen red (a single PROM serves both maps).

`SCHASER` has ROM at `0x0000-0x1FFF` and `0x4000-0x47FF`, RAM at
`0x2000-0x3FFF` and 2 KB of color RAM at `0xC000-0xDFFF`: the color of the
video byte at `0x2000 + n` is at `0xC000 + n`, and bits 5 and 6 of `n` are not
decoded, so a color covers 8×4 pixels. The background PROM paints each 8x8
block blue, or green where port 5 bit 4 selects the field; port 5 bit 3 turns
it off. Its inputs are active high: port 1 has the joystick, fire, the starts
and the coin.

### Sound

The sound comes from the boards' analog circuits and SN76477 chips,
emulated with the values of their components as MAME does, so no sample
files are needed, and each sound starts at the moment the game writes to
its port (output ports 3 and 5):

- **Space Invaders:** the shot, the explosions, the fleet's march, the UFO
  and the rest. Bit 5 of port 3 turns the amplifier on; the game keeps it
  off in attract mode.
- **Space Chaser:** its own board: the dots, the music, the effects and the
  explosion.
- **Ozma Wars:** no schematic of its board is known: its sounds are
  modelled from recordings of a real one (MAME's sample set), measuring
  each one's oscillators, noise and envelope. No sample files are played.
- **Space Phantoms, Solar Fight and the Ozma Wars bootleg:** the Space
  Invaders board, as in MAME.

Lunar Rescue has its own sound hardware, not emulated yet: until then it
plays the Space Invaders board, which may not match the game. Use
`--no-sound` to mute:

```
xpire run --no-sound path/to/rom
```

### Debugger

`xpire run --debug path/to/rom` opens a debugger window next to the game,
paused at the first instruction. Press `D` while a game runs to open it later.

- Disassembly around `PC`, registers, flags, the stack and a memory viewer.
- Continue/pause (`F5`), step one instruction (`F10`), run to the end of the
  frame (`F11`).
- Breakpoints: double-click a line, press `F9` on the selected line, or type
  an address (`0x0008`, `$0008`, `0008h`).
- Raise the screen interrupts by hand: `F7` (RST 1) and `F8` (RST 2).

The window uses Tk in a separate process (Tk and pygame cannot share a
process on macOS). It needs Tk 8.6 or newer: the Python 3.9 that ships with
Xcode has Tk 8.5, which leaves the window's text blank; use a Python from
python.org, Homebrew (`python-tk`) or `uv`.

## Development

```
make venv        # (re)create .venv (Python 3.13 via uv if installed) + package and dev tools
make test        # unit tests
make test_roms   # download the 8080 diagnostic ROMs used by the integration tests
make test_slow   # also run CPUTEST
make lint
make run_invaders   # ROM=path/to/invaders.rom, default ROMS/invaders/invaders.rom
make bot_invaders   # watch a bot clear the first wave
make benchmark      # emulator speed in fps, without a window
make screenshots    # render docs/screenshots from the ROMs in ROMS/ (all but frontend.png)
```

## Feel free to contribute or contact me about this project jjuarez007@gmail.com


https://github.com/user-attachments/assets/79b43232-25ed-473c-aa20-df3f69df9975

