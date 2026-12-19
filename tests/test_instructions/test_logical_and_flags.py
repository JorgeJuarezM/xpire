"""
Logical instructions (ANA, ORA, XRA and their immediate/memory forms), the
flags register layout, and program counter wrap-around (issue #53).
"""

import unittest

from tests.memory import peek, poke
from xpire.cpus.intel_8080 import Intel8080

FLAG_S = 0x80
FLAG_Z = 0x40
FLAG_A = 0x10
FLAG_P = 0x04
FLAG_ALWAYS_ONE = 0x02


def reference_logic(result: int, aux_carry: bool) -> int:
    flags = FLAG_ALWAYS_ONE
    flags |= FLAG_S if result & 0x80 else 0
    flags |= FLAG_Z if result == 0 else 0
    flags |= FLAG_P if bin(result).count("1") % 2 == 0 else 0
    flags |= FLAG_A if aux_carry else 0
    return flags  # C is always reset


OPERATIONS = {
    "AND": (lambda a, b: a & b, lambda a, b: bool((a | b) & 0x08)),
    "OR": (lambda a, b: a | b, lambda a, b: False),
    "XOR": (lambda a, b: a ^ b, lambda a, b: False),
}


class TestLogicalExhaustive(unittest.TestCase):

    def setUp(self):
        self.cpu = Intel8080()
        self.cpu.registers.HL = 0x2000

    def check(self, name, operation, execute):
        compute, aux_carry = OPERATIONS[operation]
        mismatches = []
        for incoming_flags in (0x00, 0xFF):
            for a in range(0x100):
                for b in range(0x100):
                    self.cpu.flags.set_flags(incoming_flags)
                    self.cpu.registers.A = a
                    execute(b)

                    result = compute(a, b)
                    expected = (result, reference_logic(result, aux_carry(a, b)))
                    actual = (self.cpu.registers.A, self.cpu.flags.get_flags())
                    if actual != expected:
                        mismatches.append(
                            f"A=0x{a:02X} B=0x{b:02X} F=0x{incoming_flags:02X}: "
                            f"got {actual} expected {expected}"
                        )
        self.assertEqual(
            mismatches,
            [],
            f"{name}: {len(mismatches)} mismatches, e.g. {mismatches[:3]}",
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

    def immediate(self, method):
        def execute(b):
            self.cpu.PC = 0x0101
            poke(self.cpu, 0x0101, b)
            method()

        return execute

    def test_and(self):
        self.check("ANA B", "AND", self.register(self.cpu.ana_reg))
        self.check("ANA M", "AND", self.memory(self.cpu.and_memory_to_accumulator))
        self.check("ANI", "AND", self.immediate(self.cpu.ani_d8))

    def test_or(self):
        self.check("ORA B", "OR", self.register(self.cpu.ora_reg))
        self.check("ORA M", "OR", self.memory(self.cpu.ora_m))
        self.check("ORI", "OR", self.immediate(self.cpu.ori_d8))

    def test_xor(self):
        self.check("XRA B", "XOR", self.register(self.cpu.xra))
        self.check("XRA M", "XOR", self.memory(self.cpu.xra_m))
        self.check("XRI", "XOR", self.immediate(self.cpu.xri_d8))


class TestFlagsRegister(unittest.TestCase):

    def test_pop_psw_keeps_fixed_bits(self):
        cpu = Intel8080()
        cpu.SP = 0x2400
        for value in range(0x100):
            with self.subTest(flags=f"0x{value:02X}"):
                cpu.SP = 0x2400
                poke(cpu, 0x2400, value)  # flags byte
                poke(cpu, 0x2401, 0x12)  # accumulator
                cpu.pop_psw()

                self.assertEqual(cpu.registers.A, 0x12)
                # Bit 1 always set, bits 3 and 5 always reset.
                self.assertEqual(cpu.flags.get_flags(), (value & 0xD7) | 0x02)

    def test_push_psw_after_pop_psw(self):
        cpu = Intel8080()
        cpu.SP = 0x2400
        poke(cpu, 0x2400, 0xFF)
        poke(cpu, 0x2401, 0x34)
        cpu.pop_psw()
        cpu.push_psw()

        self.assertEqual(peek(cpu, 0x2400), 0xD7)
        self.assertEqual(peek(cpu, 0x2401), 0x34)


class TestProgramCounterWrap(unittest.TestCase):

    def test_pc_wraps_after_0xffff(self):
        cpu = Intel8080()
        cpu.PC = 0xFFFF
        poke(cpu, 0xFFFF, 0x00)  # NOP

        cpu.execute_instruction()

        self.assertEqual(cpu.PC, 0x0000)

    def test_operand_fetch_wraps(self):
        cpu = Intel8080()
        cpu.PC = 0xFFFE
        poke(cpu, 0xFFFE, 0xC3)  # JMP a16, low byte at 0xFFFF, high at 0x0000
        poke(cpu, 0xFFFF, 0x34)
        poke(cpu, 0x0000, 0x12)

        cpu.execute_instruction()

        self.assertEqual(cpu.PC, 0x1234)

    def test_call_at_end_of_memory_pushes_wrapped_return_address(self):
        cpu = Intel8080()
        cpu.SP = 0x2400
        cpu.PC = 0xFFFD
        poke(cpu, 0xFFFD, 0xCD)  # CALL 0x1234
        poke(cpu, 0xFFFE, 0x34)
        poke(cpu, 0xFFFF, 0x12)

        cpu.execute_instruction()

        self.assertEqual(cpu.PC, 0x1234)
        self.assertEqual(cpu.read_memory_word(cpu.SP), 0x0000)
