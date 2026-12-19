"""The Space Invaders sound circuits, driven by ports 3 and 5."""

import math
import unittest
import unittest.mock
from types import SimpleNamespace

from xpire.devices.invaders_audio import InvadersAudio

RATE = 24000
AMP = 0x20
CHUNK = 400  # about a frame


class Board:
    def __init__(self) -> None:
        self.ports = SimpleNamespace(port_1=AMP, port_2=0)
        self.audio = InvadersAudio(self.ports, RATE)
        self.run(1.0)  # power up: the circuits settle

    def run(self, seconds, port_1=AMP, port_2=0):
        """Render ``seconds`` with the ports at these values."""
        self.ports.port_1, self.ports.port_2 = port_1, port_2
        out = []
        for _ in range(int(seconds * RATE / CHUNK)):
            samples = self.audio.render(CHUNK)
            out += samples or [0.0] * CHUNK
        return out


def rms(samples):
    return math.sqrt(sum(v * v for v in samples) / len(samples))


class TestEffects(unittest.TestCase):
    def setUp(self):
        self.board = Board()

    def test_silent_at_rest(self):
        self.assertEqual(self.board.run(0.5), [0.0] * (RATE // 2))

    def test_each_bit_sounds_its_effect_until_it_dies_away(self):
        effects = {
            "missile": (AMP | 0x02, 0, 0.3),
            "explosion": (AMP | 0x04, 0, 0.3),
            "invader hit": (AMP | 0x08, 0, 0.3),
            "bonus base": (AMP | 0x10, 0, 0.5),
            "fleet": (AMP, 0x01, 0.1),
            "saucer hit": (AMP, 0x10, 0.3),
            "saucer": (AMP | 0x01, 0, 0.3),
        }
        for name, (port_1, port_2, seconds) in effects.items():
            with self.subTest(effect=name):
                board = Board()
                sound = board.run(seconds, port_1, port_2)
                self.assertGreater(rms(sound), 0.005)
                board.run(3.0)  # off: it dies away
                self.assertEqual(board.run(0.1), [0.0] * 2400)

    def test_the_amplifier_off_mutes_everything(self):
        self.assertEqual(self.board.run(0.3, 0x01 | 0x02 | 0x04, 0x01), [0.0] * 7200)

    def test_the_saucer_is_the_sn76477_at_half_volume(self):
        # The chip's high and low levels (amplitude 56k, feedback 10k),
        # routed at 0.5 as in MAME; the circuits rest meanwhile.
        sound = Board().run(0.2, AMP | 0x01)
        peak = 3.818 * 10 / 56 + 0.03
        span = 2.57 - 0.715
        high = (2.57 + peak * 1.00 - 0.715) / span - 1
        low = (2.57 - peak * 0.85 - 0.715) / span - 1
        # Within a 16-bit step: the discrete mixer adds its tiny residue.
        self.assertAlmostEqual(max(sound), 0.5 * high, places=5)
        self.assertAlmostEqual(min(sound), 0.5 * low, places=5)

    def test_the_saucer_sweeps_about_seven_times_a_second(self):
        sound = Board().run(1.0, AMP | 0x01)
        windows = [sound[n : n + 240] for n in range(0, RATE, 240)]
        crossings = [sum(1 for a, b in zip(w, w[1:]) if a < 0 <= b) for w in windows]
        # Fast and slow in turn: count the slow stretches.
        slow = [c <= sorted(crossings)[len(crossings) // 4] for c in crossings]
        stretches = sum(1 for a, b in zip(slow, slow[1:]) if not a and b)
        self.assertIn(stretches, range(6, 9))

    def test_fleet_notes_follow_the_555_formula(self):
        # F3: R1 chosen by the bits, R2 = 75k, C = 0.1 uF, charging towards
        # 4.4 V between 5/3 and 10/3 V.
        for bit, r1 in ((0x01, 40e3), (0x02, 68e3), (0x04, 82e3), (0x08, 100e3)):
            with self.subTest(bit=bit):
                sound = Board().run(1.0, AMP, bit)[RATE // 4 :]
                t_high = (r1 + 75e3) * 0.1e-6 * math.log((4.4 - 5 / 3) / (4.4 - 10 / 3))
                expected = 1 / (t_high + 75e3 * 0.1e-6 * math.log(2))
                mean = sum(sound) / len(sound)
                edges = [
                    n for n in range(1, len(sound)) if sound[n - 1] < mean <= sound[n]
                ]
                measured = RATE * (len(edges) - 1) / (edges[-1] - edges[0])
                self.assertAlmostEqual(measured, expected, delta=0.5)

    def test_the_march_is_louder_than_the_shot(self):
        # As on the board, and in MAME: the fleet goes into the mixer
        # through 10.2k, the missile through 150k and a 1 nF capacitor.
        fleet = rms(Board().run(0.1, AMP, 0x01))
        missile = rms(Board().run(0.3, AMP | 0x02))
        self.assertGreater(fleet, 5 * missile)


class TestWork(unittest.TestCase):
    def setUp(self):
        self.board = Board()
        self.audio = self.board.audio

    def test_nothing_is_computed_while_quiet(self):
        with unittest.mock.patch.object(self.audio.mixer, "render") as mixer:
            self.assertEqual(self.audio.render(CHUNK), [])
        mixer.assert_not_called()

    def test_only_the_effects_that_sound_are_computed(self):
        self.board.run(0.1, AMP, 0x01)
        self.assertIsNone(self.audio.fleet.resting)
        self.assertIsNotNone(self.audio.missile.resting)
        self.assertIsNotNone(self.audio.saucer_hit.resting)

    def test_the_noise_runs_only_for_the_missile_and_the_explosion(self):
        with unittest.mock.patch.object(
            self.audio.noise, "render", wraps=self.audio.noise.render
        ) as noise:
            self.board.run(0.1, AMP, 0x01)
            noise.assert_not_called()
            self.board.run(0.1, AMP | 0x04)
            noise.assert_called()

    def test_an_effect_wakes_from_rest(self):
        self.assertIsNotNone(self.audio.explosion.resting)
        self.board.run(0.02, AMP | 0x04)
        self.assertIsNone(self.audio.explosion.resting)


class TestTheBoard(unittest.TestCase):
    def test_the_scene_feeds_its_ports_to_the_circuits(self):
        from xpire.scenes.space_invaders import SpaceInvadersScene

        scene = SpaceInvadersScene()
        audio = next(
            source
            for source in scene.speaker.sources
            if isinstance(source, InvadersAudio)
        )
        self.assertIs(audio.sound_board, scene.sound_board)
        self.assertEqual(audio.noise.dt, 1 / scene.speaker.rate)


if __name__ == "__main__":
    unittest.main()
