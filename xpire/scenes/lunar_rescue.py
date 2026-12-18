"""
Lunar Rescue (Taito, 1979), on a Space Invaders board with 4 KB more ROM
(0x4000-0x4FFF) and one colour PROM, used for both maps: see
xpire.scenes.color_board.
"""

from xpire.scenes.color_board import ColorBoardScene


class LunarRescueScene(ColorBoardScene):
    CHIP_SETS = (
        (
            ("lrescue.1", "lrescue.2", "lrescue.3", "lrescue.4"),
            ("lrescue.5", "lrescue.6"),
        ),
    )
    COLOR_PROMS = ("7643-1.cpu",)
