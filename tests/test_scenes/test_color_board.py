import os
import tempfile
import unittest

from tests.memory import MemoryView, peek, poke
from xpire.constants import Colors
from xpire.devices.bus import Bus
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.exceptions import RomIsADirectory, RomNotFound, RomTooLarge
from xpire.scenes.color_board import (
    COLOR_MAP_BIT,
    DIP_SWITCHES_PORT,
    PALETTE,
    SCREEN_RED_BIT,
    UNUSED_PORT,
)
from xpire.scenes.lunar_rescue import LunarRescueScene
from xpire.scenes.ozma_wars import OzmaWarsScene
from xpire.scenes.solar_fight import SolarFightScene
from xpire.scenes.space_invaders import SpaceInvadersScene
from xpire.scenes.space_phantoms import SpacePhantomsScene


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

    def test_memory_map(self):
        bus = self.cpu.memory_bus
        scene = self.scene
        for address, device, offset in (
            (0x0000, scene.rom, 0x0000),
            (0x2400, scene.ram, 0x0400),
            (0x4000, scene.upper_rom, 0x0000),
            (0x6000, scene.ram, 0x0000),  # A14 is ignored for the RAM
            (0x8000, scene.rom, 0x0000),  # A15 is not decoded
            (0xC000, scene.upper_rom, 0x0000),
            (0xFFFF, scene.ram, 0x1FFF),
        ):
            self.assertEqual(bus.device_at(address), (device, offset), hex(address))

    def test_writes_to_both_rom_areas_are_ignored(self):
        before = MemoryView(self.cpu)[:]
        for address in (0x0000, 0x1FFF, 0x4000, 0x5FFF, 0x8000, 0xC000):
            self.cpu.write_memory_byte(address, 0xAA)
        self.assertEqual(MemoryView(self.cpu)[:], before)

    def test_writes_to_ram(self):
        self.cpu.write_memory_byte(0x2400, 0x1AA)  # masked to a byte
        self.cpu.write_memory_byte(0xBFFF, 0x55)  # A15 is not decoded
        self.assertEqual(peek(self.cpu, 0x2400), 0xAA)
        self.assertEqual(peek(self.cpu, 0x3FFF), 0x55)

    def test_ram_answers_at_0x6000(self):
        self.cpu.write_memory_byte(0x6400, 0x42)
        self.assertEqual(self.scene.ram.data[0x0400], 0x42)
        self.assertEqual(self.cpu.read_memory_byte(0x2400), 0x42)

    def test_upper_rom_is_not_a_mirror_of_the_lower_one(self):
        poke(self.cpu, 0x4000, 0x42)
        self.assertEqual(self.cpu.read_memory_byte(0x4000), 0x42)
        self.assertEqual(self.cpu.read_memory_byte(0xC000), 0x42)
        self.assertEqual(self.cpu.read_memory_byte(0x0000), 0x00)

    def test_ports(self):
        bus = self.cpu.bus
        self.assertEqual(bus.read(DIP_SWITCHES_PORT), 0x00)
        bus.write(UNUSED_PORT, 0xFF)  # accepted and ignored
        self.assertEqual(bus.write_mapping[UNUSED_PORT], Bus.Address.DUMMY_DEVICE)

    def load_chip_set(self, index: int) -> None:
        lower, upper = OzmaWarsScene.CHIP_SETS[index]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        for name in lower + upper:
            write(os.path.join(directory.name, name), bytes(0x2000 // len(lower)))
        self.scene.load_rom(directory.name)

    def test_its_own_sound_board(self):
        self.load_chip_set(0)
        self.assertEqual(self.scene.speaker.sources, [self.scene.ozma_audio])
        bus = self.cpu.bus
        bus.write(SOUND_PORT_1, 0x20 | 0x02)  # sound on, a shot
        self.assertIsNotNone(self.scene.ozma_audio.channels[0])
        bus.write(0x04, 0x15)  # the stage with invaders
        self.assertIsNotNone(self.scene.ozma_audio.channels[4])
        bus.write(SOUND_PORT_2, 0x20)  # the second colour map
        self.assertEqual(self.scene.sound_board.port_2, 0x20)  # the video's

    def test_the_bootleg_has_the_space_invaders_board(self):
        self.load_chip_set(3)
        self.assertIsNone(self.scene.ozma_audio)
        self.assertEqual(self.scene.speaker.sources, [self.scene.invaders_audio])
        self.cpu.bus.write(SOUND_PORT_1, 0x20 | 0x02)
        self.assertEqual(self.scene.sound_board.port_1, 0x22)

    def test_a_single_file_has_its_own_board(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = os.path.join(directory.name, "ozmawars.rom")
        write(path, bytes(0x2800))
        self.scene.load_rom(path)
        self.assertIsNotNone(self.scene.ozma_audio)

    def test_the_speaker_renders_up_to_each_write(self):
        self.load_chip_set(0)
        seen = []
        self.scene.speaker.update = lambda: seen.append(self.scene.ozma_audio.port_3)
        self.cpu.bus.write(SOUND_PORT_1, 0x20)
        self.cpu.bus.write(SOUND_PORT_1, 0x22)
        self.assertEqual(seen[:1], [0x00])
        self.assertIn(0x20, seen)  # before the second write changes it

    def test_the_shifter_still_gets_port_4(self):
        bus = self.cpu.bus
        bus.write(0x04, 0xFF)
        bus.write(0x02, 0x00)
        self.assertEqual(bus.read(0x03), 0xFF)

    def test_load_rom_from_each_chip_set(self):
        for lower, upper in OzmaWarsScene.CHIP_SETS:
            with self.subTest(first_chip=lower[0]):
                directory = tempfile.TemporaryDirectory()
                self.addCleanup(directory.cleanup)
                size = 0x2000 // len(lower)
                for index, name in enumerate(lower + upper, start=1):
                    write(os.path.join(directory.name, name), bytes([index]) * size)

                self.scene.load_rom(directory.name)

                memory = MemoryView(self.cpu)
                self.assertEqual(len(memory), 0x10000)
                self.assertEqual(memory[0x0000], 1)
                self.assertEqual(memory[0x1FFF], len(lower))
                self.assertEqual(memory[0x2000], 0)  # RAM
                self.assertEqual(memory[0x4000], len(lower) + 1)
                end = 0x4000 + len(upper) * size
                self.assertEqual(memory[end - 1], len(lower) + len(upper))
                self.assertEqual(memory[end], 0)

    def test_ozmawars3_takes_the_missing_chips_from_ozmawars2(self):
        lower, upper = OzmaWarsScene.CHIP_SETS[2]
        self.assertEqual(lower[:5], ("u36", "u35", "u34", "u33", "u32"))
        self.assertEqual(upper[2], "u38")
        self.write_chips(lower + upper, 0x400)

        self.scene.load_rom(self.directory.name)

        memory = MemoryView(self.cpu)
        self.assertEqual(memory[0x0000], 1)  # u36
        self.assertEqual(memory[0x1000], 5)  # u32
        self.assertEqual(memory[0x1400], 6)  # oz6
        self.assertEqual(memory[0x4800], 11)  # u38

    def test_load_rom_directory_without_a_known_dump(self):
        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertTrue(str(context.exception).endswith("mw01 or oz1 or u36"))

    def test_ozmawarsmr_is_not_mistaken_for_ozmawars2(self):
        # Both start with oz1: the complete dump is chosen.
        lower, upper = OzmaWarsScene.CHIP_SETS[3]
        self.assertEqual(lower[0], "oz1")
        self.write_chips(lower + upper, 0x400)

        self.scene.load_rom(self.directory.name)

        memory = MemoryView(self.cpu)
        self.assertEqual(memory[0x0000], 1)  # oz1
        self.assertEqual(memory[0x1000], 5)  # 77.1l
        self.assertEqual(memory[0x4C00], 12)  # 84.1b

    def test_an_incomplete_dump_names_a_chip_of_the_closest_one(self):
        lower, upper = OzmaWarsScene.CHIP_SETS[3]
        self.write_chips(lower + upper[:-1], 0x400)  # without 84.1b

        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertEqual(context.exception.path, self.path("84.1b"))

    def test_load_rom_with_a_missing_chip(self):
        lower, upper = OzmaWarsScene.CHIP_SETS[0]
        self.write_chips(lower + upper[:-1], 0x800)

        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertEqual(context.exception.path, self.path(upper[-1]))

    def test_load_rom_with_chips_too_large(self):
        lower, upper = OzmaWarsScene.CHIP_SETS[0]
        self.write_chips(lower + upper, 0x1000)

        with self.assertRaises(RomTooLarge):
            self.scene.load_rom(self.directory.name)

    def test_load_rom_from_a_single_file(self):
        write(self.path("ozma.rom"), bytes([1]) * 0x2000 + bytes([2]) * 0x1000)

        self.scene.load_rom(self.path("ozma.rom"))

        memory = MemoryView(self.cpu)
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


class TestOzmaWarsColor(unittest.TestCase):
    """Colour from the PROMs 01.1 and 02.2."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        lower, upper = OzmaWarsScene.CHIP_SETS[0]
        for name in lower + upper:
            write(self.path(name), bytes(0x800))
        self.scene = OzmaWarsScene()

    def path(self, name: str) -> str:
        return os.path.join(self.directory.name, name)

    def write_proms(self, first: bytes, second: bytes) -> None:
        write(self.path(OzmaWarsScene.COLOR_PROMS[0]), first)
        write(self.path(OzmaWarsScene.COLOR_PROMS[1]), second)

    def pixel(self, line: int, x: int):
        return tuple(self.scene.screen.surface.get_at((x, line)))[:3]

    def test_palette(self):
        self.assertEqual(PALETTE[0], Colors.BLACK)
        self.assertEqual(PALETTE[1], Colors.RED)
        self.assertEqual(PALETTE[2], Colors.BLUE)
        self.assertEqual(PALETTE[4], Colors.GREEN)
        self.assertEqual(PALETTE[7], Colors.WHITE)

    def test_without_proms_it_is_black_and_white(self):
        self.scene.load_rom(self.directory.name)
        self.assertIsNone(self.scene.color_maps)

        poke(self.scene.cpu, 0x2400, 0xFF)
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), Colors.WHITE)

    def test_each_8x8_block_has_its_color(self):
        # Row 4 of the PROM is the first 8 lines of video RAM (0x2400).
        first = bytearray(0x400)
        first[4 * 32 + 0] = 0x09  # bit 3 is ignored: red
        first[4 * 32 + 1] = 0x04  # green
        first[5 * 32 + 0] = 0x02  # next block of 8 lines: blue
        self.write_proms(bytes(first), bytes(0x400))
        self.scene.load_rom(self.directory.name)
        for line in (0, 7, 8):
            poke(self.scene.cpu, 0x2400 + line * 32, 0x01)  # leftmost pixel of byte 0
            poke(
                self.scene.cpu, 0x2400 + line * 32 + 1, 0x80
            )  # rightmost pixel of byte 1
            self.scene.draw_line(line)

        self.assertEqual(self.pixel(0, 0), Colors.RED)
        self.assertEqual(self.pixel(0, 1), Colors.BLACK)  # background
        self.assertEqual(self.pixel(0, 15), Colors.GREEN)
        self.assertEqual(self.pixel(7, 0), Colors.RED)
        self.assertEqual(self.pixel(8, 0), Colors.BLUE)

    def test_port_5_selects_the_second_map(self):
        second = bytearray(0x400)
        second[4 * 32] = 0x04
        self.write_proms(bytes([0x01]) * 0x400, bytes(second))
        self.scene.load_rom(self.directory.name)
        poke(self.scene.cpu, 0x2400, 0x01)

        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), Colors.RED)
        self.scene.cpu.bus.write(SOUND_PORT_2, COLOR_MAP_BIT)
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), Colors.GREEN)

    def test_port_3_turns_the_screen_red(self):
        self.write_proms(bytes([0x04]) * 0x400, bytes(0x400))
        self.scene.load_rom(self.directory.name)
        poke(self.scene.cpu, 0x2400, 0x01)

        self.scene.cpu.bus.write(SOUND_PORT_1, SCREEN_RED_BIT)
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), Colors.RED)
        self.scene.cpu.bus.write(SOUND_PORT_1, 0)
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), Colors.GREEN)

    def test_loading_a_rom_without_proms_drops_the_colors(self):
        self.write_proms(bytes(0x400), bytes(0x400))
        self.scene.load_rom(self.directory.name)
        self.scene.draw_line(0)
        write(self.path("ozma.rom"), bytes(0x3000))

        self.scene.load_rom(self.path("ozma.rom"))
        self.assertIsNone(self.scene.color_maps)
        self.assertEqual(self.scene._line_tables, {})

    def test_a_missing_prom(self):
        write(self.path(OzmaWarsScene.COLOR_PROMS[0]), bytes(0x400))
        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertEqual(
            context.exception.path, self.path(OzmaWarsScene.COLOR_PROMS[1])
        )

    def test_a_short_prom_is_padded_with_black(self):
        self.write_proms(bytes([0x07]) * 0x80, bytes(0x400))
        self.scene.load_rom(self.directory.name)
        self.assertEqual(len(self.scene.color_maps[0]), 0x400)
        self.assertEqual(self.scene.color_maps[0][0x80], 0x00)

    def test_a_prom_too_large(self):
        self.write_proms(bytes(0x400), bytes(0x401))
        with self.assertRaises(RomTooLarge) as context:
            self.scene.load_rom(self.directory.name)
        self.assertEqual(context.exception.max_size, 0x400)


class TestLunarRescueScene(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.scene = LunarRescueScene()

    def path(self, name: str) -> str:
        return os.path.join(self.directory.name, name)

    def test_loads_its_chips_and_uses_its_single_prom_for_both_maps(self):
        lower, upper = LunarRescueScene.CHIP_SETS[0]
        for index, name in enumerate(lower + upper, start=1):
            write(self.path(name), bytes([index]) * 0x800)
        prom = bytearray(0x400)
        prom[4 * 32] = 0x04
        write(self.path(LunarRescueScene.COLOR_PROMS[0]), bytes(prom))

        self.scene.load_rom(self.directory.name)

        memory = MemoryView(self.scene.cpu)
        self.assertEqual((memory[0x0000], memory[0x1FFF]), (1, 4))
        self.assertEqual((memory[0x4000], memory[0x4FFF]), (5, 6))
        first, second = self.scene.color_maps
        self.assertEqual(first, bytes(prom))
        self.assertIs(first, second)
        poke(self.scene.cpu, 0x2400, 0x01)
        self.scene.cpu.bus.write(SOUND_PORT_2, COLOR_MAP_BIT)
        self.scene.draw_line(0)
        self.assertEqual(
            tuple(self.scene.screen.surface.get_at((0, 0)))[:3], Colors.GREEN
        )

    def test_does_not_load_ozma_wars(self):
        for name in OzmaWarsScene.CHIP_SETS[0][0]:
            write(self.path(name), bytes(0x800))
        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertIn("lrescue.1", str(context.exception))


class TestSpacePhantomsScene(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.scene = SpacePhantomsScene()

    def test_loads_its_twelve_1kb_chips_in_black_and_white(self):
        lower, upper = SpacePhantomsScene.CHIP_SETS[0]
        self.assertEqual(lower[0], "sv01.bin")
        self.assertEqual(upper[-1], "sv12.bin")
        for index, name in enumerate(lower + upper, start=1):
            write(os.path.join(self.directory.name, name), bytes([index]) * 0x400)

        self.scene.load_rom(self.directory.name)

        memory = MemoryView(self.scene.cpu)
        self.assertEqual((memory[0x0000], memory[0x1FFF]), (1, 8))
        self.assertEqual((memory[0x4000], memory[0x4FFF]), (9, 12))
        self.assertIsNone(self.scene.color_maps)


class TestSolarFightScene(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.scene = SolarFightScene()

    def test_loads_its_chips_with_mw05_at_0x4000(self):
        lower, upper = SolarFightScene.CHIP_SETS[0]
        self.assertEqual(upper, ("mw05", "solfight.t"))
        for index, name in enumerate(lower + upper, start=1):
            write(os.path.join(self.directory.name, name), bytes([index]) * 0x800)

        self.scene.load_rom(self.directory.name)

        memory = MemoryView(self.scene.cpu)
        self.assertEqual((memory[0x0000], memory[0x1FFF]), (1, 4))
        self.assertEqual((memory[0x4000], memory[0x4800], memory[0x4FFF]), (5, 6, 6))
        self.assertIsNone(self.scene.color_maps)

    def test_mw05_is_required(self):
        lower, upper = SolarFightScene.CHIP_SETS[0]
        for name in lower + upper[1:]:
            write(os.path.join(self.directory.name, name), bytes(0x800))
        with self.assertRaises(RomNotFound) as context:
            self.scene.load_rom(self.directory.name)
        self.assertTrue(context.exception.path.endswith("mw05"))
