import os
from typing import Callable, Dict, Optional

import pygame

from xpire.cpus.intel_8080 import Intel8080
from xpire.devices.bus import Bus
from xpire.devices.clock import ClockDivider, Oscillator
from xpire.devices.device import Device, P1Controls, Shifter
from xpire.devices.memory import RAM, ROM, MemoryBus
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2, SoundBoard
from xpire.devices.sync_chain import CounterChain, SyncChain
from xpire.engine import GameScene
from xpire.exceptions import RomIsADirectory, RomNotFound, RomTooLarge

SCREEN_WIDTH = 256
SCREEN_HEIGHT = 224
SCREEN_LINE_SIZE = 32
VIDEO_MEMORY_BASE = 0x2400
BYTES_PER_PIXEL = 3  # RGB
FRAME_ROW_SIZE = SCREEN_WIDTH * BYTES_PER_PIXEL

# Memory map: 8 KB of ROM (0x0000-0x1FFF) and 8 KB of RAM (0x2000-0x3FFF),
# on the CPU's memory bus, decoded as MAME's main_map
# (src/mame/midw8080/mw8080bw.cpp). A15 is not decoded; A13 selects ROM or
# RAM, and A14 the ROM area (0x4000-0x5FFF, an empty socket here, reads as
# 0) or nothing for the RAM, which also answers at 0x6000-0x7FFF.
ROM_START = 0x0000
ROM_END = 0x1FFF
ROM_SIZE = ROM_END - ROM_START + 1
RAM_START = 0x2000
RAM_END = 0x3FFF
RAM_SIZE = RAM_END - RAM_START + 1
ROM_MIRROR = 0x8000  # A15
RAM_MIRROR = 0xC000  # A14 and A15

# Clocks of the board, as MAME describes them (src/mame/midw8080/
# mw8080bw.cpp, .h). There is no clock chip: a 19.968 MHz oscillator is
# divided by counters into the CPU clock (/10) and the pixel clock (/4, the
# counter at C7 and the flip-flop at B5).
MASTER_CLOCK = Oscillator(19_968_000)
CPU_CLOCK = ClockDivider(MASTER_CLOCK, 10)
PIXEL_CLOCK = ClockDivider(MASTER_CLOCK, 4)

# The sync chains, clocked by the pixel clock: the horizontal one (D5, E5)
# reloads 0 and 192, 320 pixels per line; the vertical one (E6, E7) reloads
# 32 and 218, 262 lines per frame, the 224 visible ones (SCREEN_HEIGHT).
SYNC_CHAIN = SyncChain(
    horizontal=CounterChain(active_start=0, blank_start=192),
    vertical=CounterChain(active_start=32, blank_start=218),
)


def interrupt_clock(counter: int, vblank: bool) -> bool:
    """
    The signal that clocks the INT flip-flop at E3: !(64V | !128V) | VBLANK.
    It rises when the vertical chain reaches 0x80 and when VBLANK begins
    (0xDA): lines 96 and 224.
    """
    v64, v128 = bool(counter & 0x40), bool(counter & 0x80)
    return not (v64 or not v128) or vblank


def interrupt_vector(counter: int) -> int:
    """
    The instruction the board puts on the data bus when the CPU takes the
    interrupt: 0xC7 | (64V << 4) | (!64V << 3), RST 1 (0xCF) on line 96 and
    RST 2 (0xD7) on line 224.
    """
    v64 = counter >> 6 & 1
    return 0xC7 | v64 << 4 | (v64 ^ 1) << 3


def line_interrupts(chain: SyncChain) -> Dict[int, int]:
    """The interrupt that each line raises when the beam starts it."""
    frame = chain.frame()
    return {
        line: interrupt_vector(frame[line][0])
        for line in chain.rising_edges(interrupt_clock)
    }


