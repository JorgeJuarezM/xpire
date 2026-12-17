"""
CPU module for the CPU emulator.

This module defines the CPU class, which represents the CPU emulator.
It provides methods to read and write memory cells, and to execute
instructions.
"""

import xpire.instructions.common as OPCodes
from xpire.cpus.abstract import AbstractCPU
from xpire.devices.bus import Bus
from xpire.exceptions import UnknownOpcode
from xpire.flags import FlagsManager
from xpire.instructions.manager import InstructionManager as manager
from xpire.registers.intel_8080 import Registers
from xpire.utils import join_bytes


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

    memory: bytearray
    registers: Registers

    # Memory map. The default is 64 KB of flat, writable RAM. A machine can
    # mirror its memory (address_mask) and make its first rom_size bytes
    # read-only.
    address_mask: int
    rom_size: int

    def __init__(self) -> None:
        """
        Initialize a new CPU object.

        This method initializes a new CPU object by setting the memory object and
        initializing the registers to zero. It also sets the program counter to 0x00
        and the stack pointer to 0xFF.

        The CPU object starts a new thread to execute instructions.
        """
        self.memory = bytearray(0x10000)
        self.address_mask = 0xFFFF
        self.rom_size = 0x0000
        self.registers = Registers()

        self.SP = 0x0000
        self.PC = 0x0000

        self.cycles = 0x00
        self.interrupts_enabled = False
        self.halted = False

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
        """
        if self.halted:
            self.cycles += self.HALTED_STEP_CYCLES
            return

        # Hot path: fetch and dispatch inline instead of calling fetch_byte()
        # and manager.execute(), which costs two extra calls per instruction.
        pc = self.PC
        opcode = self.memory[pc & self.address_mask]
        self.PC = (pc + 1) & 0xFFFF
        try:
            handler, registers = self.instructions[opcode]
        except KeyError:
            raise UnknownOpcode(opcode) from None
        handler(self, *registers)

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

        Memory is read directly, as read_memory_byte() does, to save a call.

        Returns:
            int: The value of the fetched byte.
        """
        pc = self.PC
        self.PC = (pc + 1) & 0xFFFF
        return self.memory[pc & self.address_mask]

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
        mask = self.address_mask
        return self.memory[(pc + 1) & mask] << 8 | self.memory[pc & mask]

    def read_memory_byte(self, addr: int) -> int:
        """
        Read a byte from memory at the specified address.

        This method retrieves a byte from the memory at the given
        address. The address is masked with the machine's address mask,
        so it wraps around the address space and follows its mirrors.

        Args:
            addr (int): The memory address to read the byte from.

        Returns:
            int: The byte value stored at the specified memory address.
        """
        return self.memory[addr & self.address_mask]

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
