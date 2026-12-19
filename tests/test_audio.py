"""
Tests for the procedural sound effects, their voices and the audio stream.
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


class TestEffectVoices(unittest.TestCase):
    def setUp(self):
        self.voices = audio.EffectVoices(rate=8000)
        self.shot = self.voices.sounds[Sounds.SHOT]
        self.ufo = self.voices.sounds[Sounds.UFO]

    def test_every_effect_is_ready(self):
        self.assertEqual(set(self.voices.sounds), set(Sounds.ALL))

    def test_silent_when_nothing_sounds(self):
        self.assertEqual(self.voices.render(100), [])

    def test_an_effect_plays_once_from_its_start(self):
        self.voices.play(Sounds.SHOT)
        self.assertEqual(self.voices.render(10), self.shot[:10])
        self.assertEqual(self.voices.render(10), self.shot[10:20])
        rest = self.voices.render(len(self.shot))
        self.assertEqual(rest[: len(self.shot) - 20], self.shot[20:])
        self.assertEqual(rest[len(self.shot) - 20 :], [0.0] * 20)
        self.assertEqual(self.voices.render(10), [])  # finished

    def test_effects_are_mixed(self):
        self.voices.play(Sounds.SHOT)
        self.voices.play(Sounds.SHOT)
        self.assertEqual(self.voices.render(5), [2 * s for s in self.shot[:5]])

    def test_a_looping_effect_wraps_until_stopped(self):
        self.voices.set_looping(Sounds.UFO, True)
        self.voices.render(len(self.ufo) - 3)
        self.assertEqual(self.voices.render(6), self.ufo[-3:] + self.ufo[:3])
        self.voices.set_looping(Sounds.UFO, False)
        self.assertEqual(self.voices.render(6), [])


class TestAudioStream(unittest.TestCase):
    RATE = 24000

    def make_stream(self, names=("Speakers",)):
        sdl_audio = unittest.mock.Mock(AUDIO_S16=0x8010)
        sdl_audio.get_audio_device_names.return_value = list(names)
        package = unittest.mock.Mock(audio=sdl_audio)
        modules = {"pygame._sdl2": package, "pygame._sdl2.audio": sdl_audio}
        with contextlib.ExitStack() as stack:
            stack.enter_context(unittest.mock.patch.dict("sys.modules", modules))
            stack.enter_context(unittest.mock.patch.object(pygame, "init"))
            stack.enter_context(unittest.mock.patch("sys.stderr"))
            stream = audio.AudioStream(self.RATE)
        self.sdl_audio = sdl_audio
        return stream

    def write(self, stream, seconds, start=0):
        samples = array.array("h", range(start, start + int(self.RATE * seconds)))
        stream.write(samples.tobytes())

    def fill(self, stream, samples):
        buffer = bytearray(2 * samples)
        stream._fill(stream.device, buffer)
        return list(array.array("h", bytes(buffer)))

    def test_opens_the_sound_card_at_the_speakers_rate(self):
        stream = self.make_stream()
        self.assertTrue(stream.enabled)
        kwargs = self.sdl_audio.AudioDevice.call_args.kwargs
        self.assertEqual(kwargs["devicename"], "Speakers")
        self.assertEqual(kwargs["frequency"], self.RATE)
        self.assertEqual(kwargs["audioformat"], self.sdl_audio.AUDIO_S16)
        self.assertEqual(kwargs["numchannels"], 1)
        self.assertEqual(kwargs["allowed_changes"], 0)  # SDL converts
        self.assertEqual(kwargs["callback"], stream._fill)

    def test_starts_playing_once_a_prebuffer_waits(self):
        stream = self.make_stream()
        self.write(stream, 0.02)
        stream.device.pause.assert_not_called()
        self.write(stream, 0.02)
        stream.device.pause.assert_called_once_with(0)
        self.write(stream, 0.02)
        stream.device.pause.assert_called_once_with(0)  # only once

    def test_the_sound_card_takes_the_samples_in_order(self):
        stream = self.make_stream()
        self.write(stream, 0.001)  # 24 samples: 0..23
        self.assertEqual(self.fill(stream, 10), list(range(10)))
        self.assertEqual(self.fill(stream, 10), list(range(10, 20)))
        self.assertEqual(stream.underruns, 0)

    def test_silence_when_the_samples_run_out(self):
        stream = self.make_stream()
        self.write(stream, 0.0002)  # 4 samples
        self.assertEqual(self.fill(stream, 6), [0, 1, 2, 3, 0, 0])
        self.assertEqual(stream.underruns, 1)

    def test_skips_ahead_when_it_falls_too_far_behind(self):
        stream = self.make_stream()
        self.write(stream, 0.2)  # more than MAX_LATENCY
        waiting = len(stream.pending) // 2
        self.assertEqual(waiting, int(stream.PREBUFFER * self.RATE))
        last = int(self.RATE * 0.2) - 1
        self.assertEqual(self.fill(stream, waiting)[-1], last)  # the newest kept

    def test_without_a_sound_card_it_is_disabled(self):
        stream = self.make_stream(names=())
        self.assertFalse(stream.enabled)
        stream.write(b"\x00\x00")  # ignored

    def test_without_sdl_audio_it_is_disabled(self):
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                unittest.mock.patch.dict("sys.modules", {"pygame._sdl2": None})
            )
            stack.enter_context(unittest.mock.patch("sys.stderr"))
            self.assertFalse(audio.AudioStream(self.RATE).enabled)


class TestAttachSound(unittest.TestCase):
    def setUp(self):
        from xpire.scenes.space_invaders import SpaceInvadersScene

        self.scene = SpaceInvadersScene()

    def test_the_effects_play_on_the_speaker_through_the_stream(self):
        with unittest.mock.patch.object(audio, "AudioStream") as stream:
            stream.return_value.enabled = True
            self.assertTrue(audio.attach_sound(self.scene))
        stream.assert_called_once_with(self.scene.speaker.rate)
        voices = self.scene.sound_board.player
        self.assertIsInstance(voices, audio.EffectVoices)
        self.assertEqual(self.scene.speaker.sources, [voices])
        self.assertIs(self.scene.speaker.output, stream.return_value)

    def test_without_a_sound_card_it_stays_silent(self):
        with unittest.mock.patch.object(audio, "AudioStream") as stream:
            stream.return_value.enabled = False
            self.assertFalse(audio.attach_sound(self.scene))
        self.assertIsNone(self.scene.sound_board.player)
        self.assertIsNone(self.scene.speaker.output)
