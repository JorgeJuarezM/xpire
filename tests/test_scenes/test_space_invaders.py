"""
Test class for Space Invaders Scene.
"""

import os
import tempfile
import unittest
import unittest.mock

import pygame
from faker import Faker

from tests.base.base import ColorBaseTest
from xpire.constants import Colors
from xpire.exceptions import RomNotFound, RomTooLarge
from xpire.scenes.space_invaders import SpaceInvadersScene

fake = Faker()


class TestSpaceInvadersScene(ColorBaseTest):

    def setUp(self):
        self.scene = SpaceInvadersScene()

    def test_load_rom(self):
        temp = tempfile.NamedTemporaryFile(delete=False)
        memory_data = fake.binary(length=0xFFFF)
        with open(temp.name, "wb") as f:
            f.write(bytearray(memory_data))

        self.scene.load_rom(temp.name)
        for i in range(len(memory_data)):
            self.assertEqual(self.scene.cpu.memory[i], memory_data[i])
        self.assertEqual(len(self.scene.cpu.memory), 0x10000)

    def test_load_rom_not_found(self):
        with self.assertRaises(RomNotFound):
            self.scene.load_rom(fake.file_path())

    def write_rom(self, directory: str, size: int) -> str:
        path = os.path.join(directory, "rom.bin")
        with open(path, "wb") as f:
            f.write(bytes(i & 0xFF for i in range(size)))
        return path

    def test_load_rom_of_exactly_64kb(self):
        with tempfile.TemporaryDirectory() as directory:
            self.scene.load_rom(self.write_rom(directory, 0x10000))

        self.assertEqual(len(self.scene.cpu.memory), 0x10000)
        self.assertEqual(self.scene.cpu.memory[0x0000], 0x00)
        self.assertEqual(self.scene.cpu.memory[0xFFFF], 0xFF)

    def test_load_rom_larger_than_64kb(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RomTooLarge) as context:
                self.scene.load_rom(self.write_rom(directory, 0x10001))

        self.assertEqual(context.exception.size, 0x10001)
        self.assertEqual(context.exception.max_size, 0x10000)

    def test_load_small_rom_fills_memory_with_zeros(self):
        with tempfile.TemporaryDirectory() as directory:
            self.scene.load_rom(self.write_rom(directory, 0x2000))

        self.assertEqual(len(self.scene.cpu.memory), 0x10000)
        self.assertEqual(self.scene.cpu.memory[0x1FFF], 0xFF)
        self.assertEqual(bytes(self.scene.cpu.memory[0x2000:]), bytes(0x10000 - 0x2000))

    def test_rom_is_read_only(self):
        self.scene.cpu.memory[0x1FFF] = 0xAA
        self.scene.cpu.write_memory_byte(0x0000, 0x12)
        self.scene.cpu.write_memory_byte(0x1FFF, 0x34)

        self.assertEqual(self.scene.cpu.memory[0x0000], 0x00)
        self.assertEqual(self.scene.cpu.memory[0x1FFF], 0xAA)

    def test_ram_is_writable(self):
        self.scene.cpu.write_memory_byte(0x2000, 0x12)
        self.scene.cpu.write_memory_byte(0x3FFF, 0x34)

        self.assertEqual(self.scene.cpu.read_memory_byte(0x2000), 0x12)
        self.assertEqual(self.scene.cpu.read_memory_byte(0x3FFF), 0x34)

    def test_writes_above_0x4000_mirror_ram(self):
        self.scene.cpu.write_memory_byte(0x6000, 0x12)
        self.scene.cpu.write_memory_byte(0xFFFF, 0x34)

        self.assertEqual(self.scene.cpu.memory[0x2000], 0x12)
        self.assertEqual(self.scene.cpu.memory[0x3FFF], 0x34)

    def test_writes_to_rom_mirror_are_ignored(self):
        self.scene.cpu.write_memory_byte(0x4000, 0x12)
        self.assertEqual(self.scene.cpu.memory[0x0000], 0x00)

    def test_reads_above_0x4000_mirror_rom_and_ram(self):
        self.scene.cpu.memory[0x0010] = 0x12
        self.scene.cpu.memory[0x2010] = 0x34

        self.assertEqual(self.scene.cpu.read_memory_byte(0x4010), 0x12)
        self.assertEqual(self.scene.cpu.read_memory_byte(0xE010), 0x34)
        self.assertEqual(self.scene.cpu.read_memory_word(0x7FFF), 0x0000)

    def test_handle_events_no_key_pressed(self):
        self.scene.p1_controller.write = unittest.mock.Mock()

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: False,
                pygame.K_RETURN: False,
                pygame.K_SPACE: False,
                pygame.K_LEFT: False,
                pygame.K_RIGHT: False,
            }
            self.scene.handle_events()
            self.scene.p1_controller.write.assert_not_called()

    def test_port_1_reads_bit_3_set_when_no_key_pressed(self):
        self.scene.p1_controller.write(0x10)  # key pressed in a previous frame

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: False,
                pygame.K_RETURN: False,
                pygame.K_SPACE: False,
                pygame.K_LEFT: False,
                pygame.K_RIGHT: False,
            }
            self.scene.handle_events()

        # IN 1, as executed by the game
        self.scene.cpu.PC = 0x0000
        self.scene.cpu.memory[0x0000:0x0002] = bytes([0xDB, 0x01])
        self.scene.cpu.execute_instruction()
        self.assertEqual(self.scene.cpu.registers.A, 0x08)

    def test_handle_events_coin_key_pressed(self):
        self.scene.p1_controller.write = unittest.mock.Mock()

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: True,
                pygame.K_RETURN: False,
                pygame.K_SPACE: False,
                pygame.K_LEFT: False,
                pygame.K_RIGHT: False,
            }
            self.scene.handle_events()
            self.scene.p1_controller.write.assert_called_with(0x01)

    def test_handle_events_start_key_pressed(self):
        self.scene.p1_controller.write = unittest.mock.Mock()

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: False,
                pygame.K_RETURN: True,
                pygame.K_SPACE: False,
                pygame.K_LEFT: False,
                pygame.K_RIGHT: False,
            }
            self.scene.handle_events()
            self.scene.p1_controller.write.assert_called_with(0x04)

    def test_handle_events_fire_key_pressed(self):
        self.scene.p1_controller.write = unittest.mock.Mock()

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: False,
                pygame.K_RETURN: False,
                pygame.K_SPACE: True,
                pygame.K_LEFT: False,
                pygame.K_RIGHT: False,
            }
            self.scene.handle_events()
            self.scene.p1_controller.write.assert_called_with(0x10)

    def test_handle_events_left_key_pressed(self):
        self.scene.p1_controller.write = unittest.mock.Mock()

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: False,
                pygame.K_RETURN: False,
                pygame.K_SPACE: False,
                pygame.K_LEFT: True,
                pygame.K_RIGHT: False,
            }
            self.scene.handle_events()
            self.scene.p1_controller.write.assert_called_with(0x20)

    def test_handle_events_right_key_pressed(self):
        self.scene.p1_controller.write = unittest.mock.Mock()

        with unittest.mock.patch("pygame.key.get_pressed") as mock_get_pressed:
            mock_get_pressed.return_value = {
                pygame.K_c: False,
                pygame.K_RETURN: False,
                pygame.K_SPACE: False,
                pygame.K_LEFT: False,
                pygame.K_RIGHT: True,
            }
            self.scene.handle_events()
            self.scene.p1_controller.write.assert_called_with(0x40)

    @unittest.mock.patch("xpire.scenes.space_invaders.CYCLES_PER_LINE", 1)
    @unittest.mock.patch("xpire.scenes.space_invaders.SCREEN_HEIGHT", 1)
    def test_update(self):
        def mock_execute_instruction():
            self.scene.cpu.cycles += 1

        self.scene.cpu.execute_instruction = mock_execute_instruction
        self.scene.handle_events = unittest.mock.Mock()
        self.scene.handle_interrupts = unittest.mock.Mock()
        self.scene.draw_line = unittest.mock.Mock()

        self.scene.update()
        self.scene.handle_events.assert_called_once()
        self.scene.handle_interrupts.assert_called_once()
        self.scene.draw_line.assert_called_once()

    def test_handle_interrupts(self):
        self.scene.cpu.execute_interrupt = unittest.mock.Mock()

        self.scene.handle_interrupts(line_number=95)  # Interrupt on line 96
        self.scene.cpu.execute_interrupt.assert_called_once_with(0xCF)

        self.scene.handle_interrupts(line_number=223)  # Interrupt on line 224
        self.scene.cpu.execute_interrupt.assert_called_with(0xD7)

    def test_draw_line(self):
        self.scene.get_ink_color = unittest.mock.Mock()
        self.scene.get_ink_color.return_value = Colors.RED

        self.scene.cpu.memory[0x2400:0x2420] = [0xFF] * 0x20
        self.scene.draw_line(0)
        for i in range(self.scene.surface.get_width()):
            self.assertEqual(self.scene.surface.get_at((i, 0)), Colors.RED)
            self.assertNotEqual(self.scene.surface.get_at((i, 1)), Colors.RED)

    def test_draw_line_bit_0_is_the_leftmost_pixel(self):
        self.scene.cpu.memory[0x2400 + 5 * 32] = 0b00000101
        self.scene.draw_line(5)

        lit = [x for x in range(8) if self.scene.surface.get_at((x, 5)) == Colors.WHITE]
        self.assertEqual(lit, [0, 2])
        self.assertEqual(self.scene.surface.get_at((1, 5)), Colors.BLACK)

    def test_draw_line_maps_each_byte_to_8_pixels(self):
        self.scene.cpu.memory[0x2400 + 31] = 0x80  # last byte of line 0
        self.scene.draw_line(0)

        self.assertEqual(self.scene.surface.get_at((255, 0)), Colors.WHITE)
        self.assertEqual(self.scene.surface.get_at((247, 0)), Colors.BLACK)

    def test_pixel_table_is_cached_per_color_pair(self):
        table = self.scene.pixel_table(Colors.BLACK, Colors.WHITE)

        self.assertIs(self.scene.pixel_table(Colors.BLACK, Colors.WHITE), table)
        self.assertIsNot(self.scene.pixel_table(Colors.RED, Colors.WHITE), table)
        self.assertEqual(len(table), 0x100)
        self.assertEqual(table[0x01], bytes(Colors.WHITE) + bytes(Colors.BLACK) * 7)

    def test_frame_is_rotated_to_portrait(self):
        frame = self.scene.get_frame()
        self.assertEqual(frame.get_size(), (224, 256))

    def test_sound_ports_are_routed_to_the_sound_board(self):
        player = unittest.mock.Mock()
        self.scene.sound_board.player = player

        self.scene.cpu.bus.write(0x03, 0x20 | 0x02)  # amplifier on + shot
        self.scene.cpu.bus.write(0x05, 0x01)  # fleet tone 1

        self.assertEqual(
            [c.args[0] for c in player.play.call_args_list], ["shot", "fleet1"]
        )

    @unittest.mock.patch("xpire.scenes.space_invaders.CYCLES_PER_LINE", 8)
    @unittest.mock.patch("xpire.scenes.space_invaders.SCREEN_HEIGHT", 2)
    def test_step_instruction_walks_lines_and_frames(self):
        # NOPs (4 cycles): two per line, two lines per frame.
        self.scene.handle_interrupts = unittest.mock.Mock()

        results = [self.scene.step_instruction() for _ in range(4)]

        self.assertEqual(results, [False, False, False, True])
        self.assertEqual(self.scene.cpu.PC, 4)
        self.assertEqual(self.scene.frame_count, 1)
        self.assertEqual(self.scene.line, 0)
        self.assertEqual(self.scene.handle_interrupts.call_count, 2)

    @unittest.mock.patch("xpire.scenes.space_invaders.CYCLES_PER_LINE", 8)
    @unittest.mock.patch("xpire.scenes.space_invaders.SCREEN_HEIGHT", 2)
    def test_run_frame_stops_and_resumes_at_the_same_point(self):
        self.scene.handle_interrupts = unittest.mock.Mock()

        completed = self.scene.run_frame(should_stop=lambda: self.scene.cpu.PC == 3)
        self.assertFalse(completed)
        self.assertEqual((self.scene.cpu.PC, self.scene.line), (3, 1))

        self.assertTrue(self.scene.run_frame())
        self.assertEqual(self.scene.cpu.PC, 4)
        self.assertEqual(self.scene.frame_count, 1)
        # Line 1 was started once, not again when resuming.
        self.assertEqual(self.scene.handle_interrupts.call_count, 2)

    def test_step_instruction_after_the_line_budget_moves_on(self):
        self.scene.line_started = True
        self.scene.cpu.cycles = 10**6
        self.assertFalse(self.scene.step_instruction())
        self.assertEqual(self.scene.cpu.PC, 0)
        self.assertEqual(self.scene.line, 1)

    def test_get_ink_color(self):
        color = self.scene.get_ink_color()
        self._test_colors(color)
