import os
import tempfile
import unittest

from xpire.devices.bus import Bus
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.exceptions import RomIsADirectory, RomNotFound, RomTooLarge
from xpire.scenes.ozma_wars import (
    CHIP_SETS,
    DIP_SWITCHES_PORT,
    UNUSED_PORT,
    OzmaWarsCPU,
    OzmaWarsScene,
)
from xpire.scenes.space_invaders import SpaceInvadersScene


def write(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)


class TestOzmaWarsScene(unittest.TestCase):
    def setUp(self):
        self.scene = OzmaWarsScene()
        self.cpu = self.scene.cpu
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def path(self, name: str) -> str:
        return os.path.join(self.directory.name, name)

    def write_chips(self, chips, size: int) -> None:
        """Each chip is filled with its index (1, 2, ...) to check the order."""
        for index, name in enumerate(chips, start=1):
            write(self.path(name), bytes([index]) * size)

    def test_uses_the_ozma_wars_cpu(self):
        self.assertIsInstance(self.cpu, OzmaWarsCPU)
        self.assertIsInstance(SpaceInvadersScene().cpu, SpaceInvadersScene.CPU)
        self.assertNotIsInstance(SpaceInvadersScene().cpu, OzmaWarsCPU)

    def test_writes_to_both_rom_areas_are_ignored(self):
        self.cpu.memory = bytearray(0x10000)
        for address in (0x0000, 0x1FFF, 0x4000, 0x5FFF, 0x8000, 0xC000):
            self.cpu.write_memory_byte(address, 0xAA)
        self.assertEqual(self.cpu.memory, bytearray(0x10000))

    def test_writes_to_ram(self):
        self.cpu.memory = bytearray(0x10000)
        self.cpu.write_memory_byte(0x2400, 0x1AA)  # masked to a byte
        self.cpu.write_memory_byte(0xBFFF, 0x55)  # A15 is not decoded
        self.assertEqual(self.cpu.memory[0x2400], 0xAA)
        self.assertEqual(self.cpu.memory[0x3FFF], 0x55)

    def test_upper_rom_is_not_a_mirror_of_the_lower_one(self):
        self.cpu.memory = bytearray(0x10000)
        self.cpu.memory[0x4000] = 0x42
        self.assertEqual(self.cpu.read_memory_byte(0x4000), 0x42)
        self.assertEqual(self.cpu.read_memory_byte(0xC000), 0x42)
        self.assertEqual(self.cpu.read_memory_byte(0x0000), 0x00)

    def test_ports(self):
        bus = self.cpu.bus
        self.assertEqual(bus.read(DIP_SWITCHES_PORT), 0x00)
        bus.write(UNUSED_PORT, 0xFF)  # accepted and ignored
        self.assertEqual(bus.write_mapping[UNUSED_PORT], Bus.Address.DUMMY_DEVICE)

    def test_plays_the_space_invaders_sounds(self):
        bus = self.cpu.bus
        for port in (SOUND_PORT_1, SOUND_PORT_2):
            self.assertEqual(bus.write_mapping[port], Bus.Address.SOUND)

    def test_load_rom_from_each_chip_set(self):
        for lower, upper in CHIP_SETS:
            with self.subTest(first_chip=lower[0]):
                directory = tempfile.TemporaryDirectory()
                self.addCleanup(directory.cleanup)
                size = 0x2000 // len(lower)
                for index, name in enumerate(lower + upper, start=1):
                    write(os.path.join(directory.name, name), bytes([index]) * size)

                self.scene.load_rom(directory.name)

                memory = self.cpu.memory
                self.assertEqual(len(memory), 0x10000)
                self.assertEqual(memory[0x0000], 1)
                self.assertEqual(memory[0x1FFF], len(lower))
                self.assertEqual(memory[0x2000], 0)  # RAM
                self.assertEqual(memory[0x4000], len(lower) + 1)
                end = 0x4000 + len(upper) * size
                self.assertEqual(memory[end - 1], len(lower) + len(upper))
                self.assertEqual(memory[end], 0)

    def test_load_rom_directory_without_a_known_dump(self):
        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertIn("mw01 or oz1", str(context.exception))

    def test_load_rom_with_a_missing_chip(self):
        lower, upper = CHIP_SETS[0]
        self.write_chips(lower + upper[:-1], 0x800)

        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertEqual(context.exception.path, self.path(upper[-1]))

    def test_load_rom_with_chips_too_large(self):
        lower, upper = CHIP_SETS[0]
        self.write_chips(lower + upper, 0x1000)

        with self.assertRaises(RomTooLarge):
            self.scene.load_rom(self.directory.name)

    def test_load_rom_from_a_single_file(self):
        write(self.path("ozma.rom"), bytes([1]) * 0x2000 + bytes([2]) * 0x1000)

        self.scene.load_rom(self.path("ozma.rom"))

        memory = self.cpu.memory
        self.assertEqual((memory[0x1FFF], memory[0x2000]), (1, 0))
        self.assertEqual((memory[0x4000], memory[0x4FFF], memory[0x5000]), (2, 2, 0))

    def test_load_rom_single_file_too_large(self):
        write(self.path("ozma.rom"), bytes(0x4001))
        with self.assertRaises(RomTooLarge) as context:
            self.scene.load_rom(self.path("ozma.rom"))
        self.assertEqual(context.exception.max_size, 0x4000)

    def test_load_rom_not_found(self):
        with self.assertRaises(RomNotFound):
            self.scene.load_rom(self.path("missing.rom"))

    def test_space_invaders_rejects_a_directory(self):
        with self.assertRaises(RomIsADirectory):
            SpaceInvadersScene().load_rom(self.directory.name)
