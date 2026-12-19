"""
Space Invaders boards with more ROM and colour PROMs (Taito's Space
Invaders Part II board and its relatives, such as SNK's Ozma Wars or
Taito's Lunar Rescue).

They have 8 KB of ROM at 0x0000-0x1FFF, as Space Invaders, and up to 8 KB
more at 0x4000-0x5FFF. RAM stays at 0x2000-0x3FFF (video RAM from 0x2400).
Only A15 is not decoded, so 0x8000-0xFFFF mirror 0x0000-0x7FFF. The chips
are mapped on the CPU's memory bus (see map_memory). The
controls are those of Space Invaders; input port 0 (DIP switches) reads 0
and writes to it are ignored. The sound hardware differs from game to
game; for now they play the Space Invaders effects on the same ports.

Colour comes from 1 KB PROMs: each one maps every 8x8 block of RAM to one
of 8 colours. Bit 5 of port 5 selects the second map (cocktail mode) and
bit 2 of port 3 turns every pixel red (when the player's ship is hit). A
game with a single PROM uses it for both maps. Without the PROMs (a dump
without them, a single file) the game is drawn in black and white.

A game is a subclass that names its ROM chips (CHIP_SETS) and its colour
PROMs (COLOR_PROMS), as in MAME.
"""

import os
from typing import Dict, List, Optional, Sequence, Tuple

from xpire.constants import Colors
from xpire.devices.bus import Bus
from xpire.devices.memory import RAM, ROM
from xpire.exceptions import RomNotFound, RomTooLarge
from xpire.scenes.space_invaders import (
    FRAME_ROW_SIZE,
    RAM_END,
    RAM_START,
    SCREEN_LINE_SIZE,
    VIDEO_MEMORY_BASE,
    SpaceInvadersScene,
)

NOT_DECODED = 0x8000  # A15
LOWER_ROM_START = 0x0000
LOWER_ROM_END = 0x1FFF
LOWER_ROM_SIZE = LOWER_ROM_END - LOWER_ROM_START + 1
UPPER_ROM_START = 0x4000
UPPER_ROM_END = 0x5FFF
UPPER_ROM_SIZE = UPPER_ROM_END - UPPER_ROM_START + 1
# 0x6000-0x7FFF: xpire keeps 8 KB of RAM of its own here.
HIGH_RAM_START = 0x6000
HIGH_RAM_END = 0x7FFF
DIP_SWITCHES_PORT = 0x00
UNUSED_PORT = 0x00

ChipSet = Tuple[Sequence[str], Sequence[str]]

# Colour PROMs: one byte per 8x8 block of RAM (32 rows of 8 lines x 32
# bytes), counted from RAM_START; the low 3 bits are the colour.
COLOR_PROM_SIZE = 0x400
COLOR_BITS = 0x07
SCREEN_RED_BIT = 0x04  # port 3
COLOR_MAP_BIT = 0x20  # port 5
# Colour index bits: 0 red, 1 blue, 2 green.
PALETTE = tuple(
    (0xFF * (i & 1), 0xFF * (i >> 2 & 1), 0xFF * (i >> 1 & 1)) for i in range(8)
)


