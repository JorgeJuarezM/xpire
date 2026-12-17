"""
InstructionManager class.

Instructions are methods of a CPU class tagged with ``add_instruction``. Each
CPU class gets its own instruction table, built when the class is defined
(see ``AbstractCPU.__init_subclass__``), so several CPUs can use the same
opcodes without colliding.

A table maps each opcode to a tuple with the instruction handler and the
registers passed to it.
"""

from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Tuple

from xpire.exceptions import DuplicateOpcode, UnknownOpcode

if TYPE_CHECKING:  # pragma: no cover
    from xpire.cpus.abstract import AbstractCPU

InstructionTable = Dict[int, Tuple[Callable, List[str]]]

# Attribute where add_instruction stores the (opcode, registers) pairs of a
# method. A method can implement several opcodes.
OPCODES_ATTRIBUTE = "_instruction_opcodes"


class InstructionManager:
    """InstructionManager class."""

    @staticmethod
    def add_instruction(opcode: int, registers: Optional[List[str]] = None) -> Callable:
        """
        Tag a CPU method as the handler of an instruction.

        The method is added to its class's instruction table when the class is
        defined.

        Args:
            opcode (int): The opcode of the instruction.
            registers (Optional[List[str]], optional): The registers passed to
                the handler. Defaults to None.

        Returns:
            Callable: The decorator.
        """

        def wrapper(func):
            opcodes = func.__dict__.setdefault(OPCODES_ATTRIBUTE, [])
            opcodes.append((opcode, registers or []))
            return func

        return wrapper

    @staticmethod
    def build_table(cpu_class: type) -> InstructionTable:
        """
        Build the instruction table of a CPU class.

        The table starts as a copy of the parent classes' tables; the class's
        own instructions are added on top and may override inherited opcodes.

        Raises:
            DuplicateOpcode: If the class defines the same opcode twice.
        """
        table: InstructionTable = {}
        for base in reversed(cpu_class.__mro__[1:]):
            table.update(getattr(base, "instructions", {}))

        own: InstructionTable = {}
        for name, attribute in vars(cpu_class).items():
            for opcode, registers in getattr(attribute, OPCODES_ATTRIBUTE, ()):
                if opcode in own:
                    raise DuplicateOpcode(opcode, cpu_class.__name__)
                own[opcode] = attribute, registers

        table.update(own)
        return table

    @staticmethod
    def execute(opcode: int, cpu: "AbstractCPU") -> None:
        """
        Execute an instruction with the CPU's instruction table.

        Args:
            opcode (int): The opcode of the instruction.
            cpu (AbstractCPU): The CPU object.

        Raises:
            UnknownOpcode: If the opcode is unknown.
        """
        try:
            handler, registers = cpu.instructions[opcode]
        except KeyError:
            raise UnknownOpcode(opcode) from None
        handler(cpu, *registers)
