"""Ozma Wars' sound board, modelled from recordings of a real one."""

import math
import unittest

from xpire.devices import ozma_audio as oa
from xpire.devices.ozma_audio import (
    Channel,
    Curve,
    OutputStage,
    OzmaWarsAudio,
    Segment,
    Sound,
    Voice,
)

RATE = 24000
FAST = 44100
MS = 1e-3


def rising_edges(samples):
    return [i for i, (a, b) in enumerate(zip(samples, samples[1:])) if a < 0 <= b]


def rms(samples):
    return math.sqrt(sum(v * v for v in samples) / len(samples))


class TestCurves(unittest.TestCase):
    def test_straight_segment(self):
        segment = Segment(1.0, 2.0, 4.0)
        self.assertAlmostEqual(segment.at(0.5), 3.0)

    def test_rc_segment_slows_down(self):
        segment = Segment(1.0, 0.0, 1.0, 0.25)
        self.assertAlmostEqual(segment.at(0.0), 0.0)
        self.assertAlmostEqual(segment.at(1.0), 1.0)
        self.assertGreater(segment.at(0.25), 0.6)  # most of the way early

    def test_negative_tau_accelerates(self):
        segment = Segment(1.0, 0.0, 1.0, -0.25)
        self.assertLess(segment.at(0.75), 0.4)

    def test_a_curve_holds_its_end_or_loops(self):
        segments = [Segment(1.0, 0.0, 1.0), Segment(1.0, 1.0, 3.0)]
        self.assertAlmostEqual(Curve(segments).at(1.5), 2.0)
        self.assertAlmostEqual(Curve(segments).at(5.0), 3.0)
        self.assertAlmostEqual(Curve(segments, loop=True).at(2.5), 0.5)
        self.assertAlmostEqual(Curve(segments, offset=1.5).at(0.0), 2.0)

    def test_waveform_helpers(self):
        self.assertAlmostEqual(oa._high_part(0.2, 0.4, 0.3), 0.5)
        self.assertAlmostEqual(oa._high_part(0.9, 1.1, 0.05), 0.25)  # wraps
        self.assertAlmostEqual(oa._ramp(0.15, 0.3), 0.0)
        self.assertAlmostEqual(oa._ramp(0.65, 0.3), 0.0)
        self.assertAlmostEqual(oa._triangle(0.25), 0.0)
        self.assertAlmostEqual(oa._triangle(0.5), 1.0)


class TestVoice(unittest.TestCase):
    def test_a_pulse_of_its_period_and_duty(self):
        sound = Sound(None, oa.FULL, oa.constant(2 * MS), duty=0.25)
        out = Voice(sound, FAST).render(FAST)
        self.assertAlmostEqual(len(rising_edges(out)), 500, delta=1)
        self.assertAlmostEqual(sum(v > 0 for v in out) / len(out), 0.25, delta=0.01)

    def test_it_ends_after_its_duration(self):
        voice = Voice(Sound(0.01, oa.FULL, oa.constant(1 * MS)), FAST)
        out = voice.render(1000)
        self.assertTrue(voice.done)
        self.assertEqual(out[500:], [0.0] * 500)

    def test_a_triangle(self):
        sound = Sound(None, oa.FULL, oa.constant(10 * MS), duty=0.3, triangle=True)
        out = Voice(sound, FAST).render(441)
        peak = out.index(max(out))
        self.assertAlmostEqual(peak / 441, 0.3, delta=0.01)

    def test_the_gate_is_a_555_with_a_longer_first_cycle(self):
        sound = Sound(None, oa.FULL, oa.constant(1 * MS), gate=(0.1, 0.03, 0.16))
        out = Voice(sound, FAST).render(int(0.5 * FAST))
        silent = [i / FAST for i in range(1, len(out)) if out[i] == 0 != out[i - 1]]
        self.assertAlmostEqual(silent[0], 0.16, delta=0.002)
        self.assertAlmostEqual(silent[1] - silent[0], 0.13, delta=0.002)

    def test_vibrato_and_jitter_move_the_pitch(self):
        steady = Sound(None, oa.FULL, oa.constant(1 * MS))
        for wobbly in (
            steady._replace(vibrato=(0.1, 5.0)),
            steady._replace(jitter=0.3, noise_clock=10000, noise_tau=0.1 * MS),
        ):
            out = Voice(wobbly, FAST).render(FAST)
            gaps = [b - a for a, b in zip(rising_edges(out), rising_edges(out)[1:])]
            self.assertGreater(max(gaps) - min(gaps), 4)

    def test_noise_through_its_filter(self):
        sound = Sound(
            None, oa.FULL, tone=0.0, noise=1.0, noise_clock=8000, noise_tau=0.5 * MS
        )
        out = Voice(sound, FAST).render(FAST)
        self.assertGreater(rms(out), 0.2)
        self.assertLess(max(map(abs, out)), 1.0)

    def test_the_output_stage_removes_the_dc(self):
        out = OutputStage(FAST).render([1.0] * 2000)
        self.assertAlmostEqual(out[-1], 0.0, places=3)


