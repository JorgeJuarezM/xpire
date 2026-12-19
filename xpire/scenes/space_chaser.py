"""
Space Chaser (Taito, 1979): a Space Invaders board with color RAM.

Memory map (MAME's schaser_map, src/mame/midw8080/8080bw.cpp):

    0x0000-0x1FFF  ROM
    0x2000-0x3FFF  RAM (video RAM from 0x2400, as Space Invaders)
    0x4000-0x5FFF  ROM (up to 2 KB used)
    0xC000-0xDFFF  color RAM: 2 KB with mirrors

The color RAM gives the color of each block of 8 pixels by 4 lines: the
cell of address 0xC000 + offset is (offset & 0x1F) | (offset & 0x1F80) >> 2,
so bits 5 and 6 of the offset are not decoded and the four addresses that
differ in them are the same cell. The CPU writes all four, so that any of
them reads it back. The video draws the byte at 0x2000 + offset with the
color at 0xC000 + offset (low 3 bits: red, blue, green).

The background comes from a 1 KB PROM (rt06.ic2), one byte per 8x8 block:
blue, or green where bits 2 and 3 are set and bit 4 of port 5 selects it
(the field). Bit 3 of port 5 turns the background off (black).

Inputs are active high: port 1 has the player's joystick (up, left, down,
right), fire, start 2, start 1 and the coin; port 0 the second player and
port 2 the DIP switches (all off: 3 lives, easy). The sound (discrete and
an SN76477) is not emulated yet.
"""

from typing import Dict, List, Optional, Tuple

import pygame

from xpire.cpus.intel_8080 import Intel8080
from xpire.devices.bus import Bus
from xpire.devices.device import Device
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.scenes.color_board import PALETTE, RAM_START, ColorBoardScene
from xpire.scenes.space_invaders import (
    FRAME_ROW_SIZE,
    SCREEN_LINE_SIZE,
    VIDEO_MEMORY_BASE,
)

RAM_END = 0x4000
COLOR_RAM_START = 0xC000
COLOR_RAM_END = 0xE000
COLOR_RAM_MIRRORS = (0x00, 0x20, 0x40, 0x60)  # bits 5 and 6 are not decoded
COLOR_BITS = 0x07

# Port 5
BACKGROUND_OFF_BIT = 0x08
FIELD_BIT = 0x10
# Background PROM: a block is field where both bits are set.
FIELD_MASK = 0x0C
BLACK, BLUE, GREEN = 0, 2, 4  # palette indexes

# Port 1
UP, LEFT, DOWN, RIGHT, FIRE, START_2, START_1, COIN = (1 << bit for bit in range(8))
KEYS = (
    (pygame.K_UP, UP),
    (pygame.K_LEFT, LEFT),
    (pygame.K_DOWN, DOWN),
    (pygame.K_RIGHT, RIGHT),
    (pygame.K_SPACE, FIRE),
    (pygame.K_2, START_2),
    (pygame.K_RETURN, START_1),
    (pygame.K_c, COIN),
)


class SpaceChaserCPU(Intel8080):
    """Intel 8080 with the memory map of Space Chaser."""

    def write_memory_byte(self, address, value) -> None:
        address &= 0xFFFF
        value &= 0xFF
        if RAM_START <= address < RAM_END:
            self.memory[address] = value
        elif COLOR_RAM_START <= address < COLOR_RAM_END:
            cell = address & ~0x60
            for mirror in COLOR_RAM_MIRRORS:
                self.memory[cell | mirror] = value
        # ROM and unmapped addresses ignore writes.


class Latch(Device):
    """An output port that keeps the last value written."""

    def write(self, value: int, port: Optional[int] = None):
        self._value = value


class SpaceChaserScene(ColorBoardScene):
    CPU = SpaceChaserCPU
    CHIP_SETS = (
        (  # schaser: 1 KB chips
            (
                "rt13.bin", "rt14.bin", "rt15.bin", "rt16.bin",
                "rt17.bin", "rt18.bin", "rt19.bin", "rt20.bin",
            ),
            ("rt21.bin", "rt22.bin"),
        ),
        (  # schaserc: three chips of its own
            (
                "45.ic30", "46.ic36", "rt15.bin", "rt16.bin",
                "rt17.bin", "rt18.bin", "rt19.bin", "47.ic39",
            ),
            ("rt21.bin", "rt22.bin"),
        ),
        (  # schasera: 2 KB chips (with the names of the 1 KB ones)
            ("rt13.bin", "rt15.bin", "rt17.bin", "rt19.bin"),
            ("rt21.bin",),
        ),
        (  # schaserb: 2 KB chips
            ("rt33.bin", "rt34.bin", "rt35.bin", "rt36.bin"),
            ("rt37.bin",),
        ),
    )  # fmt: skip
    COLOR_PROMS = ("rt06.ic2",)

    def __init__(self):
        super().__init__()
        self.cpu.address_mask = 0xFFFF
        bus = self.cpu.bus
        self.controls = Device()
        bus.add_device(Bus.Address.P1_CONTROLLER, self.controls)
        # Its sound is not the one of Space Invaders: ports 3 and 5 are
        # latches; port 5 also controls the background.
        self.port_3 = Latch()
        self.port_5 = Latch()
        bus.add_device(0x13, self.port_3)
        bus.add_device(0x15, self.port_5)
        bus.write_mapping[SOUND_PORT_1] = 0x13
        bus.write_mapping[SOUND_PORT_2] = 0x15
        self._background_rows: Dict[Tuple[int, int], List[int]] = {}
        self._tables: Dict[int, list] = {}

    def load_rom(self, program_path: str) -> None:
        super().load_rom(program_path)
        self._background_rows.clear()

    def handle_events(self):
        pressed = pygame.key.get_pressed()
        value = 0
        for key, bit in KEYS:
            if pressed[key]:
                value |= bit
        self.controls.write(value)

    def _table(self, background: int, ink: int) -> list:
        key = background << 3 | ink
        table = self._tables.get(key)
        if table is None:
            table = self.pixel_table(PALETTE[background], PALETTE[ink])
            self._tables[key] = table
        return table

    def _background_row(self, row: int) -> List[int]:
        """The background color of the 32 blocks of a row of 8 lines."""
        port = self.port_5.read() & (BACKGROUND_OFF_BIT | FIELD_BIT)
        key = (row, port)
        colors = self._background_rows.get(key)
        if colors is None:
            if port & BACKGROUND_OFF_BIT or self.color_maps is None:
                colors = [BLACK] * SCREEN_LINE_SIZE
            else:
                prom = self.color_maps[0]
                field = bool(port & FIELD_BIT)
                start = row * SCREEN_LINE_SIZE
                colors = [
                    GREEN if field and value & FIELD_MASK == FIELD_MASK else BLUE
                    for value in prom[start : start + SCREEN_LINE_SIZE]
                ]
            self._background_rows[key] = colors
        return colors

    def draw_line(self, line):
        """Draw a line: each byte with its color RAM ink on the background."""
        memory = self.cpu.memory
        address = VIDEO_MEMORY_BASE + line * SCREEN_LINE_SIZE
        offset = address - RAM_START
        video = memory[address : address + SCREEN_LINE_SIZE]
        start = COLOR_RAM_START + offset
        inks = memory[start : start + SCREEN_LINE_SIZE]
        backgrounds = self._background_row(offset >> 8)
        table = self._table
        start = line * FRAME_ROW_SIZE
        self.framebuffer[start : start + FRAME_ROW_SIZE] = b"".join(
            [
                table(background, ink & COLOR_BITS)[value]
                for value, ink, background in zip(video, inks, backgrounds)
            ]
        )
