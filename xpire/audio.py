"""
Sound for the boards: the stream that plays the board's speaker on the
computer's sound card, and the saucer, still an imitation.

The board's effects come from its circuits (xpire.devices.invaders_audio),
except the flying saucer, made by an SN76477 chip that is not emulated yet:
until it is, ``EffectVoices`` plays a waveform that imitates it (ported
from the author's `emu` project), generated at start-up, as a source of the
board's speaker, so it sounds at the tick the program starts it.
"""

import math
import sys
import threading
from typing import Dict, List

import pygame

from xpire.devices.sound import Sounds
from xpire.devices.speaker import SAMPLE_RATE


def synthesize(name: str, rate: int) -> List[float]:
    """Return the samples (-1.0..1.0) of an imitated effect at the rate."""
    if name != Sounds.UFO:
        raise ValueError(f"Unknown sound: {name}")
    # Warble; 0.5 s holds whole cycles of carrier and vibrato, so it loops
    # without a click.
    samples, phase = [], 0.0
    for i in range(int(rate * 0.5)):
        t = i / rate
        samples.append(0.4 * math.sin(2 * math.pi * phase))
        phase += (520 + 120 * math.sin(2 * math.pi * 8 * t)) / rate
    return samples


class EffectVoices:
    """
    The sound board's player (see xpire.devices.sound.Player) and a source
    of its speaker: it plays the imitated effects, from the position each one
    has reached, and ignores the ones the circuits make.
    """

    VOLUME = 0.5  # as the SN76477's route to the speaker in MAME

    def __init__(self, rate: int = SAMPLE_RATE) -> None:
        self.sounds: Dict[str, List[float]] = {
            Sounds.UFO: [v * self.VOLUME for v in synthesize(Sounds.UFO, rate)]
        }
        # Each voice: [samples, position, looping].
        self.voices: List[list] = []

    def play(self, name: str) -> None:
        if name in self.sounds:
            self.voices.append([self.sounds[name], 0, False])

    def set_looping(self, name: str, active: bool) -> None:
        samples = self.sounds.get(name)
        if samples is None:
            return
        self.voices = [voice for voice in self.voices if voice[0] is not samples]
        if active:
            self.voices.append([samples, 0, True])

    def render(self, count: int) -> List[float]:
        if not self.voices:
            return []
        mix = [0.0] * count
        for voice in self.voices:
            samples, position, looping = voice
            done = 0
            while done < count:
                part = samples[position : position + count - done]
                for i, sample in enumerate(part, done):
                    mix[i] += sample
                done += len(part)
                position += len(part)
                if position < len(samples):
                    continue
                if not looping:
                    break
                position = 0
            voice[1] = position
        self.voices = [
            voice for voice in self.voices if voice[2] or voice[1] < len(voice[0])
        ]
        return mix


class AudioStream:
    """
    Plays the speaker's samples on the computer's sound card as one
    continuous stream (see xpire.devices.speaker.Output).

    The sound card asks for samples when it needs them (an SDL audio
    callback, on its own thread), so the stream has no gaps between frames.
    Each frame's samples wait in a buffer until it does. Playback starts
    once PREBUFFER seconds are waiting, so a late frame does not leave the
    sound card without samples; if more than MAX_LATENCY seconds pile up,
    the oldest are dropped, so the sound keeps up with the picture.

    If there is no sound card the stream stays disabled and silent.
    """

    PREBUFFER = 0.04
    MAX_LATENCY = 0.15
    CHUNK = 512  # samples the sound card asks for at a time

    def __init__(self, rate: int) -> None:
        self.enabled = False
        self.rate = rate
        self.bytes_per_second = 2 * rate
        self.pending = bytearray()
        self.lock = threading.Lock()
        self.started = False
        self.underruns = 0
        try:
            from pygame._sdl2 import audio as sdl_audio

            pygame.init()
            names = sdl_audio.get_audio_device_names(False)
            if not names:
                raise pygame.error("no sound card")
            # SDL converts to what the sound card takes; the samples stay
            # at the speaker's rate, 16-bit mono.
            self.device = sdl_audio.AudioDevice(
                devicename=names[0],
                iscapture=False,
                frequency=rate,
                audioformat=sdl_audio.AUDIO_S16,
                numchannels=1,
                chunksize=self.CHUNK,
                allowed_changes=0,
                callback=self._fill,
            )
        except (ImportError, pygame.error) as error:
            print(f"Sound disabled: {error}", file=sys.stderr)
            return
        self.enabled = True

    def write(self, pcm: bytes) -> None:
        if not self.enabled:
            return
        with self.lock:
            self.pending += pcm
            if len(self.pending) > self.MAX_LATENCY * self.bytes_per_second:
                keep = int(self.PREBUFFER * self.bytes_per_second) & ~1
                del self.pending[:-keep]  # too far behind: skip ahead
            ready = len(self.pending) >= self.PREBUFFER * self.bytes_per_second
        if ready and not self.started:
            self.started = True
            self.device.pause(0)

    def _fill(self, device, stream) -> None:
        """The sound card's callback: fill ``stream`` with the next samples."""
        size = len(stream)
        with self.lock:
            data = bytes(self.pending[:size])
            del self.pending[:size]
        if len(data) < size:
            self.underruns += 1
            data += bytes(size - len(data))  # silence until more arrive
        stream[:] = data


def attach_sound(scene) -> bool:
    """
    Make the scene's board sound: the imitated saucer on its speaker (its
    circuits already are), and the speaker on the computer's sound card.
    Returns False if there is no sound card.
    """
    speaker = scene.speaker
    stream = AudioStream(speaker.rate)
    if not stream.enabled:
        return False
    voices = EffectVoices(speaker.rate)
    scene.sound_board.player = voices
    speaker.sources.append(voices)
    speaker.output = stream
    return True
