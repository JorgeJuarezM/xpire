"""
This module contains the exception classes used in the emulator.
"""


class XpireError(Exception):
    """
    Base class for all the emulator's exceptions.

    Catch it to handle any expected emulator error (invalid ROM, unknown
    opcode, ...).
    """

    def __init__(self, message):
        """
        Initialize a new XpireError with a given message.

        Args:
            message: the message to associate with the exception.
        """
        super().__init__(message)
        self.message = message


class InvalidReadPort(XpireError):
    def __init__(self, port: int):
        message = f"Invalid read port: {port}"
        super().__init__(message)


class InvalidWritePort(XpireError):
    def __init__(self, port: int):
        message = f"Invalid write port: {port}"
        super().__init__(message)


class InvalidReadAddress(XpireError):
    def __init__(self, address: int):
        message = f"Invalid read address: {address}"
        super().__init__(message)


class InvalidWriteAddress(XpireError):
    def __init__(self, address: int):
        message = f"Invalid write address: {address}"
        super().__init__(message)


class InvalidMemoryMap(XpireError):
    """
    Raised when a machine maps a memory device on addresses that the memory
    bus cannot decode.
    """


class UnknownOpcode(XpireError):
    """
    Raised when the CPU fetches an opcode that has no registered handler.
    """

    def __init__(self, opcode: int):
        self.opcode = opcode
        super().__init__(f"Unknown opcode: 0x{opcode:02x}")


class DuplicateOpcode(XpireError):
    """
    Raised when a CPU class defines the same opcode twice.
    """

    def __init__(self, opcode: int, cpu_name: str):
        self.opcode = opcode
        self.cpu_name = cpu_name
        super().__init__(f"Duplicate opcode in {cpu_name}: 0x{opcode:02x}")


class RomNotFound(XpireError):
    """
    Raised when the ROM file does not exist.
    """

    def __init__(self, path: str):
        self.path = path
        super().__init__(f"ROM not found: {path}")


class RomIsADirectory(XpireError):
    """
    Raised when a machine that loads a single ROM file is given a directory.
    """

    def __init__(self, path: str):
        self.path = path
        super().__init__(f"ROM is a directory, expected a file: {path}")


class RomTooLarge(XpireError):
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
