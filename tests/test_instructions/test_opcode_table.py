"""
Opcode-level checks for the Intel 8080: every opcode is implemented and
takes the number of cycles stated in the Intel 8080 datasheet.

Tests marked with ``expectedFailure`` document known bugs. When a fix makes
one of them pass, unittest reports an "unexpected success": remove the
decorator in that same PR.
"""

import unittest

from xpire.cpus.intel_8080 import Intel8080
from xpire.instructions.manager import InstructionManager

# Cycles for every opcode. For conditional CALL and RET this is the value
# when the condition is NOT met; when it is met they take 6 more cycles.
# Undocumented opcodes behave like their documented aliases.
# fmt: off
OPCODE_CYCLES = [
    #  0   1   2   3   4   5   6   7   8   9   A   B   C   D   E   F
       4, 10,  7,  5,  5,  5,  7,  4,  4, 10,  7,  5,  5,  5,  7,  4,  # 0
       4, 10,  7,  5,  5,  5,  7,  4,  4, 10,  7,  5,  5,  5,  7,  4,  # 1
       4, 10, 16,  5,  5,  5,  7,  4,  4, 10, 16,  5,  5,  5,  7,  4,  # 2
       4, 10, 13,  5, 10, 10, 10,  4,  4, 10, 13,  5,  5,  5,  7,  4,  # 3
       5,  5,  5,  5,  5,  5,  7,  5,  5,  5,  5,  5,  5,  5,  7,  5,  # 4
       5,  5,  5,  5,  5,  5,  7,  5,  5,  5,  5,  5,  5,  5,  7,  5,  # 5
       5,  5,  5,  5,  5,  5,  7,  5,  5,  5,  5,  5,  5,  5,  7,  5,  # 6
       7,  7,  7,  7,  7,  7,  7,  7,  5,  5,  5,  5,  5,  5,  7,  5,  # 7
       4,  4,  4,  4,  4,  4,  7,  4,  4,  4,  4,  4,  4,  4,  7,  4,  # 8
       4,  4,  4,  4,  4,  4,  7,  4,  4,  4,  4,  4,  4,  4,  7,  4,  # 9
       4,  4,  4,  4,  4,  4,  7,  4,  4,  4,  4,  4,  4,  4,  7,  4,  # A
       4,  4,  4,  4,  4,  4,  7,  4,  4,  4,  4,  4,  4,  4,  7,  4,  # B
       5, 10, 10, 10, 11, 11,  7, 11,  5, 10, 10, 10, 11, 17,  7, 11,  # C
       5, 10, 10, 10, 11, 11,  7, 11,  5, 10, 10, 10, 11, 17,  7, 11,  # D
       5, 10, 10, 18, 11, 11,  7, 11,  5,  5, 10,  4, 11, 17,  7, 11,  # E
       5, 10, 10,  4, 11, 11,  7, 11,  5,  5, 10,  4, 11, 17,  7, 11,  # F
]
# fmt: on

CONDITIONAL_EXTRA_CYCLES = 6


def is_conditional_call_or_return(opcode: int) -> bool:
    return opcode & 0xC7 in (0xC0, 0xC4)


def condition_met(opcode: int, flags_set: bool) -> bool:
    """
    Condition code in bits 3-5: NZ, Z, NC, C, PO, PE, P, M.
    Odd codes (Z, C, PE, M) are met when the flag is set.
    """
    condition = (opcode >> 3) & 0x07
    return bool(condition & 0x01) == flags_set


class StubBus:
    def read(self, port: int) -> int:
        return 0x00

    def write(self, port: int, value: int) -> None:
        pass


def execute_single(opcode: int, flags_set: bool) -> int:
    """Execute ``opcode`` once (operands are zero) and return its cycles."""
    cpu = Intel8080()
    cpu.bus = StubBus()
    cpu.PC = 0x0100
    cpu.SP = 0x2400
    cpu.registers.BC = 0x2000
    cpu.registers.DE = 0x2000
    cpu.registers.HL = 0x2000
    for flag in ("C", "P", "A", "Z", "S"):
        setattr(cpu.flags, flag, flags_set)
    cpu.memory[cpu.PC] = opcode

    cpu.cycles = 0
    cpu.execute_instruction()
    return cpu.cycles


class TestOpcodeTable(unittest.TestCase):

    def test_reference_table_has_256_entries(self):
        self.assertEqual(len(OPCODE_CYCLES), 0x100)

    @unittest.expectedFailure  # Missing RST 0 and undocumented aliases: #52
    def test_all_opcodes_are_implemented(self):
        missing = sorted(set(range(0x100)) - set(InstructionManager.instructions))
        self.assertEqual(
            missing,
            [],
            "Missing opcodes: " + ", ".join(f"0x{op:02X}" for op in missing),
        )

    @unittest.expectedFailure  # Wrong cycles, conditions and missing opcodes: #43, #44, #45, #50, #51, #52
    def test_opcode_cycles(self):
        for opcode, base_cycles in enumerate(OPCODE_CYCLES):
            for flags_set in (False, True):
                expected = base_cycles
                if is_conditional_call_or_return(opcode) and condition_met(
                    opcode, flags_set
                ):
                    expected += CONDITIONAL_EXTRA_CYCLES

                with self.subTest(opcode=f"0x{opcode:02X}", flags_set=flags_set):
                    self.assertEqual(execute_single(opcode, flags_set), expected)
