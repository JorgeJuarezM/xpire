import os
import tempfile
import unittest
import unittest.mock

import pygame

from tests.memory import MemoryView, peek, poke
from xpire.devices.sound import SOUND_PORT_1, SOUND_PORT_2
from xpire.scenes import space_chaser
from xpire.scenes.color_board import PALETTE
from xpire.scenes.space_chaser import (
    BACKGROUND_OFF_BIT,
    BLUE,
    COLOR_RAM_START,
    FIELD_BIT,
    GREEN,
    SpaceChaserScene,
)
from xpire.scenes.space_invaders import FRAME_ROW_SIZE, VIDEO_MEMORY_BASE


def write(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)


class TestSpaceChaserMemory(unittest.TestCase):
    def setUp(self):
        self.scene = SpaceChaserScene()
        self.cpu = self.scene.cpu

    def test_memory_map_decodes_all_address_lines(self):
        bus = self.cpu.memory_bus
        scene = self.scene
        for address, device, offset in (
            (0x0000, scene.rom, 0x0000),
            (0x2400, scene.ram, 0x0400),
            (0x4000, scene.upper_rom, 0x0000),
            (0xC447, scene.color_ram, 0x0447),
            (0x6000, bus.unmapped, 0),
            (0x8000, bus.unmapped, 0),
            (0xE000, bus.unmapped, 0),
        ):
            self.assertEqual(bus.device_at(address), (device, offset), hex(address))

    def test_rom_and_unmapped_addresses_ignore_writes(self):
        before = MemoryView(self.cpu)[:]
        for address in (0x0000, 0x1FFF, 0x4000, 0x5FFF, 0x6000, 0xBFFF, 0xE000):
            self.cpu.write_memory_byte(address, 0xAA)
        self.assertEqual(MemoryView(self.cpu)[:], before)
        self.assertEqual(before, bytes(0x10000))

    def test_ram(self):
        self.cpu.write_memory_byte(0x2000, 0x1AA)  # masked to a byte
        self.cpu.write_memory_byte(0x3FFF, 0x55)
        self.assertEqual(peek(self.cpu, 0x2000), 0xAA)
        self.assertEqual(peek(self.cpu, 0x3FFF), 0x55)

    def test_color_ram_cells_have_four_mirrors(self):
        # Bits 5 and 6 of the offset are not decoded.
        self.cpu.write_memory_byte(0xC000 + 0x0447, 0x05)

        for mirror in (0x0407, 0x0427, 0x0447, 0x0467):
            self.assertEqual(peek(self.cpu, 0xC000 + mirror), 0x05, hex(mirror))
        self.assertEqual(peek(self.cpu, 0xC000 + 0x0487), 0x00)  # next cell
        self.assertEqual(peek(self.cpu, 0xC000 + 0x0406), 0x00)

    def test_color_ram_keeps_eight_bits(self):
        self.cpu.write_memory_byte(0xC000, 0x1AB)
        self.assertEqual(self.scene.color_ram.cells[0], 0xAB)

    def test_the_last_color_ram_cell(self):
        self.cpu.write_memory_byte(0xDFFF, 0x03)
        self.assertEqual(peek(self.cpu, 0xDF9F), 0x03)
        self.assertEqual(peek(self.cpu, 0xDFFF), 0x03)


class TestSpaceChaserLoad(unittest.TestCase):
    def setUp(self):
        self.scene = SpaceChaserScene()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def path(self, name: str) -> str:
        return os.path.join(self.directory.name, name)

    def test_loads_each_chip_set(self):
        for index, (lower, upper) in enumerate(SpaceChaserScene.CHIP_SETS):
            with self.subTest(set=index):
                for name in os.listdir(self.directory.name):
                    os.remove(self.path(name))
                size = 0x2000 // len(lower)
                for number, name in enumerate(lower + upper, start=1):
                    write(self.path(name), bytes([number]) * size)

                self.scene.load_rom(self.directory.name)

                memory = MemoryView(self.scene.cpu)
                self.assertEqual(memory[0x0000], 1)
                self.assertEqual(memory[0x1FFF], len(lower))
                self.assertEqual(memory[0x4000], len(lower) + 1)
                self.assertEqual(
                    memory[0x4000 + size * len(upper) - 1], len(lower) + len(upper)
                )
                self.assertIsNone(self.scene.color_maps)  # no PROM: black

    def test_the_background_prom(self):
        lower, upper = SpaceChaserScene.CHIP_SETS[0]
        for name in lower + upper:
            write(self.path(name), b"\x00" * 0x400)
        write(self.path("rt06.ic2"), b"\x0c" * 0x400)

        self.scene.load_rom(self.directory.name)

        self.assertEqual(self.scene.color_maps[0][:2], b"\x0c\x0c")


