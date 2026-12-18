"""
Solar Fight (bootleg of Ozma Wars, 1979), on the same board (4 KB more ROM
at 0x4000-0x4FFF), in 2 KB chips and without colour PROMs: see
xpire.scenes.color_board.

The MAME dump only has the chips that differ from Ozma Wars; the chip at
0x4000 is mw05 of ozmawars.
"""

from xpire.scenes.color_board import ColorBoardScene


class SolarFightScene(ColorBoardScene):
    CHIP_SETS = (
        (
            ("solfight.m", "solfight.n", "solfight.p", "solfight.r"),
            ("mw05", "solfight.t"),
        ),
    )
