"""
Minimal CP/M environment to run 8080 diagnostic programs (.COM files).

Only what the diagnostic ROMs need is emulated:

- The program is loaded at 0x0100 (CP/M TPA) and execution starts there.
- A jump to 0x0000 (warm boot) ends the program.
- ``CALL 0x0005`` (BDOS) supports function 2 (print the character in E)
  and function 9 (print the ``$``-terminated string at DE).
"""

from dataclasses import dataclass

from xpire.cpus.intel_8080 import Intel8080
from xpire.utils import join_bytes

TPA_ADDRESS = 0x0100
WARM_BOOT_ADDRESS = 0x0000
BDOS_ADDRESS = 0x0005

BDOS_PRINT_CHAR = 0x02
BDOS_PRINT_STRING = 0x09

RET_OPCODE = 0xC9


@dataclass
class CpmResult:
    output: str
    instructions: int
    cycles: int
    finished: bool


class CpmHarness:
    def __init__(self, program: bytes):
        if len(program) > 0x10000 - TPA_ADDRESS:
            raise ValueError("Program does not fit in memory")

        self.cpu = Intel8080()
        self.cpu.memory[TPA_ADDRESS : TPA_ADDRESS + len(program)] = program
        # BDOS calls are intercepted before executing; RET is a fallback.
        self.cpu.memory[BDOS_ADDRESS] = RET_OPCODE
        self.cpu.PC = TPA_ADDRESS
        self.output = []
        self.total_cycles = 0

    def _bdos_call(self) -> None:
        registers = self.cpu.registers
        function = registers.C

        if function == BDOS_PRINT_CHAR:
            self.output.append(chr(registers.E))
        elif function == BDOS_PRINT_STRING:
            address = registers.DE
            while (char := self.cpu.read_memory_byte(address)) != ord("$"):
                self.output.append(chr(char))
                address += 1

        # Emulate the RET at the end of the BDOS routine.
        low = self.cpu.read_memory_byte(self.cpu.SP)
        high = self.cpu.read_memory_byte(self.cpu.SP + 1)
        self.cpu.SP = (self.cpu.SP + 2) & 0xFFFF
        self.cpu.PC = join_bytes(high, low)

    def run(self, max_instructions: int) -> CpmResult:
        """
        Run the program until it jumps to the warm boot address or
        ``max_instructions`` have been executed.
        """
        cpu = self.cpu
        for executed in range(max_instructions):
            if cpu.PC == WARM_BOOT_ADDRESS:
                return self._result(executed, finished=True)
            if cpu.PC == BDOS_ADDRESS:
                self._bdos_call()
                continue

            cpu.cycles = 0
            cpu.execute_instruction()
            self.total_cycles += cpu.cycles

        return self._result(max_instructions, finished=False)

    def _result(self, instructions: int, finished: bool) -> CpmResult:
        return CpmResult(
            output="".join(self.output),
            instructions=instructions,
            cycles=self.total_cycles,
            finished=finished,
        )
