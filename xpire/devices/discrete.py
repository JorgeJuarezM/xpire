# The circuit models in this module are derived from MAME's discrete sound
# system (src/devices/sound/disc_wav.hxx, disc_dev.hxx, disc_mth.hxx and
# disc_flt.hxx), which is distributed under the BSD-3-Clause license:
#
#   Copyright (c) K.Wilkins, Derrick Renaud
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
Building blocks of the boards' analog sound circuits.

The sound of these boards comes from circuits of discrete components: op
amps, 555 timers, resistors and capacitors. Each class here is one of those
circuits, described by the values of its components (ohms, farads, volts),
and computes the voltage at its output, sample by sample, as MAME's discrete
sound system does: the code follows its nodes (src/devices/sound/disc_*.hxx),
so the same components give the same sound.

A block renders a buffer at a time, ``render(count, *inputs)``, to keep the
work per sample low. An input is either the samples of another block (a
list) or a number, a voltage that does not change in the buffer (a port bit,
for instance). The output is a list of ``count`` voltages.

Only the modes the boards use are modeled. Norton op amps (LM3900) are the
only op amps of these boards; their inputs sit a junction voltage
(``NORTON_VBE``) above ground and they are driven by currents.
"""

import math
from itertools import repeat
from typing import Iterable, List, Sequence, Union

Signal = Union[float, Sequence[float]]

NORTON_VBE = 0.5  # the junction voltage at a Norton op amp's inputs
TTL_HIGH = 3.4  # a TTL output at logic 1, in volts


def samples(signal: Signal, count: int) -> Iterable[float]:
    """The ``count`` samples of an input: its list, or a constant repeated."""
    if isinstance(signal, (int, float)):
        return repeat(float(signal), count)
    return signal


def charge_exponent(rc: float, dt: float) -> float:
    """The part of the way to its target a capacitor charges in ``dt``."""
    return 1.0 - math.exp(-dt / rc)


def parallel(r1: float, r2: float) -> float:
    return r1 * r2 / (r1 + r2)


class LfsrNoise:
    """
    Noise from a 17-bit shift register clocked at ``clock`` Hz, whose input
    is the XOR of two of its bits (MAME DSS_LFSR_NOISE with the Midway
    board's description): the output is one of its bits, ``amplitude``
    peak to peak around ``bias``. At power up an RC network presets every
    bit to 1.
    """

    BITS = 17
    TAPS = (4, 16)
    OUTPUT_BIT = 12

    def __init__(self, rate: int, clock: float, amplitude: float, bias: float) -> None:
        self.dt = 1.0 / rate
        self.period = 1.0 / clock
        self.high = bias + amplitude / 2
        self.low = bias - amplitude / 2
        self.t_left = 0.0
        self.register = (1 << self.BITS) - 1
        self.feedback = self._feedback(self.register)
        self.v_out = self._output()

    def _feedback(self, register: int) -> int:
        tap0, tap1 = self.TAPS
        return ((register >> tap0) ^ (register >> tap1)) & 1

    def _output(self) -> float:
        return self.high if (self.register >> self.OUTPUT_BIT) & 1 else self.low

    def shift(self) -> None:
        """One clock: shift the register and bring in the feedback bit."""
        mask = (1 << self.BITS) - 1
        self.register = ((self.register << 1) & mask) | self.feedback
        self.feedback = self._feedback(self.register)

    def render(self, count: int) -> List[float]:
        out = []
        for _ in range(count):
            cycles = (self.t_left + self.dt) / self.period
            clocks = int(cycles)
            self.t_left = (cycles - clocks) * self.period
            if clocks:
                for _ in range(clocks):
                    self.shift()
                self.v_out = self._output()
            out.append(self.v_out)
        return out


class Timer555Astable:
    """
    A 555 timer free running (astable): its capacitor ``c`` charges through
    R1 + R2 up to 2/3 of ``v_pos`` and discharges through R2 down to 1/3,
    and the output is high while it charges (MAME DSD_555_ASTBL).

    ``v_charge`` is the voltage the capacitor charges towards (``v_pos``
    unless a diode drops it) and ``v_out_high`` the output's high level.
    The output is a square wave, or with ``energy`` the part of each sample
    the output was high, which keeps a tone close to the sample rate from
    aliasing.

    R1 is an input, as it can be switched by the program; with R1 at 0 the
    capacitor has no charge path and the oscillation stops. The reset input
    stops it too while it is 0, with the output low.
    """

    BLEED_R = 10e6  # the circuit's losses, when there is no charge path

    def __init__(
        self,
        rate: int,
        r2: float,
        c: float,
        v_pos: float,
        v_charge: float = None,
        v_out_high: float = None,
        energy: bool = False,
    ) -> None:
        self.dt = 1.0 / rate
        self.r2 = r2
        self.c = c
        self.v_charge = v_pos if v_charge is None else v_charge
        self.v_out_high = v_pos - 1.2 if v_out_high is None else v_out_high
        self.energy = energy
        self.threshold = v_pos * 2.0 / 3.0
        self.trigger = v_pos / 3.0
        self.t_rc_discharge = r2 * c
        self.t_rc_bleed = self.BLEED_R * c
        self.exp_discharge = charge_exponent(self.t_rc_discharge, self.dt)
        self.exp_bleed = charge_exponent(self.t_rc_bleed, self.dt)
        self.last_r1 = None
        self.flip_flop = 1
        self.v_cap = 0.0

    def _set_r1(self, r1: float) -> None:
        self.last_r1 = r1
        self.t_rc_charge = (r1 + self.r2) * self.c
        self.exp_charge = charge_exponent(self.t_rc_charge, self.dt)

    def render(self, count: int, reset: Signal, r1: Signal) -> List[float]:
        out = []
        dt_sample = self.dt
        threshold, trigger = self.threshold, self.trigger
        v_charge, v_high = self.v_charge, self.v_out_high
        for running, r in zip(samples(reset, count), samples(r1, count)):
            if not running:
                self.flip_flop = 1
                self.v_cap = 0.0
                out.append(0.0)
                continue
            if r != self.last_r1:
                self._set_r1(r)
            flip_flop = self.flip_flop
            v_cap = self.v_cap
            dt = dt_sample
            x_time = 0.0
            toggles = 0
            update_exponent = False
            while True:
                if flip_flop:
                    if r == 0:
                        # No charge path: the capacitor bleeds away.
                        if update_exponent:
                            exponent = charge_exponent(self.t_rc_bleed, dt)
                        else:
                            exponent = self.exp_bleed
                        v_next = v_cap - v_cap * exponent
                        dt = 0.0
                    else:
                        if update_exponent:
                            exponent = charge_exponent(self.t_rc_charge, dt)
                        else:
                            exponent = self.exp_charge
                        v_next = v_cap + (v_charge - v_cap) * exponent
                        dt = 0.0
                        if v_next >= threshold:
                            # The time it went past the threshold.
                            dt = self.t_rc_charge * math.log(
                                1.0 / (1.0 - (v_next - threshold) / (v_charge - v_cap))
                            )
                            x_time = dt
                            v_next = threshold
                            flip_flop = 0
                            toggles += 1
                            update_exponent = True
                else:
                    if update_exponent:
                        exponent = charge_exponent(self.t_rc_discharge, dt)
                    else:
                        exponent = self.exp_discharge
                    v_next = v_cap - v_cap * exponent
                    dt = 0.0
                    if v_next <= trigger:
                        if v_next < trigger:
                            dt = self.t_rc_discharge * math.log(
                                1.0 / (1.0 - (trigger - v_next) / v_cap)
                            )
                        x_time = dt
                        v_next = trigger
                        flip_flop = 1
                        toggles += 1
                        update_exponent = True
                v_cap = v_next
                if not dt:
                    break
            if self.energy:
                x_time = x_time / dt_sample or 1.0
                v_out = v_high * (x_time if flip_flop else 1.0 - x_time)
            elif toggles >= 2:
                v_out = 0.0 if self.flip_flop else v_high  # show a toggle
            else:
                v_out = flip_flop * v_high
            self.v_cap = v_cap
            self.flip_flop = flip_flop
            out.append(v_out)
        return out


class SquareWave:
    """
    A square wave of a fixed frequency and duty cycle, ``amplitude`` peak to
    peak around ``bias`` (MAME DSS_SQUAREWFIX). At phase 0 it starts low.
    """

    def __init__(
        self, rate: int, frequency: float, amplitude: float, duty: float, bias: float
    ) -> None:
        self.dt = 1.0 / rate
        period = 1.0 / frequency
        self.t_on = period * duty / 100.0
        self.t_off = period - self.t_on
        self.high = bias + amplitude / 2.0
        self.low = bias - amplitude / 2.0
        self.flip_flop = 1
        self.t_left = 0.0
        while self.t_left <= 0:
            self._toggle()

    def _toggle(self) -> None:
        self.flip_flop ^= 1
        self.t_left += self.t_on if self.flip_flop else self.t_off

    def render(self, count: int) -> List[float]:
        out = []
        for _ in range(count):
            self.t_left -= self.dt
            while self.t_left <= 0:
                self._toggle()
            out.append(self.high if self.flip_flop else self.low)
        return out


class ParallelResistors:
    """
    Resistors switched in parallel by the bits of a data input (MAME
    DST_COMP_ADDER with DISC_COMP_P_RESISTOR): the output is the resistance
    of the ones selected, or 0 if none is.
    """

    def __init__(self, resistors: Sequence[float]) -> None:
        self.table = []
        for select in range(1 << len(resistors)):
            conductance = sum(
                1.0 / r for bit, r in enumerate(resistors) if select >> bit & 1
            )
            self.table.append(1.0 / conductance if conductance else 0.0)

    def render(self, count: int, select: Signal) -> List[float]:
        table = self.table
        return [table[int(value)] for value in samples(select, count)]


class RCFilter:
    """A low-pass RC filter (MAME DST_RCFILTER)."""

    def __init__(self, rate: int, r: float, c: float) -> None:
        self.exponent = charge_exponent(r * c, 1.0 / rate)
        self.v_out = 0.0

    def render(self, count: int, signal: Signal) -> List[float]:
        out = []
        v_out, exponent = self.v_out, self.exponent
        for v_in in samples(signal, count):
            v_out += (v_in - v_out) * exponent
            out.append(v_out)
        self.v_out = v_out
        return out


class CRFilter:
    """A high-pass CR filter: a capacitor in series (MAME DST_CRFILTER)."""

    def __init__(self, rate: int, r: float, c: float) -> None:
        self.exponent = charge_exponent(r * c, 1.0 / rate)
        self.v_cap = 0.0

    def render(self, count: int, signal: Signal) -> List[float]:
        out = []
        v_cap, exponent = self.v_cap, self.exponent
        for v_in in samples(signal, count):
            v_out = v_in - v_cap
            out.append(v_out)
            v_cap += v_out * exponent
        self.v_cap = v_cap
        return out


class NortonAmp:
    """
    A Norton op amp (MAME DST_OP_AMP with DISC_OP_AMP_IS_NORTON).

    The current into its - input comes from input 0 through ``r1`` and from
    the supply through ``r3``; the current into its + input comes from
    input 1 through ``r2``. The difference drives the output: through the
    feedback resistor ``r4``, charging ``c`` across it (an integrator
    without ``r4``), or to the rail when there is neither. Unused parts are
    0.
    """

    def __init__(
        self,
        rate: int,
        r1: float = 0,
        r2: float = 0,
        r3: float = 0,
        r4: float = 0,
        c: float = 0,
        v_n: float = 0,
        v_p: float = 12,
    ) -> None:
        self.r1, self.r2, self.r4, self.c = r1, r2, r4, c
        self.v_n = v_n
        self.v_max = v_p - NORTON_VBE
        self.i_fixed = (v_p - NORTON_VBE) / r3 if r3 else 0.0
        if c and r4:
            self.exponent = charge_exponent(r4 * c, 1.0 / rate)
        elif c:
            self.exponent = rate * c  # linear charge: dv = i / (C / dt)
        self.v_cap = 0.0

    def render(self, count: int, input0: Signal, input1: Signal) -> List[float]:
        out = []
        r1, r2, r4, c = self.r1, self.r2, self.r4, self.c
        v_max, v_n = self.v_max, self.v_n
        for v0, v1 in zip(samples(input0, count), samples(input1, count)):
            i_neg = max(0.0, (v0 - NORTON_VBE) / r1) if r1 else 0.0
            i_neg += self.i_fixed
            i_pos = max(0.0, (v1 - NORTON_VBE) / r2)
            i = i_pos - i_neg
            if c:
                if r4:
                    self.v_cap += (i * r4 - self.v_cap) * self.exponent
                else:
                    self.v_cap += i / self.exponent
                v_out = self.v_cap
            elif r4:
                v_out = i * r4
            else:
                v_out = v_max if i > 0 else 0.0
            v_out = min(v_max, max(v_n, v_out))
            self.v_cap = v_out
            out.append(v_out)
        return out


class NortonOneShot:
    """
    A one-shot made with a Norton op amp (MAME DST_OP_AMP_1SHT, type 1): a
    rising edge of the trigger, through ``c2`` and ``r2``, sets the output
    high; it stays high while ``c1`` charges through ``r3`` and ``r4``,
    until the current through ``r3`` outweighs the output's own feedback
    through ``r5``. ``r1`` feeds the - input from the supply.
    """

    def __init__(
        self,
        rate: int,
        r1: float,
        r2: float,
        r3: float,
        r4: float,
        r5: float,
        c1: float,
        c2: float,
        v_n: float = 0,
        v_p: float = 12,
    ) -> None:
        dt = 1.0 / rate
        self.r2, self.r3, self.r5 = r2, r3, r5
        self.v_n = v_n
        self.exponent1c = charge_exponent(parallel(r3, r4) * c1, dt)
        self.exponent1d = charge_exponent(r4 * c1, dt)
        self.exponent2 = charge_exponent(r2 * c2, dt)
        self.i_fixed = (v_p - NORTON_VBE) / r1
        self.v_max = v_p - NORTON_VBE
        self.r34ratio = r3 / (r3 + r4)
        self.v_cap1 = 0.0
        self.v_cap2 = 0.0
        self.v_out = 0.0

    def render(self, count: int, trigger: Signal) -> List[float]:
        out = []
        for v_trigger in samples(trigger, count):
            i_pos = (v_trigger - self.v_cap2) / self.r2 + self.v_out / self.r5
            self.v_cap2 += (v_trigger - self.v_cap2) * self.exponent2
            i_neg = max(0.0, (self.v_cap1 - NORTON_VBE) / self.r3) + self.i_fixed
            self.v_out = self.v_max if i_pos > i_neg else self.v_n
            # c1 discharges at once through the diode, or through r4.
            v_diode = self.v_out + 0.6
            if self.v_cap1 > self.v_out:
                if self.v_cap1 > v_diode:
                    self.v_cap1 = v_diode
                else:
                    self.v_cap1 += (self.v_out - self.v_cap1) * self.exponent1d
            else:
                target = (self.v_out - NORTON_VBE) * self.r34ratio + NORTON_VBE
                self.v_cap1 += (target - self.v_cap1) * self.exponent1c
            out.append(self.v_out)
        return out


class NortonOscillator:
    """
    Oscillators made with a Norton op amp (MAME DSS_OP_AMP_OSC): a capacitor
    charged and discharged by currents between the two thresholds of a
    Schmitt trigger. ``kind`` is the circuit:

    - ``"osc1"`` (DISC_OP_AMP_OSCILLATOR_1): fixed frequency, set by the
      resistors: r1 discharges, r2 charges, r3 to r5 set the thresholds.
    - ``"vco1"`` (DISC_OP_AMP_OSCILLATOR_VCO_1): the voltage at input
      ``vmod1`` sets the frequency, through r1 and r2.
    - ``"vco3"`` (DISC_OP_AMP_OSCILLATOR_VCO_3): ``vmod1`` through r1 and
      ``vmod2`` through r6 discharge the capacitor, r7 adds a fixed current,
      r2 charges it.

    The output is the capacitor's voltage (``output="cap"``) or the
    square wave of the Schmitt trigger (``output="sqw"``).
    """

    def __init__(
        self,
        rate: int,
        kind: str,
        output: str,
        r1: float,
        r2: float,
        r3: float,
        r4: float,
        r5: float,
        c: float,
        v_p: float = 12,
        r6: float = 0,
        r7: float = 0,
    ) -> None:
        if kind not in ("osc1", "vco1", "vco3") or output not in ("cap", "sqw"):
            raise ValueError(f"Unsupported oscillator: {kind}, {output}")
        self.dt = 1.0 / rate
        self.kind, self.output = kind, output
        self.r1, self.r2, self.r6, self.r7 = r1, r2, r6, r7
        self.c = c
        self.v_out_high = v_p - NORTON_VBE
        vbe = NORTON_VBE
        if kind == "osc1":
            # Charges while the flip-flop is high: an inverting Schmitt.
            self.flip_flop_xor = 0
            self.flip_flop = 1
            i1 = self.v_out_high / r5
            self.threshold_low = (i1 - vbe / r4) * r3 + vbe
            self.threshold_high = (i1 + (self.v_out_high - vbe) / r4) * r3 + vbe
            self.charge0 = self.v_out_high / r1
            self.charge1 = (self.v_out_high - vbe) / r2 - self.charge0
        elif kind == "vco1":
            # Charges while the flip-flop is low: a non-inverting Schmitt.
            self.flip_flop_xor = 1
            self.flip_flop = 0
            i1 = (v_p - vbe) / r5
            self.threshold_low = (i1 - (v_p - 2 * vbe) / r4) * r3 + vbe
            self.threshold_high = (i1 + vbe / r4) * r3 + vbe
            if r7:
                self.i_fixed = vbe / r1 + vbe / r2 + (v_p / r6 if r6 else 0.0)
                conductance = 1.0 / r1 + 1.0 / r2 + 1.0 / r7
                conductance += 1.0 / r6 if r6 else 0.0
                self.r_total = 1.0 / conductance
        else:
            self.flip_flop_xor = 0
            self.flip_flop = 1
            self.i_fixed = (v_p - vbe) / r7 if r7 else 0.0
            self.i_charge = (v_p - 2 * vbe) / r2
            i1 = (v_p - vbe) / r5
            self.threshold_low = (i1 - vbe / r4) * r3 + vbe
            self.threshold_high = (i1 + (v_p - 2 * vbe) / r4) * r3 + vbe
        self.v_cap = 0.0

    def _charges(self, vmod1: float, vmod2: float):
        """The currents that discharge and charge the capacitor now."""
        if self.kind == "osc1":
            return self.charge0, self.charge1
        if self.kind == "vco1":
            if self.r7:
                v = (self.i_fixed + vmod1 / self.r7) * self.r_total
            else:
                v = vmod1  # the modulation drives the circuit directly
            v -= NORTON_VBE
            charge0 = v / self.r1
            return charge0, v / self.r2 - charge0
        charge0 = self.i_fixed + max(0.0, vmod1 - NORTON_VBE) / self.r1
        if self.r6:
            charge0 += (vmod2 - NORTON_VBE) / self.r6
        return charge0, self.i_charge - charge0

    def render(
        self, count: int, vmod1: Signal = 0.0, vmod2: Signal = 0.0
    ) -> List[float]:
        out = []
        c = self.c
        low, high = self.threshold_low, self.threshold_high
        xor = self.flip_flop_xor
        v_out_high = self.v_out_high
        for v1, v2 in zip(samples(vmod1, count), samples(vmod2, count)):
            charge0, charge1 = self._charges(v1, v2)
            flip_flop = self.flip_flop
            v_cap = self.v_cap
            dt = self.dt
            toggles = 0
            while True:
                if flip_flop ^ xor:
                    v_next = v_cap + charge1 * dt / c
                    dt = 0.0
                    if v_next > high:
                        flip_flop = xor
                        toggles += 1
                        dt = c * (v_next - high) / charge1  # past the threshold
                        v_next = high
                else:
                    v_next = v_cap - charge0 * dt / c
                    dt = 0.0
                    if v_next < low:
                        flip_flop = xor ^ 1
                        toggles += 1
                        dt = c * (low - v_next) / charge0
                        v_next = low
                v_cap = v_next
                if not dt:
                    break
            v_cap = min(v_out_high, max(0.0, v_cap))
            if self.output == "cap":
                v_out = v_cap
            elif toggles >= 2:
                v_out = 0.0 if self.flip_flop else v_out_high  # show a toggle
            else:
                v_out = flip_flop * v_out_high
            self.v_cap = v_cap
            self.flip_flop = flip_flop
            out.append(v_out)
        return out


class TriggeredVCA:
    """
    A voltage controlled amplifier made with a Norton op amp, switched by a
    trigger (MAME DST_TVCA_OP_AMP), in the form the boards use: while the
    trigger is high, ``c1`` charges from ``v1`` through ``r5``; while it is
    low, it discharges through ``r6`` + ``r7``. The capacitor's current
    into the + input sets the gain; the signal at the input, through
    ``r2``, and the supply, through ``r1``, feed the - input. ``r4`` is the
    feedback resistor.
    """

    def __init__(
        self,
        rate: int,
        r1: float,
        r2: float,
        r4: float,
        r5: float,
        r6: float,
        r7: float,
        c1: float,
        v1: float,
        v_p: float = 12,
    ) -> None:
        dt = 1.0 / rate
        self.r2, self.r4 = r2, r4
        self.r67 = r6 + r7
        self.v_out_max = v_p - NORTON_VBE
        self.v_trig = (v1 - 0.6 - NORTON_VBE) * (
            self.r67 / (r5 + self.r67)
        ) + NORTON_VBE
        self.i_fixed = self.v_out_max / r1
        self.exponent_c = charge_exponent(parallel(r5, self.r67) * c1, dt)
        self.exponent_d = charge_exponent(self.r67 * c1, dt)
        self.v_cap1 = 0.0

    def render(self, count: int, trigger: Signal, signal: Signal) -> List[float]:
        out = []
        for v_trigger, v_in in zip(samples(trigger, count), samples(signal, count)):
            i_neg = self.i_fixed + max(0.0, (v_in - NORTON_VBE) / self.r2)
            if int(v_trigger):
                self.v_cap1 += (self.v_trig - self.v_cap1) * self.exponent_c
            else:
                self.v_cap1 += (NORTON_VBE - self.v_cap1) * self.exponent_d
            i_pos = max(0.0, (self.v_cap1 - NORTON_VBE) / self.r67)
            i_out = max(0.0, i_pos - i_neg)
            out.append(min(self.v_out_max, i_out * self.r4))
        return out


class OpAmpMixer:
    """
    The final mixer: an op amp summing its inputs, each through its
    resistor (MAME DST_MIXER, DISC_MIXER_IS_OP_AMP without rI). An input
    with a capacitor is AC coupled. ``c_amp`` couples the output to the
    amplifier, about 100k ohms, which takes away its DC. The output is
    inverted, as the op amp's.
    """

    AMP_IMPEDANCE = 100e3

    def __init__(
        self,
        rate: int,
        resistors: Sequence[float],
        capacitors: Sequence[float],
        r_f: float,
        c_amp: float = 0,
        v_ref: float = 0,
        gain: float = 1,
    ) -> None:
        dt = 1.0 / rate
        self.resistors = list(resistors)
        self.exponents = [
            charge_exponent(r * c, dt) if c else 0.0
            for r, c in zip(resistors, capacitors)
        ]
        self.v_caps = [0.0] * len(self.resistors)
        self.r_f, self.v_ref, self.gain = r_f, v_ref, gain
        self.exponent_amp = (
            charge_exponent(self.AMP_IMPEDANCE * c_amp, dt) if c_amp else 0.0
        )
        self.v_cap_amp = 0.0

    def render(self, count: int, *inputs: Signal) -> List[float]:
        out = []
        channels = list(zip(self.resistors, self.exponents))
        v_ref = self.v_ref
        v_caps = self.v_caps
        for values in zip(*(samples(signal, count) for signal in inputs)):
            i = 0.0
            for n, ((r, exponent), v) in enumerate(zip(channels, values)):
                if exponent:
                    v_caps[n] += (v - v_ref - v_caps[n]) * exponent
                    v -= v_caps[n]
                i += (v_ref - v) / r
            v = i * self.r_f
            if self.exponent_amp:
                self.v_cap_amp += (v - self.v_cap_amp) * self.exponent_amp
                v -= self.v_cap_amp
            out.append(v * self.gain)
        return out
