from typing import Dict

from xpire.devices.device import Device
from xpire.exceptions import (
    InvalidReadAddress,
    InvalidReadPort,
    InvalidWriteAddress,
    InvalidWritePort,
)


class Bus:

    class Address:
        SHIFTER = 0x00
        P1_CONTROLLER = 0x01
        P2_CONTROLLER = 0x02
        BACKGROUND_COLOR = 0x03
        SOUND = 0x04
        DUMMY_DEVICE = 0xFF

    def __init__(self):
        self.devices: Dict[int, Device] = {}
        self.read_mapping = {
            0x01: self.Address.P1_CONTROLLER,
            0x02: self.Address.P2_CONTROLLER,
            0x03: self.Address.SHIFTER,
        }

        self.write_mapping = {
            0x02: self.Address.SHIFTER,
            0x03: self.Address.DUMMY_DEVICE,
            0x04: self.Address.SHIFTER,
            0x05: self.Address.DUMMY_DEVICE,
            0x06: self.Address.DUMMY_DEVICE,
        }

    def _read_device(self, address: int) -> int:
        if not address in self.devices:
            raise InvalidReadAddress(address)

        return self.devices[address].read()

    def _write_device(self, address: int, value: int, port: int):
        if not address in self.devices:
            raise InvalidWriteAddress(address)

        self.devices[address].write(value, port)

    def _get_read_port_address(self, port: int) -> int:
        if port not in self.read_mapping:
            raise InvalidReadPort(port)

        return self.read_mapping[port]

    def _get_write_port_address(self, port: int) -> int:
        if port not in self.write_mapping:
            raise InvalidWritePort(port)

        return self.write_mapping[port]

    def add_device(self, address: int, device: Device):
        self.devices[address] = device

    def read(self, port: int) -> int:
        address = self._get_read_port_address(port)
        return self._read_device(address)

    def write(self, port: int, value: int):
        address = self._get_write_port_address(port)
        self._write_device(address, value, port)
