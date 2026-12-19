import os
from typing import Callable, Optional

import pygame

from xpire.cpus.intel_8080 import Intel8080
from xpire.devices.bus import Bus
from xpire.devices.clock import ClockDivider, Oscillator
from xpire.devices.device import Device, P1Controls, Shifter
from xpire.devices.interrupt import InterruptFlipFlop
from xpire.devices.invaders_audio import InvadersAudio
from xpire.devices.memory import RAM, ROM, MemoryBus
from xpire.devices.scheduler import Scheduler
from xpire.devices.screen import Screen
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2, SoundBoard
from xpire.devices.speaker import Speaker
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
# counter at C7 and the flip-flop at B5). The board's timeline counts ticks
# of the oscillator (see xpire.devices.scheduler).
MASTER_CLOCK = Oscillator(19_968_000)
CPU_CLOCK = ClockDivider(MASTER_CLOCK, 10)
PIXEL_CLOCK = ClockDivider(MASTER_CLOCK, 4)


def sync_chain() -> SyncChain:
    """
    The sync chains, clocked by the pixel clock: the horizontal one (D5, E5)
    reloads 0 and 192, 320 pixels per line; the vertical one (E6, E7)
    reloads 32 and 218, 262 lines per frame, the 224 visible ones.
    """
    return SyncChain(
        horizontal=CounterChain(active_start=0, blank_start=192),
        vertical=CounterChain(active_start=32, blank_start=218),
    )


def interrupt_clock(counter: int, vblank: bool) -> bool:
    """
    The signal that clocks the INT flip-flop at E3, decoded from the
    vertical chain: !(64V | !128V) | VBLANK. It rises when the chain
    reaches 0x80 and when VBLANK begins (0xDA): lines 96 and 224.
    """
    v64, v128 = bool(counter & 0x40), bool(counter & 0x80)
    return not (v64 or not v128) or vblank


def interrupt_vector(counter: int) -> int:
    """
    The instruction the board puts on the data bus when the CPU
    acknowledges the interrupt, from the vertical chain at that moment:
    0xC7 | (64V << 4) | (!64V << 3), RST 1 (0xCF) after line 96 and
    RST 2 (0xD7) after line 224.
    """
    v64 = counter >> 6 & 1
    return 0xC7 | v64 << 4 | (v64 ^ 1) << 3


# Timing that follows from them: a line lasts 320 pixels, that is 128 CPU
# cycles, and a frame 262 lines: 33,536 cycles, at about 59.54 Hz.
_CHAIN = sync_chain()
CPU_FREQUENCY = int(CPU_CLOCK.frequency)
CYCLES_PER_LINE = int(CPU_CLOCK.ticks_per(PIXEL_CLOCK) * _CHAIN.pixels_per_line)
LINES_PER_FRAME = _CHAIN.lines_per_frame
CYCLES_PER_FRAME = CYCLES_PER_LINE * LINES_PER_FRAME
FRAME_RATE = float(PIXEL_CLOCK.frequency / _CHAIN.pixels_per_line / LINES_PER_FRAME)


