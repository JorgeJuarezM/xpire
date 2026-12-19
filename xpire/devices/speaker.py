"""
The board's audio output, on the board's timeline.

The sound circuits of these boards run all the time, in step with the rest
of the board: when the program writes to a sound port, the circuit changes
at that moment, not when the frame ends. ``Speaker`` keeps the audio at the
board's time, as MAME's sound streams do: it renders samples up to the tick
the board is at (``update``) before anything changes a circuit, so each
change takes effect at the sample of its tick, and at the end of each frame
it hands the frame's samples to its output (``flush``).

What makes the sound are its sources: anything with
``render(count) -> List[float]``, the next ``count`` samples between -1.0
and 1.0. A source that is silent can return an empty list.

Without an output the speaker renders nothing, at no cost: the emulation
runs the same.
"""

import array
import sys
from typing import List, Optional, Protocol

from xpire.devices.clock import Oscillator
from xpire.devices.scheduler import Scheduler

# 24 kHz divides the boards' 19.968 MHz master clock exactly (832 ticks per
# sample), and holds their sounds: their noise is clocked at 7.5 kHz.
SAMPLE_RATE = 24_000
MAX_LEVEL = 32767  # 16-bit signed samples
# The mix is scaled by this before it is clipped to 16 bits, so that a few
# effects at once do not saturate.
VOLUME = 0.5


class Source(Protocol):
    def render(self, count: int) -> List[float]:
        """The next ``count`` samples, or an empty list if silent."""


class Output(Protocol):
    def write(self, pcm: bytes) -> None:
        """Play these 16-bit mono samples after the ones already written."""


class Speaker:
    """The board's audio output, rendered at ``rate`` samples per second."""

    def __init__(self, scheduler: Scheduler, rate: int = SAMPLE_RATE) -> None:
        self.scheduler = scheduler
        self.rate = rate
        self.sample_period = scheduler.period(Oscillator(rate))
        self.sources: List[Source] = []
        self.output: Optional[Output] = None
        # The tick of the next sample to render.
        self.time = scheduler.time
        self._pcm = array.array("h")

    def update(self) -> None:
        """Render the samples up to the tick the board is at now."""
        count = (self.scheduler.time - self.time) // self.sample_period
        if count <= 0:
            return
        self.time += count * self.sample_period
        if self.output is None:
            return  # nobody listens: skip the work
        mix = [0.0] * count
        for source in self.sources:
            samples = source.render(count)
            if samples:
                mix = [a + b for a, b in zip(mix, samples)]
        scale = VOLUME * MAX_LEVEL
        self._pcm.extend(
            int(max(-MAX_LEVEL, min(MAX_LEVEL, sample * scale))) for sample in mix
        )

    def flush(self) -> None:
        """Render up to now and send the samples rendered to the output."""
        self.update()
        if self.output is not None and self._pcm:
            if sys.byteorder == "big":  # pragma: no cover
                self._pcm.byteswap()
            self.output.write(self._pcm.tobytes())
        self._pcm = array.array("h")
