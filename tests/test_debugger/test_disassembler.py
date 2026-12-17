"""
Tests for the Intel 8080 disassembler.
"""

import unittest

import suite8080.dis80 as dis80

from xpire.cpus.intel_8080 import Intel8080
from xpire.debugger.disassembler import (
    TABLE,
    decode,
    disassemble,
    disassemble_around,
)


def reader(data: bytes, base: int = 0):
    memory = bytearray(0x10000)
    memory[base : base + len(data)] = data
    return memory.__getitem__


class TestTable(unittest.TestCase):

    def test_every_opcode_has_a_mnemonic(self):
        self.assertEqual(len(TABLE), 0x100)
        for opcode, (text, size) in enumerate(TABLE):
            with self.subTest(opcode=f"0x{opcode:02X}"):
                self.assertTrue(text)
                self.assertIn(size, (1, 2, 3))

    def test_sizes_match_suite8080(self):
        for opcode, (text, size) in enumerate(TABLE):
            with self.subTest(opcode=f"0x{opcode:02X}", text=text):
                self.assertEqual(size, dis80.instructions[opcode][1])

    def test_every_implemented_opcode_is_known(self):
        self.assertEqual(set(Intel8080.instructions), set(range(0x100)))

    def test_undocumented_opcodes_are_marked(self):
        marked = {opcode for opcode, (text, _) in enumerate(TABLE) if text[0] == "*"}
        expected = {0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x38}
        expected |= {0xCB, 0xD9, 0xDD, 0xED, 0xFD}
        self.assertEqual(marked, expected)


class TestDecode(unittest.TestCase):

    def assertDecodes(self, data, text):
        instruction = decode(reader(bytes(data)), 0)
        self.assertEqual(instruction.text, text)
        self.assertEqual(instruction.data, bytes(data))
        self.assertEqual(instruction.size, len(data))

    def test_documented_instructions(self):
        cases = [
            ([0x00], "NOP"),
            ([0x01, 0x34, 0x12], "LXI B,0x1234"),
            ([0x31, 0x00, 0x24], "LXI SP,0x2400"),
            ([0x09], "DAD B"),
            ([0x0A], "LDAX B"),
            ([0x22, 0x00, 0x20], "SHLD 0x2000"),
            ([0x3A, 0xEA, 0x20], "LDA 0x20EA"),
            ([0x2B], "DCX H"),
            ([0x34], "INR M"),
            ([0x3D], "DCR A"),
            ([0x06, 0xFF], "MVI B,0xFF"),
            ([0x27], "DAA"),
            ([0x41], "MOV B,C"),
            ([0x77], "MOV M,A"),
            ([0x76], "HLT"),
            ([0x86], "ADD M"),
            ([0xBF], "CMP A"),
            ([0xC0], "RNZ"),
            ([0xF8], "RM"),
            ([0xC1], "POP B"),
            ([0xF1], "POP PSW"),
            ([0xC9], "RET"),
            ([0xE9], "PCHL"),
            ([0xF9], "SPHL"),
            ([0xC2, 0x00, 0x10], "JNZ 0x1000"),
            ([0xC3, 0xD4, 0x18], "JMP 0x18D4"),
            ([0xD3, 0x03], "OUT 0x03"),
            ([0xDB, 0x01], "IN 0x01"),
            ([0xE3], "XTHL"),
            ([0xEB], "XCHG"),
            ([0xF3], "DI"),
            ([0xFB], "EI"),
            ([0xCC, 0x00, 0x10], "CZ 0x1000"),
            ([0xC5], "PUSH B"),
            ([0xF5], "PUSH PSW"),
            ([0xCD, 0xCD, 0x17], "CALL 0x17CD"),
            ([0xE6, 0x0F], "ANI 0x0F"),
            ([0xFE, 0x01], "CPI 0x01"),
            ([0xCF], "RST 1"),
            ([0xFF], "RST 7"),
        ]
        for data, text in cases:
            with self.subTest(text=text):
                self.assertDecodes(data, text)

    def test_undocumented_aliases(self):
        self.assertDecodes([0x08], "*NOP")
        self.assertDecodes([0xCB, 0x00, 0x10], "*JMP 0x1000")
        self.assertDecodes([0xD9], "*RET")
        self.assertDecodes([0xFD, 0x00, 0x10], "*CALL 0x1000")

    def test_operands_wrap_around_the_address_space(self):
        memory = bytearray(0x10000)
        memory[0xFFFF], memory[0x0000], memory[0x0001] = 0xC3, 0x34, 0x12
        instruction = decode(memory.__getitem__, 0xFFFF)
        self.assertEqual(instruction.text, "JMP 0x1234")
        self.assertEqual(instruction.address, 0xFFFF)


class TestDisassemble(unittest.TestCase):

    def setUp(self):
        # 0000 NOP / 0001 LXI H,0x2000 / 0004 MVI A,0x01 / 0006 NOP / 0007 NOP
        self.read = reader(bytes([0x00, 0x21, 0x00, 0x20, 0x3E, 0x01, 0x00, 0x00]))

    def addresses(self, instructions):
        return [instruction.address for instruction in instructions]

    def test_disassemble_consecutive_instructions(self):
        self.assertEqual(self.addresses(disassemble(self.read, 0, 4)), [0, 1, 4, 6])

    def test_around_pc_keeps_instructions_before_and_after(self):
        around = disassemble_around(self.read, 4, before=2, after=2)
        self.assertEqual(self.addresses(around), [0, 1, 4, 6, 7])

    def test_around_pc_limits_the_instructions_before(self):
        around = disassemble_around(self.read, 6, before=1, after=0)
        self.assertEqual(self.addresses(around), [4, 6])

    def test_around_pc_at_zero(self):
        around = disassemble_around(self.read, 0, before=5, after=1)
        self.assertEqual(self.addresses(around), [0, 1])

    def test_around_pc_without_instructions_before(self):
        self.assertEqual(
            self.addresses(disassemble_around(self.read, 4, before=0, after=1)),
            [4, 6],
        )

    def test_around_pc_that_no_decoding_reaches(self):
        # 0x0000 is LXI (3 bytes), so decoding from 0 skips 0x0001.
        read = reader(bytes([0x01, 0x00, 0x00, 0x00]))
        self.assertEqual(
            self.addresses(disassemble_around(read, 1, before=3, after=1)), [1, 2]
        )
