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

## Development

```
make venv        # create .venv and install the package in editable mode + dev tools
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