class TestSpaceChaserPorts(unittest.TestCase):
    def setUp(self):
        self.scene = SpaceChaserScene()
        self.bus = self.scene.cpu.bus

    def test_inputs(self):
        self.scene.controls.write(space_chaser.COIN | space_chaser.FIRE)
        self.assertEqual(self.bus.read(0x01), 0x90)  # active high, no fixed bits
        self.assertEqual(self.bus.read(0x00), 0x00)  # second player, DIPs off
        self.assertEqual(self.bus.read(0x02), 0x00)  # DIPs: 3 lives, easy

    def test_sound_ports_are_latches_without_space_invaders_sounds(self):
        self.bus.write(SOUND_PORT_1, 0x21)
        self.bus.write(SOUND_PORT_2, 0x18)
        self.assertEqual(self.scene.port_3.read(), 0x21)
        self.assertEqual(self.scene.port_5.read(), 0x18)
        self.assertEqual(self.scene.sound_board.port_1, 0)
        self.assertEqual(self.scene.sound_board.port_2, 0)

    def test_its_own_sound_board_is_the_speakers_source(self):
        self.assertEqual(self.scene.speaker.sources, [self.scene.audio])
        self.bus.write(SOUND_PORT_1, 0x21)
        self.bus.write(SOUND_PORT_2, 0x02)
        self.assertEqual(self.scene.audio.port_1, 0x21)
        self.assertEqual(self.scene.audio.port_2, 0x02)
        self.assertTrue(self.scene.audio.explosion)

    def test_the_speaker_renders_up_to_each_write(self):
        seen = []
        self.scene.speaker.update = lambda: seen.append(self.scene.audio.port_1)
        self.bus.write(SOUND_PORT_1, 0x01)
        self.bus.write(SOUND_PORT_1, 0x03)
        self.assertEqual(seen, [0x00, 0x01])  # each time, before it changes

    def test_watchdog_and_shifter(self):
        self.bus.write(0x06, 0xFF)  # watchdog: ignored
        self.bus.write(0x04, 0xFF)
        self.bus.write(0x02, 0x00)
        self.assertEqual(self.bus.read(0x03), 0xFF)

    def test_keys(self):
        pressed = {pygame.K_UP, pygame.K_RIGHT, pygame.K_SPACE, pygame.K_c}
        keys = unittest.mock.Mock()
        keys.__getitem__ = lambda self, key: key in pressed
        with unittest.mock.patch("pygame.key.get_pressed", return_value=keys):
            self.scene.handle_events()
        self.assertEqual(self.scene.controls.read(), 0x01 | 0x08 | 0x10 | 0x80)

        pressed = {pygame.K_LEFT, pygame.K_DOWN, pygame.K_RETURN, pygame.K_2}
        with unittest.mock.patch("pygame.key.get_pressed", return_value=keys):
            self.scene.handle_events()
        self.assertEqual(self.scene.controls.read(), 0x02 | 0x04 | 0x40 | 0x20)


class TestSpaceChaserVideo(unittest.TestCase):
    def setUp(self):
        self.scene = SpaceChaserScene()
        prom = bytearray(0x400)
        prom[(0x400 >> 8) * 32 + 1] = 0x0C  # row of line 0, second block: field
        self.scene.color_maps = (bytes(prom), bytes(prom))

    def pixel(self, line: int, x: int) -> tuple:
        start = line * FRAME_ROW_SIZE + x * 3
        return tuple(self.scene.screen.framebuffer[start : start + 3])

    def test_ink_from_color_ram_on_a_blue_background(self):
        poke(self.scene.cpu, VIDEO_MEMORY_BASE, 0x01)  # leftmost pixel of line 0
        self.scene.cpu.write_memory_byte(COLOR_RAM_START + 0x400, 0x06)  # 2+4: cyan

        self.scene.draw_line(0)

        self.assertEqual(self.pixel(0, 0), PALETTE[6])
        self.assertEqual(self.pixel(0, 1), PALETTE[BLUE])

    def test_a_color_covers_four_lines(self):
        for line in range(5):
            poke(self.scene.cpu, VIDEO_MEMORY_BASE + line * 32, 0x01)
        self.scene.cpu.write_memory_byte(COLOR_RAM_START + 0x400, 0x01)  # red

        for line in range(5):
            self.scene.draw_line(line)

        for line in range(4):
            self.assertEqual(self.pixel(line, 0), PALETTE[1], line)
        self.assertEqual(self.pixel(4, 0), PALETTE[0])  # next cell: black ink

    def test_field_is_green_when_port_5_selects_it(self):
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 8), PALETTE[BLUE])

        self.scene.port_5.write(FIELD_BIT)
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 8), PALETTE[GREEN])
        self.assertEqual(self.pixel(0, 0), PALETTE[BLUE])  # not field in the PROM

    def test_background_off(self):
        self.scene.port_5.write(BACKGROUND_OFF_BIT | FIELD_BIT)
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), (0, 0, 0))
        self.assertEqual(self.pixel(0, 8), (0, 0, 0))

    def test_without_the_prom_the_background_is_black(self):
        self.scene.color_maps = None
        self.scene.draw_line(0)
        self.assertEqual(self.pixel(0, 0), (0, 0, 0))

    def test_loading_a_rom_forgets_the_background_rows(self):
        self.scene.draw_line(0)
        self.assertTrue(self.scene._background_rows)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "rom.bin")
            write(path, b"\x00" * 0x100)
            self.scene.load_rom(path)
        self.assertFalse(self.scene._background_rows)
