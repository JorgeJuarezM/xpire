"""
Ozma Wars' sound board, modelled from recordings of a real one.

No schematic or manual of the board could be found. MAME says it has an
SN76477 for the enemies' movement, another for their death, and analog
circuits for the shots and explosions, and plays recordings of a real
board (its ozmawars sample set). xpire does not play them: each sound is
modelled with the parts such a board is made of, with their values
measured from those recordings:

- An oscillator whose period follows a capacitor's voltage, as an
  SN76477's VCO follows its SLF or an RC: a chain of segments, each from
  one period to another along an RC curve (a time constant; linear if
  none, accelerating if negative), played once or in a loop, maybe with a
  slow oscillator's vibrato or shaken by the noise. Its output is a pulse
  of a given duty cycle, or a capacitor's ramps (a triangle).
- Noise: a pseudo-random bit held at a clock rate, through a low-pass RC.
- An envelope: the level over time, a chain of linear or RC segments, and
  maybe a 555 that cuts the sound (its first cycle longer, as a 555's).
- The output: a coupling capacitor (high-pass) and the amplifier's
  roll-off (low-pass).

Every sound was measured from its recording: its periods cycle by cycle,
its duty cycle, its envelope and its spectrum, then the values fitted.
They run at least at the recordings' rate (44.1 kHz) and are averaged
down to the speaker's.

The game starts and stops the sounds through the bits of output ports 3,
4 and 5 on five channels, as MAME's ozmawars_port03_w to _port05_w start
its recordings (src/mame/midw8080/8080bw_a.cpp): starting a sound on a
channel stops the one it played.

    port 3  bit 0  rising: the globe after the comet (channel 4, loop)
            bit 1  rising: shot (channel 0)
            bit 2  rising: the player dies (channel 1)
            bit 3  rising: an invader hit (channel 2)
            bit 4  rising: refuel (channel 4)
            bit 5  sound on; off, it stops channel 4
    port 4  0x01: the stage with wheels (channel 4, loop)
            0x15: the stage with invaders (channel 4, loop)
            0x17: a meteor hit (channel 3)
            0x1F: the meteor stage (channel 4, loop)
            0x00: stops channel 4, even with the sound off
    port 5  bits 0-3  rising: docking, steps 1 to 4 (channel 4)
            bit 4     rising: the comet (channel 4)

Nothing starts while the sound is off.
"""

import math
from typing import List, NamedTuple, Optional, Sequence, Tuple

MS = 1e-3


class Segment(NamedTuple):
    """
    From ``start`` to ``end`` in ``duration`` seconds, along an RC curve of
    time constant ``tau`` (seconds): the curve of a capacitor charging
    toward a level beyond ``end``. None is a straight line; a negative
    ``tau`` accelerates instead of slowing down.
    """

    duration: float
    start: float
    end: float
    tau: Optional[float] = None

    def at(self, t: float) -> float:
        if self.tau is None:
            x = t / self.duration
        else:
            x = (1 - math.exp(-t / self.tau)) / (
                1 - math.exp(-self.duration / self.tau)
            )
        return self.start + (self.end - self.start) * x


class Curve:
    """
    A chain of segments, once (then it holds its last value) or looping,
    from ``offset`` seconds into it.
    """

    def __init__(
        self, segments: Sequence[Segment], loop: bool = False, offset: float = 0.0
    ) -> None:
        self.segments = segments
        self.loop = loop
        self.offset = offset
        self.length = sum(s.duration for s in segments)

    def at(self, t: float) -> float:
        t += self.offset
        if self.loop:
            t %= self.length
        for segment in self.segments:
            if t < segment.duration:
                return segment.at(t)
            t -= segment.duration
        last = self.segments[-1]
        return last.end


class Sound(NamedTuple):
    """One of the board's sounds: what makes it and for how long."""

    duration: Optional[float]  # seconds; None: until stopped
    level: Curve  # its amplitude over time
    period: Optional[Curve] = None  # the oscillator's period (seconds)
    duty: float = 0.5  # the pulse's high part of each period
    tone: float = 1.0  # the oscillator's share of the level
    noise: float = 0.0  # the noise's share of the level
    noise_clock: float = 0.0  # Hz
    noise_tau: float = 0.0  # its low-pass filter (seconds)
    # Cut by a 555: on, off, and its first on time, longer since its
    # capacitor starts from 0 V instead of a third of the supply (seconds).
    gate: Optional[Tuple[float, float, float]] = None
    high_pass: float = 0.0  # its own coupling (seconds), or the board's
    gain: float = 1.0  # its level at the output, as a fraction of full scale
    vibrato: Optional[Tuple[float, float]] = None  # depth (of the period), Hz
    triangle: bool = False  # a ramp up for ``duty``, then down, not a pulse
    jitter: float = 0.0  # how much the noise shakes the period


