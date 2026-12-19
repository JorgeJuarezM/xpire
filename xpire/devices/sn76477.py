# The model of the SN76477 in this module is derived from MAME's
# (src/devices/sound/sn76477.cpp), which is distributed under the
# BSD-3-Clause license:
#
#   Copyright (c) Zsolt Vasvari, Derrick Renaud
#   All rights reserved.
#
#   Redistribution and use in source and binary forms, with or without
#   modification, are permitted provided that the following conditions are
#   met:
#
#   1. Redistributions of source code must retain the above copyright
#      notice, this list of conditions and the following disclaimer.
#   2. Redistributions in binary form must reproduce the above copyright
#      notice, this list of conditions and the following disclaimer in the
#      documentation and/or other materials provided with the distribution.
#   3. Neither the name of the copyright holder nor the names of its
#      contributors may be used to endorse or promote products derived from
#      this software without specific prior written permission.
#
#   THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS
#   IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED
#   TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
#   PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
#   HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
#   SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
#   TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
#   PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
#   LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
#   NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
#   SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

"""
The Texas Instruments SN76477 Complex Sound Generator.

A chip of analog sound blocks, set up by the resistors and capacitors
around it and by the logic level of a few pins:

- SLF: a super low frequency oscillator, a triangle on its capacitor.
- VCO: an oscillator whose frequency follows the SLF, or an external
  voltage.
- Noise: a pseudo-random generator, clocked by a resistor, and a filter.
- One-shot: a pulse started when the chip is enabled.
- Mixer (pins A, B, C): which of the VCO, SLF and noise make the output.
- Envelope (pins 1, 2): what charges the attack/decay capacitor, whose
  voltage sets the output's amplitude: the VCO, the one-shot, nothing (no
  decay) or the VCO on alternate cycles.
- Enable (active low): while high the output stays at its centre; when it
  goes low the attack starts and the one-shot fires.

The model is MAME's: the rates of each capacitor were measured on a real
chip, and each sample every capacitor moves by its rate and the flip-flops
follow their thresholds. Unused resistors are open (infinite) and unused
capacitors absent (0), as on the chip.

The output is MAME's: -1 at the lowest voltage the chip puts out, 0 at its
centre, as a fraction of full scale.
"""

import math
from typing import List, Optional

ONE_SHOT_CAP_VOLTAGE_MIN = 0.0
ONE_SHOT_CAP_VOLTAGE_MAX = 2.5
ONE_SHOT_CAP_VOLTAGE_RANGE = ONE_SHOT_CAP_VOLTAGE_MAX - ONE_SHOT_CAP_VOLTAGE_MIN
SLF_CAP_VOLTAGE_MIN = 0.33
SLF_CAP_VOLTAGE_MAX = 2.37
SLF_CAP_VOLTAGE_RANGE = SLF_CAP_VOLTAGE_MAX - SLF_CAP_VOLTAGE_MIN
VCO_TO_SLF_VOLTAGE_DIFF = 0.35
VCO_CAP_VOLTAGE_MIN = SLF_CAP_VOLTAGE_MIN
VCO_CAP_VOLTAGE_MAX = SLF_CAP_VOLTAGE_MAX + VCO_TO_SLF_VOLTAGE_DIFF
VCO_CAP_VOLTAGE_RANGE = VCO_CAP_VOLTAGE_MAX - VCO_CAP_VOLTAGE_MIN
VCO_DUTY_CYCLE_50 = 5.0  # the pitch voltage that gives a 50% duty cycle
VCO_MIN_DUTY_CYCLE = 18  # %
NOISE_MIN_CLOCK_RES = 10e3
NOISE_MAX_CLOCK_RES = 3.3e6
NOISE_CAP_VOLTAGE_MIN = 0.0
NOISE_CAP_VOLTAGE_MAX = 5.0
NOISE_CAP_VOLTAGE_RANGE = NOISE_CAP_VOLTAGE_MAX - NOISE_CAP_VOLTAGE_MIN
NOISE_CAP_HIGH_THRESHOLD = 3.35
NOISE_CAP_LOW_THRESHOLD = 0.74
AD_CAP_VOLTAGE_MIN = 0.0
AD_CAP_VOLTAGE_MAX = 4.44
AD_CAP_VOLTAGE_RANGE = AD_CAP_VOLTAGE_MAX - AD_CAP_VOLTAGE_MIN
OUT_CENTER_LEVEL_VOLTAGE = 2.57
OUT_HIGH_CLIP_THRESHOLD = 3.51
OUT_LOW_CLIP_THRESHOLD = 0.715

