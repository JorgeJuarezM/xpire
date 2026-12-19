"""
The stream that plays the board's speaker on the computer's sound card.

The sound itself comes from the board's circuits, on the board's timeline
(xpire.devices.speaker, xpire.devices.invaders_audio).
"""

import sys
import threading

import pygame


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
    Make the scene's board sound: its speaker on the computer's sound card.
    Returns False if there is no sound card.
    """
    speaker = scene.speaker
    stream = AudioStream(speaker.rate)
    if not stream.enabled:
        return False
    speaker.output = stream
    return True
