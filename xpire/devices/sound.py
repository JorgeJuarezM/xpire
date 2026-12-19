"""
Space Invaders sound board.

The game drives its sound circuits through output ports 3 and 5. Each bit
starts one effect when it goes from 0 to 1 (rising edge); the UFO sound
plays for as long as its bit stays set. Bit 5 of port 3 enables the
amplifier: while it is clear (for example in attract mode) nothing sounds.

The board only decides which effect to start or stop; a player (see
xpire.audio.EffectVoices) makes the sound. Without a player it is silent.

The effects start at the moment the program writes to the port, on the
board's timeline: before anything changes, the speaker renders the sound up
to that tick (see xpire.devices.speaker).
"""

from typing import Optional, Protocol

from xpire.devices.device import Device
from xpire.exceptions import InvalidWritePort

SOUND_PORT_1 = 0x03
SOUND_PORT_2 = 0x05


class Sounds:
    UFO = "ufo"
    SHOT = "shot"
    PLAYER_DIE = "player_die"
    INVADER_DIE = "invader_die"
    EXTENDED_PLAY = "extended_play"
    FLEET_1 = "fleet1"
    FLEET_2 = "fleet2"
    FLEET_3 = "fleet3"
    FLEET_4 = "fleet4"
    UFO_HIT = "ufo_hit"

    ALL = (
        UFO,
        SHOT,
        PLAYER_DIE,
        INVADER_DIE,
        EXTENDED_PLAY,
        FLEET_1,
        FLEET_2,
        FLEET_3,
        FLEET_4,
        UFO_HIT,
    )


UFO_BIT = 0x01
AMP_ENABLE_BIT = 0x20

# One-shot effects started by a rising edge, per port.
PORT_1_EFFECTS = {
    0x02: Sounds.SHOT,
    0x04: Sounds.PLAYER_DIE,
    0x08: Sounds.INVADER_DIE,
    0x10: Sounds.EXTENDED_PLAY,
}
PORT_2_EFFECTS = {
    0x01: Sounds.FLEET_1,
    0x02: Sounds.FLEET_2,
    0x04: Sounds.FLEET_3,
    0x08: Sounds.FLEET_4,
    0x10: Sounds.UFO_HIT,
}


class Player(Protocol):
    def play(self, name: str) -> None:
        """Play a one-shot effect."""

    def set_looping(self, name: str, active: bool) -> None:
        """Start or stop a looping effect."""


class SoundBoard(Device):
    def __init__(self, player: Optional[Player] = None, speaker=None):
        super().__init__()
        self.player = player
        self.speaker = speaker  # a xpire.devices.speaker.Speaker
        self.port_1 = 0x00
        self.port_2 = 0x00
        self.ufo_playing = False

    @property
    def amp_enabled(self) -> bool:
        return bool(self.port_1 & AMP_ENABLE_BIT)

    def write(self, value: int, port: Optional[int] = None):
        if self.speaker is not None:
            self.speaker.update()  # the sound so far, before it changes
        if port == SOUND_PORT_1:
            rising = value & ~self.port_1
            self.port_1 = value
            self._play(rising, PORT_1_EFFECTS)
            self._update_ufo()
        elif port == SOUND_PORT_2:
            rising = value & ~self.port_2
            self.port_2 = value
            self._play(rising, PORT_2_EFFECTS)
        else:
            raise InvalidWritePort(port)

    def _play(self, rising: int, effects: dict) -> None:
        if self.player is None or not self.amp_enabled:
            return
        for bit, name in effects.items():
            if rising & bit:
                self.player.play(name)

    def _update_ufo(self) -> None:
        playing = self.amp_enabled and bool(self.port_1 & UFO_BIT)
        if playing != self.ufo_playing:
            self.ufo_playing = playing
            if self.player is not None:
                self.player.set_looping(Sounds.UFO, playing)
