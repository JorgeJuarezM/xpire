"""
Intel 8080 disassembler.

The mnemonics are built from the opcode's bit fields, as the 8080 decodes
them. Undocumented opcodes (aliases of documented instructions) are marked
with a leading "*".
"""

from typing import Callable, List, NamedTuple, Tuple

REGISTERS = ("B", "C", "D", "E", "H", "L", "M", "A")
PAIRS = ("B", "D", "H", "SP")
PAIRS_PSW = ("B", "D", "H", "PSW")
CONDITIONS = ("NZ", "Z", "NC", "C", "PO", "PE", "P", "M")
ALU = ("ADD", "ADC", "SUB", "SBB", "ANA", "XRA", "ORA", "CMP")
ALU_IMMEDIATE = ("ADI", "ACI", "SUI", "SBI", "ANI", "XRI", "ORI", "CPI")

# Operand placeholders: an 8-bit or a 16-bit value after the opcode.
D8 = "{d8}"
D16 = "{d16}"


def _build_table() -> List[Tuple[str, int]]:
    table: List[Tuple[str, int]] = [("", 0)] * 0x100

    for opcode in range(0x100):
        group, middle, low = opcode >> 6, (opcode >> 3) & 7, opcode & 7
        pair = PAIRS[middle >> 1]
        if group == 0:
            if low == 0:
                text = "NOP" if middle == 0 else "*NOP"
            elif low == 1:
                text = f"DAD {pair}" if middle & 1 else f"LXI {pair},{D16}"
            elif low == 2:
                text = (
                    "STAX B",
                    "LDAX B",
                    "STAX D",
                    "LDAX D",
                    f"SHLD {D16}",
                    f"LHLD {D16}",
                    f"STA {D16}",
                    f"LDA {D16}",
                )[middle]
            elif low == 3:
                text = f"DCX {pair}" if middle & 1 else f"INX {pair}"
            elif low == 4:
                text = f"INR {REGISTERS[middle]}"
            elif low == 5:
                text = f"DCR {REGISTERS[middle]}"
            elif low == 6:
                text = f"MVI {REGISTERS[middle]},{D8}"
            else:
                text = ("RLC", "RRC", "RAL", "RAR", "DAA", "CMA", "STC", "CMC")[middle]
        elif group == 1:
            text = (
                "HLT" if opcode == 0x76 else f"MOV {REGISTERS[middle]},{REGISTERS[low]}"
            )
        elif group == 2:
            text = f"{ALU[middle]} {REGISTERS[low]}"
        else:
            if low == 0:
                text = f"R{CONDITIONS[middle]}"
            elif low == 1:
                if middle & 1:
                    text = ("RET", "*RET", "PCHL", "SPHL")[middle >> 1]
                else:
                    text = f"POP {PAIRS_PSW[middle >> 1]}"
            elif low == 2:
                text = f"J{CONDITIONS[middle]} {D16}"
            elif low == 3:
                text = (
                    f"JMP {D16}",
                    f"*JMP {D16}",
                    f"OUT {D8}",
                    f"IN {D8}",
                    "XTHL",
                    "XCHG",
                    "DI",
                    "EI",
                )[middle]
            elif low == 4:
                text = f"C{CONDITIONS[middle]} {D16}"
            elif low == 5:
                if middle & 1:
                    text = f"CALL {D16}" if middle == 1 else f"*CALL {D16}"
                else:
                    text = f"PUSH {PAIRS_PSW[middle >> 1]}"
            elif low == 6:
                text = f"{ALU_IMMEDIATE[middle]} {D8}"
            else:
                text = f"RST {middle}"

        size = 3 if D16 in text else 2 if D8 in text else 1
        table[opcode] = (text, size)
    return table


TABLE = _build_table()


class Instruction(NamedTuple):
    address: int
    data: bytes
    text: str

    @property
    def size(self) -> int:
        return len(self.data)


def decode(read: Callable[[int], int], address: int) -> Instruction:
    """
    Decode the instruction at address.

    Args:
        read: returns the byte at an address (e.g. cpu.read_memory_byte).
        address: where the instruction starts.
    """
    address &= 0xFFFF
    opcode = read(address)
    template, size = TABLE[opcode]
    data = bytes(read((address + i) & 0xFFFF) for i in range(size))
    if size == 2:
        text = template.format(d8=f"0x{data[1]:02X}")
    elif size == 3:
        text = template.format(d16=f"0x{data[2]:02X}{data[1]:02X}")
    else:
        text = template
    return Instruction(address, data, text)


def disassemble(
    read: Callable[[int], int], start: int, count: int
) -> List[Instruction]:
    """Decode count consecutive instructions from start."""
    instructions = []
    address = start
    for _ in range(count):
        instruction = decode(read, address)
        instructions.append(instruction)
        address = (address + instruction.size) & 0xFFFF
    return instructions


def disassemble_around(
    read: Callable[[int], int], pc: int, before: int, after: int
) -> List[Instruction]:
    """
    Decode the instructions around pc: up to `before` instructions before it,
    the one at pc and `after` instructions after it.

    Instructions have different sizes, so there is no single way to decode
    backwards. This starts some bytes earlier and keeps the first start whose
    instructions land exactly on pc.
    """
    tail = disassemble(read, pc, 1 + after)
    if before == 0:
        return tail
    for back in range(min(before * 3, pc), 0, -1):
        prefix, address = [], pc - back
        while address < pc:
            instruction = decode(read, address)
            prefix.append(instruction)
            address += instruction.size
        if address == pc:
            return prefix[-before:] + tail
    return tail
