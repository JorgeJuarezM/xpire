"""
Space Phantoms (Zilec, 1979): Ozma Wars with other graphics and texts, on
the same board (4 KB more ROM at 0x4000-0x4FFF), in 1 KB chips like the
ozmawars2 dump and without colour PROMs: see xpire.scenes.color_board.

The MAME dump only has the chips that differ from Ozma Wars; sv02, sv04,
sv10 and sv11 are oz2, oz4, oz10 and oz11 of ozmawars2.
"""

from xpire.scenes.color_board import ColorBoardScene


class SpacePhantomsScene(ColorBoardScene):
    CHIP_SETS = (
        (
            tuple(f"sv{index:02}.bin" for index in range(1, 9)),
            tuple(f"sv{index:02}.bin" for index in range(9, 13)),
        ),
    )
