"""
Sound for the boards: effects that imitate their circuits, and the stream
that plays the board's speaker through pygame.mixer.

The waveforms imitate the arcade's analog sound circuits (ported from the
author's `emu` project). They are generated at start-up with the standard
library, so no sample files or extra dependencies are needed. They stand in
for the circuits themselves until those are emulated: ``EffectVoices``
plays them as a source of the board's speaker (xpire.devices.speaker), so
they sound at the tick the program starts them.
"""

import math
import random
import sys
import threading
from typing import Callable, Dict, List

import pygame

from xpire.devices.sound import Sounds
from xpire.devices.speaker import SAMPLE_RATE

NOISE_SEED = 1978  # the noise is the same on every run

Wave = Callable[[float, float], float]  # (time, phase) -> sample


def _sweep(start: float, end: float, duration: float) -> Callable[[float], float]:
    """Frequency that goes linearly from start to end over duration."""
    return lambda t: start + (end - start) * t / duration


def synthesize(name: str, rate: int) -> List[float]:
    """Return the samples (-1.0..1.0) of a sound effect at the given rate."""
    noise = random.Random(NOISE_SEED).uniform

    def render(duration: float, frequency: Callable[[float], float], shape: Wave):
        samples, phase = [], 0.0
        for i in range(int(rate * duration)):
            t = i / rate
            samples.append(shape(t, phase))
            phase += frequency(t) / rate
        return samples

    def sine(phase: float) -> float:
        return math.sin(2 * math.pi * phase)

    def square(phase: float) -> float:
        return 1.0 if (phase % 1.0) < 0.5 else -1.0

    if name == Sounds.SHOT:
        # Laser: fast downward sweep.
        return render(
            0.22,
            _sweep(1500, 200, 0.22),
            lambda t, p: sine(p) * math.exp(-t * 8),
        )
    if name == Sounds.INVADER_DIE:
        # Short, crisp pop of noise and tone.
        return render(
            0.12,
            lambda t: 320,
            lambda t, p: (0.7 * noise(-1, 1) + 0.3 * sine(p)) * math.exp(-t * 25),
        )
    if name == Sounds.PLAYER_DIE:
        # Low rumble.
        return render(
            0.55,
            lambda t: 80,
            lambda t, p: (0.8 * noise(-1, 1) + 0.5 * sine(p)) * math.exp(-t * 4),
        )
    fleet = {
        Sounds.FLEET_1: 88.0,
        Sounds.FLEET_2: 78.0,
        Sounds.FLEET_3: 70.0,
        Sounds.FLEET_4: 62.0,
    }
    if name in fleet:
        # The fleet's march: four descending low tones.
        return render(
            0.08,
            lambda t: fleet[name],
            lambda t, p: square(p) * math.exp(-t * 20),
        )
    if name == Sounds.UFO:
        # Warble; 0.5 s holds whole cycles of carrier and vibrato, so it
        # loops without a click.
        return render(
            0.5,
            lambda t: 520 + 120 * math.sin(2 * math.pi * 8 * t),
            lambda t, p: 0.4 * sine(p),
        )
    if name == Sounds.UFO_HIT:
        return render(0.35, lambda t: 0, lambda t, p: noise(-1, 1) * math.exp(-t * 8))
    if name == Sounds.EXTENDED_PLAY:
        # Chime.
        return render(0.4, lambda t: 987.77, lambda t, p: sine(p) * math.exp(-t * 5))
    raise ValueError(f"Unknown sound: {name}")


class EffectVoices:
    """
    The sound board's player (see xpire.devices.sound.Player) and a source
    of its speaker: it mixes the effects that are sounding, from the
    position each one has reached.
    """

    def __init__(self, rate: int = SAMPLE_RATE) -> None:
        self.sounds: Dict[str, List[float]] = {
            name: synthesize(name, rate) for name in Sounds.ALL
        }
        # Each voice: [samples, position, looping].
        self.voices: List[list] = []

    def play(self, name: str) -> None:
        self.voices.append([self.sounds[name], 0, False])

    def set_looping(self, name: str, active: bool) -> None:
        samples = self.sounds[name]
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
    Make the scene's board sound: its effects on its speaker, and the
    speaker on the computer's sound card. Returns False if there is none.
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
