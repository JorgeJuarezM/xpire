"""
Space Chaser's sound board: its discrete circuits and its SN76477.

The game drives it through output ports 3 and 5 (MAME's schaser sound,
src/mame/midw8080/8080bw_a.cpp):

    port 3  bit 0    dot sound on (the dots the car eats)
            bit 1    dot sound pitch: 4V (2294 Hz) or 8V (1147 Hz)
            bits 2-4 effect: the rate of a 555 that fires the SN76477
            bit 5    explosion: the SN76477's noise, louder
    port 5  bit 0    music, a 1-bit DAC the program toggles
            bit 1    sound on (the amplifier)

The effects come from one SN76477, enabled (its enable is active low)
while the 555 is in its low phase or during an explosion:

- The 555's high phase lasts 0.8873 R C, with R from a diode array the
  three effect bits select; its low phase 13.86 ms. While the effect is 0
  its charging resistor is disconnected: the 555 holds where it was (MAME:
  its capacitor bleeds too slowly to matter) and resumes from there, or,
  in its low phase, stops at the end of it.

  Unlike MAME's code, which times each high phase with the effect it had
  when the previous phase began, a high phase here uses the effect bits as
  they are when it starts, as the resistors do: in MAME an effect turned
  off during a chirp keeps chirping (against its own comment, "stops at
  end of low cycle"), and one changed during a chirp waits a cycle.
- While the chip is off, its one-shot capacitor is held at 0 V; each time
  it is enabled the one-shot fires a short chirp of its VCO, swept by its
  SLF.
- The explosion selects the noise (mixer pin B) and lowers the amplitude
  resistor (200k in parallel with 68k): a loud noise that decays through
  2.2 M and 1 uF.

The dot tone is the 4V or 8V line of the video counters, the music a bit
of port 5; each goes through its filters and a volume control (VR1 to
VR3, at MAME's default positions) to an adder, the amplifier's input.

As in xpire.devices.invaders_audio, a path whose input is constant and
whose output has settled is not computed, and the SN76477 is not computed
while it is disabled.
"""

import math
from typing import List, Optional, Tuple

from xpire.devices.discrete import TTL_HIGH, CRFilter, RCFilter, Signal, SquareWave
from xpire.devices.sn76477 import SN76477

K = 1e3
M = 1e6
U = 1e-6
P = 1e-12

# Port 3
DOT_ENABLE_BIT = 0x01
DOT_SELECT_BIT = 0x02
EFFECT_SHIFT, EFFECT_MASK = 2, 0x07
EXPLOSION_BIT = 0x20
# Port 5
MUSIC_BIT = 0x01
SOUND_ENABLE_BIT = 0x02

# The video counters' 4V and 8V lines: 19.968 MHz / 2 / 2 / 272 is the
# line rate; 4V toggles every 4 lines and 8V every 8.
HSYNC = 18352.94
DOT_4V = HSYNC / 2 / 4
DOT_8V = HSYNC / 2 / 8


def _parallel(*resistors: float) -> float:
    return 1.0 / sum(1.0 / r for r in resistors)


# The 555's charging R C for each value of the effect bits (the diode array
# adds R in parallel, plus the 20k of the 555), with 1 uF.
EFFECT_RC = (
    0.0,
    (15 * K + 20 * K) * 1 * U,
    (39 * K + 20 * K) * 1 * U,
    (_parallel(15 * K, 39 * K) + 20 * K) * 1 * U,
    (82 * K + 20 * K) * 1 * U,
    (_parallel(15 * K, 82 * K) + 20 * K) * 1 * U,
    (_parallel(15 * K, 82 * K) + 20 * K) * 1 * U,
    (_parallel(15 * K, 39 * K, 82 * K) + 20 * K) * 1 * U,
)
EFFECT_HIGH_FACTOR = 0.8873  # measured: not the 0.693 of a plain 555
EFFECT_LOW_TIME = 0.693 * (2 * 20 * K) * 1 * U / 2
NEVER = math.inf

