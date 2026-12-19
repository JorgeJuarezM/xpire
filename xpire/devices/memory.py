"""
The memory bus and the memory chips connected to it.

On the arcade boards the CPU is not wired to the memory: it puts an address
on the address bus and the board's decoding logic selects the chip that
answers, using only some of the address lines. The lines that the logic
ignores make the same chip answer at several addresses (its mirrors), and an
address that selects no chip reads whatever is left on the data bus.

``MemoryBus`` models that logic. A machine maps its chips (``RAM``, ``ROM`` or
any other ``MemoryDevice``) on address ranges, with the lines each range
ignores, and the CPU reads and writes only through the bus. Each chip sees
addresses relative to its first byte, as its own address pins would.

The decoding works in pages of 256 bytes, which is enough for these boards: a
chip that ignores lower address lines (the color RAM of Space Chaser) decodes
them itself.
"""

from typing import Callable, List, Optional, Tuple

from xpire.exceptions import InvalidMemoryMap

ADDRESS_SPACE = 0x10000
PAGE_SIZE = 0x100
PAGE_BITS = 8
PAGE_COUNT = ADDRESS_SPACE // PAGE_SIZE
ADDRESS_MASK = ADDRESS_SPACE - 1


class MemoryDevice:
    """
    A chip on the memory bus.

    ``read`` and ``write`` receive the address relative to the chip, from 0 to
    ``size - 1``.

    A chip whose bytes can be read without side effects (RAM, ROM) sets
    ``data`` to them: the bus then reads them directly instead of calling
    ``read``, which is much faster, as MAME does with its memory banks. The
    bus keeps the ``data`` it was mapped with: map the device again after
    replacing it.
    """

    size: int
    data: Optional[bytearray] = None

    def read(self, address: int) -> int:
        raise NotImplementedError

    def write(self, address: int, value: int) -> None:
        raise NotImplementedError


class RAM(MemoryDevice):
    """Read and write memory of ``size`` bytes, cleared at power on."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.data = bytearray(size)

    def read(self, address: int) -> int:
        return self.data[address]

    def write(self, address: int, value: int) -> None:
        self.data[address] = value & 0xFF


class ROM(MemoryDevice):
    """
    Read-only memory with the given contents: the CPU's writes are ignored.
    ``data`` is a copy of the contents, which the machine (or a test) can
    program, as an EPROM programmer would.
    """

    def __init__(self, data: bytes) -> None:
        self.data = bytearray(data)
        self.size = len(self.data)

    def read(self, address: int) -> int:
        return self.data[address]

    def write(self, address: int, value: int) -> None:
        """The ROM does not see writes: the CPU's write is lost."""


class Unmapped(MemoryDevice):
    """
    What the CPU finds where no chip is selected: reads return ``value`` (the
    level the data bus floats to) and writes are lost.
    """

    size = ADDRESS_SPACE

    def __init__(self, value: int) -> None:
        self.value = value

    def read(self, address: int) -> int:
        return self.value

    def write(self, address: int, value: int) -> None:
        """No chip is selected: the write is lost."""


class MemoryBus:
    """
    The address decoding of a board: which chip answers at each address.

    Every address starts unmapped. ``map`` connects a chip to a range of
    addresses, and later maps take precedence over earlier ones.
    """

    def __init__(self, unmapped_value: int = 0x00) -> None:
        self.unmapped = Unmapped(unmapped_value)
        # For each page: the device, the address of the page in it, and the
        # function that reads a byte of it (see MemoryDevice.data).
        self._pages: List[Tuple[MemoryDevice, int, Callable[[int], int]]] = [
            (self.unmapped, 0, self.unmapped.read)
        ] * PAGE_COUNT

    def map(
        self,
        start: int,
        end: int,
        device: MemoryDevice,
        mirror: int = 0x0000,
    ) -> None:
        """
        Connect ``device`` to the addresses ``start``-``end`` (inclusive).

        ``mirror`` has a bit set for each address line that the decoding
        ignores for this range: the device also answers at every address that
        differs from the range only in those lines. The range must start and
        end on a page boundary, and must fit in the device; a range larger
        than the device would need more address lines than the chip has.

        Example: the RAM of Space Invaders, 8 KB at 0x2000 that ignores A14
        and A15, so that it also answers at 0x6000, 0xA000 and 0xE000:

            bus.map(0x2000, 0x3FFF, RAM(0x2000), mirror=0xC000)
        """
        size = end - start + 1
        if start % PAGE_SIZE or size % PAGE_SIZE or size <= 0:
            raise InvalidMemoryMap(
                f"0x{start:04X}-0x{end:04X} does not start and end on a page"
            )
        if end > ADDRESS_MASK:
            raise InvalidMemoryMap(f"0x{end:04X} is outside the address space")
        if size > device.size:
            raise InvalidMemoryMap(
                f"0x{start:04X}-0x{end:04X} is larger than the device "
                f"({device.size} bytes)"
            )
        if mirror & (PAGE_SIZE - 1):
            raise InvalidMemoryMap(
                f"mirror 0x{mirror:04X} ignores lines inside a page: the device "
                "must decode them itself"
            )
        if mirror & (start | end):
            raise InvalidMemoryMap(
                f"mirror 0x{mirror:04X} overlaps 0x{start:04X}-0x{end:04X}"
            )

        decoded = ~mirror & ADDRESS_MASK
        reader = device.read if device.data is None else device.data.__getitem__
        for page in range(PAGE_COUNT):
            address = (page << PAGE_BITS) & decoded
            if start <= address <= end:
                self._pages[page] = (device, address - start, reader)

    def unmap(self, start: int, end: int, mirror: int = 0x0000) -> None:
        """Disconnect the addresses ``start``-``end`` and their mirrors."""
        self.map(start, end, self.unmapped, mirror)

    def device_at(self, address: int) -> Tuple[MemoryDevice, int]:
        """The device that answers at ``address``, and its address in it."""
        device, offset, _ = self._pages[(address >> PAGE_BITS) & (PAGE_COUNT - 1)]
        if device is self.unmapped:
            return device, 0
        return device, offset + (address & (PAGE_SIZE - 1))

    def read(self, address: int) -> int:
        """The byte that the selected device puts on the data bus."""
        _, offset, reader = self._pages[(address >> 8) & 0xFF]
        return reader(offset + (address & 0xFF))

    def write(self, address: int, value: int) -> None:
        """Write ``value`` to the device selected by ``address``, if any."""
        device, offset, _ = self._pages[(address >> 8) & 0xFF]
        device.write(offset + (address & 0xFF), value)
