"""
Tests for the audio stream.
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

    def test_the_speaker_plays_through_the_stream(self):
        with unittest.mock.patch.object(audio, "AudioStream") as stream:
            stream.return_value.enabled = True
            self.assertTrue(audio.attach_sound(self.scene))
        stream.assert_called_once_with(self.scene.speaker.rate)
        self.assertIs(self.scene.speaker.output, stream.return_value)

    def test_without_a_sound_card_it_stays_silent(self):
        with unittest.mock.patch.object(audio, "AudioStream") as stream:
            stream.return_value.enabled = False
            self.assertFalse(audio.attach_sound(self.scene))
        self.assertIsNone(self.scene.speaker.output)