def constant(value: float) -> Curve:
    return Curve([Segment(1.0, value, value)], loop=True)


# The output stage of every sound: the coupling capacitor and the roll-off.
HIGH_PASS_TAU = 1.3 * MS
LOW_PASS_TAU = 0.01 * MS


def _high_part(start: float, end: float, duty: float) -> float:
    """
    The part of the phases from ``start`` (0 to 1) to ``end`` (less than a
    period later) where a pulse of this duty cycle is high.
    """
    high = 0.0
    for period_start in (0.0, 1.0):
        overlap = min(end, period_start + duty) - max(start, period_start)
        if overlap > 0:
            high += overlap
    return high / (end - start)


def _ramp(phase: float, rise: float) -> float:
    """A capacitor's ramp: up from -1 to 1 for ``rise`` of the period, down."""
    if phase < rise:
        return 2.0 * phase / rise - 1.0
    return 1.0 - 2.0 * (phase - rise) / (1.0 - rise)


def _triangle(x: float) -> float:
    """A triangle wave of period 1, from -1 to 1."""
    x -= math.floor(x)
    return 4 * x - 1 if x < 0.5 else 3 - 4 * x


class Voice:
    """A sound playing: its oscillator, noise and envelope, sample by sample."""

    def __init__(self, sound: Sound, rate: int) -> None:
        self.sound = sound
        self.dt = 1.0 / rate
        self.t = 0.0
        self.phase = 0.0
        self.rng = 1
        self.noise_count = 0.0
        self.noise_bit = 0.0
        self.noise_out = 0.0
        self.noise_alpha = (
            1 - math.exp(-self.dt / sound.noise_tau) if sound.noise_tau else 1.0
        )
        self.done = False

    def _next_noise(self) -> float:
        # A 17-bit LFSR (as the SN76477's and the discrete noise sources).
        bit = ((self.rng >> 0) ^ (self.rng >> 3)) & 1
        self.rng = (self.rng >> 1) | (bit << 16)
        return 1.0 if bit else -1.0

    def render(self, count: int) -> List[float]:
        sound = self.sound
        out = []
        dt = self.dt
        for _ in range(count):
            t = self.t
            if sound.duration is not None and t >= sound.duration:
                self.done = True
                out += [0.0] * (count - len(out))
                break
            value = 0.0
            if sound.noise or sound.jitter:
                self.noise_count += sound.noise_clock * dt
                while self.noise_count >= 1.0:
                    self.noise_count -= 1.0
                    self.noise_bit = self._next_noise()
                self.noise_out += (self.noise_bit - self.noise_out) * self.noise_alpha
                value += sound.noise * self.noise_out
            if sound.period is not None and sound.tone:
                period = sound.period.at(t)
                if sound.vibrato:
                    depth, rate = sound.vibrato
                    period *= 1.0 + depth * _triangle(t * rate)
                if sound.jitter:
                    period *= 1.0 + sound.jitter * self.noise_out
                start = self.phase
                end = start + dt / period
                if sound.triangle:
                    wave = _ramp(start, sound.duty)
                else:
                    # The pulse's average over the sample: its edges fall
                    # between samples (a value at one instant would alias).
                    wave = 2.0 * _high_part(start, end, sound.duty) - 1.0
                value += sound.tone * wave
                self.phase = end - int(end)
            if sound.gate is not None:
                on, off, first = sound.gate
                if t >= first and (t - first) % (on + off) < off:
                    value = 0.0
            out.append(value * sound.level.at(t))
            self.t = t + dt
        return out


class OutputStage:
    """The coupling capacitor and the amplifier's roll-off."""

    def __init__(self, rate: int, high_pass: float = HIGH_PASS_TAU) -> None:
        self.hp = 1 - math.exp(-1.0 / (rate * high_pass))
        self.lp = 1 - math.exp(-1.0 / (rate * LOW_PASS_TAU))
        self.cap = 0.0
        self.out = 0.0

    def render(self, signal: Sequence[float]) -> List[float]:
        out = []
        cap, level, hp, lp = self.cap, self.out, self.hp, self.lp
        for v in signal:
            high = v - cap
            cap += high * hp
            level += (high - level) * lp
            out.append(level)
        self.cap, self.out = cap, level
        return out


