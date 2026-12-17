"""
Tests for the per-CPU instruction tables and the AbstractCPU interface.
"""

import unittest

from xpire.cpus.abstract import AbstractCPU
from xpire.cpus.cpu import CPU
from xpire.cpus.intel_8080 import Intel8080
from xpire.exceptions import DuplicateOpcode, UnknownOpcode
from xpire.instructions.manager import InstructionManager as manager


class FakeCPU(AbstractCPU):
    """Minimal CPU that records the instructions it executes."""

    def __init__(self):
        self.executed = []

    def execute_instruction(self) -> None:
        pass

    def execute_interrupt(self, opcode: int) -> bool:
        return False

    def read_memory_byte(self, addr: int) -> int:
        return 0

    def write_memory_byte(self, address: int, value: int) -> None:
        pass


class CPUA(FakeCPU):
    @manager.add_instruction(0x00)
    def a_nop(self):
        self.executed.append("A.nop")

    @manager.add_instruction(0x01, ["X"])
    @manager.add_instruction(0x02, ["Y"])
    def a_load(self, register):
        self.executed.append(f"A.load {register}")


class CPUB(FakeCPU):
    @manager.add_instruction(0x00)
    def b_nop(self):
        self.executed.append("B.nop")


class CPUA2(CPUA):
    @manager.add_instruction(0x01, ["Z"])
    def a2_load(self, register):
        self.executed.append(f"A2.load {register}")

    @manager.add_instruction(0x03)
    def a2_extra(self):
        self.executed.append("A2.extra")


class TestInstructionTables(unittest.TestCase):

    def run_opcodes(self, cpu, *opcodes):
        for opcode in opcodes:
            manager.execute(opcode, cpu)
        return cpu.executed

    def test_cpus_with_the_same_opcode_do_not_collide(self):
        self.assertEqual(self.run_opcodes(CPUA(), 0x00), ["A.nop"])
        self.assertEqual(self.run_opcodes(CPUB(), 0x00), ["B.nop"])

    def test_each_cpu_has_only_its_own_opcodes(self):
        self.assertEqual(set(CPUA.instructions), {0x00, 0x01, 0x02})
        self.assertEqual(set(CPUB.instructions), {0x00})
        self.assertEqual(FakeCPU.instructions, {})
        self.assertEqual(AbstractCPU.instructions, {})

    def test_one_method_can_implement_several_opcodes(self):
        self.assertEqual(self.run_opcodes(CPUA(), 0x01, 0x02), ["A.load X", "A.load Y"])

    def test_subclass_inherits_and_overrides_opcodes(self):
        executed = self.run_opcodes(CPUA2(), 0x00, 0x01, 0x02, 0x03)
        self.assertEqual(executed, ["A.nop", "A2.load Z", "A.load Y", "A2.extra"])
        # The parent's table is unchanged.
        self.assertEqual(self.run_opcodes(CPUA(), 0x01), ["A.load X"])

    def test_duplicate_opcode_in_one_class_raises(self):
        with self.assertRaises(DuplicateOpcode) as context:

            class Broken(FakeCPU):
                @manager.add_instruction(0x10)
                def first(self):
                    pass

                @manager.add_instruction(0x10)
                def second(self):
                    pass

        self.assertEqual(context.exception.opcode, 0x10)
        self.assertEqual(context.exception.cpu_name, "Broken")
        self.assertIn("0x10", context.exception.message)

    def test_unknown_opcode_in_this_cpu_raises(self):
        with self.assertRaises(UnknownOpcode):
            manager.execute(0x03, CPUA())

    def test_intel_8080_inherits_base_cpu_instructions(self):
        self.assertIs(Intel8080.instructions[0x00], CPU.instructions[0x00])
        self.assertIs(Intel8080.instructions[0x76], CPU.instructions[0x76])


class TestAbstractCPU(unittest.TestCase):

    def test_abstract_cpu_cannot_be_instantiated(self):
        with self.assertRaises(TypeError):
            AbstractCPU()

    def test_cpu_missing_part_of_the_interface_cannot_be_instantiated(self):
        class Incomplete(AbstractCPU):
            def execute_instruction(self) -> None:
                pass

        with self.assertRaises(TypeError):
            Incomplete()

    def test_intel_8080_implements_the_interface(self):
        self.assertIsInstance(Intel8080(), AbstractCPU)
