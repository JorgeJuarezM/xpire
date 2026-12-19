"""
Tests for the memory bus and the memory chips.
"""

import unittest

from xpire.devices.memory import (
    RAM,
    ROM,
    MemoryBus,
    MemoryDevice,
    Unmapped,
)
from xpire.exceptions import InvalidMemoryMap


class TestRAM(unittest.TestCase):

    def test_starts_cleared(self) -> None:
        ram = RAM(0x400)
        self.assertEqual(ram.size, 0x400)
        self.assertEqual(ram.data, bytearray(0x400))

    def test_write_and_read(self) -> None:
        ram = RAM(0x400)
        ram.write(0x3FF, 0x5A)
        self.assertEqual(ram.read(0x3FF), 0x5A)

    def test_write_keeps_eight_bits(self) -> None:
        ram = RAM(0x10)
        ram.write(0x00, 0x1AB)
        self.assertEqual(ram.read(0x00), 0xAB)


class TestROM(unittest.TestCase):

    def test_read(self) -> None:
        rom = ROM(b"\x01\x02\x03")
        self.assertEqual(rom.size, 3)
        self.assertEqual(rom.read(2), 0x03)

    def test_write_is_ignored(self) -> None:
        rom = ROM(b"\x01\x02")
        rom.write(0, 0xFF)
        self.assertEqual(rom.read(0), 0x01)

    def test_keeps_a_copy(self) -> None:
        data = bytearray(b"\x01")
        rom = ROM(data)
        data[0] = 0x02
        self.assertEqual(rom.read(0), 0x01)


class TestUnmapped(unittest.TestCase):

    def test_reads_its_value_and_ignores_writes(self) -> None:
        unmapped = Unmapped(0xFF)
        unmapped.write(0x10, 0x00)
        self.assertEqual(unmapped.read(0x10), 0xFF)


class TestMemoryDevice(unittest.TestCase):

    def test_read_and_write_are_abstract(self) -> None:
        device = MemoryDevice()
        with self.assertRaises(NotImplementedError):
            device.read(0)
        with self.assertRaises(NotImplementedError):
            device.write(0, 0)


class TestMemoryBus(unittest.TestCase):

    def setUp(self) -> None:
        self.bus = MemoryBus()

    def test_unmapped_addresses_read_the_unmapped_value(self) -> None:
        self.assertEqual(self.bus.read(0x1234), 0x00)
        self.assertEqual(MemoryBus(unmapped_value=0xFF).read(0x1234), 0xFF)

    def test_unmapped_writes_are_lost(self) -> None:
        self.bus.write(0x1234, 0x55)
        self.assertEqual(self.bus.read(0x1234), 0x00)

    def test_device_sees_relative_addresses(self) -> None:
        ram = RAM(0x2000)
        self.bus.map(0x2000, 0x3FFF, ram)
        self.bus.write(0x2400, 0x81)
        self.assertEqual(ram.data[0x0400], 0x81)
        self.assertEqual(self.bus.read(0x2400), 0x81)
        self.assertEqual(self.bus.read(0x1FFF), 0x00)
        self.assertEqual(self.bus.read(0x4000), 0x00)

    def test_rom_on_the_bus_ignores_writes(self) -> None:
        self.bus.map(0x0000, 0x00FF, ROM(bytes(range(256))))
        self.bus.write(0x0010, 0xAA)
        self.assertEqual(self.bus.read(0x0010), 0x10)

    def test_mirror_lines_are_ignored(self) -> None:
        ram = RAM(0x2000)
        self.bus.map(0x2000, 0x3FFF, ram, mirror=0xC000)
        self.bus.write(0x6400, 0x42)
        for address in (0x2400, 0x6400, 0xA400, 0xE400):
            self.assertEqual(self.bus.read(address), 0x42)
        self.assertEqual(self.bus.device_at(0xE400), (ram, 0x0400))
        self.assertEqual(self.bus.read(0x4400), 0x00)

    def test_a_smaller_range_than_the_device(self) -> None:
        ram = RAM(0x1000)
        self.bus.map(0x4000, 0x47FF, ram)
        self.bus.write(0x47FF, 0x01)
        self.assertEqual(ram.data[0x07FF], 0x01)
        self.assertEqual(self.bus.read(0x4800), 0x00)

    def test_later_maps_take_precedence(self) -> None:
        first, second = RAM(0x1000), RAM(0x100)
        self.bus.map(0x0000, 0x0FFF, first)
        self.bus.map(0x0100, 0x01FF, second)
        self.bus.write(0x0100, 0x07)
        self.assertEqual(second.data[0x00], 0x07)
        self.assertEqual(first.data[0x100], 0x00)

    def test_unmap(self) -> None:
        self.bus.map(0x0000, 0xFFFF, RAM(0x10000))
        self.bus.write(0x8000, 0x01)
        self.bus.unmap(0x8000, 0x80FF)
        self.assertEqual(self.bus.read(0x8000), 0x00)
        self.assertEqual(self.bus.device_at(0x8000), (self.bus.unmapped, 0))

    def test_addresses_wrap_at_sixteen_bits(self) -> None:
        ram = RAM(0x100)
        self.bus.map(0x0000, 0x00FF, ram)
        self.bus.write(0x10001, 0x33)
        self.assertEqual(self.bus.read(0x0001), 0x33)

    def test_rejects_ranges_off_page_boundaries(self) -> None:
        for start, end in ((0x0010, 0x00FF), (0x0000, 0x00FE), (0x0100, 0x00FF)):
            with self.assertRaises(InvalidMemoryMap):
                self.bus.map(start, end, RAM(0x10000))

    def test_rejects_ranges_outside_the_address_space(self) -> None:
        with self.assertRaises(InvalidMemoryMap):
            self.bus.map(0xFF00, 0x100FF, RAM(0x10000))

    def test_rejects_ranges_larger_than_the_device(self) -> None:
        with self.assertRaises(InvalidMemoryMap):
            self.bus.map(0x0000, 0x01FF, RAM(0x100))

    def test_rejects_mirrors_inside_a_page(self) -> None:
        with self.assertRaises(InvalidMemoryMap):
            self.bus.map(0x0000, 0x00FF, RAM(0x100), mirror=0x0060)

    def test_rejects_mirrors_that_overlap_the_range(self) -> None:
        with self.assertRaises(InvalidMemoryMap):
            self.bus.map(0x0000, 0x3FFF, RAM(0x4000), mirror=0x2000)
