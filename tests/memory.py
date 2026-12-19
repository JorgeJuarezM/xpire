"""
Helpers for the tests to load and inspect memory without the CPU.

The CPU only reaches memory through its memory bus, where a ROM ignores its
writes. A test sets up memory as an EPROM programmer would: ``poke`` writes
to the chip that answers at each address, whatever it is.
"""

from typing import Iterable, Union

from xpire.devices.memory import ROM


def poke(cpu, address: int, data: Union[int, Iterable[int]]) -> None:
    """Write a byte, or a sequence of bytes, to the chips from ``address``."""
    values = [data] if isinstance(data, int) else list(data)
    for index, value in enumerate(values):
        device, offset = cpu.memory_bus.device_at((address + index) & 0xFFFF)
        if isinstance(device, ROM):
            device.data[offset] = value & 0xFF
        else:
            device.write(offset, value)


def peek(cpu, address: int) -> int:
    """The byte the CPU reads at ``address``."""
    return cpu.memory_bus.read(address & 0xFFFF)


class MemoryView:
    """What the CPU reads, indexed as a 64 KB array: ``view[0x2400]``."""

    def __init__(self, cpu) -> None:
        self.cpu = cpu

    def __len__(self) -> int:
        return 0x10000

    def __getitem__(self, index):
        if isinstance(index, slice):
            return bytes(peek(self.cpu, i) for i in range(*index.indices(len(self))))
        return peek(self.cpu, index)
