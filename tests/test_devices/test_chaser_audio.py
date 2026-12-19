"""Space Chaser's sound board, driven by ports 3 and 5."""

import math
import unittest

from xpire.devices import chaser_audio as board
from xpire.devices.chaser_audio import SpaceChaserAudio
from xpire.devices.discrete import CRFilter, RCFilter

RATE = 24000
CHUNK = 400  # about a frame
SOUND_ON = 0x02  # port 5


def rms(samples):
    return math.sqrt(sum(v * v for v in samples) / len(samples))


def crossings(samples):
    mean = sum(samples) / len(samples)
    return sum(1 for a, b in zip(samples, samples[1:]) if a < mean <= b)


class Board:
    def __init__(self) -> None:
        self.audio = SpaceChaserAudio(RATE)
        self.audio.write_port_2(SOUND_ON)
        self.run(1.0)  # power up: the circuits settle

    def run(self, seconds, port_1=None):
        if port_1 is not None:
            self.audio.write_port_1(port_1)
        out = []
        for _ in range(int(seconds * RATE / CHUNK)):
            out += self.audio.render(CHUNK) or [0.0] * CHUNK
        return out

    def sn_enables(self, seconds, port_1):
        """When the SN76477 is enabled, sample by sample."""
        self.audio.write_port_1(port_1)
        out = []
        for _ in range(int(seconds * RATE)):
            self.audio.render(1)
            out.append(not self.audio.sn.enable)
        return out


def starts(enables):
    return [i for i, (a, b) in enumerate(zip(enables, enables[1:])) if not a and b]


class TestSounds(unittest.TestCase):
    def test_quiet_at_rest(self):
        audio = Board().audio
        self.assertEqual(audio.render(CHUNK), [])

    def test_the_amplifier_off_mutes_everything(self):
        b = Board()
        b.audio.write_port_2(0)
        self.assertEqual(b.run(0.2, 0x01 | 0x20), [0.0] * 4800)

    def test_dot_pitch(self):
        for port_1, expected in ((0x01, board.DOT_4V), (0x03, board.DOT_8V)):
            with self.subTest(port_1=port_1):
                sound = Board().run(1.0, port_1)
                self.assertAlmostEqual(crossings(sound), expected, delta=10)
                self.assertGreater(rms(sound), 0.05)

    def test_the_dot_dies_away(self):
        b = Board()
        b.run(0.2, 0x01)
        b.run(0.5, 0x00)
        self.assertEqual(b.audio.render(CHUNK), [])

    def test_music_is_a_bit_through_a_capacitor(self):
        b = Board()
        b.audio.write_port_2(SOUND_ON | 0x01)
        step = b.audio.render(CHUNK)
        self.assertAlmostEqual(step[0], 3.4 * board.VR1 * board.OUTPUT_GAIN, delta=0.01)
        self.assertLess(abs(step[-1]), abs(step[0]))  # 5.2 ms: it decays
        b.run(0.5)
        self.assertEqual(b.audio.render(CHUNK), [])

    def test_the_explosion_is_loud_noise_that_decays(self):
        b = Board()
        sound = b.run(0.5, 0x20)
        self.assertTrue(b.audio.sn.mixer_mode & 0x02)  # noise
        self.assertGreater(rms(sound[: RATE // 10]), 0.1)
        b.audio.write_port_1(0)
        self.assertFalse(b.audio.sn.mixer_mode & 0x02)
        self.assertEqual(b.audio.sn.amplitude_res, board.AMPLITUDE_RES)

    def test_an_effect_chirps(self):
        sound = Board().run(0.5, 1 << 2)
        self.assertGreater(rms(sound), 0.02)


class TestTheEffect555(unittest.TestCase):
    def period(self, effect):
        return (
            board.EFFECT_HIGH_FACTOR * board.EFFECT_RC[effect] + board.EFFECT_LOW_TIME
        )

    def test_each_effect_sets_its_rate(self):
        for effect in range(1, 8):
            with self.subTest(effect=effect):
                enables = Board().sn_enables(1.0, effect << 2)
                gaps = [b - a for a, b in zip(starts(enables), starts(enables)[1:])]
                self.assertAlmostEqual(
                    sum(gaps) / len(gaps) / RATE, self.period(effect), delta=0.001
                )
                low = sum(enables) / len(starts(enables)) / RATE
                self.assertAlmostEqual(low, board.EFFECT_LOW_TIME, delta=0.001)

    def test_the_first_chirp_waits_a_high_phase(self):
        enables = Board().sn_enables(0.2, 1 << 2)
        first = starts([False] + enables)[0]
        self.assertAlmostEqual(
            first / RATE, board.EFFECT_HIGH_FACTOR * board.EFFECT_RC[1], delta=0.001
        )

    def test_paused_in_its_high_phase_it_resumes_where_it_was(self):
        b = Board()
        high = board.EFFECT_HIGH_FACTOR * board.EFFECT_RC[4]
        b.sn_enables(high / 2, 4 << 2)
        self.assertEqual(b.sn_enables(0.5, 0), [False] * (RATE // 2))
        self.assertAlmostEqual(b.audio.time_remain, high / 2, delta=0.001)
        enables = b.sn_enables(0.1, 4 << 2)
        self.assertAlmostEqual(enables.index(True) / RATE, high / 2, delta=0.001)

    def test_paused_in_its_low_phase_it_ends_the_chirp(self):
        b = Board()
        high = board.EFFECT_HIGH_FACTOR * board.EFFECT_RC[1]
        b.sn_enables(high + 0.005, 1 << 2)
        self.assertTrue(b.audio.is_low)
        enables = b.sn_enables(0.1, 0)
        self.assertIn(True, enables[:10])
        self.assertNotIn(True, enables[RATE // 50 :])  # then it stops
        self.assertEqual(b.audio.timer_left, board.NEVER)

    def test_a_new_effect_in_the_high_phase_restarts_it(self):
        b = Board()
        b.sn_enables(0.01, 1 << 2)
        enables = b.sn_enables(0.2, 4 << 2)
        high = board.EFFECT_HIGH_FACTOR * board.EFFECT_RC[4]
        self.assertAlmostEqual(enables.index(True) / RATE, high, delta=0.001)

    def test_while_off_the_one_shot_is_held_at_zero(self):
        b = Board()
        self.assertTrue(b.audio.sn.one_shot_external)
        self.assertEqual(b.audio.sn.one_shot_cap_voltage, 0.0)
        b.audio.write_port_1(0x20)
        self.assertFalse(b.audio.sn.one_shot_external)


class TestPath(unittest.TestCase):
    def test_rests_once_settled_and_wakes_on_a_new_input(self):
        path = board.Path(RCFilter(RATE, 1 * board.K, 1 * board.U))
        path.render(CHUNK, 1.0)
        self.assertEqual(path.render(CHUNK, 1.0), 1.0)
        out = path.render(CHUNK, 2.0)
        self.assertIsInstance(out, list)
        self.assertIsInstance(path.render(1, [0.0]), list)  # a signal

    def test_a_single_sample_does_not_settle_it(self):
        path = board.Path(CRFilter(RATE, 100 * board.K, 1 * board.U))
        first = path.render(1, 2.0)
        self.assertIsInstance(path.render(1, 2.0), list)  # still decaying
        self.assertAlmostEqual(first[0], 2.0)


if __name__ == "__main__":
    unittest.main()
