[![codecov](https://codecov.io/gh/JorgeJuarezM/xpire/graph/badge.svg?token=ZL54DIVD0M)](https://codecov.io/gh/JorgeJuarezM/xpire)

# XPIRE – eXtended PYthon Interpreter for Retro Emulation

## Basic implementation of an Intel 8080 Emulator

Right now, the emulator is able to run simple 8080 binary programs. I will work on more complex features later.

For future releases, i expect to emulate another CPU / Machines and make this project extensible enough to handle this.

## Usage

```
pip install .                 # or: pip install xpire
xpire machines                # list the available machines
xpire run path/to/rom         # run a ROM (default machine: SI)
xpire run -m XPIRE path/to/rom
```

`python -m xpire ...` works as well.

### Machines

Both machines use the Space Invaders memory map: 8 KB of read-only ROM at
`0x0000-0x1FFF`, 8 KB of RAM at `0x2000-0x3FFF` (video memory from `0x2400`),
and `0x4000-0xFFFF` mirroring `0x0000-0x3FFF`. Writes to the ROM are ignored.

On `XPIRE`, a program selects the background color with `OUT 07h`
(0 black, 1 red, 2 green, 3 blue).

### Sound

Both machines emulate the Space Invaders sound board on output ports 3 and 5
(shot, explosions, the fleet's march, the UFO...). The effects are generated
at start-up, so no sample files are needed. Bit 5 of port 3 turns the
amplifier on; the game keeps it off in attract mode. Use `--no-sound` to mute:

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
make run_invaders ROM=path/to/invaders.rom
make bot_invaders ROM=path/to/invaders.rom   # watch a bot clear the first wave
make benchmark ROM=path/to/invaders.rom      # emulator speed in fps, without a window
```

## Feel free to contribute or contact me about this project jjuarez007@gmail.com


https://github.com/user-attachments/assets/79b43232-25ed-473c-aa20-df3f69df9975

