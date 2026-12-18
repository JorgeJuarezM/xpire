"""
Ozma Wars (SNK, 1979).

It runs on the Space Invaders board with 4 KB more ROM: 8 KB at
0x0000-0x1FFF, as Space Invaders, and 4 KB at 0x4000-0x4FFF. RAM stays at
0x2000-0x3FFF (video RAM from 0x2400). Only A15 is not decoded, so
0x8000-0xFFFF mirror 0x0000-0x7FFF.

The controls are those of Space Invaders. The game also reads input
port 0 (DIP switches on the board). Its sound hardware is different from
Space Invaders'; for now it plays the Space Invaders effects on the same
ports.

Colour comes from two 1 KB PROMs (01.1 and 02.2), as on Taito's Space
Invaders Part II board: each one maps every 8x8 block of video RAM to one
of 8 colours. Bit 5 of port 5 selects the second map (cocktail mode) and
bit 2 of port 3 turns every pixel red (when the player's ship is hit).
Without the PROMs (the ozmawars2 dump, a single file) the game is drawn in
black and white.
"""

import os
from typing import Dict, List, Optional, Sequence, Tuple

from xpire.constants import Colors
from xpire.cpus.intel_8080 import Intel8080
from xpire.devices.bus import Bus
from xpire.exceptions import RomNotFound, RomTooLarge
from xpire.scenes.space_invaders import (
    FRAME_ROW_SIZE,
    SCREEN_LINE_SIZE,
    VIDEO_MEMORY_BASE,
    SpaceInvadersScene,
)

ADDRESS_MASK = 0x7FFF
LOWER_ROM_START = 0x0000
LOWER_ROM_SIZE = 0x2000
UPPER_ROM_START = 0x4000
UPPER_ROM_SIZE = 0x2000  # 0x4000-0x5FFF is ROM space; the game uses 4 KB
DIP_SWITCHES_PORT = 0x00
UNUSED_PORT = 0x00

# ROM chips of the known dumps, as named in MAME: the chips of the lower
# ROM (0x0000) and those of the upper ROM (0x4000), in address order.
CHIP_SETS: Tuple[Tuple[Sequence[str], Sequence[str]], ...] = (
    (("mw01", "mw02", "mw03", "mw04"), ("mw05", "mw06")),  # ozmawars
    (  # ozmawars2: the same program in 1 KB chips (6 bytes differ)
        ("oz1", "oz2", "oz3", "oz4", "oz5", "oz6", "oz7", "oz8"),
        ("oz9", "oz10", "oz11", "oz12"),
    ),
)


RAM_START = 0x2000
# Colour PROMs: one byte per 8x8 block of RAM (32 rows of 8 lines x 32
# bytes), counted from RAM_START; the low 3 bits are the colour.
COLOR_PROMS = ("01.1", "02.2")
COLOR_PROM_SIZE = 0x400
COLOR_BITS = 0x07
SCREEN_RED_BIT = 0x04  # port 3
COLOR_MAP_BIT = 0x20  # port 5
# Colour index bits: 0 red, 1 blue, 2 green.
PALETTE = tuple(
    (0xFF * (i & 1), 0xFF * (i >> 2 & 1), 0xFF * (i >> 1 & 1)) for i in range(8)
)


class OzmaWarsCPU(Intel8080):
    """Intel 8080 whose writes to both ROM areas are ignored."""

    def write_memory_byte(self, address, value) -> None:
        address = address & self.address_mask
        if address < LOWER_ROM_SIZE or (
            UPPER_ROM_START <= address < UPPER_ROM_START + UPPER_ROM_SIZE
        ):
            return
        self.memory[address] = value & 0xFF


class OzmaWarsScene(SpaceInvadersScene):
    CPU = OzmaWarsCPU

    def __init__(self):
        super().__init__()
        self.cpu.address_mask = ADDRESS_MASK
        bus = self.cpu.bus
        bus.read_mapping[DIP_SWITCHES_PORT] = Bus.Address.DUMMY_DEVICE
        # The game builds an OUT instruction in RAM (0x2001) and calls it; the
        # second dump also writes to port 0, which the board does not decode.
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

        memory = bytearray(0x10000)
        memory[LOWER_ROM_START : LOWER_ROM_START + len(lower)] = lower
        memory[UPPER_ROM_START : UPPER_ROM_START + len(upper)] = upper
        self.cpu.memory = memory

    @staticmethod
    def _read_color_proms(directory: str) -> Optional[Tuple[bytes, bytes]]:
        """Both colour PROMs, or None if the directory has none of them."""
        paths = [os.path.join(directory, name) for name in COLOR_PROMS]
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
        return proms[0], proms[1]

    def draw_line(self, line):
        """Draw a screen line, each byte with the colour of its 8x8 block."""
        if self.color_maps is None:
            super().draw_line(line)
            return
        tables = self._tables_for_line(line)
        memory_base = VIDEO_MEMORY_BASE + line * SCREEN_LINE_SIZE
        video_line = self.cpu.memory[memory_base : memory_base + SCREEN_LINE_SIZE]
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

    @staticmethod
    def _read_chips(directory: str) -> Tuple[bytes, bytes]:
        for lower_chips, upper_chips in CHIP_SETS:
            if os.path.isfile(os.path.join(directory, lower_chips[0])):
                break
        else:
            names = " or ".join(chips[0][0] for chips in CHIP_SETS)
            raise RomNotFound(os.path.join(directory, names))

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
