"""
Tests for the procedural sound effects and the sound player.
"""

import array
import contextlib
import os
import unittest
import unittest.mock

# This module is the first to import pygame; hide its banner as the CLI does.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from xpire import audio  # noqa: E402
from xpire.devices.sound import Sounds  # noqa: E402


class TestSynthesize(unittest.TestCase):

    def test_every_sound_is_generated_within_range(self):
        for name in Sounds.ALL:
            with self.subTest(sound=name):
                samples = audio.synthesize(name, 8000)
                self.assertGreater(len(samples), 0)
                self.assertTrue(all(-1.5 <= s <= 1.5 for s in samples))
                self.assertGreater(max(abs(s) for s in samples), 0.1)

    def test_duration_follows_the_sample_rate(self):
        self.assertEqual(len(audio.synthesize(Sounds.SHOT, 10000)), 2200)
        self.assertEqual(len(audio.synthesize(Sounds.FLEET_1, 10000)), 800)

    def test_noise_is_the_same_on_every_run(self):
        self.assertEqual(
            audio.synthesize(Sounds.UFO_HIT, 8000),
            audio.synthesize(Sounds.UFO_HIT, 8000),
        )

    def test_ufo_loop_ends_near_where_it_starts(self):
        samples = audio.synthesize(Sounds.UFO, 22050)
        self.assertAlmostEqual(samples[0], 0.0, places=6)
        self.assertLess(abs(samples[-1] - samples[0]), 0.1)

    def test_unknown_sound(self):
        with self.assertRaises(ValueError):
            audio.synthesize("nope", 8000)

    def test_to_pcm16_clips_scales_and_repeats_channels(self):
        pcm = array.array("h", audio.to_pcm16([2.0, -2.0, 0.5], channels=2, volume=1))
        self.assertEqual(list(pcm), [32767, 32767, -32767, -32767, 16383, 16383])


class TestSoundPlayer(unittest.TestCase):

    def make_player(self, init=(22050, -16, 1)):
        with contextlib.ExitStack() as stack:
            patch = stack.enter_context
            patch(
                unittest.mock.patch.object(
                    pygame.mixer, "get_init", side_effect=[None, init]
                )
            )
            mixer_init = patch(unittest.mock.patch.object(pygame.mixer, "init"))
            sound = patch(unittest.mock.patch.object(pygame.mixer, "Sound"))
            sound.side_effect = lambda **kwargs: unittest.mock.Mock()
            player = audio.SoundPlayer()
        return player, mixer_init, sound

    def test_initializes_the_mixer_and_builds_every_sound(self):
        player, mixer_init, sound = self.make_player()

        self.assertTrue(player.enabled)
        mixer_init.assert_called_once_with(
            frequency=audio.SAMPLE_RATE, size=-16, channels=1
        )
        self.assertEqual(set(player.sounds), set(Sounds.ALL))
        self.assertEqual(sound.call_count, len(Sounds.ALL))

    def test_stereo_mixer_gets_stereo_samples(self):
        mono, _, mono_sound = self.make_player((22050, -16, 1))
        stereo, _, stereo_sound = self.make_player((22050, -16, 2))

        mono_bytes = mono_sound.call_args_list[0].kwargs["buffer"]
        stereo_bytes = stereo_sound.call_args_list[0].kwargs["buffer"]
        self.assertEqual(len(stereo_bytes), 2 * len(mono_bytes))

    def test_no_audio_device_disables_the_player(self):
        with contextlib.ExitStack() as stack:
            patch = stack.enter_context
            patch(
                unittest.mock.patch.object(pygame.mixer, "get_init", return_value=None)
            )
            patch(
                unittest.mock.patch.object(
                    pygame.mixer, "init", side_effect=pygame.error("no device")
                )
            )
            patch(unittest.mock.patch("sys.stderr"))
            player = audio.SoundPlayer()

        self.assertFalse(player.enabled)
        player.play(Sounds.SHOT)
        player.set_looping(Sounds.UFO, True)

    def test_unsupported_sample_size_disables_the_player(self):
        with unittest.mock.patch("sys.stderr"):
            player, _, sound = self.make_player((22050, 32, 2))

        self.assertFalse(player.enabled)
        sound.assert_not_called()

    def test_play_and_loop(self):
        player, _, _ = self.make_player()
        ufo = player.sounds[Sounds.UFO]
        channel = ufo.play.return_value

        player.play(Sounds.SHOT)
        player.sounds[Sounds.SHOT].play.assert_called_once_with()

        player.set_looping(Sounds.UFO, True)
        ufo.play.assert_called_once_with(loops=-1)
        player.set_looping(Sounds.UFO, False)
        channel.stop.assert_called_once()
        self.assertNotIn(Sounds.UFO, player.loops)
