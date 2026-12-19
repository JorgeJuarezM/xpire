"""
The analog circuit blocks, checked against the formulas of their circuits:
each expected value is worked out here from the components' values.
"""

import math
import unittest

from xpire.devices.discrete import (
    NORTON_VBE,
    CRFilter,
    LfsrNoise,
    NortonAmp,
    NortonOneShot,
    NortonOscillator,
    OpAmpMixer,
    ParallelResistors,
    RCFilter,
    SquareWave,
    Timer555Astable,
    TriggeredVCA,
    charge_exponent,
    parallel,
    samples,
)

RATE = 24000
K = 1e3
M = 1e6
U = 1e-6
P = 1e-12


def rising_edges(signal, level):
    """The sample indexes where the signal goes above ``level``."""
    return [n for n in range(1, len(signal)) if signal[n - 1] <= level < signal[n]]


def frequency(signal, level):
    """The frequency of a periodic signal, from its rising edges."""
    edges = rising_edges(signal, level)[1:]  # the first period settles
    return RATE * (len(edges) - 1) / (edges[-1] - edges[0])


class TestHelpers(unittest.TestCase):
    def test_samples_of_a_constant_and_of_a_list(self):
        self.assertEqual(list(samples(2, 3)), [2.0, 2.0, 2.0])
        self.assertEqual(samples([1.0, 2.0], 2), [1.0, 2.0])

    def test_charge_exponent_and_parallel(self):
        self.assertAlmostEqual(charge_exponent(1.0, 1.0), 1 - math.exp(-1))
        self.assertEqual(parallel(2 * K, 2 * K), 1 * K)


class TestLfsrNoise(unittest.TestCase):
    def setUp(self):
        # The Midway board's noise: IC N5, measured at 7515 Hz.
        self.noise = LfsrNoise(RATE, clock=7515, amplitude=12, bias=6)

    def test_clocked_at_its_frequency(self):
        shifts = []
        shift = self.noise.shift
        self.noise.shift = lambda: (shifts.append(1), shift())
        self.noise.render(RATE)
        self.assertIn(len(shifts), (7514, 7515))

    def test_output_is_0_or_12_volts_and_starts_high(self):
        out = self.noise.render(RATE)
        self.assertEqual(set(out), {0.0, 12.0})
        self.assertEqual(out[0], 12.0)  # every bit preset to 1
        self.assertAlmostEqual(sum(out) / len(out), 6.0, delta=0.5)

    def test_the_sequence_is_as_long_as_17_bits_allow(self):
        start = (self.noise.register, self.noise.feedback)
        period = 0
        while True:
            self.noise.shift()
            period += 1
            if (self.noise.register, self.noise.feedback) == start:
                break
        self.assertEqual(period, 2**17 - 1)


