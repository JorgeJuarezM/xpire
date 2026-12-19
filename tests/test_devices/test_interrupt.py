import unittest
import unittest.mock

from xpire.devices.interrupt import InterruptFlipFlop


class TestInterruptFlipFlop(unittest.TestCase):

    def setUp(self) -> None:
        self.cpu = unittest.mock.Mock(int_line=True)
        self.flip_flop = InterruptFlipFlop(self.cpu)

    def test_starts_cleared(self) -> None:
        self.assertFalse(self.flip_flop.output)
        self.assertFalse(self.cpu.int_line)

    def test_a_rising_edge_sets_and_asserts_int(self) -> None:
        self.flip_flop.clock(True)
        self.assertTrue(self.flip_flop.output)
        self.assertTrue(self.cpu.int_line)

    def test_a_high_level_sets_only_once(self) -> None:
        self.flip_flop.clock(True)
        self.flip_flop.clear()
        self.flip_flop.clock(True)
        self.assertFalse(self.cpu.int_line)
        self.flip_flop.clock(False)
        self.flip_flop.clock(True)
        self.assertTrue(self.cpu.int_line)

    def test_int_is_held_until_cleared(self) -> None:
        self.flip_flop.clock(True)
        self.flip_flop.clock(False)
        self.assertTrue(self.cpu.int_line)
        self.flip_flop.clear()
        self.assertFalse(self.cpu.int_line)