class ColorBoardScene(SpaceInvadersScene):
    # ROM chips of the known dumps, as named in MAME: for each dump, the
    # chips of the lower ROM (0x0000) and of the upper ROM (0x4000), in
    # address order. Its colour PROMs: one name per map, or one for both.
    CHIP_SETS: Tuple[ChipSet, ...] = ()
    COLOR_PROMS: Tuple[str, ...] = ()

    def __init__(self):
        self.upper_rom = ROM(bytes(UPPER_ROM_SIZE))
        self.high_ram = RAM(HIGH_RAM_END - HIGH_RAM_START + 1)
        super().__init__()
        bus = self.cpu.bus
        bus.read_mapping[DIP_SWITCHES_PORT] = Bus.Address.DUMMY_DEVICE
        # Not decoded by the board (Ozma Wars' second dump writes to it).
        bus.write_mapping[UNUSED_PORT] = Bus.Address.DUMMY_DEVICE
        self.color_maps: Optional[Tuple[bytes, bytes]] = None
        self._line_tables: Dict[Tuple[int, bool, int], List[List[bytes]]] = {}

    def load_rom(self, program_path: str) -> None:
        """
        Load the game from a directory with the ROM chips of a known dump
        (see CHIP_SETS), or from a single file: its first 8 KB go to
        0x0000 and the rest to 0x4000.

        Raises:
            RomNotFound: If the path does not exist or a chip is missing.
            RomTooLarge: If the ROM does not fit in the ROM areas.
        """
        self.color_maps = None
        self._line_tables.clear()
        if os.path.isdir(program_path):
            lower, upper = self._read_chips(program_path)
            self.color_maps = self._read_color_proms(program_path)
        else:
            try:
                with open(program_path, "rb") as f:
                    data = f.read()
            except FileNotFoundError as e:
                raise RomNotFound(program_path) from e
            lower, upper = data[:LOWER_ROM_SIZE], data[LOWER_ROM_SIZE:]

        size = len(lower) + len(upper)
        if len(lower) > LOWER_ROM_SIZE or len(upper) > UPPER_ROM_SIZE:
            raise RomTooLarge(program_path, size, LOWER_ROM_SIZE + UPPER_ROM_SIZE)

        self.rom = ROM(lower.ljust(LOWER_ROM_SIZE, b"\x00"))
        self.upper_rom = ROM(upper.ljust(UPPER_ROM_SIZE, b"\x00"))
        self.map_memory()

    def map_memory(self) -> None:
        """Connect the board's chips to the CPU's memory bus."""
        bus = self.cpu.memory_bus
        bus.map(LOWER_ROM_START, LOWER_ROM_END, self.rom, mirror=NOT_DECODED)
        bus.map(RAM_START, RAM_END, self.ram, mirror=NOT_DECODED)
        bus.map(UPPER_ROM_START, UPPER_ROM_END, self.upper_rom, mirror=NOT_DECODED)
        bus.map(HIGH_RAM_START, HIGH_RAM_END, self.high_ram, mirror=NOT_DECODED)

    def _read_color_proms(self, directory: str) -> Optional[Tuple[bytes, bytes]]:
        """The two colour maps, or None if the directory has no PROMs."""
        paths = [os.path.join(directory, name) for name in self.COLOR_PROMS]
        if not any(os.path.isfile(path) for path in paths):
            return None
        proms = []
        for path in paths:
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except FileNotFoundError as e:
                raise RomNotFound(path) from e
            if len(data) > COLOR_PROM_SIZE:
                raise RomTooLarge(path, len(data), COLOR_PROM_SIZE)
            proms.append(data.ljust(COLOR_PROM_SIZE, b"\x00"))  # short: black
        return proms[0], proms[-1]

    def draw_line(self, line):
        """Draw a screen line, each byte with the colour of its 8x8 block."""
        if self.color_maps is None:
            super().draw_line(line)
            return
        tables = self._tables_for_line(line)
        memory_base = VIDEO_MEMORY_BASE + line * SCREEN_LINE_SIZE
        start = memory_base - RAM_START
        video_line = self.ram.data[start : start + SCREEN_LINE_SIZE]
        start = line * FRAME_ROW_SIZE
        self.framebuffer[start : start + FRAME_ROW_SIZE] = b"".join(
            [table[value] for table, value in zip(tables, video_line)]
        )

    def _tables_for_line(self, line: int) -> List[List[bytes]]:
        """The pixel table of each byte of a line, in the current mode."""
        second_map = bool(self.sound_board.port_2 & COLOR_MAP_BIT)
        red = bool(self.sound_board.port_1 & SCREEN_RED_BIT)
        row = (VIDEO_MEMORY_BASE - RAM_START + line * SCREEN_LINE_SIZE) >> 8
        key = (second_map, red, row)
        tables = self._line_tables.get(key)
        if tables is None:
            background = self.get_background_color()
            prom = self.color_maps[second_map]
            colors = prom[row * SCREEN_LINE_SIZE : (row + 1) * SCREEN_LINE_SIZE]
            tables = [
                self.pixel_table(
                    background, Colors.RED if red else PALETTE[c & COLOR_BITS]
                )
                for c in colors
            ]
            self._line_tables[key] = tables
        return tables

    def _choose_chip_set(self, directory: str) -> ChipSet:
        """
        The first dump whose chips are all in the directory; else the one
        with most of them, so that the error names a chip it misses.
        """
        best: Optional[ChipSet] = None
        best_found = 0
        for chip_set in self.CHIP_SETS:
            names = tuple(chip_set[0]) + tuple(chip_set[1])
            found = sum(os.path.isfile(os.path.join(directory, n)) for n in names)
            if found == len(names):
                return chip_set
            if found > best_found:
                best, best_found = chip_set, found
        if best is None:
            first_chips = dict.fromkeys(chips[0][0] for chips in self.CHIP_SETS)
            raise RomNotFound(os.path.join(directory, " or ".join(first_chips)))
        return best

    def _read_chips(self, directory: str) -> Tuple[bytes, bytes]:
        lower_chips, upper_chips = self._choose_chip_set(directory)

        def read(names: Sequence[str]) -> bytes:
            data = b""
            for name in names:
                path = os.path.join(directory, name)
                try:
                    with open(path, "rb") as f:
                        data += f.read()
                except FileNotFoundError as e:
                    raise RomNotFound(path) from e
            return data

        return read(lower_chips), read(upper_chips)