class TestTimer555Astable(unittest.TestCase):
    def test_frequency_and_levels_of_the_classic_astable(self):
        # The bonus base's 555 (IC F4): 1/(ln 2 (R1 + 2 R2) C).
        timer = Timer555Astable(RATE, r2=47 * K, c=1 * U, v_pos=5)
        out = timer.render(3 * RATE, reset=1, r1=100 * K)
        expected = 1 / (math.log(2) * (100 * K + 2 * 47 * K) * 1 * U)
        self.assertAlmostEqual(frequency(out, 1.0), expected, delta=0.01)
        self.assertEqual(set(out), {0.0, 5 - 1.2})

    def test_fleet_notes_with_a_diode_in_the_charge_path(self):
        # The fleet's 555 (IC F3) charges towards 4.4 V, not 5 V: its time
        # high is (R1 + R2) C ln((Vc - Vtrig) / (Vc - Vthr)).
        v_charge, trigger, threshold = 4.4, 5 / 3, 10 / 3
        for r1 in (40 * K, 68 * K, 82 * K, 100 * K):
            with self.subTest(r1=r1):
                timer = Timer555Astable(
                    RATE,
                    r2=75 * K,
                    c=0.1 * U,
                    v_pos=5,
                    v_charge=v_charge,
                    v_out_high=3.4,
                    energy=True,
                )
                out = timer.render(RATE, reset=1, r1=r1)
                t_high = (
                    (r1 + 75 * K)
                    * 0.1
                    * U
                    * math.log((v_charge - trigger) / (v_charge - threshold))
                )
                t_low = 75 * K * 0.1 * U * math.log(2)
                expected = 1 / (t_high + t_low)
                self.assertAlmostEqual(frequency(out, 1.7), expected, delta=0.2)
                # Energy output: the average is the time high.
                settled = out[RATE // 2 :]
                duty = t_high / (t_high + t_low)
                self.assertAlmostEqual(
                    sum(settled) / len(settled), 3.4 * duty, delta=0.05
                )

    def test_r1_switched_by_the_program_changes_the_note(self):
        timer = Timer555Astable(RATE, r2=75 * K, c=0.1 * U, v_pos=5, v_charge=4.4)
        r1 = [40 * K] * RATE + [100 * K] * RATE
        out = timer.render(2 * RATE, reset=1, r1=r1)
        self.assertGreater(frequency(out[:RATE], 1.0), frequency(out[RATE:], 1.0))

    def test_without_r1_the_oscillation_stops(self):
        timer = Timer555Astable(RATE, r2=75 * K, c=0.1 * U, v_pos=5, energy=True)
        timer.render(RATE, reset=1, r1=40 * K)
        out = timer.render(RATE, reset=1, r1=0)
        self.assertEqual(set(out[RATE // 2 :]), {5 - 1.2})  # held high
        self.assertLess(timer.v_cap, 5 / 3)  # bleeding away

    def test_r1_taken_away_while_discharging_stops_at_the_bottom(self):
        timer = Timer555Astable(RATE, r2=75 * K, c=0.1 * U, v_pos=5)
        while timer.flip_flop:  # until it discharges
            timer.render(1, reset=1, r1=40 * K)
        timer.render(RATE // 10, reset=1, r1=0)
        self.assertEqual(timer.flip_flop, 1)
        self.assertLess(timer.v_cap, 5 / 3)

    def test_reset_holds_it_low_and_restarts_it(self):
        timer = Timer555Astable(RATE, r2=47 * K, c=1 * U, v_pos=5)
        timer.render(RATE // 3, reset=1, r1=100 * K)
        self.assertEqual(timer.render(100, reset=0, r1=100 * K), [0.0] * 100)
        self.assertEqual(timer.v_cap, 0.0)
        self.assertEqual(timer.render(1, reset=1, r1=100 * K), [3.8])

    def test_a_tone_near_the_sample_rate_still_toggles(self):
        # About 1.5 samples per period: some samples hold two toggles.
        timer = Timer555Astable(RATE, r2=3 * K, c=0.01 * U, v_pos=5)
        out = timer.render(100, reset=1, r1=3 * K)
        self.assertEqual(set(out), {0.0, 3.8})


class TestSquareWave(unittest.TestCase):
    def test_frequency_duty_and_levels(self):
        # The bonus base's 480 Hz tone, 0 to 1 (logic levels).
        out = SquareWave(RATE, 480, amplitude=1, duty=50, bias=0.5).render(RATE)
        self.assertEqual(out[0], 0.0)  # at phase 0 it starts low
        self.assertEqual(set(out), {0.0, 1.0})
        self.assertIn(len(rising_edges(out, 0.5)), (479, 480))
        self.assertAlmostEqual(sum(out) / len(out), 0.5, delta=0.01)


class TestParallelResistors(unittest.TestCase):
    def test_the_bits_select_resistors_in_parallel(self):
        adder = ParallelResistors([40 * K, 68 * K, 82 * K, 100 * K])
        out = adder.render(4, [0, 1, 3, 0b1000])
        self.assertEqual(out[0], 0.0)  # none: no resistor
        self.assertAlmostEqual(out[1], 40 * K)
        self.assertAlmostEqual(out[2], parallel(40 * K, 68 * K))
        self.assertAlmostEqual(out[3], 100 * K)


class TestFilters(unittest.TestCase):
    RC = 100 * K * 0.1 * U  # 10 ms
    STEPS = int(RATE * 0.01)  # one RC

    def test_rc_filter_reaches_63_percent_in_rc(self):
        out = RCFilter(RATE, 100 * K, 0.1 * U).render(self.STEPS, 1.0)
        self.assertAlmostEqual(out[-1], 1 - math.exp(-1), places=3)

    def test_cr_filter_passes_the_step_and_decays(self):
        out = CRFilter(RATE, 100 * K, 0.1 * U).render(self.STEPS + 1, 1.0)
        self.assertEqual(out[0], 1.0)
        self.assertAlmostEqual(out[-1], math.exp(-1), places=3)


class TestNortonAmp(unittest.TestCase):
    def test_amplifies_the_current_difference_through_r4(self):
        # IC D3, pin 4: R55, R54, R56, R57.
        amp = NortonAmp(RATE, r1=470 * K, r2=680 * K, r3=2.7 * M, r4=680 * K)
        v0, v1 = 2.0, 8.0
        i = (v1 - NORTON_VBE) / (680 * K)
        i -= (v0 - NORTON_VBE) / (470 * K) + (12 - NORTON_VBE) / (2.7 * M)
        self.assertAlmostEqual(amp.render(1, v0, v1)[0], i * 680 * K)

    def test_the_output_stays_between_its_rails(self):
        amp = NortonAmp(RATE, r1=470 * K, r2=680 * K, r3=2.7 * M, r4=680 * K)
        self.assertEqual(amp.render(1, 12.0, 0.0), [0.0])
        self.assertEqual(amp.render(1, 0.0, 1000.0), [12 - NORTON_VBE])

    def test_with_c_and_r4_it_filters(self):
        amp = NortonAmp(RATE, r2=1 * M, r4=100 * K, c=0.1 * U)
        out = amp.render(int(RATE * 0.01), 0.0, 10.5)  # 10 uA, RC 10 ms
        self.assertAlmostEqual(out[-1], 1.0 * (1 - math.exp(-1)), places=3)

    def test_with_c_alone_it_integrates(self):
        # IC B3, pin 9 without input: R71 bleeds -, R72 feeds +, C23.
        amp = NortonAmp(RATE, r2=100 * K, r3=1 * M, c=1 * U)
        i = (12 - NORTON_VBE) / (100 * K) - (12 - NORTON_VBE) / (1 * M)
        out = amp.render(RATE // 100, 0.0, 12.0)
        self.assertAlmostEqual(out[-1], i * 0.01 / (1 * U), places=6)

    def test_without_r4_or_c_it_swings_to_a_rail(self):
        amp = NortonAmp(RATE, r1=100 * K, r2=100 * K)
        self.assertEqual(amp.render(2, [5.0, 1.0], [1.0, 5.0]), [0.0, 11.5])


class TestNortonOneShot(unittest.TestCase):
    def make(self, c1=1 * U):
        # The missile's one-shot (IC B3, pin 4): R32, R30, R31, R33, R34.
        return NortonOneShot(
            RATE,
            r1=4.7 * M,
            r2=100 * K,
            r3=1 * M,
            r4=1 * M,
            r5=2.2 * M,
            c1=c1,
            c2=470 * P,
        )

    def pulse(self, one_shot, seconds=1.0):
        out = one_shot.render(int(RATE * seconds), 5.0)  # trigger held high
        return out.index(0.0) / RATE

    def expected_width(self, c1):
        # High until the current through R31 outweighs R34's feedback:
        # (v - Vbe)/R31 + Vp/R32 > Vout/R34, while C1 charges towards
        # (Vout - Vbe) R31/(R31 + R33) + Vbe through R31 || R33.
        v_out = 12 - NORTON_VBE
        v_switch = (v_out / (2.2 * M) - v_out / (4.7 * M)) * 1 * M + NORTON_VBE
        target = (v_out - NORTON_VBE) / 2 + NORTON_VBE
        return parallel(1 * M, 1 * M) * c1 * math.log(target / (target - v_switch))

    def test_a_rising_edge_starts_a_pulse_of_the_expected_width(self):
        for c1 in (1 * U, 2.2 * U):
            with self.subTest(c1=c1):
                width = self.pulse(self.make(c1), seconds=2)
                self.assertAlmostEqual(width, self.expected_width(c1), delta=0.002)

    def test_the_pulse_is_high_and_then_stays_low(self):
        one_shot = self.make()
        out = one_shot.render(RATE, 5.0)
        self.assertEqual(out[0], 12 - NORTON_VBE)
        self.assertEqual(set(out[RATE // 2 :]), {0.0})

    def test_no_pulse_without_an_edge(self):
        self.assertEqual(set(self.make().render(RATE // 10, 0.0)), {0.0})


class TestNortonOscillator(unittest.TestCase):
    def test_osc1_frequency_from_its_resistors(self):
        # The saucer hit's slow oscillator (IC A4, pin 5).
        r1, r2, r3, r4, r5, c = 1 * M, 470 * K, 100 * K, 120 * K, 1 * M, 0.1 * U
        osc = NortonOscillator(RATE, "osc1", "cap", r1, r2, r3, r4, r5, c)
        out = osc.render(5 * RATE)
        v_high = 12 - NORTON_VBE
        low = (v_high / r5 - NORTON_VBE / r4) * r3 + NORTON_VBE
        high = (v_high / r5 + (v_high - NORTON_VBE) / r4) * r3 + NORTON_VBE
        discharge = v_high / r1
        charge = (v_high - NORTON_VBE) / r2 - discharge
        period = c * (high - low) * (1 / charge + 1 / discharge)
        self.assertAlmostEqual(frequency(out, (low + high) / 2), 1 / period, delta=0.01)
        self.assertAlmostEqual(min(out[RATE:]), low, delta=0.01)
        self.assertAlmostEqual(max(out[RATE:]), high, delta=0.01)

    def vco1(self, output="sqw"):
        # The saucer hit's VCO (IC A4, pin 9).
        return NortonOscillator(
            RATE, "vco1", output, 1 * M, 470 * K, 680 * K, 1 * M, 1 * M, 470 * P
        )

    def test_vco1_frequency_follows_its_input(self):
        r1, r2, c = 1 * M, 470 * K, 470 * P
        v_p = 12
        i1 = (v_p - NORTON_VBE) / (1 * M)
        low = (i1 - (v_p - 2 * NORTON_VBE) / (1 * M)) * 680 * K + NORTON_VBE
        high = (i1 + NORTON_VBE / (1 * M)) * 680 * K + NORTON_VBE
        for vmod in (3.0, 6.0):
            with self.subTest(vmod=vmod):
                out = self.vco1().render(RATE // 4, vmod)
                discharge = (vmod - NORTON_VBE) / r1
                charge = (vmod - NORTON_VBE) / r2 - discharge
                period = c * (high - low) * (1 / charge + 1 / discharge)
                self.assertAlmostEqual(
                    frequency(out, 5.0), 1 / period, delta=1 / period * 0.02
                )
                self.assertEqual(set(out), {0.0, 12 - NORTON_VBE})

    def test_vco1_capacitor_output(self):
        out = self.vco1("cap").render(RATE // 10, 6.0)
        self.assertGreater(max(out), min(out))
        self.assertTrue(all(0 <= v <= 12 - NORTON_VBE for v in out))

    def test_vco1_mixing_its_input_through_r7(self):
        osc = NortonOscillator(
            RATE,
            "vco1",
            "sqw",
            1 * M,
            470 * K,
            680 * K,
            1 * M,
            1 * M,
            470 * P,
            r6=10 * M,
            r7=1 * M,
        )
        slow = frequency(osc.render(RATE // 4, 3.0), 5.0)
        fast = frequency(osc.render(RATE // 4, 9.0), 5.0)
        self.assertGreater(fast, slow)

    def vco3(self):
        # The missile's VCO (IC C1, pin 4).
        r1 = 1 / (1 / (1 * M) + 1 / (330 * K)) + 1.5 * M
        return NortonOscillator(
            RATE,
            "vco3",
            "sqw",
            r1,
            1 * M,
            560 * K,
            2.2 * M,
            1 * M,
            330 * P,
            r6=4.7 * M,
            r7=3.3 * M,
        )

    def test_vco3_frequency_from_its_currents(self):
        r1 = 1 / (1 / (1 * M) + 1 / (330 * K)) + 1.5 * M
        r2, r3, r4, r5, r6, r7, c, v_p = (
            1 * M,
            560 * K,
            2.2 * M,
            1 * M,
            4.7 * M,
            3.3 * M,
            330 * P,
            12,
        )
        vmod1, vmod2 = 4.0, 6.0
        i1 = (v_p - NORTON_VBE) / r5
        low = (i1 - NORTON_VBE / r4) * r3 + NORTON_VBE
        high = (i1 + (v_p - 2 * NORTON_VBE) / r4) * r3 + NORTON_VBE
        discharge = (v_p - NORTON_VBE) / r7 + (vmod1 - NORTON_VBE) / r1
        discharge += (vmod2 - NORTON_VBE) / r6
        charge = (v_p - 2 * NORTON_VBE) / r2 - discharge
        period = c * (high - low) * (1 / charge + 1 / discharge)
        out = self.vco3().render(RATE // 4, vmod1, vmod2)
        self.assertAlmostEqual(frequency(out, 5.0), 1 / period, delta=1 / period * 0.02)

    def test_vco3_ignores_a_modulation_below_the_junction(self):
        low = self.vco3().render(RATE // 4, 0.0, 6.0)
        at_vbe = self.vco3().render(RATE // 4, NORTON_VBE, 6.0)
        self.assertEqual(low, at_vbe)

    def test_a_tone_faster_than_the_samples_still_toggles(self):
        osc = NortonOscillator(
            RATE, "vco1", "sqw", 1 * M, 470 * K, 680 * K, 1 * M, 1 * M, 1 * P
        )
        self.assertEqual(set(osc.render(50, 11.0)), {0.0, 12 - NORTON_VBE})

    def test_unknown_circuits(self):
        for kind, output in (("vco9", "cap"), ("osc1", "energy")):
            with self.assertRaises(ValueError):
                NortonOscillator(RATE, kind, output, 1, 1, 1, 1, 1, 1)


class TestTriggeredVCA(unittest.TestCase):
    def make(self):
        # The missile's VCA (IC A3, pin 10): R25, R23, R26, 1k, R60, C14.
        return TriggeredVCA(
            RATE,
            r1=2.7 * M,
            r2=560 * K,
            r4=560 * K,
            r5=1 * K,
            r6=0,
            r7=560 * K,
            c1=0.1 * U,
            v1=5,
        )

    def steady(self, v_in):
        r67 = 560 * K
        v_trig = (5 - 0.6 - NORTON_VBE) * r67 / (1 * K + r67) + NORTON_VBE
        i_pos = (v_trig - NORTON_VBE) / r67
        i_neg = (12 - NORTON_VBE) / (2.7 * M) + max(
            0.0, (v_in - NORTON_VBE) / (560 * K)
        )
        return max(0.0, i_pos - i_neg) * 560 * K

    def test_the_trigger_opens_it_to_its_steady_level(self):
        vca = self.make()
        out = vca.render(RATE // 10, 5.0, 0.0)  # C1 charges through 1k
        self.assertAlmostEqual(out[-1], self.steady(0.0), places=4)

    def test_the_input_on_the_minus_side_lowers_it(self):
        vca = self.make()
        out = vca.render(RATE // 10, 5.0, 1.5)
        self.assertAlmostEqual(out[-1], self.steady(1.5), places=4)
        self.assertLess(out[-1], self.steady(0.0))

    def test_without_the_trigger_it_closes_slowly(self):
        vca = self.make()
        vca.render(RATE // 10, 5.0, 0.0)
        # C1 discharges through R60 (560k x 0.1 uF = 56 ms).
        out = vca.render(RATE // 2, 0.0, 0.0)
        self.assertGreater(out[RATE // 100], 0.0)
        self.assertEqual(out[-1], 0.0)


class TestOpAmpMixer(unittest.TestCase):
    def test_sums_the_inputs_inverted(self):
        mixer = OpAmpMixer(RATE, [200 * K, 10 * K], [0, 0], r_f=100 * K)
        out = mixer.render(1, 1.0, 2.0)
        self.assertAlmostEqual(out[0], -(1.0 * 100 / 200 + 2.0 * 100 / 10))

    def test_c_amp_takes_away_the_dc(self):
        mixer = OpAmpMixer(RATE, [10 * K], [0], r_f=100 * K, c_amp=0.1 * U)
        out = mixer.render(RATE // 10, 1.0)  # 100k x 0.1 uF = 10 ms
        self.assertAlmostEqual(out[0], -10.0, delta=0.05)
        self.assertAlmostEqual(out[-1], 0.0, places=3)

    def test_an_input_capacitor_couples_only_ac(self):
        mixer = OpAmpMixer(RATE, [150 * K, 10 * K], [0.001 * U, 0], r_f=100 * K)
        out = mixer.render(RATE // 100, 5.0, 0.0)  # 150 us
        self.assertLess(abs(out[-1]), 1e-6)
        # The other input is DC coupled.
        self.assertAlmostEqual(mixer.render(1, 5.0, 1.0)[0], -10.0, places=4)

    def test_gain(self):
        mixer = OpAmpMixer(RATE, [100 * K], [0], r_f=100 * K, gain=2)
        self.assertEqual(mixer.render(1, 1.0), [-2.0])


if __name__ == "__main__":
    unittest.main()
