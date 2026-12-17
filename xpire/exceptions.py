"""
This module contains the exception classes used in the emulator.
"""


class BaseException(Exception):
    """
    Base class for all exceptions.
    """

    def __init__(self, message):
        """
        Initialize a new BaseException with a given message.

        Args:
            message: the message to associate with the exception.
        """
        self.message = message


class InvalidReadPort(BaseException):
    def __init__(self, port: int):
        message = f"Invalid read port: {port}"
        super().__init__(message)


class InvalidWritePort(BaseException):
    def __init__(self, port: int):
        message = f"Invalid write port: {port}"
        super().__init__(message)


class InvalidReadAddress(BaseException):
    def __init__(self, address: int):
        message = f"Invalid read address: {address}"
        super().__init__(message)


class InvalidWriteAddress(BaseException):
    def __init__(self, address: int):
        message = f"Invalid write address: {address}"
        super().__init__(message)


class UnknownOpcode(BaseException):
    """
    Raised when the CPU fetches an opcode that has no registered handler.
    """

    def __init__(self, opcode: int):
        self.opcode = opcode
        super().__init__(f"Unknown opcode: 0x{opcode:02x}")


class DuplicateOpcode(BaseException):
    """
    Raised when a CPU class defines the same opcode twice.
    """

    def __init__(self, opcode: int, cpu_name: str):
        self.opcode = opcode
        self.cpu_name = cpu_name
        super().__init__(f"Duplicate opcode in {cpu_name}: 0x{opcode:02x}")


class RomNotFound(BaseException):
    """
    Raised when the ROM file does not exist.
    """

    def __init__(self, path: str):
        self.path = path
        super().__init__(f"ROM not found: {path}")


class RomTooLarge(BaseException):
    """
    Raised when the ROM does not fit in the CPU address space.
    """

    def __init__(self, path: str, size: int, max_size: int):
        self.path = path
        self.size = size
        self.max_size = max_size
        super().__init__(
            f"ROM is too large: {path} has {size} bytes, max size is {max_size} bytes"
        )
