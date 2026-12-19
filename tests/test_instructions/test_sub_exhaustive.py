"""
Exhaustive tests for SUB, SBB, SUI, SBI, CMP, CPI, INR and DCR
(issues #46 and #47).

Each instruction is checked against an independent reference model for
every accumulator value, every operand value and both incoming carries.
"""

import unittest

from tests.memory import peek, poke
from xpire.cpus.intel_8080 import Intel8080

FLAG_S = 0x80
FLAG_Z = 0x40
FLAG_A = 0x10
FLAG_P = 0x04
FLAG_ALWAYS_ONE = 0x02
FLAG_C = 0x01


def szp_flags(value: int) -> int:
    flags = FLAG_ALWAYS_ONE
    if value & 0x80:
        flags |= FLAG_S
    if value == 0:
        flags |= FLAG_Z
    if bin(value).count("1") % 2 == 0:
        flags |= FLAG_P
    return flags


def reference_sub(a: int, b: int, borrow: int) -> tuple:
    """Expected (result, flags byte) for A - B - borrow on the 8080."""
    result = a - b - borrow
    value = result & 0xFF
    flags = szp_flags(value)
    # AC is set when the low nibble does NOT borrow.
    if (a & 0x0F) - (b & 0x0F) - borrow >= 0:
        flags |= FLAG_A
    if result < 0:
        flags |= FLAG_C
    return value, flags


def reference_inr(value: int, carry: int) -> tuple:
    result = (value + 1) & 0xFF
    flags = szp_flags(result) | (FLAG_C if carry else 0)
    if (value & 0x0F) == 0x0F:
        flags |= FLAG_A
    return result, flags


def reference_dcr(value: int, carry: int) -> tuple:
    result = (value - 1) & 0xFF
    flags = szp_flags(result) | (FLAG_C if carry else 0)
    if (value & 0x0F) != 0x00:
        flags |= FLAG_A
    return result, flags


class TestSubtractionExhaustive(unittest.TestCase):

    def setUp(self):
        self.cpu = Intel8080()
        self.cpu.registers.HL = 0x2000

    def check(self, name, execute, uses_borrow, keeps_accumulator=False):
        """
        ``execute(a, b)`` runs the instruction with A = a and operand b.
        """
        mismatches = []
        for incoming_carry in (0, 1):
            borrow = incoming_carry if uses_borrow else 0
            for a in range(0x100):
                for b in range(0x100):
                    self.cpu.flags.clear_flags()
                    self.cpu.flags.C = bool(incoming_carry)
                    self.cpu.registers.A = a
                    execute(b)

                    result, flags = reference_sub(a, b, borrow)
                    expected = (a if keeps_accumulator else result, flags)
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

    def register(self, method):
        def execute(b):
            self.cpu.registers.B = b
            method("B")

        return execute

    def memory(self, method):
        def execute(b):
            poke(self.cpu, 0x2000, b)
            method()

        return execute

    def immediate(self, method, *args):
        def execute(b):
            self.cpu.PC = 0x0101
            poke(self.cpu, 0x0101, b)
            method(*args)

        return execute

    def test_sub(self):
        self.check("SUB B", self.register(self.cpu.sub_reg), uses_borrow=False)
        self.check("SUB M", self.memory(self.cpu.sub_m), uses_borrow=False)
        self.check("SUI", self.immediate(self.cpu.sui_d8), uses_borrow=False)

    def test_sbb(self):
        self.check("SBB B", self.register(self.cpu.sbb_reg), uses_borrow=True)
        self.check("SBB M", self.memory(self.cpu.sbb_m), uses_borrow=True)
        self.check("SBI", self.immediate(self.cpu.sbi_d8), uses_borrow=True)

    def test_cmp(self):
        self.check(
            "CMP B",
            self.register(self.cpu.cmp_reg),
            uses_borrow=False,
            keeps_accumulator=True,
        )
        self.check(
            "CMP M",
            self.memory(self.cpu.cmp_m),
            uses_borrow=False,
            keeps_accumulator=True,
        )
        self.check(
            "CPI",
            self.immediate(self.cpu.cpi_d8, "A"),
            uses_borrow=False,
            keeps_accumulator=True,
        )

    def test_sub_and_sbb_accumulator_with_itself(self):
        for carry in (0, 1):
            for a in range(0x100):
                for name, method, borrow in (
                    ("SUB A", self.cpu.sub_reg, 0),
                    ("SBB A", self.cpu.sbb_reg, carry),
                    ("CMP A", self.cpu.cmp_reg, 0),
                ):
                    with self.subTest(instruction=name, A=f"0x{a:02X}", CY=carry):
                        self.cpu.flags.clear_flags()
                        self.cpu.flags.C = bool(carry)
                        self.cpu.registers.A = a
                        method("A")

                        result, flags = reference_sub(a, a, borrow)
                        if name == "CMP A":
                            result = a
                        self.assertEqual(
                            (self.cpu.registers.A, self.cpu.flags.get_flags()),
                            (result, flags),
                        )


class TestIncrementDecrementExhaustive(unittest.TestCase):

    def setUp(self):
        self.cpu = Intel8080()
        self.cpu.registers.HL = 0x2000

    def check(self, reference, read, write, execute):
        for carry in (0, 1):
            for value in range(0x100):
                with self.subTest(value=f"0x{value:02X}", CY=carry):
                    self.cpu.flags.clear_flags()
                    self.cpu.flags.C = bool(carry)
                    write(value)
                    execute()
                    self.assertEqual(
                        (read(), self.cpu.flags.get_flags()),
                        reference(value, carry),
                    )

    def set_b(self, value):
        self.cpu.registers.B = value

    def set_m(self, value):
        poke(self.cpu, 0x2000, value)

    def test_inr_register(self):
        self.check(
            reference_inr,
            lambda: self.cpu.registers.B,
            self.set_b,
            lambda: self.cpu.inr_reg("B"),
        )

    def test_inr_memory(self):
        self.check(
            reference_inr, lambda: peek(self.cpu, 0x2000), self.set_m, self.cpu.inr_m
        )

    def test_dcr_register(self):
        self.check(
            reference_dcr,
            lambda: self.cpu.registers.B,
            self.set_b,
            lambda: self.cpu.dcr_reg("B"),
        )

    def test_dcr_memory(self):
        self.check(
            reference_dcr, lambda: peek(self.cpu, 0x2000), self.set_m, self.cpu.dcr_m
        )
