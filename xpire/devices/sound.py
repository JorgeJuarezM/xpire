"""
Space Invaders sound board: the latches of output ports 3 and 5.

The game drives its sound circuits through output ports 3 and 5: each bit
switches a circuit on or off while it holds its value (see
xpire.devices.invaders_audio for what each one does). The board keeps the
values last written, as its latches do, and the circuits read them.

A write changes the circuits at the moment the program makes it, on the
board's timeline: before the value changes, the speaker renders the sound
up to that tick (see xpire.devices.speaker).
"""

from typing import Optional

from xpire.devices.device import Device
from xpire.exceptions import InvalidWritePort

SOUND_PORT_1 = 0x03
SOUND_PORT_2 = 0x05


class SoundBoard(Device):
    def __init__(self, speaker=None):
        super().__init__()
        self.speaker = speaker  # a xpire.devices.speaker.Speaker
        self.port_1 = 0x00
        self.port_2 = 0x00

    def write(self, value: int, port: Optional[int] = None):
        if port not in (SOUND_PORT_1, SOUND_PORT_2):
            raise InvalidWritePort(port)
        if self.speaker is not None:
            self.speaker.update()  # the sound so far, before it changes
        if port == SOUND_PORT_1:
            self.port_1 = value
        else:
            self.port_2 = value