def hold_then(hold: float, total: float, end: float, tau: Optional[float]) -> Curve:
    """Full level until ``hold``, then to ``end`` at ``total``."""
    return Curve([Segment(hold, 1.0, 1.0), Segment(total - hold, 1.0, end, tau)])


FULL = constant(1.0)

# The sounds, as measured from MAME's ozmawars recordings (ow0 to ow14):
# periods and durations in seconds.
SHOT = Sound(  # ow0: a 2.4 kHz pulse with noise, through a short coupling
    0.3332,
    hold_then(0.148, 0.3332, 0.0, 0.047),
    constant(0.42 * MS),
    duty=0.55,
    tone=0.53,
    noise=0.47,
    noise_clock=20000,
    noise_tau=0.0718 * MS,
    high_pass=0.017 * MS,
    jitter=0.2,  # the noise shakes its pitch
)
DEATH = Sound(  # ow1: low noise that dies away
    2.2966,
    hold_then(0.653, 2.2966, 0.0, None),
    tone=0.0,
    noise=1.0,
    noise_clock=7287,
    noise_tau=1.165 * MS,
    high_pass=1.159 * MS,
)
DOCKING = [  # ow2 to ow5: fixed pulses
    Sound(0.1826, FULL, constant(1.5357 * MS), duty=0.36),
    Sound(0.1802, FULL, constant(1.77 * MS), duty=0.30),
    Sound(0.1759, FULL, constant(1.87 * MS), duty=0.29),
    Sound(0.334, FULL, constant(2.04 * MS), duty=0.28),
]
REFUEL = Sound(  # ow6: a 980 Hz square that a 555 cuts 34.5 ms every 143.7 ms
    2.7573, FULL, constant(1.02 * MS), gate=(0.1092, 0.0345, 0.1749)
)
COMET = Sound(  # ow7: noise that fades
    8.6808,
    hold_then(1.092, 8.6808, 0.27, -6.37),
    tone=0.0,
    noise=1.0,
    noise_clock=7943,
    noise_tau=0.612 * MS,
    high_pass=0.612 * MS,
)
INVADER_HIT = Sound(  # ow8: a falling sweep, again every 0.178 s, fading
    2.4232,
    hold_then(0.625, 2.4232, 0.0, 3.94),
    Curve([Segment(0.1777, 2.164 * MS, 16.501 * MS, -0.0434)], True, 0.0744),
    duty=0.3,
    triangle=True,  # a capacitor's ramps
)
METEOR_HIT = Sound(  # ow9: a rising sweep along an RC curve
    1.452,
    FULL,
    Curve([Segment(1.452, 3.273 * MS, 0.410 * MS, 0.3362)]),
    duty=0.51,
    vibrato=(0.05, 7.7),  # a slow oscillator wobbles it
)
INVADER_STAGE = Sound(  # ow10: a square swept by a slow triangle
    None,
    FULL,
    Curve(
        [
            Segment(0.071, 0.415 * MS, 0.373 * MS, -0.2267),
            Segment(0.0798, 0.373 * MS, 0.415 * MS, 0.0461),
        ],
        loop=True,
    ),
    duty=0.53,
)
GLOBE = Sound(  # ow11
    None,
    FULL,
    Curve(
        [
            Segment(0.081, 1.110 * MS, 1.397 * MS, -0.0614),
            Segment(0.0648, 1.397 * MS, 1.110 * MS, 0.1211),
        ],
        loop=True,
    ),
)
SWEEP_12 = Sound(  # ow12: up along an RC curve, then down to a buzz
    None,
    FULL,
    Curve(
        [
            Segment(0.089, 1.200 * MS, 0.18 * MS, 0.0243),
            Segment(0.157, 0.18 * MS, 5.452 * MS, 0.0605),
        ],
        loop=True,
    ),
)
WHEEL_STAGE = Sound(  # ow13
    None,
    FULL,
    Curve(
        [
            Segment(0.062, 0.547 * MS, 0.440 * MS, 0.1054),
            Segment(0.0693, 0.440 * MS, 0.547 * MS, -0.2262),
        ],
        loop=True,
    ),
)
METEOR_STAGE = Sound(  # ow14
    None,
    FULL,
    Curve(
        [
            Segment(0.089, 3.751 * MS, 0.846 * MS, 0.0318),
            Segment(0.157, 0.846 * MS, 20.551 * MS, 0.0541),
        ],
        loop=True,
    ),
)
SOUNDS = [
    SHOT, DEATH, *DOCKING, REFUEL, COMET, INVADER_HIT, METEOR_HIT,
    INVADER_STAGE, GLOBE, SWEEP_12, WHEEL_STAGE, METEOR_STAGE,
]  # fmt: skip

