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
differ in them are the same cell (ColorRAM decodes them). The video draws the byte at 0x2000 + offset with the
color at 0xC000 + offset (low 3 bits: red, blue, green).

The background comes from a 1 KB PROM (rt06.ic2), one byte per 8x8 block:
blue, or green where bits 2 and 3 are set and bit 4 of port 5 selects it
(the field). Bit 3 of port 5 turns the background off (black).

Inputs are active high: port 1 has the player's joystick (up, left, down,
right), fire, start 2, start 1 and the coin; port 0 the second player and
port 2 the DIP switches (all off: 3 lives, easy).

The sound board (discrete circuits and an SN76477) is on ports 3 and 5:
see xpire.devices.chaser_audio.
"""

from typing import Callable, Dict, List, Optional, Tuple

import pygame

from xpire.devices.bus import Bus
from xpire.devices.chaser_audio import SpaceChaserAudio
from xpire.devices.device import Device
from xpire.devices.memory import MemoryDevice
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.scenes.color_board import (
    LOWER_ROM_END,
    LOWER_ROM_START,
    PALETTE,
    UPPER_ROM_END,
    UPPER_ROM_START,
    ColorBoardScene,
)
from xpire.scenes.space_invaders import (
    RAM_END,
    RAM_START,
    SCREEN_LINE_SIZE,
    VIDEO_MEMORY_BASE,
)

COLOR_RAM_START = 0xC000
COLOR_RAM_END = 0xDFFF
COLOR_RAM_SIZE = 0x800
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


def color_cell(offset: int) -> int:
    """The cell of the color RAM at an offset: bits 5 and 6 are ignored."""
    return (offset & 0x1F) | ((offset & 0x1F80) >> 2)


class ColorRAM(MemoryDevice):
    """
    The 2 KB color RAM, on 8 KB of addresses: its address pins are not
    wired to bits 5 and 6 of the offset, so each cell answers at four
    addresses.
    """

    size = COLOR_RAM_END - COLOR_RAM_START + 1

    def __init__(self) -> None:
        self.cells = bytearray(COLOR_RAM_SIZE)

    def read(self, address: int) -> int:
        return self.cells[color_cell(address)]

    def write(self, address: int, value: int) -> None:
        self.cells[color_cell(address)] = value & 0xFF


class SoundLatch(Device):
    """
    An output port of the sound board: it keeps the last value written and
    passes it to the circuits, once the speaker has rendered up to the
    write.
    """

    def __init__(self, speaker, circuits: Callable[[int], None]) -> None:
        super().__init__()
        self.speaker = speaker
        self.circuits = circuits

    def write(self, value: int, port: Optional[int] = None):
        self.speaker.update()  # the sound so far, before it changes
        self._value = value
        self.circuits(value)


class SpaceChaserScene(ColorBoardScene):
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
        self.color_ram = ColorRAM()
        super().__init__()
        bus = self.cpu.bus
        self.controls = Device()
        bus.add_device(Bus.Address.P1_CONTROLLER, self.controls)
        # Its sound board is not the one of Space Invaders: ports 3 and 5
        # are latches read by its circuits; port 5 also controls the
        # background.
        self.audio = SpaceChaserAudio(self.speaker.rate)
        self.speaker.sources = [self.audio]
        self.port_3 = SoundLatch(self.speaker, self.audio.write_port_1)
        self.port_5 = SoundLatch(self.speaker, self.audio.write_port_2)
        bus.add_device(0x13, self.port_3)
        bus.add_device(0x15, self.port_5)
        bus.write_mapping[SOUND_PORT_1] = 0x13
        bus.write_mapping[SOUND_PORT_2] = 0x15
        self._background_rows: Dict[Tuple[int, int], List[int]] = {}
        self._tables: Dict[int, list] = {}

    def load_rom(self, program_path: str) -> None:
        super().load_rom(program_path)
        self._background_rows.clear()

    def map_memory(self) -> None:
        """
        Connect the board's chips to the CPU's memory bus. All 16 address
        lines are decoded: nothing has mirrors but the color RAM, which
        decodes them itself, and the rest of the addresses are unmapped.
        """
        bus = self.cpu.memory_bus
        bus.map(LOWER_ROM_START, LOWER_ROM_END, self.rom)
        bus.map(RAM_START, RAM_END, self.ram)
        bus.map(UPPER_ROM_START, UPPER_ROM_END, self.upper_rom)
        bus.map(COLOR_RAM_START, COLOR_RAM_END, self.color_ram)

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

    def line_pixels(self, line) -> bytes:
        """A line: each byte with its color RAM ink on the background."""
        offset = VIDEO_MEMORY_BASE - RAM_START + line * SCREEN_LINE_SIZE
        video = self.ram.data[offset : offset + SCREEN_LINE_SIZE]
        # A line is 32 consecutive cells of the color RAM.
        start = color_cell(offset)
        inks = self.color_ram.cells[start : start + SCREEN_LINE_SIZE]
        backgrounds = self._background_row(offset >> 8)
        table = self._table
        return b"".join(
            [
                table(background, ink & COLOR_BITS)[value]
                for value, ink, background in zip(video, inks, backgrounds)
            ]
        )