# The output's gain, by the attack/decay capacitor's voltage in tenths of
# a volt (measured).
OUT_POS_GAIN = (
    0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.01,
    0.03, 0.11, 0.15, 0.19, 0.21, 0.23, 0.26, 0.29, 0.31, 0.33,
    0.36, 0.38, 0.41, 0.43, 0.46, 0.49, 0.52, 0.54, 0.57, 0.60,
    0.62, 0.65, 0.68, 0.70, 0.73, 0.76, 0.80, 0.82, 0.84, 0.87,
    0.90, 0.93, 0.96, 0.98, 1.00,
)  # fmt: skip
OUT_NEG_GAIN = (
    0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00, -0.01,
    -0.02, -0.09, -0.13, -0.15, -0.17, -0.19, -0.22, -0.24, -0.26, -0.28,
    -0.30, -0.32, -0.34, -0.37, -0.39, -0.41, -0.44, -0.46, -0.48, -0.51,
    -0.53, -0.56, -0.58, -0.60, -0.62, -0.65, -0.67, -0.69, -0.72, -0.74,
    -0.76, -0.78, -0.81, -0.84, -0.85,
)  # fmt: skip

OPEN = math.inf  # an unused resistor
VERY_SLOW = 1e-30  # a capacitor without a resistor to charge it (V/s)
INSTANT = 1e30  # a resistor without a capacitor to slow it (V/s)

MIXER_VCO, MIXER_SLF, MIXER_NOISE = 0, 1, 2
MIXER_VCO_NOISE, MIXER_SLF_NOISE, MIXER_VCO_SLF_NOISE, MIXER_VCO_SLF = 3, 4, 5, 6
ENVELOPE_VCO, ENVELOPE_ONE_SHOT, ENVELOPE_MIXER_ONLY, ENVELOPE_VCO_ALT = 0, 1, 2, 3


def _rc_rate(range_: float, r: float, c: float, slope: float, offset: float):
    """A capacitor's measured rate (V/s), or the limits without r or c."""
    if r > 0 and c > 0:
        return range_ / (slope * r * c + offset)
    if c > 0:
        return VERY_SLOW
    if r > 0:
        return INSTANT
    return 0.0


