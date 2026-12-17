"""
Test class for Devices.
"""

import unittest
import unittest.mock

from faker import Faker

from xpire.devices.device import Device, P1Controls, Shifter
from xpire.exceptions import InvalidWritePort

fake = Faker()


class TestSpaceInvadersScene(unittest.TestCase):
    def setUp(self):
        self.device = Device()

    def test_write(self):
        expected_value = 0x01
        self.device.write(expected_value)
        self.assertEqual(self.device.read(), expected_value)

    def test_reset(self):
        self.device.write(0x5A)
        self.device.reset()
        self.assertEqual(self.device.read(), 0x00)

    def test_devices_do_not_share_state(self):
        other = Device()
        self.device.write(0x42)
        self.assertEqual(other.read(), 0x00)

    def test_read(self):
        expected_value = 0x01
        self.device._value = expected_value
        self.assertEqual(self.device.read(), expected_value)

    def test_p1_controller(self):
        write_value = 0x01
        expected_value = write_value | 0x08
        p1_controller = P1Controls()
        p1_controller.write(expected_value)
        self.assertEqual(p1_controller.read(), expected_value)

    def test_p1_controller_initial_value_has_bit_3_set(self):
        self.assertEqual(P1Controls().read(), 0x08)

    def test_p1_controller_reset_keeps_bit_3_set(self):
        p1_controller = P1Controls()
        p1_controller.write(0x10 | 0x20)  # fire + left
        p1_controller.reset()
        self.assertEqual(p1_controller.read(), 0x08)

    def test_p1_controller_accumulates_pressed_keys(self):
        p1_controller = P1Controls()
        p1_controller.reset()
        p1_controller.write(0x01)  # coin
        p1_controller.write(0x40)  # right
        self.assertEqual(p1_controller.read(), 0x01 | 0x40 | 0x08)

    def test_shifter(self):
        write_value = fake.pyint(min_value=0, max_value=255)
        write_offset = fake.pyint(min_value=0, max_value=7)
        expected_value = (write_value << write_offset) & 0xFF
        shifter = Shifter()

        shifter.write(write_offset, 0x02)  # write to offset
        shifter.write(write_value, 0x04)  # write to value
        self.assertEqual(shifter.read(), expected_value)

    def test_shifter_invalid_port(self):
        shifter = Shifter()
        with self.assertRaises(InvalidWritePort) as context:
            shifter.write(0x01, 0x05)
        self.assertEqual(context.exception.message, "Invalid write port: 5")
