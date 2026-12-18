"""
Ozma Wars (SNK, 1979), on a Space Invaders board with 4 KB more ROM
(0x4000-0x4FFF) and two colour PROMs: see xpire.scenes.color_board.

The game builds an OUT instruction in RAM (0x2001) and calls it; the
ozmawars2 dump uses it with port 0, which the board does not decode.
"""

from xpire.scenes.color_board import ColorBoardScene


class OzmaWarsScene(ColorBoardScene):
    CHIP_SETS = (
        (("mw01", "mw02", "mw03", "mw04"), ("mw05", "mw06")),  # ozmawars
        (  # ozmawars2: the same program in 1 KB chips (6 bytes differ), no PROMs
            ("oz1", "oz2", "oz3", "oz4", "oz5", "oz6", "oz7", "oz8"),
            ("oz9", "oz10", "oz11", "oz12"),
        ),
    )
    COLOR_PROMS = ("01.1", "02.2")