# Timing derived from them: a line lasts 320 pixel clocks, that is 128 CPU
# cycles, and a frame 262 lines: 33,536 cycles, at about 59.54 Hz.
_cycles_per_line = CPU_CLOCK.ticks_per(PIXEL_CLOCK) * SYNC_CHAIN.pixels_per_line
assert _cycles_per_line.denominator == 1, "a line must last whole CPU cycles"
CPU_FREQUENCY = int(CPU_CLOCK.frequency)
CYCLES_PER_LINE = int(_cycles_per_line)
LINES_PER_FRAME = SYNC_CHAIN.lines_per_frame
CYCLES_PER_FRAME = CYCLES_PER_LINE * LINES_PER_FRAME
FRAME_RATE = float(PIXEL_CLOCK.frequency / SYNC_CHAIN.pixels_per_line / LINES_PER_FRAME)
LINE_INTERRUPTS = line_interrupts(SYNC_CHAIN)


class SpaceInvadersScene(GameScene):
    # CPU class of the machine; a subclass may change its memory map.
    CPU = Intel8080
    FRAME_RATE = FRAME_RATE

    def __init__(self):
        super().__init__()
        # Timing of the board, from its clocks and sync chains.
        self.cycles_per_line = CYCLES_PER_LINE
        self.lines_per_frame = LINES_PER_FRAME
        self.line_interrupts = dict(LINE_INTERRUPTS)
        self.cpu = self.CPU()
        # The board's own memory bus, where only its chips answer (see
        # map_memory). The video circuit reads the video RAM directly,
        # without the CPU.
        self.cpu.memory_bus = MemoryBus()
        self.rom = ROM(bytes(ROM_SIZE))
        self.ram = RAM(RAM_SIZE)
        self.map_memory()
        self.p1_controller = P1Controls()
        self.cpu.bus.add_device(Bus.Address.SHIFTER, Shifter())
        self.cpu.bus.add_device(Bus.Address.P1_CONTROLLER, self.p1_controller)
        self.cpu.bus.add_device(Bus.Address.P2_CONTROLLER, Device())
        self.cpu.bus.add_device(Bus.Address.DUMMY_DEVICE, Device())
        # Silent until a player is attached: sound_board.player = SoundPlayer()
        self.sound_board = SoundBoard()
        self.cpu.bus.add_device(Bus.Address.SOUND, self.sound_board)
        self.cpu.bus.write_mapping[SOUND_PORT_1] = Bus.Address.SOUND
        self.cpu.bus.write_mapping[SOUND_PORT_2] = Bus.Address.SOUND
        # RGB framebuffer shared with self.surface: writing a line of bytes
        # updates the surface without per-pixel calls.
        self.framebuffer = bytearray(SCREEN_HEIGHT * FRAME_ROW_SIZE)
        self.surface = pygame.image.frombuffer(
            self.framebuffer, (SCREEN_WIDTH, SCREEN_HEIGHT), "RGB"
        )
        self._pixel_tables = {}
        # Position in the current frame (see run_frame).
        self.line = 0
        self.line_started = False
        self.frame_count = 0

    def load_rom(self, program_path: str) -> None:
        """
        Load a ROM file into the 8 KB ROM at 0x0000; a shorter file is
        padded with zeros.

        Raises:
            RomNotFound: If the file does not exist.
            RomIsADirectory: If the path is a directory.
            RomTooLarge: If the file is larger than the ROM.
        """
        if os.path.isdir(program_path):
            raise RomIsADirectory(program_path)
        try:
            file_size = os.path.getsize(program_path)
        except FileNotFoundError as e:
            raise RomNotFound(program_path) from e

        if file_size > ROM_SIZE:
            raise RomTooLarge(program_path, file_size, ROM_SIZE)

        with open(program_path, "rb") as f:
            self.rom = ROM(f.read().ljust(ROM_SIZE, b"\x00"))
        self.map_memory()

    def map_memory(self) -> None:
        """Connect the board's chips to the CPU's memory bus."""
        bus = self.cpu.memory_bus
        bus.map(ROM_START, ROM_END, self.rom, mirror=ROM_MIRROR)
        bus.map(RAM_START, RAM_END, self.ram, mirror=RAM_MIRROR)

    def handle_events(self):
        self.p1_controller.reset()
        if pygame.key.get_pressed()[pygame.K_c]:
            self.p1_controller.write(0x01)
        if pygame.key.get_pressed()[pygame.K_RETURN]:
            self.p1_controller.write(0x04)
        if pygame.key.get_pressed()[pygame.K_SPACE]:
            self.p1_controller.write(0x10)
        if pygame.key.get_pressed()[pygame.K_LEFT]:
            self.p1_controller.write(0x20)
        if pygame.key.get_pressed()[pygame.K_RIGHT]:
            self.p1_controller.write(0x40)

    def handle_interrupts(self, line_number=0):
        """Raise the interrupt of the line the beam starts, if any."""
        vector = self.line_interrupts.get(line_number)
        if vector is not None:
            self.cpu.execute_interrupt(vector)

    def pixel_table(self, background, ink) -> list:
        """
        Return the RGB bytes of the 8 pixels of every video memory byte
        (bit 0 is the leftmost pixel), for the given colors.
        """
        key = (tuple(background), tuple(ink))
        table = self._pixel_tables.get(key)
        if table is None:
            background_pixel, ink_pixel = bytes(key[0]), bytes(key[1])
            table = [
                b"".join(
                    ink_pixel if value >> bit & 1 else background_pixel
                    for bit in range(8)
                )
                for value in range(0x100)
            ]
            self._pixel_tables[key] = table
        return table

    def draw_line(self, line):
        """Draw a screen line from video memory, with the current colors."""
        table = self.pixel_table(self.get_background_color(), self.get_ink_color())
        memory_base = VIDEO_MEMORY_BASE + line * SCREEN_LINE_SIZE
        start = memory_base - RAM_START
        video_line = self.ram.data[start : start + SCREEN_LINE_SIZE]
        start = line * FRAME_ROW_SIZE
        self.framebuffer[start : start + FRAME_ROW_SIZE] = b"".join(
            map(table.__getitem__, video_line)
        )

    def get_frame(self):
        return pygame.transform.rotate(self.surface, 90)

    def update(self) -> pygame.surface.Surface:
        """Update the game state."""
        self.handle_events()
        self.run_frame()
        return self.get_frame()

    # A frame is a sequence of screen lines. Each line draws itself from
    # video memory, raises the interrupts due at that point and then runs
    # CYCLES_PER_LINE cycles of the CPU. The position in the frame is kept
    # in self.line, so a debugger can stop and resume in the middle of it.

    def _start_line(self) -> None:
        if self.line < SCREEN_HEIGHT:
            self.draw_line(self.line)
        self.handle_interrupts(self.line)
        self.line_started = True

    def _end_line(self) -> bool:
        """Move to the next line. Return True if the frame is complete."""
        # The last instruction of a line may end a few cycles into the next
        # one: those cycles are already spent, so the next line has less.
        self.cpu.cycles -= self.cycles_per_line
        self.line_started = False
        self.line += 1
        if self.line < self.lines_per_frame:
            return False
        self.line = 0
        self.frame_count += 1
        return True

    def run_frame(self, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        """
        Run until the end of the current frame.

        If should_stop is given, it is called before each instruction; when
        it returns True the frame stops there and run_frame returns False.
        A later call resumes at the same point.
        """
        cpu = self.cpu
        execute = cpu.execute_instruction
        cycles_per_line = self.cycles_per_line
        while True:
            if not self.line_started:
                self._start_line()
            if should_stop is None:
                while cpu.cycles < cycles_per_line:
                    execute()
            else:
                while cpu.cycles < cycles_per_line:
                    if should_stop():
                        return False
                    execute()
            if self._end_line():
                return True

    def step_instruction(self) -> bool:
        """Execute one instruction. Return True if it completed the frame."""
        if not self.line_started:
            self._start_line()
        if self.cpu.cycles < self.cycles_per_line:
            self.cpu.execute_instruction()
        if self.cpu.cycles >= self.cycles_per_line:
            return self._end_line()
        return False
