"""
The SN76477, checked against the rates MAME measured on the chip.
"""

import math
import unittest

from xpire.devices import sn76477 as chip
from xpire.devices.sn76477 import SN76477

RATE = 24000
CHIP_RATE = 2 * RATE  # the chip runs at 48 kHz, as in MAME
K = 1e3
M = 1e6
U = 1e-6


def saucer():
    """The Space Invaders saucer's chip, as MAME sets it up."""
    return SN76477(
        RATE, noise_clock_res=0, noise_filter_res=0, noise_filter_cap=0,
        decay_res=0, attack_decay_cap=0, attack_res=100 * K, amplitude_res=56 * K,
        feedback_res=10 * K, vco_voltage=0, vco_cap=0.1 * U, vco_res=8.2 * K,
        pitch_voltage=5.0, slf_cap=1 * U, slf_res=120 * K, one_shot_cap=0,
        one_shot_res=0, vco_mode=1, mixer=(0, 0, 0), envelope=(1, 0), enable=1,
    )  # fmt: skip


def sample(voltage):
    """MAME's sample for an output voltage."""
    low, centre = chip.OUT_LOW_CLIP_THRESHOLD, chip.OUT_CENTER_LEVEL_VOLTAGE
    return (voltage - low) / (centre - low) - 1


def steps(device, seconds, attribute):
    """Step the chip; return the values of one of its flip-flops."""
    values = []
    for _ in range(int(seconds * CHIP_RATE)):
        device._step()
        values.append(getattr(device, attribute))
    return values


def rising(values):
    return sum(1 for a, b in zip(values, values[1:]) if not a and b)