AMPLITUDE_RES = 200 * K
EXPLOSION_AMPLITUDE_RES = _parallel(200 * K, 68 * K)

# The SN76477's output into the discrete circuits (MAME: its 16-bit sample
# / 14100 + 2.323, about its voltage).
SN_GAIN = 32768 / 14100
SN_OFFSET = 2.323

# The volume controls: their divider at MAME's default positions.
VR1 = 0.70 * 50 * K / (50 * K + 470 * K)  # music
VR2 = 0.90 * 50 * K / (50 * K + 560 + 6.8 * K + 2 * K)  # explosion/effect
VR3 = 0.70 * 50 * K / (50 * K + 560 + 6.8 * K + 10 * K)  # dot
OUTPUT_GAIN = 33080 / 32768  # MAME's DISCRETE_OUTPUT, as full scale

REST_SPREAD = 1e-4  # volts: a filter this close to its resting point has settled


def _rest(block, v_in: float) -> Optional[float]:
    """
    A filter's output once settled on a constant input, or None if it is
    still moving.
    """
    if isinstance(block, RCFilter):
        return v_in if abs(block.v_out - v_in) < REST_SPREAD else None
    return 0.0 if abs(block.v_cap - v_in) < REST_SPREAD else None  # CRFilter


class Path:
    """
    Filters in series. Once its input is a constant and every filter has
    settled, its output is that resting value until the input changes.
    """

    def __init__(self, *filters) -> None:
        self.filters = filters
        self.resting: Optional[Tuple[float, float]] = None  # (input, output)

    def render(self, count: int, signal: Signal) -> Signal:
        constant = not isinstance(signal, list)
        if constant and self.resting is not None and self.resting[0] == signal:
            return self.resting[1]
        source = signal
        for block in self.filters:
            signal = block.render(count, signal)
        self.resting = None
        if constant:
            # Settled when every filter is at its resting point: not just
            # still within this buffer, which may be a single sample.
            level: Optional[float] = source
            for block in self.filters:
                level = _rest(block, level)
                if level is None:
                    break
            else:
                self.resting = (source, level)
        return signal


