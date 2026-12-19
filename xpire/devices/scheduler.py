"""
The timeline of a board: when each hardware event happens.

On the board everything runs from one oscillator, so time is counted in ticks
of the master clock: on the Space Invaders board a CPU cycle is 10 ticks and
a pixel 4. The devices do not run tick by tick, which would be far too slow;
instead each one schedules an event for the tick when its state next matters
(a counter overflows, a flip-flop is clocked), as MAME's timers do, and the
scheduler runs the CPU until the next event, fires it and goes on.

The CPU executes whole instructions, so an event fires after the instruction
that reaches its time: the 8080 only sees the rest of the board (its INT
line, for instance) between instructions. The callback receives the tick the
event was scheduled for, so a device can compute its exact state.
"""

import heapq
import itertools
from typing import Callable, List, Optional, Tuple

from xpire.devices.clock import Clock

Callback = Callable[[int], None]


class Event:
    """An event scheduled on the timeline: ``callback(time)`` at ``time``."""

    __slots__ = ("time", "callback", "cancelled")

    def __init__(self, time: int, callback: Callback) -> None:
        self.time = time
        self.callback = callback
        self.cancelled = False

    def cancel(self) -> None:
        """Do not fire the event."""
        self.cancelled = True


class Scheduler:
    """The timeline of a board, in ticks of its master clock."""

    def __init__(self, master: Clock) -> None:
        self.master = master
        self.now = 0
        self._queue: List[Tuple[int, int, Event]] = []
        self._order = itertools.count()  # same time: in the order scheduled
        # (cpu, cycles at start, period) while run_cpu runs the CPU (see time).
        self._running = None

    def period(self, clock: Clock) -> int:
        """Ticks of the master clock in one tick of ``clock``."""
        ticks = self.master.ticks_per(clock)
        if ticks.denominator != 1:
            raise ValueError(f"{clock!r} is not a whole division of the master clock")
        return int(ticks)

    def schedule_at(self, time: int, callback: Callback) -> Event:
        """
        Fire ``callback(time)`` at the tick ``time``. A time already past
        (an event that fired late schedules the next one from its own time)
        fires at the next chance.
        """
        event = Event(time, callback)
        heapq.heappush(self._queue, (time, next(self._order), event))
        return event

    def schedule_in(self, delay: int, callback: Callback) -> Event:
        """Fire ``callback`` ``delay`` ticks from now."""
        return self.schedule_at(self.now + delay, callback)

    @property
    def next_time(self) -> Optional[int]:
        """The tick of the next event, or None if there is none."""
        queue = self._queue
        while queue and queue[0][2].cancelled:
            heapq.heappop(queue)
        return queue[0][0] if queue else None

    def _fire_due(self) -> None:
        """Fire, in order, the events whose time has come."""
        queue = self._queue
        while queue and queue[0][0] <= self.now:
            _, _, event = heapq.heappop(queue)
            if not event.cancelled:
                event.callback(event.time)

    def advance(self, time: int) -> None:
        """Move to the tick ``time`` without a CPU, firing the events on the way."""
        if time < self.now:
            raise ValueError(f"tick {time} is in the past (now is {self.now})")
        while True:
            next_time = self.next_time
            if next_time is None or next_time > time:
                break
            self.now = max(self.now, next_time)
            self._fire_due()
        self.now = time

    def run_cpu(
        self,
        cpu,
        period: int,
        until: int,
        should_stop: Optional[Callable[[], bool]] = None,
    ) -> bool:
        """
        Run ``cpu``, clocked every ``period`` ticks, until the tick ``until``,
        firing each event after the instruction that reaches its time.

        If ``should_stop`` is given it is called before each instruction;
        when it returns True the run stops there and returns False. A later
        call resumes at the same point.
        """
        execute = cpu.execute_instruction
        while self.now < until:
            next_time = self.next_time
            target = until if next_time is None else min(next_time, until)
            # The CPU runs whole cycles: enough of them to reach the target.
            start = cpu.cycles
            goal = start + -(-(target - self.now) // period)
            self._running = (cpu, start, period)
            try:
                if should_stop is None:
                    while cpu.cycles < goal:
                        execute()
                else:
                    while cpu.cycles < goal:
                        if should_stop():
                            self.now += (cpu.cycles - start) * period
                            return False
                        execute()
            finally:
                self._running = None
            self.now += (cpu.cycles - start) * period
            self._fire_due()
        return True

    @property
    def time(self) -> int:
        """
        The tick the board is at now. While run_cpu runs the CPU between two
        events, ``now`` stays at the last one: this adds the cycles the CPU
        has run since, so that a device the CPU writes to knows when.
        """
        if self._running is None:
            return self.now
        cpu, start, period = self._running
        return self.now + (cpu.cycles - start) * period
