"""
CPU module for the CPU emulator.

This module defines the CPU class, which represents the CPU emulator.
It provides methods to read and write memory cells, and to execute
instructions.

The CPU has no memory of its own: as on the hardware, it reads and writes
through the memory bus (``memory_bus``), and the machine decides which chip
answers at each address by mapping its chips on the bus.
"""

from typing import Callable

import xpire.instructions.common as OPCodes
from xpire.cpus.abstract import AbstractCPU
from xpire.devices.bus import Bus
from xpire.devices.memory import RAM, MemoryBus
from xpire.exceptions import UnknownOpcode
from xpire.flags import FlagsManager
from xpire.instructions.manager import InstructionManager as manager
from xpire.registers.intel_8080 import Registers
from xpire.utils import join_bytes

# RST 7: what the CPU reads from a data bus that nothing drives.
RST_7 = 0xFF


class CPU(AbstractCPU):
    """
    CPU class for the CPU emulator.

    This class represents the CPU emulator.
    It provides methods to read and write memory cells, and to execute
    instructions.
    """

    PC: int
    SP: int

    halted: bool
    interrupts_enabled: bool

    cycles: int

    registers: Registers

    # The memory bus. By default it has 64 KB of RAM on the whole address
    # space; a machine maps its own chips on it.
    memory_bus: MemoryBus

    def __init__(self) -> None:
        """
        Initialize a new CPU object.

        This method initializes a new CPU object by setting the memory object and
        initializing the registers to zero. It also sets the program counter to 0x00
        and the stack pointer to 0xFF.

        The CPU object starts a new thread to execute instructions.
        """
        self.memory_bus = MemoryBus()
        self.memory_bus.map(0x0000, 0xFFFF, RAM(0x10000))
        self.registers = Registers()

        self.SP = 0x0000
        self.PC = 0x0000

        self.cycles = 0x00
        self.interrupts_enabled = False
        self.halted = False

        # The INT input, driven by the board (see xpire.devices.interrupt),
        # and the board's answer to the acknowledge: the instruction it puts
        # on the data bus. Without a board the data bus floats high, which
        # reads as RST 7.
        self.int_line = False
        self.interrupt_acknowledge: Callable[[], int] = lambda: RST_7
        # Cycle count right after the last EI: interrupts are only taken
        # once the instruction that follows it has completed.
        self.enabled_interrupts_at = -1

        self.flags = FlagsManager()
        self.bus = Bus()

    # Cycles consumed by each step while the CPU is halted, so that loops
    # waiting for a number of cycles (e.g. a screen line) keep advancing.
    HALTED_STEP_CYCLES = 4

    def execute_instruction(self) -> None:
        """
        Execute a single instruction.

        While the CPU is halted no instruction is fetched: the program counter
        does not change and only ``HALTED_STEP_CYCLES`` cycles elapse. The CPU
        leaves the halted state when an interrupt is accepted.

        Before it, as the 8080 does between instructions, the CPU samples its
        INT line and, if interrupts are enabled, takes the interrupt instead.
        """
        if self.int_line and self.take_interrupt():
            return
        if self.halted:
            self.cycles += self.HALTED_STEP_CYCLES
            return

        # Hot path: fetch and dispatch inline instead of calling fetch_byte()
        # and manager.execute(), which costs two extra calls per instruction.
        pc = self.PC
        opcode = self.memory_bus.read(pc)
        self.PC = (pc + 1) & 0xFFFF
        try:
            handler, registers = self.instructions[opcode]
        except KeyError:
            raise UnknownOpcode(opcode) from None
        handler(self, *registers)

    def take_interrupt(self) -> bool:
        """
        Take the interrupt on the INT line, if interrupts are enabled: the
        board answers the acknowledge with the instruction to execute (see
        interrupt_acknowledge), which is executed. Interrupts enabled by the
        instruction just executed (EI) are not yet active.

        Returns:
            True if the interrupt was taken.
        """
        if not self.interrupts_enabled or self.cycles == self.enabled_interrupts_at:
            return False
        return self.execute_interrupt(self.interrupt_acknowledge())

    def execute_interrupt(self, opcode: int) -> bool:
        """
        Request a hardware interrupt that places ``opcode`` on the data bus
        (usually an ``RST n`` instruction).

        The interrupt is ignored if interrupts are disabled. Otherwise
        interrupts are disabled, the CPU leaves the halted state and the
        instruction is executed.

        Returns:
            True if the interrupt was accepted, False otherwise.
        """
        if not self.interrupts_enabled:
            return False

        self.interrupts_enabled = False
        self.halted = False
        manager.execute(opcode, self)
        return True

    def fetch_byte(self) -> int:
        """
        Fetch a byte from memory at the current program counter (PC) and
        increment the PC by one after the fetch.

        Returns:
            int: The value of the fetched byte.
        """
        pc = self.PC
        self.PC = (pc + 1) & 0xFFFF
        return self.memory_bus.read(pc)

    def fetch_word(self) -> int:
        """
        Fetch a word (two bytes) from memory at the current program counter (PC).

        This method fetches two consecutive bytes from memory, combining them
        into a single 16-bit word. The PC is incremented by two after fetching
        the word. The low byte is fetched first, followed by the high byte, and
        they are combined into a word with the high byte shifted to the left.

        Returns:
            int: The value of the fetched word.
        """
        pc = self.PC
        self.PC = (pc + 2) & 0xFFFF
        read = self.memory_bus.read
        return read((pc + 1) & 0xFFFF) << 8 | read(pc)

    def read_memory_byte(self, addr: int) -> int:
        """
        Read a byte from memory at the specified address.

        The memory bus selects the chip that answers at the address, as the
        machine mapped them; the address wraps around the 64 KB space.

        Args:
            addr (int): The memory address to read the byte from.

        Returns:
            int: The byte value stored at the specified memory address.
        """
        return self.memory_bus.read(addr)

    def read_memory_word_bytes(self, addr: int) -> tuple[int, int]:
        """
        Fetch two bytes from memory at the given address and return them as a tuple of two values.

        The first value in the tuple is the high byte of the word and the second value is the low byte.

        Args:
            addr (int): The address to fetch the word from.

        Returns:
            tuple[int, int]: The fetched word as a tuple of two values.
        """
        l_addr = self.read_memory_byte(addr)
        h_addr = self.read_memory_byte(addr + 0x01)
        return h_addr, l_addr

    def read_memory_word(self, addr: int) -> int:
        """
        Read a word (two bytes) from memory at the specified address.

        This method retrieves a 16-bit word from the memory at the given
        address. The word is composed of two bytes: the high byte and the
        low byte. The high byte is shifted to the left by 8 bits and
        combined with the low byte to form the word.

        Args:
            addr (int): The memory address from which to read the word.

        Returns:
            int: The word value stored at the specified memory address.
        """
        h_addr, l_addr = self.read_memory_word_bytes(addr)
        return join_bytes(h_addr, l_addr)

    def decrement_stack_pointer(self) -> None:
        """
        Decrement the stack pointer (SP) by one, wrapping around if necessary.

        This method adjusts the stack pointer by incrementing it by one and
        ensures it does not exceed the maximum addressable memory. The resulting
        value is wrapped using a bitwise AND with the maximum memory address,
        effectively decrementing the stack pointer with wrapping behavior.
        """
        new_value = self.SP - 0x02
        self.SP = new_value & 0xFFFF
        return None

    @manager.add_instruction(OPCodes.NOP)
    def exec_no_operation(self) -> None:
        """
        No operation.

        This instruction does nothing. It is used to indicate
        no operation should be performed.
        """
        self.cycles += 4

    @manager.add_instruction(OPCodes.HLT)
    def hlt(self) -> None:
        """
        Halt the CPU until an interrupt is accepted.

        The program counter already points to the next instruction, which is
        the return address pushed by the interrupt.
        """
        self.halted = True
        self.cycles += 7
