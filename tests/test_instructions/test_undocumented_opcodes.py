"""
Undocumented Intel 8080 opcodes behave exactly like their documented
counterparts (issue #52).
"""

import unittest

from tests.memory import peek, poke
from xpire.cpus.intel_8080 import Intel8080
from xpire.exceptions import UnknownOpcode
from xpire.instructions.manager import InstructionManager

ALIASES = {
    0x08: 0x00,  # NOP
    0x10: 0x00,
    0x18: 0x00,
    0x20: 0x00,
    0x28: 0x00,
    0x30: 0x00,
    0x38: 0x00,
    0xCB: 0xC3,  # JMP a16
    0xD9: 0xC9,  # RET
    0xDD: 0xCD,  # CALL a16
    0xED: 0xCD,
    0xFD: 0xCD,
}

START = 0x0100
STACK = 0x2400


def run(opcode: int) -> Intel8080:
    cpu = Intel8080()
    cpu.PC = START
    cpu.SP = STACK
    cpu.registers.BC = 0x1122
    cpu.registers.DE = 0x3344
    cpu.registers.HL = 0x5566
    cpu.registers.A = 0x77
    poke(cpu, START, bytes([opcode, 0x34, 0x12]))
    poke(cpu, STACK, bytes([0x78, 0x56]))

    cpu.execute_instruction()
    return cpu


def state(cpu: Intel8080) -> dict:
    registers = cpu.registers
    return {
        "PC": cpu.PC,
        "SP": cpu.SP,
        "A": registers.A,
        "BC": registers.BC,
        "DE": registers.DE,
        "HL": registers.HL,
        "flags": cpu.flags.get_flags(),
        "cycles": cpu.cycles,
        "stack": bytes(peek(cpu, STACK + i) for i in range(-2, 2)),
    }


class TestUndocumentedOpcodes(unittest.TestCase):

    def test_aliases_match_documented_instructions(self):
        for alias, documented in ALIASES.items():
            with self.subTest(alias=f"0x{alias:02X}", documented=f"0x{documented:02X}"):
                self.assertEqual(state(run(alias)), state(run(documented)))

    def test_unknown_opcode_raises_domain_exception(self):
        unregistered = 0x100
        self.assertNotIn(unregistered, Intel8080.instructions)

        with self.assertRaises(UnknownOpcode) as context:
            InstructionManager.execute(unregistered, Intel8080())

        self.assertEqual(context.exception.opcode, unregistered)
        self.assertIn("0x100", context.exception.message)