# Each sound's level at the output (a fraction of full scale): that of its
# recording, as MAME plays them.
LEVELS = (  # fmt: skip
    1.616,
    2.199,
    0.506,
    0.517,
    0.512,
    0.508,
    0.548,
    1.559,
    0.871,
    0.408,
    0.421,
    0.398,
    0.408,
    0.410,
    0.448,
)
SOUNDS = [sound._replace(gain=level) for sound, level in zip(SOUNDS, LEVELS)]

SOUND_ENABLE_BIT = 0x20
CHANNELS = 5
# Port 3: bit -> (channel, sound), the sounds numbered as their recordings
PORT_3 = {
    0x01: (4, 11),  # the globe after the comet
    0x02: (0, 0),  # shot
    0x04: (1, 1),  # the player dies
    0x08: (2, 8),  # an invader hit
    0x10: (4, 6),  # refuel
}
# Port 4: value -> (channel, sound)
PORT_4 = {
    0x01: (4, 13),  # the stage with wheels
    0x15: (4, 10),  # the stage with invaders
    0x17: (3, 9),  # a meteor hit
    0x1F: (4, 14),  # the meteor stage
}
# Port 5: bit -> (channel, sound)
PORT_5 = {
    0x01: (4, 2),  # docking, steps 1 to 4
    0x02: (4, 3),
    0x04: (4, 4),
    0x08: (4, 5),
    0x10: (4, 7),  # the comet
}


# The rate of the recordings the sounds were measured from: they run at
# least this fast, then are averaged down to the speaker's rate (a filter
# shorter than a sample would otherwise change with the rate).
MEASURED_RATE = 44100


class Channel:
    """A sound playing: its circuit and its coupling to the amplifier."""

    def __init__(self, sound: Sound, rate: int) -> None:
        self.oversample = -(-MEASURED_RATE // rate)  # rounded up
        inner = rate * self.oversample
        self.voice = Voice(sound, inner)
        self.stage = OutputStage(inner, sound.high_pass or HIGH_PASS_TAU)
        self.gain = sound.gain

    def render(self, count: int) -> List[float]:
        n = self.oversample
        out = self.stage.render(self.voice.render(count * n))
        if n == 1:
            return [v * self.gain for v in out]
        scale = self.gain / n
        return [sum(out[i : i + n]) * scale for i in range(0, len(out), n)]


class OzmaWarsAudio:
    """
    The board's sound, a source of the speaker (see
    xpire.devices.speaker). The board calls ``write(port, value)`` when the
    program writes to ports 3, 4 or 5, after the speaker has rendered up to
    that moment.
    """

    def __init__(self, rate: int) -> None:
        self.rate = rate
        self.channels: List[Optional[Channel]] = [None] * CHANNELS
        self.port_3 = 0
        self.port_5 = 0
        self.sound_enable = False

    def write(self, port: int, value: int) -> None:
        if port == 3:
            rising = value & ~self.port_3
            self.port_3 = value
            self.sound_enable = bool(value & SOUND_ENABLE_BIT)
            if self.sound_enable:
                self._start_rising(rising, PORT_3)
            else:
                self.channels[4] = None
        elif port == 4:
            if self.sound_enable and value in PORT_4:
                self._start(*PORT_4[value])
            if value == 0:
                self.channels[4] = None
        elif port == 5:
            rising = value & ~self.port_5
            self.port_5 = value
            if self.sound_enable:
                self._start_rising(rising, PORT_5)

    def _start_rising(self, rising: int, sounds: dict) -> None:
        for bit, sound in sounds.items():
            if rising & bit:
                self._start(*sound)

    def _start(self, channel: int, sound: int) -> None:
        """Start a sound on a channel: it stops the one it played."""
        self.channels[channel] = Channel(SOUNDS[sound], self.rate)

    def render(self, count: int) -> List[float]:
        mixed: Optional[List[float]] = None
        for n, channel in enumerate(self.channels):
            if channel is None:
                continue
            out = channel.render(count)
            if channel.voice.done:
                self.channels[n] = None
            mixed = out if mixed is None else [a + b for a, b in zip(mixed, out)]
        return mixed or []