class TestSounds(unittest.TestCase):
    """Each sound keeps what was measured from its recording."""

    def frequency(self, n, seconds=0.1):
        out = Channel(oa.SOUNDS[n], FAST).render(int(seconds * FAST))
        return len(rising_edges(out)) / seconds

    def test_docking_tones(self):
        for n, period in ((2, 1.5357), (3, 1.77), (4, 1.87), (5, 2.04)):
            with self.subTest(sound=n):
                self.assertAlmostEqual(self.frequency(n), 1000 / period, delta=12)

    def test_the_stages_loop_their_sweep(self):
        for n in (10, 11, 12, 13, 14):
            with self.subTest(sound=n):
                sound = oa.SOUNDS[n]
                self.assertIsNone(sound.duration)
                self.assertTrue(sound.period.loop)

    def test_levels_as_recorded(self):
        for n, sound in enumerate(oa.SOUNDS):
            with self.subTest(sound=n):
                self.assertEqual(sound.gain, oa.LEVELS[n])

    def test_it_runs_at_least_at_the_recordings_rate(self):
        # The shot's coupling is shorter than a sample at 24 kHz: there it
        # runs at 48 kHz, then each pair of samples is averaged.
        shot = oa.SOUNDS[0]
        slow = Channel(shot, RATE)
        self.assertEqual(slow.oversample, 2)
        fast = Channel(shot, 2 * RATE).render(800)
        averaged = [(a + b) / 2 for a, b in zip(fast[::2], fast[1::2])]
        for x, y in zip(slow.render(400), averaged):
            self.assertAlmostEqual(x, y)
        self.assertEqual(Channel(shot, FAST).oversample, 1)


class TestTheBoard(unittest.TestCase):
    def setUp(self):
        self.audio = OzmaWarsAudio(RATE)

    def playing(self):
        return [
            None if c is None else oa.SOUNDS.index(c.voice.sound)
            for c in self.audio.channels
        ]

    def test_silent_until_a_sound_starts(self):
        self.assertEqual(self.audio.render(400), [])

    def test_port_3_rising_edges_with_the_sound_on(self):
        self.audio.write(3, 0x02)  # sound off: nothing
        self.assertEqual(self.playing(), [None] * 5)
        self.audio.write(3, 0x20)
        self.audio.write(3, 0x20 | 0x1F)
        self.assertEqual(self.playing(), [0, 1, 8, None, 6])  # refuel last
        self.audio.write(3, 0x20 | 0x1F)  # no new edge
        self.audio.write(3, 0x00)  # sound off: channel 4 stops
        self.assertEqual(self.playing(), [0, 1, 8, None, None])

    def test_port_4_values(self):
        self.audio.write(4, 0x15)  # sound off: nothing
        self.assertEqual(self.playing()[4], None)
        self.audio.write(3, 0x20)
        for value, channel, sound in (
            (0x01, 4, 13),
            (0x15, 4, 10),
            (0x17, 3, 9),
            (0x1F, 4, 14),
        ):
            self.audio.write(4, value)
            self.assertEqual(self.playing()[channel], sound)
        self.audio.write(4, 0x35)  # not a sound
        self.assertEqual(self.playing()[4], 14)
        self.audio.write(4, 0x00)
        self.assertEqual(self.playing()[4], None)

    def test_port_5_rising_edges(self):
        self.audio.write(3, 0x20)
        for bit, sound in ((0x01, 2), (0x02, 3), (0x04, 4), (0x08, 5), (0x10, 7)):
            self.audio.write(5, bit)
            self.assertEqual(self.playing()[4], sound)
        self.audio.write(3, 0x00)
        self.audio.write(5, 0x01)  # sound off
        self.assertEqual(self.playing()[4], None)

    def test_channels_mix_and_free_when_done(self):
        self.audio.write(3, 0x20 | 0x02)  # a shot
        self.audio.write(5, 0x01)  # docking
        out = self.audio.render(400)
        self.assertGreater(rms(out), 0.1)
        self.audio.render(RATE)  # both end
        self.assertEqual(self.playing(), [None] * 5)
        self.assertEqual(self.audio.render(400), [])


if __name__ == "__main__":
    unittest.main()
