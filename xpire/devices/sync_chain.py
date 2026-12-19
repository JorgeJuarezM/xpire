"""
The sync chains: the counters that time the video, and from it the board.

A raster video circuit counts pixels and lines to know where the beam is.
On the Space Invaders board (MAME's src/mame/midw8080/mw8080bw.cpp) two
chains of 4-bit counters do it, clocked by the pixel clock:

- The horizontal chain (D5 and E5) counts 8 bits. When it overflows it
  toggles the HBLANK flip-flop (A5) and reloads: to 0 when HBLANK ends, to
  192 when it begins. So a line has 256 visible pixels and 64 of blank, 320.
- The vertical chain (E6 and E7) counts 8 bits too, once per line: it is
  only enabled by the horizontal overflow at the end of HBLANK, that is at
  the start of each line. When it overflows it toggles the VBLANK flip-flop
  and reloads: to 32 when VBLANK ends, to 218 when it begins. So a frame
  has 224 visible lines and 38 of blank, 262.

``CounterChain`` is one of those chains; ``SyncChain`` puts the two together
and gives, for each line of a frame, the value of the vertical counter and
of VBLANK, from which the board decodes its signals (its interrupts, for
instance: see ``SyncChain.rising_edges``).
"""

from typing import Callable, List, Tuple

COUNTER_SIZE = 0x100  # two 4-bit counters cascaded

# A signal decoded from the vertical counter and VBLANK.
LineSignal = Callable[[int, bool], bool]


class CounterChain:
    """
    An 8-bit counter with a blank flip-flop: when the counter overflows, the
    flip-flop toggles and the counter reloads with ``active_start`` (blank
    ends) or ``blank_start`` (blank begins).
    """

    def __init__(self, active_start: int, blank_start: int) -> None:
        for value in (active_start, blank_start):
            if not 0 <= value < COUNTER_SIZE:
                raise ValueError(f"a reload value must fit in 8 bits: {value}")
        self.active_start = active_start
        self.blank_start = blank_start
        self.counter = active_start
        self.blank = False

    @property
    def active_length(self) -> int:
        """Counts from the end of blank to its start: the visible part."""
        return COUNTER_SIZE - self.active_start

    @property
    def blank_length(self) -> int:
        """Counts during blank."""
        return COUNTER_SIZE - self.blank_start

    @property
    def total(self) -> int:
        """Counts in a whole period: visible and blank."""
        return self.active_length + self.blank_length

    def tick(self) -> bool:
        """
        Count once. Returns True when the counter overflows at the end of
        blank, which starts a new period.
        """
        if self.counter < COUNTER_SIZE - 1:
            self.counter += 1
            return False
        self.blank = not self.blank
        self.counter = self.blank_start if self.blank else self.active_start
        return not self.blank


class SyncChain:
    """
    The horizontal and vertical chains of a raster video circuit.

    Positions are counted as the screen does: pixel 0 and line 0 are the
    first visible ones, where blank ends.
    """

    def __init__(self, horizontal: CounterChain, vertical: CounterChain) -> None:
        self.horizontal = horizontal
        self.vertical = vertical

    @property
    def pixels_per_line(self) -> int:
        return self.horizontal.total

    @property
    def visible_pixels(self) -> int:
        """Pixels of a line before HBLANK begins."""
        return self.horizontal.active_length

    @property
    def lines_per_frame(self) -> int:
        return self.vertical.total

    @property
    def visible_lines(self) -> int:
        """Lines of a frame before VBLANK begins."""
        return self.vertical.active_length

    def frame(self) -> List[Tuple[int, bool]]:
        """
        The vertical counter and VBLANK during each line of a frame, from
        line 0. The chain is run from the start of a frame.
        """
        chain = CounterChain(self.vertical.active_start, self.vertical.blank_start)
        lines = []
        for _ in range(self.lines_per_frame):
            lines.append((chain.counter, chain.blank))
            chain.tick()
        return lines

    def rising_edges(self, signal: LineSignal) -> List[int]:
        """
        The lines where ``signal`` goes from low to high, as a flip-flop
        clocked by it sees them. The frame repeats, so the last line comes
        before the first one.
        """
        values = [signal(counter, blank) for counter, blank in self.frame()]
        return [
            line for line, value in enumerate(values) if value and not values[line - 1]
        ]
