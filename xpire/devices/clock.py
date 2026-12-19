"""
Clock sources of a board: an oscillator and the counters that divide it.

An arcade board has one crystal oscillator, the master clock, and every
other clock is that one divided by counters: the CPU's, the pixel clock of
the video, the sound's. Because they share the oscillator, the clocks keep an
exact ratio, which is what lets the program time its work by the beam.

On the Space Invaders board the master clock is 19.968 MHz; the CPU runs at a
tenth of it (1.9968 MHz) and the pixel clock at a quarter (4.992 MHz), divided
by the counter at C7 and the flip-flop at B5 (see MAME's
src/mame/midw8080/mw8080bw.cpp).

Frequencies are kept as exact fractions, so that ratios between clocks (CPU
cycles per pixel, for instance) have no rounding error.
"""

from fractions import Fraction
from typing import Union

Number = Union[int, Fraction]


class Clock:
    """A clock signal with a frequency in hertz."""

    frequency: Fraction

    def ticks_per(self, other: "Clock") -> Fraction:
        """How many ticks of this clock happen during one tick of ``other``."""
        return self.frequency / other.frequency


class Oscillator(Clock):
    """The crystal oscillator that every other clock of the board comes from."""

    def __init__(self, frequency: Number) -> None:
        if frequency <= 0:
            raise ValueError(f"an oscillator needs a positive frequency: {frequency}")
        self.frequency = Fraction(frequency)


class ClockDivider(Clock):
    """
    A counter that divides a clock: it gives one tick every ``ratio`` ticks
    of its ``source``.
    """

    def __init__(self, source: Clock, ratio: int) -> None:
        if ratio < 1:
            raise ValueError(f"a divider needs a ratio of at least 1: {ratio}")
        self.source = source
        self.ratio = ratio
        self.frequency = source.frequency / ratio