class SpaceInvadersScene(GameScene):
    # CPU class of the machine; a subclass may change its memory map.
    CPU = Intel8080
    FRAME_RATE = FRAME_RATE

    def __init__(self):
        super().__init__()
        self.cpu = self.CPU()
        self._build_timing()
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
        # The speaker renders the board's sound on its timeline: its sound
        # circuits, driven by ports 3 and 5. It renders nothing until it has
        # an output (xpire.audio.attach_sound).
        self.speaker = Speaker(self.scheduler)
        self.sound_board = SoundBoard(speaker=self.speaker)
        self.speaker.sources.append(InvadersAudio(self.sound_board, self.speaker.rate))
        self.cpu.bus.add_device(Bus.Address.SOUND, self.sound_board)
        self.cpu.bus.write_mapping[SOUND_PORT_1] = Bus.Address.SOUND
        self.cpu.bus.write_mapping[SOUND_PORT_2] = Bus.Address.SOUND
        self._pixel_tables = {}
        # The monitor, a separate unit of the cabinet, mounted rotated: the
        # video circuit sends it each line as the beam draws it.
        self.screen = Screen(
            SCREEN_WIDTH,
            SCREEN_HEIGHT,
            LINES_PER_FRAME - SCREEN_HEIGHT,
            rotated=True,
        )
        self.frame_count = 0
        # True from the first instruction of a frame until it completes.
        self.frame_in_progress = False

    def _build_timing(self) -> None:
        """
        The board's timeline: the sync chains run on it, clocked by the
        pixel clock, and the CPU by its own. When HBLANK begins the video
        has drawn the visible part of a line; when a line begins the INT
        flip-flop sees the new value of its clock signal. The CPU samples
        INT between instructions and, when it acknowledges, the board puts
        the vector on the data bus and clears the flip-flop.
        """
        self.scheduler = Scheduler(MASTER_CLOCK)
        self.cpu_period = self.scheduler.period(CPU_CLOCK)
        self.pixel_period = self.scheduler.period(PIXEL_CLOCK)
        self.sync_chain = sync_chain()
        self.int_flip_flop = InterruptFlipFlop(self.cpu)
        self.cpu.interrupt_acknowledge = self.acknowledge_interrupt
        self.sync_chain.on_hblank.append(self._hblank_begins)
        self.sync_chain.on_line.append(self._line_begins)
        chain = self.sync_chain
        self.frame_ticks = (
            chain.pixels_per_line * chain.lines_per_frame * self.pixel_period
        )
        self.frame_end = self.frame_ticks
        self.sync_chain.start(self.scheduler, self.pixel_period)

    @property
    def line(self) -> int:
        """The screen line the beam is on (224 and up: vertical blank)."""
        return self.sync_chain.line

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

    def _line_begins(self, time: int) -> None:
        """The vertical chain has counted: clock the INT flip-flop."""
        vertical = self.sync_chain.vertical
        self.int_flip_flop.clock(interrupt_clock(vertical.counter, vertical.blank))

    def _hblank_begins(self, time: int) -> None:
        """
        The beam has drawn the visible part of a line: the video circuit
        sends its pixels to the monitor. In the vertical blank there are
        none, but the monitor still sees the line go by.
        """
        line = self.sync_chain.line
        if line < SCREEN_HEIGHT:
            self.draw_line(line)
        else:
            self.screen.blank_line(line - SCREEN_HEIGHT)

    def draw_line(self, line):
        """Send a screen line from video memory to the monitor."""
        self.screen.draw_line(line, self.line_pixels(line))

    def acknowledge_interrupt(self) -> int:
        """
        The CPU takes the interrupt: put the vector on the data bus, from
        the vertical chain now, and clear the INT flip-flop.
        """
        self.int_flip_flop.clear()
        return interrupt_vector(self.sync_chain.vertical.counter)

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

    def line_pixels(self, line) -> bytes:
        """The RGB pixels of a screen line, from video memory."""
        table = self.pixel_table(self.get_background_color(), self.get_ink_color())
        memory_base = VIDEO_MEMORY_BASE + line * SCREEN_LINE_SIZE
        start = memory_base - RAM_START
        video_line = self.ram.data[start : start + SCREEN_LINE_SIZE]
        return b"".join(map(table.__getitem__, video_line))

    def get_frame(self):
        return self.screen.get_frame()

    def update(self) -> pygame.surface.Surface:
        """Update the game state."""
        self.handle_events()
        self.run_frame()
        return self.get_frame()

    # A frame runs the CPU on the board's timeline until the end of the
    # frame's last line; the video and the interrupts happen on the way, as
    # events of the sync chains (see _build_timing).

    def _end_of_frame(self) -> bool:
        """If the frame is complete, count it. Return True if it is."""
        if self.scheduler.now < self.frame_end:
            return False
        self.frame_end += self.frame_ticks
        self.frame_count += 1
        self.frame_in_progress = False
        self.speaker.flush()  # the frame's sound, to the sound card
        return True

    def run_frame(self, should_stop: Optional[Callable[[], bool]] = None) -> bool:
        """
        Run until the end of the current frame.

        If should_stop is given, it is called before each instruction; when
        it returns True the frame stops there and run_frame returns False.
        A later call resumes at the same point.
        """
        self.frame_in_progress = True
        done = self.scheduler.run_cpu(
            self.cpu, self.cpu_period, self.frame_end, should_stop
        )
        return done and self._end_of_frame()

    def step_instruction(self) -> bool:
        """Execute one instruction. Return True if it completed the frame."""
        self.frame_in_progress = True
        self.scheduler.run_cpu(self.cpu, self.cpu_period, self.scheduler.now + 1)
        return self._end_of_frame()
