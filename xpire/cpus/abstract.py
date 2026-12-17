"""Abstract class for CPU emulator"""

from abc import ABC, abstractmethod
from typing import ClassVar

from xpire.instructions.manager import InstructionManager, InstructionTable


class AbstractCPU(ABC):
    """
    Abstract class for CPU emulator.

    It defines the interface the machines (scenes) use to drive a CPU. Each
    subclass gets its own instruction table in ``instructions``, built from
    the methods tagged with ``InstructionManager.add_instruction``.
    """

    PC: int
    SP: int
    interrupts_enabled: bool
    cycles: int

    instructions: ClassVar[InstructionTable] = {}

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        cls.instructions = InstructionManager.build_table(cls)

    @abstractmethod
    def execute_instruction(self) -> None:
        """Fetch and execute the next instruction."""

    @abstractmethod
    def execute_interrupt(self, opcode: int) -> bool:
        """Request an interrupt; return True if it was accepted."""

    @abstractmethod
    def read_memory_byte(self, addr: int) -> int:
        """Read a byte from memory."""

    @abstractmethod
    def write_memory_byte(self, address: int, value: int) -> None:
        """Write a byte to memory."""
