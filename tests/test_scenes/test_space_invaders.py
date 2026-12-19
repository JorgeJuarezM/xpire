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
from tests.memory import peek, poke
from xpire.constants import Colors
from xpire.exceptions import RomNotFound, RomTooLarge
from xpire.scenes.space_invaders import (
    CPU_CLOCK,
    CPU_FREQUENCY,
    CYCLES_PER_FRAME,
    CYCLES_PER_LINE,
    FRAME_RATE,
    LINES_PER_FRAME,
    MASTER_CLOCK,
    PIXEL_CLOCK,
    SCREEN_HEIGHT,
    SpaceInvadersScene,
    interrupt_clock,
    interrupt_vector,
)

fake = Faker()


class TestSpaceInvadersScene(ColorBaseTest):

    def setUp(self):
        self.scene = SpaceInvadersScene()

    def test_load_rom(self):
        temp = tempfile.NamedTemporaryFile(delete=False)
        memory_data = fake.binary(length=0x2000)
        with open(temp.name, "wb") as f:
            f.write(bytearray(memory_data))

        self.scene.load_rom(temp.name)
        for i in range(len(memory_data)):
            self.assertEqual(peek(self.scene.cpu, i), memory_data[i])
        self.assertEqual(bytes(self.scene.rom.data), memory_data)

    def test_load_rom_not_found(self):
        with self.assertRaises(RomNotFound):
            self.scene.load_rom(fake.file_path())

    def write_rom(self, directory: str, size: int) -> str:
        path = os.path.join(directory, "rom.bin")
        with open(path, "wb") as f:
            f.write(bytes(i & 0xFF for i in range(size)))
        return path

    def test_load_rom_larger_than_the_rom(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RomTooLarge) as context:
                self.scene.load_rom(self.write_rom(directory, 0x2001))

        self.assertEqual(context.exception.size, 0x2001)
        self.assertEqual(context.exception.max_size, 0x2000)

    def test_load_small_rom_is_padded_with_zeros(self):
        with tempfile.TemporaryDirectory() as directory:
            self.scene.load_rom(self.write_rom(directory, 0x100))

        self.assertEqual(len(self.scene.rom.data), 0x2000)
        self.assertEqual(peek(self.scene.cpu, 0x00FF), 0xFF)
        self.assertEqual(bytes(self.scene.rom.data[0x100:]), bytes(0x1F00))

    def test_loading_a_rom_keeps_the_ram(self):
        self.scene.cpu.write_memory_byte(0x2000, 0x12)
        with tempfile.TemporaryDirectory() as directory:
            self.scene.load_rom(self.write_rom(directory, 0x2000))
        self.assertEqual(peek(self.scene.cpu, 0x2000), 0x12)

    def test_rom_is_read_only(self):
        poke(self.scene.cpu, 0x1FFF, 0xAA)
        self.scene.cpu.write_memory_byte(0x0000, 0x12)
        self.scene.cpu.write_memory_byte(0x1FFF, 0x34)

        self.assertEqual(peek(self.scene.cpu, 0x0000), 0x00)
        self.assertEqual(peek(self.scene.cpu, 0x1FFF), 0xAA)

    def test_ram_is_writable(self):
        self.scene.cpu.write_memory_byte(0x2000, 0x12)
        self.scene.cpu.write_memory_byte(0x3FFF, 0x34)

        self.assertEqual(self.scene.cpu.read_memory_byte(0x2000), 0x12)
        self.assertEqual(self.scene.cpu.read_memory_byte(0x3FFF), 0x34)
        self.assertEqual(self.scene.ram.data[0x0000], 0x12)

    def test_writes_above_0x4000_mirror_ram(self):
        self.scene.cpu.write_memory_byte(0x6000, 0x12)
        self.scene.cpu.write_memory_byte(0xFFFF, 0x34)

        self.assertEqual(peek(self.scene.cpu, 0x2000), 0x12)
        self.assertEqual(peek(self.scene.cpu, 0x3FFF), 0x34)

    def test_writes_to_rom_mirror_are_ignored(self):
        self.scene.cpu.write_memory_byte(0x4000, 0x12)
        self.assertEqual(peek(self.scene.cpu, 0x0000), 0x00)

    def test_memory_map_decodes_as_the_board(self):
        # MAME's main_map: A15 is not decoded, A14 selects the ROM area
        # (empty here) and is ignored for the RAM.
        cpu, scene = self.scene.cpu, self.scene
        poke(cpu, 0x0010, 0x12)
        poke(cpu, 0x2010, 0x34)
        bus = cpu.memory_bus
        for address, device, offset in (
            (0x0010, scene.rom, 0x0010),
            (0x8010, scene.rom, 0x0010),
            (0x2010, scene.ram, 0x0010),
            (0x6010, scene.ram, 0x0010),
            (0xA010, scene.ram, 0x0010),
            (0xE010, scene.ram, 0x0010),
            (0x4010, bus.unmapped, 0),
            (0xC010, bus.unmapped, 0),
        ):
            self.assertEqual(bus.device_at(address), (device, offset), hex(address))
        self.assertEqual(cpu.read_memory_byte(0x8010), 0x12)
        self.assertEqual(cpu.read_memory_byte(0xE010), 0x34)

    def test_the_empty_rom_socket_reads_zero(self):
        poke(self.scene.cpu, 0x0000, [0xFF] * 0x2000)
        self.assertEqual(self.scene.cpu.read_memory_byte(0x4000), 0x00)
        self.assertEqual(self.scene.cpu.read_memory_byte(0x5FFF), 0x00)
        # A word that crosses from the empty socket to the RAM at 0x6000.
        poke(self.scene.cpu, 0x2000, 0x56)
        self.assertEqual(self.scene.cpu.read_memory_word(0x5FFF), 0x5600)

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
        poke(self.scene.cpu, 0x0000, bytes([0xDB, 0x01]))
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

    def test_update(self):
        self.scene.handle_events = unittest.mock.Mock()
        self.scene.run_frame = unittest.mock.Mock()
        self.scene.update()
        self.scene.handle_events.assert_called_once()
        self.scene.run_frame.assert_called_once()

    def test_the_board_timeline(self):
        self.assertEqual(self.scene.cpu_period, 10)
        self.assertEqual(self.scene.pixel_period, 4)
        self.assertEqual(self.scene.frame_ticks, 320 * 262 * 4)
        self.assertEqual(MASTER_CLOCK.frequency, 19_968_000)
        self.assertEqual(CPU_CLOCK.frequency, 1_996_800)
        self.assertEqual(PIXEL_CLOCK.frequency, 4_992_000)
        self.assertEqual(CPU_FREQUENCY, 1_996_800)

    def test_frames_keep_their_length_over_many_frames(self):
        # MOV A,M (7 cycles) overshoots the end of most frames; the frames
        # still start every 33,536 cycles on the timeline.
        program = bytes([0x7E] * 0x10) + bytes([0xC3, 0x00, 0x00])
        executed = self.run_program(program, 20)
        self.assertLess(abs(sum(executed) - 20 * CYCLES_PER_FRAME), 10)
        self.assertEqual(self.scene.frame_end, 21 * self.scene.frame_ticks)

    def test_interrupt_clock_and_vector(self):
        self.assertFalse(interrupt_clock(0x7F, False))
        self.assertTrue(interrupt_clock(0x80, False))
        self.assertFalse(interrupt_clock(0xC0, False))
        self.assertTrue(interrupt_clock(0xDA, True))
        self.assertEqual(interrupt_vector(0x80), 0xCF)  # RST 1
        self.assertEqual(interrupt_vector(0xDA), 0xD7)  # RST 2

    def run_until_line(self, line: int) -> None:
        self.scene.handle_events = unittest.mock.Mock()
        self.scene.run_frame(should_stop=lambda: self.scene.line >= line)

    def test_int_is_raised_on_line_96(self):
        # NOPs with interrupts disabled: INT rises and stays asserted.
        poke(self.scene.cpu, 0, bytes(0x100))
        self.run_until_line(95)
        self.assertFalse(self.scene.cpu.int_line)
        self.run_until_line(97)
        self.assertTrue(self.scene.cpu.int_line)
        self.assertTrue(self.scene.int_flip_flop.output)

    def test_an_interrupt_raised_while_disabled_waits_for_ei(self):
        # DI; NOPs... At line 96 interrupts are disabled: INT stays asserted
        # until EI, and the CPU takes it after the instruction that follows.
        cpu = self.scene.cpu
        poke(cpu, 0, [0xF3] + [0x00] * 0x3FF)
        cpu.SP = 0x2400
        self.run_until_line(100)
        self.assertTrue(cpu.int_line)
        self.assertEqual(cpu.PC >= 0x10, True)

        poke(cpu, cpu.PC, [0xFB, 0x00, 0x00])  # EI; NOP; NOP
        ei_at = cpu.PC
        cpu.execute_instruction()  # EI
        cpu.execute_instruction()  # NOP: interrupts not active yet
        self.assertEqual(cpu.PC, ei_at + 2)
        self.assertTrue(cpu.int_line)
        cpu.execute_instruction()  # takes RST 1 instead of the second NOP
        self.assertEqual(cpu.PC, 0x0008)
        self.assertFalse(cpu.int_line)
        self.assertEqual(peek(cpu, 0x23FE) | peek(cpu, 0x23FF) << 8, ei_at + 2)

    def test_the_vector_is_read_when_the_cpu_takes_the_interrupt(self):
        # Interrupts disabled from line 96 until VBLANK: the board puts the
        # vector of the line where the CPU takes it.
        self.scene.sync_chain.vertical.counter = 0xDA
        self.scene.sync_chain.vertical.blank = True
        self.assertEqual(self.scene.acknowledge_interrupt(), 0xD7)
        self.scene.sync_chain.vertical.counter = 0x80
        self.scene.sync_chain.vertical.blank = False
        self.assertEqual(self.scene.acknowledge_interrupt(), 0xCF)
        self.assertFalse(self.scene.int_flip_flop.output)

    def test_lines_are_drawn_when_hblank_begins(self):
        drawn = []
        self.scene.draw_line = lambda line: drawn.append(
            (line, self.scene.scheduler.now)
        )
        self.scene.handle_events = unittest.mock.Mock()
        self.scene.run_frame()
        self.assertEqual([line for line, _ in drawn], list(range(SCREEN_HEIGHT)))
        # After the 256 visible pixels of the line (1,024 ticks), or the
        # instruction that reaches them.
        line, now = drawn[1]
        self.assertTrue(1280 + 1024 <= now < 1280 + 1024 + 18 * 10)

    def test_step_instruction_walks_to_the_end_of_the_frame(self):
        # NOPs: 4 cycles, 40 ticks each.
        self.scene.handle_events = unittest.mock.Mock()
        steps = 0
        while not self.scene.step_instruction():
            steps += 1
        self.assertEqual(self.scene.frame_count, 1)
        self.assertEqual(steps + 1, -(-self.scene.frame_ticks // 40))
        self.assertFalse(self.scene.frame_in_progress)

    def test_run_frame_stops_and_resumes_at_the_same_point(self):
        self.scene.handle_events = unittest.mock.Mock()
        completed = self.scene.run_frame(should_stop=lambda: self.scene.cpu.PC == 3)
        self.assertFalse(completed)
        self.assertEqual(self.scene.cpu.PC, 3)
        self.assertTrue(self.scene.frame_in_progress)
        self.assertEqual(self.scene.frame_count, 0)

        self.assertTrue(self.scene.run_frame())
        self.assertEqual(self.scene.frame_count, 1)

    def test_timing_of_the_board(self):
        self.assertEqual(CYCLES_PER_LINE, 128)
        self.assertEqual(LINES_PER_FRAME, 262)
        self.assertEqual(CYCLES_PER_FRAME, 33_536)
        self.assertAlmostEqual(FRAME_RATE, 59.542, places=3)
        self.assertEqual(self.scene.FRAME_RATE, FRAME_RATE)

    def run_program(self, program: bytes, frames: int) -> list:
        """Run a looping program; return the cycles executed in each frame."""
        poke(self.scene.cpu, 0, program)
        self.scene.handle_events = unittest.mock.Mock()
        executed = []
        execute = self.scene.cpu.execute_instruction

        def counting_execute():
            before = self.scene.cpu.cycles
            execute()
            executed[-1] += self.scene.cpu.cycles - before

        self.scene.cpu.execute_instruction = counting_execute
        for _ in range(frames):
            executed.append(0)
            self.scene.run_frame()
        return executed

    def test_a_frame_lasts_33536_cycles(self):
        # 4-cycle NOPs fill the 128-cycle lines exactly.
        program = bytes(0x10) + bytes([0xC3, 0x00, 0x00])  # NOPs; JMP 0
        executed = self.run_program(program, 3)
        self.assertTrue(all(abs(c - CYCLES_PER_FRAME) <= 10 for c in executed))

    def test_vertical_blank_lines_are_not_drawn(self):
        self.scene.draw_line = unittest.mock.Mock()
        self.scene.handle_events = unittest.mock.Mock()
        self.scene.run_frame()
        drawn = [c.args[0] for c in self.scene.draw_line.call_args_list]
        self.assertEqual(drawn, list(range(SCREEN_HEIGHT)))
        self.assertEqual(self.scene.frame_count, 1)

    def test_interrupts_are_128_and_134_lines_apart(self):
        # EI; HLT; JMP 0 at 0, and EI; RET at the RST 1 and RST 2 vectors.
        cpu = self.scene.cpu
        poke(cpu, 0x00, [0xFB, 0x76, 0xC3, 0x00, 0x00])
        poke(cpu, 0x08, [0xFB, 0xC9])
        poke(cpu, 0x10, [0xFB, 0xC9])
        self.scene.cpu.SP = 0x2400
        self.scene.handle_events = unittest.mock.Mock()
        accepted = []
        execute_interrupt = self.scene.cpu.execute_interrupt

        def record(opcode):
            ok = execute_interrupt(opcode)
            if ok:
                accepted.append((opcode, self.scene.frame_count, self.scene.line))
            return ok

        self.scene.cpu.execute_interrupt = record
        for _ in range(3):
            self.scene.run_frame()

        lines = [frame * LINES_PER_FRAME + line for _, frame, line in accepted]
        gaps = {b - a for a, b in zip(lines, lines[1:])}
        self.assertEqual({opcode for opcode, _, _ in accepted}, {0xCF, 0xD7})
        self.assertEqual(gaps, {128, 134})

    def test_draw_line(self):
        self.scene.get_ink_color = unittest.mock.Mock()
        self.scene.get_ink_color.return_value = Colors.RED

        poke(self.scene.cpu, 0x2400, [0xFF] * 0x20)
        self.scene.draw_line(0)
        for i in range(self.scene.screen.surface.get_width()):
            self.assertEqual(self.scene.screen.surface.get_at((i, 0)), Colors.RED)
            self.assertNotEqual(self.scene.screen.surface.get_at((i, 1)), Colors.RED)

    def test_draw_line_bit_0_is_the_leftmost_pixel(self):
        poke(self.scene.cpu, 0x2400 + 5 * 32, 0b00000101)
        self.scene.draw_line(5)

        lit = [
            x
            for x in range(8)
            if self.scene.screen.surface.get_at((x, 5)) == Colors.WHITE
        ]
        self.assertEqual(lit, [0, 2])
        self.assertEqual(self.scene.screen.surface.get_at((1, 5)), Colors.BLACK)

    def test_draw_line_maps_each_byte_to_8_pixels(self):
        poke(self.scene.cpu, 0x2400 + 31, 0x80)  # last byte of line 0
        self.scene.draw_line(0)

        self.assertEqual(self.scene.screen.surface.get_at((255, 0)), Colors.WHITE)
        self.assertEqual(self.scene.screen.surface.get_at((247, 0)), Colors.BLACK)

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

    def test_get_ink_color(self):
        color = self.scene.get_ink_color()
        self._test_colors(color)
