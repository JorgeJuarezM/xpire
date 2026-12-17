"""
Utility functions for the CPU emulator.
"""


def join_bytes(high_byte: int, low_byte: int) -> int:
    """
    Join two bytes into a 16-bit word.

    This method takes two bytes and joins them into a 16-bit word by
    shifting the high byte left by 8 bits and ORing it with the low byte.

    Returns:
        int: The joined 16-bit word.
    """
    return (high_byte << 0x08) | low_byte


def split_word(word: int) -> tuple[int, int]:
    """
    Split a 16-bit word into two bytes.

    This method takes a 16-bit word and splits it into two bytes: the high byte
    and the low byte. The high byte is the result of shifting the word right by
    8 bits and masking the result with 0xFF, and the low byte is the result of
    masking the word with 0xFF.

    Args:
        word (int): The 16-bit word to split.

    Returns:
        tuple[int, int]: A tuple containing the high byte and low byte of the
        input word.
    """
    return (word >> 0x08) & 0xFF, word & 0xFF


def get_ls_nib(value: int) -> int:
    return value & 0x0F
