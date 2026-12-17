"""
Procedural sound effects for Space Invaders.

The waveforms imitate the arcade's analog sound circuits (ported from the
author's `emu` project). They are generated at start-up with the standard
library, so no sample files or extra dependencies are needed.
"""

import array
import math
import random
import sys
from typing import Callable, Dict, List, Optional

import pygame

from xpire.devices.sound import Sounds

SAMPLE_RATE = 22050
VOLUME = 0.5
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


def to_pcm16(samples: List[float], channels: int, volume: float = VOLUME) -> bytes:
    """Convert samples to signed 16-bit PCM, repeated for each channel."""
    pcm = array.array("h")
    for sample in samples:
        value = int(max(-1.0, min(1.0, sample * volume)) * 32767)
        pcm.extend([value] * channels)
    if sys.byteorder == "big":  # pragma: no cover
        pcm.byteswap()
    return pcm.tobytes()


class SoundPlayer:
    """
    Plays the effects requested by the sound board through pygame.mixer.

    If there is no audio device the player stays disabled and silent.
    """

    def __init__(self):
        self.enabled = False
        self.sounds: Dict[str, pygame.mixer.Sound] = {}
        self.loops: Dict[str, pygame.mixer.Channel] = {}
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1)
            rate, size, channels = pygame.mixer.get_init()
        except pygame.error as error:
            print(f"Sound disabled: {error}", file=sys.stderr)
            return
        if size != -16:
            print(f"Sound disabled: unsupported sample size {size}", file=sys.stderr)
            return

        for name in Sounds.ALL:
            pcm = to_pcm16(synthesize(name, rate), channels)
            self.sounds[name] = pygame.mixer.Sound(buffer=pcm)
        self.enabled = True

    def play(self, name: str) -> None:
        if self.enabled:
            self.sounds[name].play()

    def set_looping(self, name: str, active: bool) -> None:
        if not self.enabled:
            return
        channel: Optional[pygame.mixer.Channel] = self.loops.pop(name, None)
        if channel is not None:
            channel.stop()
        if active:
            self.loops[name] = self.sounds[name].play(loops=-1)
