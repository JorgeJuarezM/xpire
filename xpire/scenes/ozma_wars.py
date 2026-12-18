"""
Ozma Wars (SNK, 1979).

It runs on the Space Invaders board with 4 KB more ROM: 8 KB at
0x0000-0x1FFF, as Space Invaders, and 4 KB at 0x4000-0x4FFF. RAM stays at
0x2000-0x3FFF (video RAM from 0x2400). Only A15 is not decoded, so
0x8000-0xFFFF mirror 0x0000-0x7FFF.

The controls are those of Space Invaders. The game also reads input
port 0 (DIP switches on the board). Its sound hardware is different from
Space Invaders', so it is silent here, and it is drawn in black and white:
the colour PROMs of the board are not used.
"""

import os
from typing import Sequence, Tuple

from xpire.cpus.intel_8080 import Intel8080
from xpire.devices.bus import Bus
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.exceptions import RomNotFound, RomTooLarge
from xpire.scenes.space_invaders import SpaceInvadersScene

ADDRESS_MASK = 0x7FFF
LOWER_ROM_START = 0x0000
LOWER_ROM_SIZE = 0x2000
UPPER_ROM_START = 0x4000
UPPER_ROM_SIZE = 0x2000  # 0x4000-0x5FFF is ROM space; the game uses 4 KB
DIP_SWITCHES_PORT = 0x00
UNUSED_PORT = 0x00

# ROM chips of the known dumps, as named in MAME: the chips of the lower
# ROM (0x0000) and those of the upper ROM (0x4000), in address order.
CHIP_SETS: Tuple[Tuple[Sequence[str], Sequence[str]], ...] = (
    (("mw01", "mw02", "mw03", "mw04"), ("mw05", "mw06")),  # ozmawars
    (  # ozmawars2: the same program in 1 KB chips (6 bytes differ)
        ("oz1", "oz2", "oz3", "oz4", "oz5", "oz6", "oz7", "oz8"),
        ("oz9", "oz10", "oz11", "oz12"),
    ),
)


class OzmaWarsCPU(Intel8080):
    """Intel 8080 whose writes to both ROM areas are ignored."""

    def write_memory_byte(self, address, value) -> None:
        address = address & self.address_mask
        if address < LOWER_ROM_SIZE or (
            UPPER_ROM_START <= address < UPPER_ROM_START + UPPER_ROM_SIZE
        ):
            return
        self.memory[address] = value & 0xFF


class OzmaWarsScene(SpaceInvadersScene):
    CPU = OzmaWarsCPU

    def __init__(self):
        super().__init__()
        self.cpu.address_mask = ADDRESS_MASK
        bus = self.cpu.bus
        bus.read_mapping[DIP_SWITCHES_PORT] = Bus.Address.DUMMY_DEVICE
        # The game builds an OUT instruction in RAM (0x2001) and calls it; the
        # second dump also writes to port 0, which the board does not decode.
        bus.write_mapping[UNUSED_PORT] = Bus.Address.DUMMY_DEVICE
        # Not the Space Invaders sound board: silent.
        bus.write_mapping[SOUND_PORT_1] = Bus.Address.DUMMY_DEVICE
        bus.write_mapping[SOUND_PORT_2] = Bus.Address.DUMMY_DEVICE

    def load_rom(self, program_path: str) -> None:
        """
        Load the game from a directory with the ROM chips of a known dump
        (see CHIP_SETS), or from a single file: its first 8 KB go to
        0x0000 and the rest to 0x4000.

        Raises:
            RomNotFound: If the path does not exist or a chip is missing.
            RomTooLarge: If the ROM does not fit in the ROM areas.
        """
        if os.path.isdir(program_path):
            lower, upper = self._read_chips(program_path)
        else:
            try:
                with open(program_path, "rb") as f:
                    data = f.read()
            except FileNotFoundError as e:
                raise RomNotFound(program_path) from e
            lower, upper = data[:LOWER_ROM_SIZE], data[LOWER_ROM_SIZE:]

        size = len(lower) + len(upper)
        if len(lower) > LOWER_ROM_SIZE or len(upper) > UPPER_ROM_SIZE:
            raise RomTooLarge(program_path, size, LOWER_ROM_SIZE + UPPER_ROM_SIZE)

        memory = bytearray(0x10000)
        memory[LOWER_ROM_START : LOWER_ROM_START + len(lower)] = lower
        memory[UPPER_ROM_START : UPPER_ROM_START + len(upper)] = upper
        self.cpu.memory = memory

    @staticmethod
    def _read_chips(directory: str) -> Tuple[bytes, bytes]:
        for lower_chips, upper_chips in CHIP_SETS:
            if os.path.isfile(os.path.join(directory, lower_chips[0])):
                break
        else:
            names = " or ".join(chips[0][0] for chips in CHIP_SETS)
            raise RomNotFound(os.path.join(directory, names))

        def read(names: Sequence[str]) -> bytes:
            data = b""
            for name in names:
                path = os.path.join(directory, name)
                try:
                    with open(path, "rb") as f:
                        data += f.read()
                except FileNotFoundError as e:
                    raise RomNotFound(path) from e
            return data

        return read(lower_chips), read(upper_chips)
