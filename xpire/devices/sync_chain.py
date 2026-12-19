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

``CounterChain`` is one of those chains. ``SyncChain`` runs the two on the
board's scheduler: it does not count pixel by pixel, but schedules an event
for each overflow of the horizontal chain, the only moments when something
changes, and tells its listeners: ``on_hblank`` when HBLANK begins (the beam
has drawn the visible part of a line) and ``on_line`` when the vertical
chain counts (a line begins), so the board can decode its signals from the
counters, as its logic does.
"""

from typing import Callable, List, Optional

from xpire.devices.scheduler import Scheduler

COUNTER_SIZE = 0x100  # two 4-bit counters cascaded

Listener = Callable[[int], None]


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
        self.reset()

    def reset(self) -> None:
        """Start a period: blank has just ended."""
        self.counter = self.active_start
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

    @property
    def counts_to_overflow(self) -> int:
        """Counts left until the counter overflows."""
        return COUNTER_SIZE - self.counter

    def overflow(self) -> bool:
        """
        Count up to the overflow: toggle blank and reload. Returns True when
        blank ends, which starts a new period.
        """
        self.blank = not self.blank
        self.counter = self.blank_start if self.blank else self.active_start
        return not self.blank

    def tick(self) -> bool:
        """
        Count once. Returns True when the counter overflows at the end of
        blank, which starts a new period.
        """
        if self.counter < COUNTER_SIZE - 1:
            self.counter += 1
            return False
        return self.overflow()


class SyncChain:
    """
    The horizontal and vertical chains of a raster video circuit, running
    on a scheduler.

    Positions are counted as the screen does: pixel 0 and line 0 are the
    first visible ones, where blank ends.
    """

    def __init__(self, horizontal: CounterChain, vertical: CounterChain) -> None:
        self.horizontal = horizontal
        self.vertical = vertical
        self.on_hblank: List[Listener] = []
        self.on_line: List[Listener] = []
        self.scheduler: Optional[Scheduler] = None
        self.pixel_period = 0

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

    @property
    def line(self) -> int:
        """The line the beam is on, counted from the first visible one."""
        vertical = self.vertical
        if vertical.blank:
            return vertical.active_length + vertical.counter - vertical.blank_start
        return vertical.counter - vertical.active_start

    def start(self, scheduler: Scheduler, pixel_period: int) -> None:
        """
        Start counting on ``scheduler`` from the first pixel of a frame, one
        pixel every ``pixel_period`` ticks. The listeners of ``on_line`` are
        told at once: line 0 begins.
        """
        self.scheduler = scheduler
        self.pixel_period = pixel_period
        self.horizontal.reset()
        self.vertical.reset()
        scheduler.schedule_at(scheduler.now, self._line_begins)

    def _line_begins(self, time: int) -> None:
        for listener in self.on_line:
            listener(time)
        self._schedule_overflow(time)

    def _schedule_overflow(self, time: int) -> None:
        delay = self.horizontal.counts_to_overflow * self.pixel_period
        self.scheduler.schedule_at(time + delay, self._horizontal_overflow)

    def _horizontal_overflow(self, time: int) -> None:
        if not self.horizontal.overflow():
            for listener in self.on_hblank:  # HBLANK begins
                listener(time)
            self._schedule_overflow(time)
            return
        # HBLANK ends: the overflow enables the vertical chain for a count.
        self.vertical.tick()
        self._line_begins(time)
