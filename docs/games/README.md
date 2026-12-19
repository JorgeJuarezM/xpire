# Technical notes of the games

How the original machines of the games that xpire runs worked: their CPU,
memory map, ROM chips, I/O ports, inputs, video, interrupts and sound, and
what xpire emulates of them.

They all run on the same family of boards, the Space Invaders board of
Taito and Midway (1978) and its derivatives. Start with the board, then read
the game:

| Document | Machine in xpire | MAME sets |
|----------|------------------|-----------|
| [The Space Invaders board](space-invaders-board.md) | | the base of all of them |
| [Space Invaders](space-invaders.md) | `SI` | `invaders` |
| [Ozma Wars](ozma-wars.md) | `OZMAWARS` | `ozmawars`, `ozmawars2`, `ozmawars3`, `ozmawarsmr` |
| [Space Phantoms](space-phantoms.md) | `SPACEPH` | `spaceph` |
| [Solar Fight](solar-fight.md) | `SOLFIGHT` | `solfight` |
| [Lunar Rescue](lunar-rescue.md) | `LRESCUE` | `lrescue` |
| [Space Chaser](space-chaser.md) | `SCHASER` | `schaser`, `schasera`, `schaserb`, `schaserc` |

[ARCADE_GAMES.md](../ARCADE_GAMES.md) lists the other games of the family
and how hard it is to add them.

## Conventions

- Addresses and port values are hexadecimal (`0x2400`, or `2400h` in 8080
  assembly). Bit 0 is the least significant bit.
- A port is *read* with `IN n` and *written* with `OUT n`. The 8080 has 256
  I/O ports, separate from memory; these boards decode only the low 3 bits.
- An input is *active high* when its bit reads 1 while the switch is closed
  (a button pressed), *active low* when it reads 0.
- The names of ROM chips, input ports (`IN0`, `IN1`, `IN2`) and machine
  configurations are those of MAME.

## Sources

- MAME's drivers for this hardware, in `src/mame/midw8080/`:
  `mw8080bw.cpp` and `mw8080bw.h` (the Midway board, Space Invaders),
  `mw8080bw_a.cpp` (its sound), `8080bw.cpp` (Taito and other makers),
  `8080bw_v.cpp` (their video) and `8080bw_a.cpp` (their sound).
- The Intel 8080 datasheet, for the cycles of each instruction.
- The ROMs themselves: some details were checked in the code of the games.
