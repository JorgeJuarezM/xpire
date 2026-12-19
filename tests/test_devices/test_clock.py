"""
Tests for the clock sources and the sync chains.
"""

import unittest
from fractions import Fraction

from xpire.devices.clock import ClockDivider, Oscillator
from xpire.devices.sync_chain import CounterChain, SyncChain

# The Space Invaders board, as MAME describes it (mw8080bw.cpp, .h).
MASTER_CLOCK = 19_968_000


def midway_sync_chain() -> SyncChain:
    return SyncChain(
        horizontal=CounterChain(active_start=0, blank_start=192),
        vertical=CounterChain(active_start=32, blank_start=218),
    )


def int_clock(counter: int, vblank: bool) -> bool:
    """The clock of the INT flip-flop at E3: !(64V | !128V) | VBLANK."""
    v64, v128 = bool(counter & 0x40), bool(counter & 0x80)
    return not (v64 or not v128) or vblank


def int_vector(counter: int) -> int:
    """The instruction on the data bus: 0xC7 | (64V << 4) | (!64V << 3)."""
    v64 = counter >> 6 & 1
    return 0xC7 | v64 << 4 | (v64 ^ 1) << 3


class TestOscillator(unittest.TestCase):

    def test_frequency(self) -> None:
        self.assertEqual(Oscillator(MASTER_CLOCK).frequency, MASTER_CLOCK)

    def test_rejects_a_frequency_that_is_not_positive(self) -> None:
        for frequency in (0, -1):
            with self.assertRaises(ValueError):
                Oscillator(frequency)


class TestClockDivider(unittest.TestCase):

    def setUp(self) -> None:
        self.master = Oscillator(MASTER_CLOCK)
        self.cpu = ClockDivider(self.master, 10)
        self.pixel = ClockDivider(self.master, 4)

    def test_divides_its_source(self) -> None:
        self.assertEqual(self.cpu.frequency, 1_996_800)
        self.assertEqual(self.pixel.frequency, 4_992_000)
        self.assertIs(self.cpu.source, self.master)
        self.assertEqual(self.cpu.ratio, 10)

    def test_dividers_can_be_chained(self) -> None:
        self.assertEqual(ClockDivider(self.pixel, 320).frequency, 15_600)

    def test_ratios_between_clocks_are_exact(self) -> None:
        self.assertEqual(self.cpu.ticks_per(self.pixel), Fraction(2, 5))
        self.assertEqual(self.pixel.ticks_per(self.cpu), Fraction(5, 2))
        self.assertEqual(self.cpu.ticks_per(self.pixel) * 320, 128)

    def test_rejects_a_ratio_below_one(self) -> None:
        with self.assertRaises(ValueError):
            ClockDivider(self.master, 0)


class TestCounterChain(unittest.TestCase):

    def test_lengths(self) -> None:
        chain = CounterChain(active_start=0, blank_start=192)
        self.assertEqual(
            (chain.active_length, chain.blank_length, chain.total), (256, 64, 320)
        )

    def test_rejects_reload_values_wider_than_eight_bits(self) -> None:
        for values in ((256, 0), (0, -1)):
            with self.assertRaises(ValueError):
                CounterChain(*values)

    def test_overflow_toggles_blank_and_reloads(self) -> None:
        chain = CounterChain(active_start=250, blank_start=253)
        ticks = [chain.tick() for _ in range(6)]
        # 250..255 visible: the overflow begins blank and reloads 253.
        self.assertEqual(ticks, [False] * 5 + [False])
        self.assertEqual((chain.counter, chain.blank), (253, True))
        ticks = [chain.tick() for _ in range(3)]
        # 253..255 blank: the overflow ends blank and starts a new period.
        self.assertEqual(ticks, [False, False, True])
        self.assertEqual((chain.counter, chain.blank), (250, False))

    def test_a_period_lasts_its_total(self) -> None:
        chain = CounterChain(active_start=0, blank_start=192)
        periods = [tick for tick in (chain.tick() for _ in range(320 * 3)) if tick]
        self.assertEqual(len(periods), 3)
        self.assertEqual((chain.counter, chain.blank), (0, False))


class TestSyncChain(unittest.TestCase):

    def setUp(self) -> None:
        self.chain = midway_sync_chain()

    def test_line_and_frame_sizes_of_the_space_invaders_board(self) -> None:
        self.assertEqual(self.chain.pixels_per_line, 320)
        self.assertEqual(self.chain.visible_pixels, 256)
        self.assertEqual(self.chain.lines_per_frame, 262)
        self.assertEqual(self.chain.visible_lines, 224)

    def test_frame_rate_of_the_space_invaders_board(self) -> None:
        pixel = ClockDivider(Oscillator(MASTER_CLOCK), 4)
        frame = self.chain.pixels_per_line * self.chain.lines_per_frame
        self.assertEqual(round(float(pixel.frequency / frame), 2), 59.54)

    def test_vertical_counter_during_a_frame(self) -> None:
        frame = self.chain.frame()
        self.assertEqual(len(frame), 262)
        self.assertEqual(frame[0], (0x20, False))
        self.assertEqual(frame[96], (0x80, False))
        self.assertEqual(frame[223], (0xFF, False))
        self.assertEqual(frame[224], (0xDA, True))
        self.assertEqual(frame[261], (0xFF, True))

    def test_frame_does_not_change_the_chain(self) -> None:
        self.chain.frame()
        self.assertEqual(self.chain.frame()[0], (0x20, False))

    def test_interrupts_of_the_space_invaders_board(self) -> None:
        frame = self.chain.frame()
        lines = self.chain.rising_edges(int_clock)
        self.assertEqual(lines, [96, 224])
        vectors = [int_vector(frame[line][0]) for line in lines]
        self.assertEqual(vectors, [0xCF, 0xD7])  # RST 1, RST 2

    def test_rising_edges_wrap_around_the_frame(self) -> None:
        # High on the first line only: low on the last, so line 0 is an edge.
        self.assertEqual(self.chain.rising_edges(lambda c, b: c == 0x20 and not b), [0])
        self.assertEqual(self.chain.rising_edges(lambda c, b: True), [])
