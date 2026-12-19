"""
Exhaustive tests for the 8-bit additions ADD, ADC, ADI and ACI (issue #49).

Each instruction is checked against an independent reference model for
every accumulator value, every operand value and both incoming carries.
"""

import unittest

from tests.memory import poke
from xpire.cpus.intel_8080 import Intel8080

FLAG_S = 0x80
FLAG_Z = 0x40
FLAG_A = 0x10
FLAG_P = 0x04
FLAG_ALWAYS_ONE = 0x02
FLAG_C = 0x01


def reference_add(a: int, b: int, carry: int) -> tuple:
    """Expected (accumulator, flags byte) for A + B + carry on the 8080."""
    result = a + b + carry
    value = result & 0xFF

    flags = FLAG_ALWAYS_ONE
    if value & 0x80:
        flags |= FLAG_S
    if value == 0:
        flags |= FLAG_Z
    if ((a & 0x0F) + (b & 0x0F) + carry) > 0x0F:
        flags |= FLAG_A
    if bin(value).count("1") % 2 == 0:
        flags |= FLAG_P
    if result > 0xFF:
        flags |= FLAG_C
    return value, flags


class TestAddExhaustive(unittest.TestCase):

    def setUp(self):
        self.cpu = Intel8080()
        self.cpu.registers.HL = 0x2000

    def check(self, name, uses_carry, execute):
        """
        ``execute(a, b)`` must leave A = a, place b where the instruction
        reads it, run the instruction and return nothing.
        """
        carries = (0, 1) if uses_carry else (0,)
        mismatches = []
        for carry in carries:
            # The incoming carry must not matter for ADD / ADI.
            for incoming_carry in (carry,) if uses_carry else (0, 1):
                for a in range(0x100):
                    for b in range(0x100):
                        self.cpu.flags.clear_flags()
                        self.cpu.flags.C = bool(incoming_carry)
                        execute(a, b)

                        expected = reference_add(a, b, carry)
                        actual = (self.cpu.registers.A, self.cpu.flags.get_flags())
                        if actual != expected:
                            mismatches.append(
                                f"A=0x{a:02X} B=0x{b:02X} CY={incoming_carry}: "
                                f"got (0x{actual[0]:02X}, 0x{actual[1]:02X}) "
                                f"expected (0x{expected[0]:02X}, 0x{expected[1]:02X})"
                            )
        self.assertEqual(
            mismatches,
            [],
            f"{name}: {len(mismatches)} mismatches, e.g. {mismatches[:5]}",
        )

    def set_accumulator_and_register(self, a, b):
        self.cpu.registers.A = a
        self.cpu.registers.B = b

    def set_accumulator_and_memory(self, a, b):
        self.cpu.registers.A = a
        poke(self.cpu, 0x2000, b)

    def set_accumulator_and_immediate(self, a, b):
        self.cpu.registers.A = a
        self.cpu.PC = 0x0101
        poke(self.cpu, 0x0101, b)

    def test_add_register(self):
        def execute(a, b):
            self.set_accumulator_and_register(a, b)
            self.cpu.add_reg("B")

        self.check("ADD B", False, execute)

    def test_add_memory(self):
        def execute(a, b):
            self.set_accumulator_and_memory(a, b)
            self.cpu.add_m()

        self.check("ADD M", False, execute)

    def test_adi(self):
        def execute(a, b):
            self.set_accumulator_and_immediate(a, b)
            self.cpu.adi_d8()

        self.check("ADI", False, execute)

    def test_adc_register(self):
        def execute(a, b):
            self.set_accumulator_and_register(a, b)
            self.cpu.adc_reg("B")

        self.check("ADC B", True, execute)

    def test_adc_memory(self):
        def execute(a, b):
            self.set_accumulator_and_memory(a, b)
            self.cpu.adc_m()

        self.check("ADC M", True, execute)

    def test_aci(self):
        def execute(a, b):
            self.set_accumulator_and_immediate(a, b)
            self.cpu.aci_d8()

        self.check("ACI", True, execute)

    def test_add_and_adc_accumulator_with_itself(self):
        for carry in (0, 1):
            for a in range(0x100):
                for name, execute, used_carry in (
                    ("ADD A", lambda: self.cpu.add_reg("A"), 0),
                    ("ADC A", lambda: self.cpu.adc_reg("A"), carry),
                ):
                    with self.subTest(instruction=name, A=f"0x{a:02X}", CY=carry):
                        self.cpu.flags.clear_flags()
                        self.cpu.flags.C = bool(carry)
                        self.cpu.registers.A = a
                        execute()
                        self.assertEqual(
                            (self.cpu.registers.A, self.cpu.flags.get_flags()),
                            reference_add(a, a, used_carry),
                        )