class SN76477:
    """
    An SN76477 with its components. ``rate`` is the output's sample rate;
    the chip runs ``oversample`` times faster inside (MAME runs it at 48 kHz:
    its oscillators step once per sample, so the rate sets their pitch) and
    averages.
    """

    def __init__(
        self,
        rate: int,
        *,
        noise_clock_res: float = OPEN,
        noise_filter_res: float = OPEN,
        noise_filter_cap: float = 0.0,
        decay_res: float = OPEN,
        attack_decay_cap: float = 0.0,
        attack_res: float = OPEN,
        amplitude_res: float = OPEN,
        feedback_res: float = OPEN,
        vco_voltage: float = 0.0,
        vco_cap: float = 0.0,
        vco_res: float = OPEN,
        pitch_voltage: float = 0.0,
        slf_cap: float = 0.0,
        slf_res: float = OPEN,
        one_shot_cap: float = 0.0,
        one_shot_res: float = OPEN,
        vco_mode: int = 0,
        mixer: tuple = (0, 0, 0),
        envelope: tuple = (0, 0),
        enable: int = 0,
        oversample: int = 2,
    ) -> None:
        self.oversample = oversample
        step = 1.0 / (rate * oversample)
        self.chip_rate = rate * oversample
        a, b, c = mixer
        self.mixer_mode = a | b << 1 | c << 2
        env1, env2 = envelope
        self.envelope_mode = env1 | env2 << 1
        self.vco_mode = vco_mode
        self.vco_voltage = vco_voltage
        self.enable = enable

        self.one_shot_charging_step = step * _rc_rate(
            ONE_SHOT_CAP_VOLTAGE_RANGE, one_shot_res, one_shot_cap, 0.8024, 0.002079
        )
        if one_shot_res > 0 and one_shot_cap > 0:
            discharge = ONE_SHOT_CAP_VOLTAGE_RANGE / (854.7 * one_shot_cap + 0.00001795)
        elif one_shot_res > 0:
            discharge = INSTANT
        else:
            discharge = 0.0
        self.one_shot_discharging_step = step * discharge
        self.slf_charging_step = step * (
            _rc_rate(SLF_CAP_VOLTAGE_RANGE, slf_res, slf_cap, 0.5885, 0.001300)
            if slf_res > 0 and slf_cap > 0
            else 0.0
        )
        self.slf_discharging_step = step * (
            _rc_rate(SLF_CAP_VOLTAGE_RANGE, slf_res, slf_cap, 0.5413, 0.001343)
            if slf_res > 0 and slf_cap > 0
            else 0.0
        )
        vco_rate = 0.0
        if vco_res > 0 and vco_cap > 0:
            vco_rate = 0.64 * 2 * VCO_CAP_VOLTAGE_RANGE / (vco_res * vco_cap)
        duty = 0.5
        if vco_voltage > 0 and pitch_voltage != VCO_DUTY_CYCLE_50:
            duty = max(0.5 * (pitch_voltage / vco_voltage), VCO_MIN_DUTY_CYCLE / 100)
            duty = min(duty, 1.0)
        multiplier = (1 - duty) * 2
        self.vco_charging_step = step * (
            vco_rate / multiplier if multiplier else INSTANT
        )
        self.vco_discharging_step = step * vco_rate * multiplier
        self.noise_filter_charging_step = step * _rc_rate(
            NOISE_CAP_VOLTAGE_RANGE, noise_filter_res, noise_filter_cap,
            0.1571, 0.00001430,
        )  # fmt: skip
        self.noise_filter_discharging_step = step * _rc_rate(
            NOISE_CAP_VOLTAGE_RANGE, noise_filter_res, noise_filter_cap,
            0.1331, 0.00001734,
        )  # fmt: skip
        self.noise_gen_freq = 0
        if NOISE_MIN_CLOCK_RES <= noise_clock_res <= NOISE_MAX_CLOCK_RES:
            self.noise_gen_freq = int(339100000 * noise_clock_res**-0.8849)
        self.attack_charging_step = step * _rc_rate(
            AD_CAP_VOLTAGE_RANGE, attack_res, attack_decay_cap, 1.0, 0.0
        )
        if decay_res > 0 and attack_decay_cap > 0:
            decay = AD_CAP_VOLTAGE_RANGE / (decay_res * attack_decay_cap)
        elif attack_decay_cap > 0:
            decay = VERY_SLOW
        elif attack_res > 0:
            decay = INSTANT  # as MAME: no capacitor, no decay time
        else:
            decay = 0.0
        self.decay_discharging_step = step * decay
        self.feedback_res = feedback_res
        self.set_amplitude_res(amplitude_res)
        self.one_shot_external = False

        self.one_shot_cap_voltage = ONE_SHOT_CAP_VOLTAGE_MIN
        self.one_shot_running = 0
        self.slf_cap_voltage = SLF_CAP_VOLTAGE_MIN
        self.slf_out = 0
        self.vco_cap_voltage = VCO_CAP_VOLTAGE_MIN
        self.vco_out = 0
        self.vco_alt_pos_edge = 0
        self.noise_filter_cap_voltage = NOISE_CAP_VOLTAGE_MIN
        self.real_noise_bit = 0
        self.filtered_noise_bit = 0
        self.noise_gen_count = 0
        self.attack_decay_cap_voltage = AD_CAP_VOLTAGE_MIN
        self.rng = 0

    def enable_w(self, state: int) -> None:
        """The enable pin (active low): going low starts the attack."""
        if state != self.enable:
            self.enable = state
            if not state:
                self.attack_decay_cap_voltage = AD_CAP_VOLTAGE_MIN
                self.one_shot_running = 1  # whatever the envelope mode

    def set_amplitude_res(self, r: float) -> None:
        """The amplitude resistor, which with the feedback one sets the level."""
        self.amplitude_res = r
        self.center_to_peak = 0.0
        if r > 0:
            self.center_to_peak = 3.818 * (self.feedback_res / r) + 0.03

    def set_mixer_b(self, state: int) -> None:
        """Pin B of the mixer."""
        self.mixer_mode = (self.mixer_mode & ~0x02) | (state << 1)

    def set_one_shot_cap_voltage(self, voltage: Optional[float]) -> None:
        """
        Hold the one-shot's capacitor at a voltage from outside, or let the
        chip charge it again (None).
        """
        self.one_shot_external = voltage is not None
        if voltage is not None:
            self.one_shot_cap_voltage = voltage

    def _next_noise_bit(self) -> int:
        rng = self.rng
        out = ((rng >> 28) & 1) ^ (rng & 1)
        if rng & 0x1000001F == 0:
            out = 1  # bits 0-4 and 28 all zero: force a 1
        self.rng = (rng >> 1) | (out << 30)
        return out

    def _step(self) -> float:
        """One sample of the chip: the voltage at its output."""
        # The one-shot.
        if self.one_shot_external:
            pass  # held from outside
        elif self.one_shot_running:
            self.one_shot_cap_voltage = min(
                self.one_shot_cap_voltage + self.one_shot_charging_step,
                ONE_SHOT_CAP_VOLTAGE_MAX,
            )
        else:
            self.one_shot_cap_voltage = max(
                self.one_shot_cap_voltage - self.one_shot_discharging_step,
                ONE_SHOT_CAP_VOLTAGE_MIN,
            )
        if self.one_shot_cap_voltage >= ONE_SHOT_CAP_VOLTAGE_MAX:
            self.one_shot_running = 0

        # The SLF.
        if not self.slf_out:
            self.slf_cap_voltage = min(
                self.slf_cap_voltage + self.slf_charging_step, SLF_CAP_VOLTAGE_MAX
            )
        else:
            self.slf_cap_voltage = max(
                self.slf_cap_voltage - self.slf_discharging_step, SLF_CAP_VOLTAGE_MIN
            )
        if self.slf_cap_voltage >= SLF_CAP_VOLTAGE_MAX:
            self.slf_out = 1
        elif self.slf_cap_voltage <= SLF_CAP_VOLTAGE_MIN:
            self.slf_out = 0

        # The VCO, up to the SLF's voltage or the external one.
        control = self.slf_cap_voltage if self.vco_mode else self.vco_voltage
        vco_max = control + VCO_TO_SLF_VOLTAGE_DIFF
        if not self.vco_out:
            self.vco_cap_voltage = min(
                self.vco_cap_voltage + self.vco_charging_step, vco_max
            )
        else:
            self.vco_cap_voltage = max(
                self.vco_cap_voltage - self.vco_discharging_step, VCO_CAP_VOLTAGE_MIN
            )
        if self.vco_cap_voltage >= vco_max:
            if not self.vco_out:
                self.vco_alt_pos_edge ^= 1
            self.vco_out = 1
        elif self.vco_cap_voltage <= VCO_CAP_VOLTAGE_MIN:
            self.vco_out = 0

        # The noise generator and its filter.
        while self.noise_gen_count <= self.noise_gen_freq:
            self.noise_gen_count += self.chip_rate
            self.real_noise_bit = self._next_noise_bit()
        self.noise_gen_count -= self.noise_gen_freq
        if self.real_noise_bit:
            self.noise_filter_cap_voltage = min(
                self.noise_filter_cap_voltage + self.noise_filter_charging_step,
                NOISE_CAP_VOLTAGE_MAX,
            )
        else:
            self.noise_filter_cap_voltage = max(
                self.noise_filter_cap_voltage - self.noise_filter_discharging_step,
                NOISE_CAP_VOLTAGE_MIN,
            )
        if self.noise_filter_cap_voltage >= NOISE_CAP_HIGH_THRESHOLD:
            self.filtered_noise_bit = 0
        elif self.noise_filter_cap_voltage <= NOISE_CAP_LOW_THRESHOLD:
            self.filtered_noise_bit = 1

        # The envelope: what charges the attack/decay capacitor.
        mode = self.envelope_mode
        if mode == ENVELOPE_VCO:
            charging = self.vco_out
        elif mode == ENVELOPE_ONE_SHOT:
            charging = self.one_shot_running
        elif mode == ENVELOPE_MIXER_ONLY:
            charging = 1  # never a decay phase
        else:
            charging = self.vco_out and self.vco_alt_pos_edge
        if charging:
            if self.attack_charging_step > 0:
                self.attack_decay_cap_voltage = min(
                    self.attack_decay_cap_voltage + self.attack_charging_step,
                    AD_CAP_VOLTAGE_MAX,
                )
            else:
                self.attack_decay_cap_voltage = AD_CAP_VOLTAGE_MAX
        elif self.decay_discharging_step > 0:
            self.attack_decay_cap_voltage = max(
                self.attack_decay_cap_voltage - self.decay_discharging_step,
                AD_CAP_VOLTAGE_MIN,
            )
        else:
            self.attack_decay_cap_voltage = AD_CAP_VOLTAGE_MIN

        # The mixer, if enabled and the VCO is not saturated.
        if self.enable or self.vco_cap_voltage > VCO_CAP_VOLTAGE_MAX:
            return OUT_CENTER_LEVEL_VOLTAGE
        vco, slf, noise = self.vco_out, self.slf_out, self.filtered_noise_bit
        out = (
            vco,
            slf,
            noise,
            vco & noise,
            slf & noise,
            vco & slf & noise,
            vco & slf,
            0,
        )[self.mixer_mode]
        gain = int(self.attack_decay_cap_voltage * 10)
        if out:
            voltage = (
                OUT_CENTER_LEVEL_VOLTAGE + self.center_to_peak * OUT_POS_GAIN[gain]
            )
            return min(voltage, OUT_HIGH_CLIP_THRESHOLD)
        voltage = OUT_CENTER_LEVEL_VOLTAGE + self.center_to_peak * OUT_NEG_GAIN[gain]
        return max(voltage, OUT_LOW_CLIP_THRESHOLD)

    def render(self, count: int) -> List[float]:
        """The next ``count`` samples, -1 to 1 around the output's centre."""
        span = OUT_CENTER_LEVEL_VOLTAGE - OUT_LOW_CLIP_THRESHOLD
        scale = 1.0 / (span * self.oversample)
        offset = OUT_LOW_CLIP_THRESHOLD * self.oversample
        step, n = self._step, self.oversample
        out = []
        for _ in range(count):
            total = 0.0
            for _ in range(n):
                total += step()
            # MAME: (V - Vlow) / (Vcentre - Vlow) - 1, averaged.
            out.append((total - offset) * scale - 1.0)
        return out
