from typing import Optional

from xpire.exceptions import InvalidWritePort


class Device:

    INITIAL_VALUE = 0x00

    def __init__(self):
        self._value = self.INITIAL_VALUE

    def write(self, value: int, port: Optional[int] = None):
        self._value = value

    def read(self) -> int:
        return self._value

    def reset(self):
        self._value = self.INITIAL_VALUE


class P1Controls(Device):
    """
    Space Invaders input port 1. Bit 3 is always 1 on the hardware, so it
    stays set after reset() and after every write.
    """

    ALWAYS_ONE = 0x08
    INITIAL_VALUE = ALWAYS_ONE

    def write(self, value: int, port: Optional[int] = None):
        self._value |= value | self.ALWAYS_ONE


class Shifter(Device):
    def __init__(self):
        super().__init__()
        self._offset = 0x00

    def write(self, value, port: Optional[int] = None):
        if port == 0x02:
            self._offset = (value ^ 0xFF) & 0x07
        elif port == 0x04:
            self._value = (self._value >> 8) | (value << 7)
        else:
            raise InvalidWritePort(port)

    def read(self):
        return (self._value >> self._offset) & 0xFF
