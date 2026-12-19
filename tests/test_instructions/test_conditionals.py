"""
Conditional jumps, calls and returns (Jcc, Ccc, Rcc) for every condition
code and flag value (issues #44 and #45).
"""

import unittest

from tests.memory import poke
from xpire.cpus.intel_8080 import Intel8080

# Condition code (bits 3-5 of the opcode): name and flag it tests.
# Even codes are met when the flag is 0, odd codes when it is 1.
CONDITIONS = [
    ("NZ", "Z"),
    ("Z", "Z"),
    ("NC", "C"),
    ("C", "C"),
    ("PO", "P"),
    ("PE", "P"),
    ("P", "S"),
    ("M", "S"),
]

JUMP_BASE = 0xC2
CALL_BASE = 0xC4
RETURN_BASE = 0xC0

START = 0x0100
OPERAND = 0x1234
RETURN_ADDRESS = 0x5678
STACK = 0x2400


class TestConditionals(unittest.TestCase):

    def run_conditional(self, base: int, condition: int, flag_value: bool):
        _, flag = CONDITIONS[condition]
        opcode = base | (condition << 3)

        cpu = Intel8080()
        cpu.PC = START
        cpu.SP = STACK
        poke(cpu, START, bytes([opcode, 0x34, 0x12]))
        poke(cpu, STACK, bytes([0x78, 0x56]))
        setattr(cpu.flags, flag, flag_value)

        cpu.execute_instruction()
        return cpu

    def cases(self):
        for condition, (name, flag) in enumerate(CONDITIONS):
            for flag_value in (False, True):
                met = flag_value == bool(condition & 0x01)
                yield condition, name, flag, flag_value, met

    def test_conditional_jumps(self):
        for condition, name, flag, flag_value, met in self.cases():
            with self.subTest(instruction=f"J{name}", **{flag: flag_value}):
                cpu = self.run_conditional(JUMP_BASE, condition, flag_value)
                self.assertEqual(cpu.PC, OPERAND if met else START + 3)
                self.assertEqual(cpu.SP, STACK)
                self.assertEqual(cpu.cycles, 10)

    def test_conditional_calls(self):
        for condition, name, flag, flag_value, met in self.cases():
            with self.subTest(instruction=f"C{name}", **{flag: flag_value}):
                cpu = self.run_conditional(CALL_BASE, condition, flag_value)
                if met:
                    self.assertEqual(cpu.PC, OPERAND)
                    self.assertEqual(cpu.SP, STACK - 2)
                    self.assertEqual(cpu.read_memory_word(cpu.SP), START + 3)
                    self.assertEqual(cpu.cycles, 17)
                else:
                    self.assertEqual(cpu.PC, START + 3)
                    self.assertEqual(cpu.SP, STACK)
                    self.assertEqual(cpu.cycles, 11)

    def test_conditional_returns(self):
        for condition, name, flag, flag_value, met in self.cases():
            with self.subTest(instruction=f"R{name}", **{flag: flag_value}):
                cpu = self.run_conditional(RETURN_BASE, condition, flag_value)
                if met:
                    self.assertEqual(cpu.PC, RETURN_ADDRESS)
                    self.assertEqual(cpu.SP, STACK + 2)
                    self.assertEqual(cpu.cycles, 11)
                else:
                    self.assertEqual(cpu.PC, START + 1)
                    self.assertEqual(cpu.SP, STACK)
                    self.assertEqual(cpu.cycles, 5)