class SpaceChaserAudio:
    """
    Space Chaser's sound board, a source of the speaker (see
    xpire.devices.speaker). The board calls ``write_port_1`` and
    ``write_port_2`` when the program writes to ports 3 and 5, after the
    speaker has rendered up to that moment.
    """

    def __init__(self, rate: int) -> None:
        self.rate = rate
        self.sn = SN76477(
            rate,
            noise_clock_res=47 * K,
            noise_filter_res=330 * K,
            noise_filter_cap=470 * P,
            decay_res=2.2 * M,
            attack_decay_cap=1 * U,
            attack_res=4.7 * K,
            amplitude_res=0,  # set by port 3
            feedback_res=33 * K,
            vco_voltage=0,
            vco_cap=0.1 * U,
            vco_res=39 * K,
            pitch_voltage=5.0,
            slf_cap=1 * U,
            slf_res=120 * K,
            one_shot_cap=0.1 * U,
            one_shot_res=220 * K,
            vco_mode=1,
            mixer=(0, 0, 0),  # the VCO; pin B, the explosion, selects noise
            envelope=(1, 0),  # the one-shot
            enable=1,  # disabled
        )
        self.dot_4v = SquareWave(rate, DOT_4V, TTL_HIGH, 50, 0)
        self.dot_8v = SquareWave(rate, DOT_8V, TTL_HIGH, 50, 0)
        self.dot = Path(
            RCFilter(rate, 560, 0.1 * U), RCFilter(rate, 6.8 * K + 560, 0.1 * U)
        )
        self.effect = Path(
            RCFilter(rate, 560, 0.1 * U),
            RCFilter(rate, 6.8 * K + 560, 0.1 * U),
            CRFilter(rate, 6.8 * K + 560 + 2 * K + 50 * K, 1 * U),
        )
        self.music = Path(CRFilter(rate, 470 * K + 50 * K, 0.01 * U))

        # The effect 555, as MAME times it.
        self.timer_left = NEVER  # seconds to its next toggle
        self.is_low = False
        self.time_remain = 0.0  # the high time left when it was paused
        self.last_effect = 0
        self.explosion = False
        self.port_1 = 0
        self.port_2 = 0
        self.write_port_1(0)
        self.write_port_2(0)

    def write_port_1(self, value: int) -> None:
        self.port_1 = value
        effect = (value >> EFFECT_SHIFT) & EFFECT_MASK
        if effect != self.last_effect:
            if effect:
                if self.time_remain:
                    # Re-enabled: use up the high time left.
                    self.timer_left = self.time_remain
                elif not self.is_low:
                    self.timer_left = EFFECT_HIGH_FACTOR * EFFECT_RC[effect]
            elif not self.is_low:
                # Disabled: it stops at the end of its low phase.
                self.time_remain = self.timer_left
                self.timer_left = NEVER
            self.last_effect = effect
        self.explosion = bool(value & EXPLOSION_BIT)
        self.sn.set_amplitude_res(
            EXPLOSION_AMPLITUDE_RES if self.explosion else AMPLITUDE_RES
        )
        self._enable_sn()
        self.sn.set_mixer_b(1 if self.explosion else 0)

    def write_port_2(self, value: int) -> None:
        self.port_2 = value

    def _enable_sn(self) -> None:
        on = self.is_low or self.explosion
        self.sn.enable_w(0 if on else 1)  # active low
        self.sn.set_one_shot_cap_voltage(None if on else 0.0)

    def _toggle_555(self) -> None:
        """The 555's output changes: MAME's schaser_effect_555_cb."""
        overshoot = self.timer_left  # <= 0: how far past the toggle we are
        effect = self.last_effect  # the resistors selected now
        self.is_low = not self.is_low
        self.time_remain = 0.0
        if self.is_low:
            period = EFFECT_LOW_TIME
        elif effect:
            period = EFFECT_HIGH_FACTOR * EFFECT_RC[effect]
        else:
            period = NEVER
        self.timer_left = period + overshoot
        self._enable_sn()

    def _render_sn(self, count: int) -> Signal:
        """The SN76477's output in volts, toggling the 555 on time."""
        out: List[float] = []
        constant = True
        left = count
        while left:
            n = left
            if self.timer_left != NEVER:
                n = min(n, max(1, math.ceil(self.timer_left * self.rate - 1e-9)))
            # Its oscillators run while it is disabled too: the pitch of
            # each chirp depends on where its SLF is.
            samples = self.sn.render(n)
            if not self.sn.enable:
                constant = False
                out += [v * SN_GAIN + SN_OFFSET for v in samples]
            else:
                out += [SN_OFFSET] * n  # disabled: at its centre
            left -= n
            if self.timer_left != NEVER:
                self.timer_left -= n / self.rate
                if self.timer_left <= 1e-12:
                    self._toggle_555()
        return SN_OFFSET if constant else out

    def render(self, count: int) -> List[float]:
        port_1, port_2 = self.port_1, self.port_2
        if port_1 & DOT_ENABLE_BIT:
            square = self.dot_8v if port_1 & DOT_SELECT_BIT else self.dot_4v
            dot = self.dot.render(count, square.render(count))
        else:
            dot = self.dot.render(count, 0.0)
        effect = self.effect.render(count, self._render_sn(count))
        music = self.music.render(count, TTL_HIGH if port_2 & MUSIC_BIT else 0.0)
        if not port_2 & SOUND_ENABLE_BIT:
            return []  # the amplifier is off: silence
        if not any(isinstance(signal, list) for signal in (dot, effect, music)):
            # At rest every path is at 0 V: the dot's input is off, and the
            # effect and the music end in a capacitor.
            return []
        dots = dot if isinstance(dot, list) else [dot] * count
        effects = effect if isinstance(effect, list) else [effect] * count
        musics = music if isinstance(music, list) else [music] * count
        return [
            (d * VR3 + e * VR2 + m * VR1) * OUTPUT_GAIN
            for d, e, m in zip(dots, effects, musics)
        ]