class TestSaucer(unittest.TestCase):
    def test_silent_at_its_centre_while_disabled(self):
        out = saucer().render(1000)
        self.assertTrue(all(abs(v) < 1e-9 for v in out))

    def test_enabled_it_swings_between_its_levels(self):
        device = saucer()
        device.enable_w(0)
        out = device.render(RATE)
        peak = 3.818 * (10 * K / (56 * K)) + 0.03  # the amplitude resistors
        high = sample(min(chip.OUT_CENTER_LEVEL_VOLTAGE + peak * 1.00, 3.51))
        low = sample(max(chip.OUT_CENTER_LEVEL_VOLTAGE - peak * 0.85, 0.715))
        self.assertAlmostEqual(max(out), high)
        self.assertAlmostEqual(min(out), low)

    def test_slf_frequency_from_its_measured_rates(self):
        device = saucer()
        r, c = 120 * K, 1 * U
        rise = chip.SLF_CAP_VOLTAGE_RANGE / (
            chip.SLF_CAP_VOLTAGE_RANGE / (0.5885 * r * c + 0.0013)
        )
        fall = 0.5413 * r * c + 0.001343
        expected = 1 / (rise + fall)  # about 7.2 Hz
        cycles = rising(steps(device, 2.0, "slf_out")) / 2.0
        self.assertAlmostEqual(cycles, expected, delta=0.5)

    def test_the_slf_sweeps_the_vco(self):
        device = saucer()
        vco = steps(device, 1 / 7.2, "vco_out")
        third = len(vco) // 3
        # Low on the SLF's capacitor: a short VCO swing, a high pitch.
        self.assertGreater(
            rising(vco[: third // 4]), rising(vco[third : third + third // 4])
        )

    def test_disabled_and_enabled_again_restarts_the_attack(self):
        device = saucer()
        device.enable_w(0)
        device.render(100)
        self.assertEqual(device.attack_decay_cap_voltage, chip.AD_CAP_VOLTAGE_MAX)
        device.enable_w(1)
        device.enable_w(0)
        self.assertEqual(device.attack_decay_cap_voltage, 0.0)
        self.assertEqual(device.one_shot_running, 1)
        device.enable_w(0)  # no change
        self.assertEqual(device.one_shot_running, 1)


class TestVco(unittest.TestCase):
    def vco(self, **kwargs):
        args = dict(
            vco_res=100 * K,
            vco_cap=0.01 * U,
            vco_voltage=1.0,
            mixer=(0, 0, 0),
            envelope=(0, 1),
        )
        args.update(kwargs)
        return SN76477(RATE, **args)

    def test_external_voltage_sets_the_frequency(self):
        device = self.vco(pitch_voltage=5.0)  # a 50% duty cycle
        rate = 0.64 * 2 * chip.VCO_CAP_VOLTAGE_RANGE / (100 * K * 0.01 * U)
        swing = 1.0 + chip.VCO_TO_SLF_VOLTAGE_DIFF - chip.VCO_CAP_VOLTAGE_MIN
        # The capacitor moves a whole step per sample, so each half period
        # lasts a whole number of samples, as in MAME.
        per_step = rate / CHIP_RATE
        half = math.ceil(swing / per_step)
        expected = CHIP_RATE / (2 * half)
        self.assertLess(abs(expected - rate / (2 * swing)) / expected, 0.1)
        measured = rising(steps(device, 1.0, "vco_out"))
        self.assertAlmostEqual(measured, expected, delta=expected * 0.03)

    def test_pitch_voltage_sets_the_duty_cycle(self):
        even = steps(self.vco(pitch_voltage=5.0), 0.5, "vco_out")
        short = steps(self.vco(pitch_voltage=0.4), 0.5, "vco_out")  # 18% min
        self.assertAlmostEqual(sum(even) / len(even), 0.5, delta=0.05)
        self.assertLess(sum(short) / len(short), 0.3)
        long = steps(self.vco(vco_voltage=0.5, pitch_voltage=3.0), 0.5, "vco_out")
        self.assertGreater(sum(long) / len(long), 0.9)  # duty capped at 100%

    def test_a_saturated_vco_silences_the_output(self):
        # Driven above what the VCO can follow, its capacitor goes past its
        # top: the output stays at its centre meanwhile.
        device = self.vco(vco_voltage=3.0, envelope=(0, 1), enable=0)
        saturated = []
        for _ in range(2000):
            voltage = device._step()
            if device.vco_cap_voltage > chip.VCO_CAP_VOLTAGE_MAX:
                saturated.append(voltage)
        self.assertTrue(saturated)
        self.assertEqual(set(saturated), {chip.OUT_CENTER_LEVEL_VOLTAGE})

    def test_without_components_it_does_not_run(self):
        device = SN76477(RATE)
        self.assertEqual(rising(steps(device, 0.01, "vco_out")), 0)


class TestNoise(unittest.TestCase):
    def test_clock_frequency_from_its_resistor(self):
        device = SN76477(RATE, noise_clock_res=47 * K)
        expected = int(339100000 * (47 * K) ** -0.8849)
        self.assertEqual(device.noise_gen_freq, expected)  # about 25 kHz
        bits = []
        next_bit = device._next_noise_bit
        device._next_noise_bit = lambda: bits.append(1) or next_bit()
        steps(device, 1.0, "real_noise_bit")
        self.assertAlmostEqual(len(bits), expected, delta=expected * 0.01)

    def test_out_of_range_resistors_stop_it(self):
        for r in (1 * K, 10 * M, chip.OPEN):
            self.assertEqual(SN76477(RATE, noise_clock_res=r).noise_gen_freq, 0)

    def test_the_register_never_sticks_at_zero(self):
        device = SN76477(RATE)
        self.assertEqual(device._next_noise_bit(), 1)  # all zero: forced 1
        bits = [device._next_noise_bit() for _ in range(1000)]
        self.assertIn(0, bits)
        self.assertIn(1, bits)

    def test_the_filter_follows_the_noise(self):
        device = SN76477(
            RATE, noise_clock_res=220 * K, noise_filter_res=10 * K,
            noise_filter_cap=0.01 * U,
        )  # fmt: skip
        filtered = steps(device, 0.2, "filtered_noise_bit")
        self.assertIn(0, filtered)
        self.assertIn(1, filtered)


class TestOneShotAndEnvelope(unittest.TestCase):
    def test_one_shot_time_from_its_measured_rate(self):
        r, c = 100 * K, 1 * U
        device = SN76477(
            RATE, one_shot_res=r, one_shot_cap=c, envelope=(1, 0), enable=1
        )
        device.enable_w(0)
        running = steps(device, 0.2, "one_shot_running")
        expected = 0.8024 * r * c + 0.002079  # about 82 ms
        self.assertAlmostEqual(sum(running) / CHIP_RATE, expected, delta=0.001)
        later = steps(device, 0.01, "one_shot_cap_voltage")
        self.assertLess(later[-1], chip.ONE_SHOT_CAP_VOLTAGE_MAX)  # discharging

    def test_attack_and_decay_with_the_one_shot(self):
        device = SN76477(
            RATE, one_shot_res=100 * K, one_shot_cap=0.1 * U, attack_res=10 * K,
            decay_res=100 * K, attack_decay_cap=1 * U, envelope=(1, 0), enable=1,
        )  # fmt: skip
        device.enable_w(0)
        rising_ad = steps(device, 0.01, "attack_decay_cap_voltage")
        # Attack: the full range in R C = 10 ms.
        self.assertAlmostEqual(rising_ad[-1], chip.AD_CAP_VOLTAGE_MAX, delta=0.05)
        falling = steps(device, 0.2, "attack_decay_cap_voltage")
        self.assertEqual(falling[-1], chip.AD_CAP_VOLTAGE_MIN)  # decayed

    def test_envelope_follows_the_vco(self):
        for envelope, expect in (((0, 0), "vco"), ((1, 1), "alternate")):
            with self.subTest(envelope=envelope):
                device = SN76477(
                    RATE, vco_res=100 * K, vco_cap=0.01 * U, vco_voltage=1.0,
                    attack_res=1 * K, decay_res=1 * K, attack_decay_cap=0.1 * U,
                    envelope=envelope,
                )  # fmt: skip
                charged = []
                for _ in range(2000):
                    device._step()
                    charged.append(device.attack_decay_cap_voltage > 4)
                self.assertIn(True, charged)
                self.assertIn(False, charged)

    def test_mixer_only_never_decays(self):
        device = SN76477(RATE, attack_res=0, envelope=(0, 1))  # no attack path
        device._step()
        self.assertEqual(device.attack_decay_cap_voltage, chip.AD_CAP_VOLTAGE_MAX)

    def test_without_a_decay_path_it_drops_at_once(self):
        # VCO low: the decay phase, without resistors or capacitor.
        device = SN76477(RATE, attack_res=0, decay_res=0, envelope=(0, 0))
        device.attack_decay_cap_voltage = 3.0
        device._step()
        self.assertEqual(device.attack_decay_cap_voltage, chip.AD_CAP_VOLTAGE_MIN)


class TestMixer(unittest.TestCase):
    def test_each_mode_selects_its_sources(self):
        expected = {
            (0, 0, 0): lambda v, s, n: v,
            (1, 0, 0): lambda v, s, n: s,
            (0, 1, 0): lambda v, s, n: n,
            (1, 1, 0): lambda v, s, n: v & n,
            (0, 0, 1): lambda v, s, n: s & n,
            (1, 0, 1): lambda v, s, n: v & s & n,
            (0, 1, 1): lambda v, s, n: v & s,
            (1, 1, 1): lambda v, s, n: 0,
        }
        for mixer, source in expected.items():
            with self.subTest(mixer=mixer):
                device = SN76477(
                    RATE, mixer=mixer, envelope=(0, 1), amplitude_res=47 * K,
                    feedback_res=47 * K, vco_res=100 * K, vco_cap=0.01 * U,
                    vco_voltage=1.0, slf_res=10 * K, slf_cap=0.1 * U,
                    noise_clock_res=220 * K, noise_filter_res=1 * K,
                    noise_filter_cap=0.001 * U, enable=0,
                )  # fmt: skip
                for _ in range(3000):
                    voltage = device._step()
                    on = source(
                        device.vco_out, device.slf_out, device.filtered_noise_bit
                    )
                    self.assertEqual(voltage > chip.OUT_CENTER_LEVEL_VOLTAGE, bool(on))

    def test_the_output_is_clipped(self):
        device = SN76477(
            RATE,
            amplitude_res=10 * K,
            feedback_res=100 * K,
            envelope=(0, 1),
            mixer=(1, 0, 0),
            enable=0,
        )
        # Without SLF components its capacitor holds; the flip-flop says
        # whether the output is high or low.
        device.slf_cap_voltage = 1.0
        device.slf_out = 1
        self.assertEqual(device._step(), chip.OUT_HIGH_CLIP_THRESHOLD)
        device.slf_out = 0
        self.assertEqual(device._step(), chip.OUT_LOW_CLIP_THRESHOLD)


class TestRates(unittest.TestCase):
    def test_limits_without_a_resistor_or_a_capacitor(self):
        self.assertEqual(chip._rc_rate(1, 0, 1, 1, 0), chip.VERY_SLOW)
        self.assertEqual(chip._rc_rate(1, 1, 0, 1, 0), chip.INSTANT)
        self.assertEqual(chip._rc_rate(1, 0, 0, 1, 0), 0.0)

    def test_one_shot_and_decay_limits(self):
        step = 1 / CHIP_RATE
        device = SN76477(RATE, one_shot_res=1 * K, decay_res=0, attack_decay_cap=1 * U)
        self.assertEqual(device.one_shot_discharging_step, chip.INSTANT * step)
        self.assertEqual(device.decay_discharging_step, chip.VERY_SLOW * step)
        device = SN76477(RATE, one_shot_res=0, attack_res=0)
        self.assertEqual(device.one_shot_discharging_step, 0.0)
        self.assertEqual(device.decay_discharging_step, 0.0)


class TestControls(unittest.TestCase):
    """What a board may change while the chip runs."""

    def test_amplitude_resistor(self):
        device = SN76477(RATE, amplitude_res=200 * K, feedback_res=33 * K)
        self.assertAlmostEqual(device.center_to_peak, 3.818 * 33 / 200 + 0.03)
        device.set_amplitude_res(50 * K)
        self.assertAlmostEqual(device.center_to_peak, 3.818 * 33 / 50 + 0.03)
        device.set_amplitude_res(0)
        self.assertEqual(device.center_to_peak, 0.0)

    def test_mixer_pin_b(self):
        device = SN76477(RATE, mixer=(1, 0, 0))
        device.set_mixer_b(1)
        self.assertEqual(device.mixer_mode, 3)
        device.set_mixer_b(0)
        self.assertEqual(device.mixer_mode, 1)

    def test_one_shot_held_from_outside(self):
        device = SN76477(
            RATE, one_shot_res=100 * K, one_shot_cap=1 * U, envelope=(1, 0), enable=1
        )
        device.set_one_shot_cap_voltage(0.0)
        device.enable_w(0)
        steps(device, 0.2, "one_shot_cap_voltage")
        self.assertEqual(device.one_shot_cap_voltage, 0.0)
        self.assertEqual(device.one_shot_running, 1)  # it never ends
        device.set_one_shot_cap_voltage(None)
        steps(device, 0.2, "one_shot_cap_voltage")
        self.assertEqual(device.one_shot_running, 0)


if __name__ == "__main__":
    unittest.main()
