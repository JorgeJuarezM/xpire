"""
Tests for RST, HLT and hardware interrupts (issues #43 and #51).
"""

import unittest

from tests.memory import poke
from xpire.cpus.intel_8080 import Intel8080

RST_VECTORS = {
    0xC7: 0x00,
    0xCF: 0x08,
    0xD7: 0x10,
    0xDF: 0x18,
    0xE7: 0x20,
    0xEF: 0x28,
    0xF7: 0x30,
    0xFF: 0x38,
}

HLT = 0x76
EI = 0xFB
NOP = 0x00
RET = 0xC9


class InterruptTestCase(unittest.TestCase):
    def setUp(self):
        self.cpu = Intel8080()
        self.cpu.PC = 0x0100
        self.cpu.SP = 0x2400

    def load(self, *program: int) -> None:
        poke(self.cpu, 0x0100, bytes(program))

    def stacked_return_address(self) -> int:
        return self.cpu.read_memory_word(self.cpu.SP)


class TestRstInstruction(InterruptTestCase):

    def test_rst_always_executes(self):
        for opcode, vector in RST_VECTORS.items():
            for interrupts_enabled in (False, True):
                with self.subTest(opcode=f"0x{opcode:02X}", ei=interrupts_enabled):
                    self.setUp()
                    self.cpu.interrupts_enabled = interrupts_enabled
                    self.load(opcode)

                    self.cpu.execute_instruction()

                    self.assertEqual(self.cpu.PC, vector)
                    self.assertEqual(self.cpu.SP, 0x23FE)
                    self.assertEqual(self.stacked_return_address(), 0x0101)
                    self.assertEqual(self.cpu.cycles, 11)
                    # As an instruction, RST does not change INTE.
                    self.assertEqual(self.cpu.interrupts_enabled, interrupts_enabled)


class TestHardwareInterrupts(InterruptTestCase):

    def test_interrupt_ignored_when_disabled(self):
        self.cpu.interrupts_enabled = False

        accepted = self.cpu.execute_interrupt(0xCF)

        self.assertFalse(accepted)
        self.assertEqual(self.cpu.PC, 0x0100)
        self.assertEqual(self.cpu.SP, 0x2400)
        self.assertEqual(self.cpu.cycles, 0)

    def test_interrupt_accepted_when_enabled(self):
        self.cpu.interrupts_enabled = True

        accepted = self.cpu.execute_interrupt(0xD7)

        self.assertTrue(accepted)
        self.assertEqual(self.cpu.PC, 0x10)
        self.assertEqual(self.stacked_return_address(), 0x0100)
        self.assertFalse(self.cpu.interrupts_enabled)
        self.assertEqual(self.cpu.cycles, 11)

    def test_second_interrupt_ignored_until_reenabled(self):
        self.cpu.interrupts_enabled = True
        self.assertTrue(self.cpu.execute_interrupt(0xCF))
        self.assertFalse(self.cpu.execute_interrupt(0xD7))
        self.assertEqual(self.cpu.PC, 0x08)


class TestHalt(InterruptTestCase):

    def test_hlt_halts_cpu(self):
        self.load(HLT)

        self.cpu.execute_instruction()

        self.assertTrue(self.cpu.halted)
        self.assertEqual(self.cpu.PC, 0x0101)
        self.assertEqual(self.cpu.cycles, 7)

    def test_halted_cpu_does_not_execute_instructions(self):
        self.load(HLT, 0x3C)  # HLT ; INR A

        for _ in range(10):
            self.cpu.execute_instruction()

        self.assertTrue(self.cpu.halted)
        self.assertEqual(self.cpu.PC, 0x0101)
        self.assertEqual(self.cpu.registers.A, 0x00)

    def test_halted_cpu_keeps_consuming_cycles(self):
        self.load(HLT)
        self.cpu.execute_instruction()
        self.cpu.cycles = 0

        self.cpu.execute_instruction()

        self.assertEqual(self.cpu.cycles, Intel8080.HALTED_STEP_CYCLES)

    def test_interrupt_resumes_halted_cpu(self):
        # EI ; HLT ; INR A        and at 0x08: RET
        self.load(EI, HLT, 0x3C)
        poke(self.cpu, 0x08, RET)
        self.cpu.execute_instruction()  # EI
        self.cpu.execute_instruction()  # HLT
        self.assertTrue(self.cpu.halted)

        self.assertTrue(self.cpu.execute_interrupt(0xCF))
        self.assertFalse(self.cpu.halted)
        self.assertEqual(self.cpu.PC, 0x08)
        self.assertEqual(self.stacked_return_address(), 0x0102)

        self.cpu.execute_instruction()  # RET
        self.cpu.execute_instruction()  # INR A
        self.assertEqual(self.cpu.PC, 0x0103)
        self.assertEqual(self.cpu.registers.A, 0x01)

    def test_interrupt_does_not_resume_when_disabled(self):
        self.load(HLT)
        self.cpu.execute_instruction()

        self.assertFalse(self.cpu.execute_interrupt(0xCF))
        self.assertTrue(self.cpu.halted)
        self.assertEqual(self.cpu.PC, 0x0101)


class TestIntLine(InterruptTestCase):
    """The INT input: sampled before each instruction, held by the board."""

    def test_int_waits_while_interrupts_are_disabled(self):
        self.load(NOP, NOP)
        self.cpu.int_line = True
        self.cpu.execute_instruction()
        self.assertEqual(self.cpu.PC, 0x0101)
        self.assertTrue(self.cpu.int_line)

    def test_the_acknowledge_gives_the_instruction(self):
        self.load(NOP)
        self.cpu.interrupts_enabled = True
        self.cpu.int_line = True
        self.cpu.interrupt_acknowledge = lambda: 0xD7  # RST 2
        self.cpu.execute_instruction()
        self.assertEqual(self.cpu.PC, 0x10)
        self.assertEqual(self.stacked_return_address(), 0x0100)
        self.assertFalse(self.cpu.interrupts_enabled)

    def test_an_undriven_data_bus_reads_rst_7(self):
        self.load(NOP)
        self.cpu.interrupts_enabled = True
        self.cpu.int_line = True
        self.cpu.execute_instruction()
        self.assertEqual(self.cpu.PC, 0x38)

    def test_interrupts_are_taken_after_the_instruction_after_ei(self):
        self.load(EI, NOP, NOP)
        self.cpu.int_line = True
        self.cpu.interrupt_acknowledge = lambda: 0xCF
        self.cpu.execute_instruction()  # EI
        self.cpu.execute_instruction()  # NOP: still runs
        self.assertEqual(self.cpu.PC, 0x0102)
        self.cpu.execute_instruction()  # the interrupt
        self.assertEqual(self.cpu.PC, 0x08)
        self.assertEqual(self.stacked_return_address(), 0x0102)

    def test_int_wakes_a_halted_cpu(self):
        self.load(EI, HLT)
        self.cpu.interrupt_acknowledge = lambda: 0xCF
        for _ in range(3):
            self.cpu.execute_instruction()
        self.assertTrue(self.cpu.halted)
        self.cpu.int_line = True
        self.cpu.execute_instruction()
        self.assertFalse(self.cpu.halted)
        self.assertEqual(self.cpu.PC, 0x08)
        self.assertEqual(self.stacked_return_address(), 0x0102)
