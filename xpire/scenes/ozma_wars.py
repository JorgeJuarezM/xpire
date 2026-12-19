"""
Ozma Wars (SNK, 1979), on a Space Invaders board with 4 KB more ROM
(0x4000-0x4FFF) and two colour PROMs: see xpire.scenes.color_board.

The game builds an OUT instruction in RAM (0x2001) and calls it; the
ozmawars2 dump uses it with port 0, which the board does not decode.

The ozmawars3 dump (another revision) only has the six 1 KB chips that
differ (u32-u38); oz6-oz10 and oz12 of ozmawars2 complete it. Likewise the ozmawarsmr bootleg only has five
(77.1l-84.1b), completed with oz1-oz4 and oz9-oz11.

Its sound board (see xpire.devices.ozma_audio) is modelled from
recordings of a real one, and driven by ports 3, 4 and 5. The ozmawarsmr
bootleg has the Space Invaders sound board instead, as in MAME.
"""

import os
from typing import Optional

from xpire.devices.bus import Bus
from xpire.devices.device import Device
from xpire.devices.ozma_audio import OzmaWarsAudio
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.scenes.color_board import ColorBoardScene

SOUND_PORT_3 = 0x04  # also the shifter's data, as on Space Invaders
BOOTLEG = 3  # ozmawarsmr, in CHIP_SETS


class SoundTap(Device):
    """
    An output port that also goes to Ozma Wars' sound board: the speaker
    renders up to the write, the port's device gets it, then the board.
    """

    def __init__(self, scene, device: Device) -> None:
        super().__init__()
        self.scene = scene
        self.device = device

    def write(self, value: int, port: Optional[int] = None):
        self.scene.speaker.update()
        self.device.write(value, port)
        if self.scene.ozma_audio is not None:
            self.scene.ozma_audio.write(port, value)


class OzmaWarsScene(ColorBoardScene):
    CHIP_SETS = (
        (("mw01", "mw02", "mw03", "mw04"), ("mw05", "mw06")),  # ozmawars
        (  # ozmawars2: the same program in 1 KB chips (6 bytes differ), no PROMs
            ("oz1", "oz2", "oz3", "oz4", "oz5", "oz6", "oz7", "oz8"),
            ("oz9", "oz10", "oz11", "oz12"),
        ),
        (  # ozmawars3: its own chips (u..) completed with those of ozmawars2
            ("u36", "u35", "u34", "u33", "u32", "oz6", "oz7", "oz8"),
            ("oz9", "oz10", "u38", "oz12"),
        ),
        (  # ozmawarsmr: its own chips completed with those of ozmawars2
            ("oz1", "oz2", "oz3", "oz4", "77.1l", "78.1kj", "79.1h", "80.1g"),
            ("oz9", "oz10", "oz11", "84.1b"),
        ),
    )
    COLOR_PROMS = ("01.1", "02.2")

    def __init__(self):
        super().__init__()
        self.invaders_audio = self.speaker.sources[0]
        self.ozma_audio: Optional[OzmaWarsAudio] = None
        bus = self.cpu.bus
        for port, address, tap in (
            (SOUND_PORT_1, 0x13, Bus.Address.SOUND),
            (SOUND_PORT_3, 0x14, Bus.Address.SHIFTER),
            (SOUND_PORT_2, 0x15, Bus.Address.SOUND),
        ):
            bus.add_device(address, SoundTap(self, bus.devices[tap]))
            bus.write_mapping[port] = address

    def load_rom(self, program_path: str) -> None:
        """
        Load the game (see ColorBoardScene.load_rom) and its sound board:
        its own, or the Space Invaders one for the bootleg.
        """
        super().load_rom(program_path)
        directory = program_path if os.path.isdir(program_path) else ""
        bootleg = bool(directory) and (
            self._choose_chip_set(directory) == self.CHIP_SETS[BOOTLEG]
        )
        if bootleg:
            self.ozma_audio = None
            self.speaker.sources = [self.invaders_audio]
            return
        self.ozma_audio = OzmaWarsAudio(self.speaker.rate)
        self.speaker.sources = [self.ozma_audio]
