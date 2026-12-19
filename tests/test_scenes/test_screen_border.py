"""The frame and the border that make the canvas as wide as the screen."""

import unittest
import unittest.mock

from tests.memory import poke
from xpire.scenes.space_invaders import (
    BORDER_COLORS,
    BORDER_LINES,
    FRAME_COLOR,
    FRAME_SIZE,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    SpaceInvadersScene,
)

WIDE_SCREEN = (1800, 1169)  # 394 lines of 256 pixels, rotated 394 x 256
TALL_SCREEN = (1000, 1600)  # 224 lines of 358 pixels
INK = (0xFF, 0xFF, 0xFF)


class TestScreenBorder(unittest.TestCase):
    def setUp(self) -> None:
        self.scene = SpaceInvadersScene()
        self.scene.handle_events = unittest.mock.Mock()

    def pixel(self, row: int, x: int) -> tuple:
        """A pixel of the canvas as the beam draws it: row = line."""
        return tuple(self.scene.surface.get_at((x, row)))[:3]

    def border(self, index: int) -> tuple:
        return self.scene.border_palette[index]

    def test_without_an_aspect_the_canvas_is_the_game(self) -> None:
        self.assertEqual(self.scene.canvas_size, (SCREEN_WIDTH, SCREEN_HEIGHT))
        self.assertFalse(self.scene.has_border)
        self.assertEqual(self.scene.get_frame().get_size(), (224, 256))

    def test_a_wide_screen_adds_lines_on_both_sides(self) -> None:
        self.scene.set_display_aspect(WIDE_SCREEN)
        self.assertEqual(self.scene.canvas_size, (256, 394))
        self.assertEqual(self.scene.first_game_row, 85)
        self.assertEqual(len(self.scene.border_rows), 394 - SCREEN_HEIGHT)
        width, height = self.scene.get_frame().get_size()
        self.assertAlmostEqual(width / height, 1800 / 1169, places=2)

    def test_a_tall_screen_makes_the_lines_longer(self) -> None:
        self.scene.set_display_aspect(TALL_SCREEN)
        self.assertEqual(self.scene.canvas_size, (358, 224))
        self.assertEqual(self.scene.border_rows, [])
        self.assertEqual(self.scene.game_offset, 51 * 3)

    def test_the_game_is_centered(self) -> None:
        for aspect in (WIDE_SCREEN, TALL_SCREEN, (1920, 1080), (2560, 1080)):
            self.scene.set_display_aspect(aspect)
            line_length, lines = self.scene.canvas_size
            first = self.scene.first_game_row
            self.assertEqual(first, lines - first - SCREEN_HEIGHT, aspect)
            start = self.scene.game_offset // 3
            self.assertEqual(start, line_length - start - SCREEN_WIDTH, aspect)

    def test_the_frame_does_not_change_the_size_of_the_canvas(self) -> None:
        sizes = {}
        for frame_size in (0, FRAME_SIZE):
            with unittest.mock.patch(
                "xpire.scenes.space_invaders.FRAME_SIZE", frame_size
            ):
                self.scene.set_display_aspect(WIDE_SCREEN)
                sizes[frame_size] = self.scene.canvas_size
        self.assertEqual(sizes[0], sizes[FRAME_SIZE])

    def test_a_line_is_drawn_over_the_border_and_the_frame(self) -> None:
        self.scene.set_display_aspect(TALL_SCREEN)  # game from pixel 51
        poke(self.scene.cpu, 0x2400 + 17 * 32, [0xFF] * 0x20)  # line 17: ink
        self.scene.draw_line(17)  # row 17: the second stripe
        self.assertEqual(self.pixel(17, 0), self.border(1))
        self.assertEqual(self.pixel(17, 48), self.border(1))
        self.assertEqual(self.pixel(17, 49), FRAME_COLOR)
        self.assertEqual(self.pixel(17, 50), FRAME_COLOR)
        self.assertEqual(self.pixel(17, 51), INK)
        self.assertEqual(self.pixel(17, 51 + 255), INK)
        self.assertEqual(self.pixel(17, 51 + 256), FRAME_COLOR)
        self.assertEqual(self.pixel(17, 51 + 257), FRAME_COLOR)
        self.assertEqual(self.pixel(17, 51 + 258), self.border(1))

    def test_on_a_wide_screen_the_frame_is_on_the_sides(self) -> None:
        # The lines are as long as the game's: the frame is drawn only on
        # the border lines next to the game, across their whole length.
        self.scene.set_display_aspect(WIDE_SCREEN)
        self.scene.run_frame()
        first, last = 85, 85 + SCREEN_HEIGHT - 1
        for row in (first - 2, first - 1, last + 1, last + 2):
            for x in (0, 128, 255):
                self.assertEqual(self.pixel(row, x), FRAME_COLOR, (row, x))
        for row in (first - 3, last + 3):
            self.assertIn(self.pixel(row, 0), BORDER_COLORS)
        self.assertNotEqual(self.pixel(first, 0), FRAME_COLOR)  # the game's

    def stripes(self) -> list:
        """The width of each stripe of the left edge of the canvas."""
        column = [self.pixel(row, 0) for row in range(self.scene.canvas_size[1])]
        widths = [1]
        for above, below in zip(column, column[1:]):
            if below == above:
                widths[-1] += 1
            else:
                widths.append(1)
        return widths

    def test_the_border_color_changes_every_16_rows(self) -> None:
        self.assertEqual(BORDER_LINES, 16)
        self.scene.set_display_aspect(WIDE_SCREEN)
        self.scene.run_frame()
        # Rows 0-82 before the frame: 5 stripes of 16 rows and one of 3,
        # then the frame and the game.
        self.assertEqual(self.pixel(0, 0), self.border(0))
        self.assertEqual(self.pixel(15, 0), self.border(0))
        self.assertEqual(self.pixel(16, 0), self.border(1))
        self.assertEqual(self.pixel(80, 0), self.border(5))
        self.assertEqual(self.pixel(311, 0), self.border(311 // 16 % 8))
        self.assertEqual(self.stripes()[:6], [16] * 5 + [3])

    def test_the_stripes_keep_their_width_whatever_the_window(self) -> None:
        for aspect in ((1800, 1169), (1200, 1000), (2560, 1080)):
            self.scene.set_display_aspect(aspect)
            for row in self.scene.border_rows:
                if row not in self.scene.frame_rows:
                    color = self.border(row // BORDER_LINES % 8)
                    self.assertEqual(self.pixel(row, 0), color, (aspect, row))
            # Whole stripes up to the one cut by the frame.
            whole = (self.scene.first_game_row - FRAME_SIZE) // BORDER_LINES
            stripes = self.stripes()[:whole]
            self.assertEqual(stripes, [BORDER_LINES] * whole, aspect)

    def test_the_border_rows_have_the_same_color_every_frame(self) -> None:
        self.scene.set_display_aspect(WIDE_SCREEN)
        frames = []
        for _ in range(3):
            self.scene.run_frame()
            frames.append([self.pixel(row, 0) for row in self.scene.border_rows])
        self.assertEqual(frames[0], frames[1])
        self.assertEqual(frames[1], frames[2])
        self.assertGreater(len(set(frames[0])), 1)  # stripes, not one color

    def test_the_colors_are_the_bars_in_an_order_chosen_at_load(self) -> None:
        self.assertCountEqual(self.scene.border_palette, BORDER_COLORS)
        with unittest.mock.patch(
            "random.sample", side_effect=lambda colors, k: list(reversed(colors))
        ):
            scene = SpaceInvadersScene()
        self.assertEqual(scene.border_palette, list(reversed(BORDER_COLORS)))
        scene.set_display_aspect(WIDE_SCREEN)
        self.assertEqual(tuple(scene.surface.get_at((0, 0)))[:3], BORDER_COLORS[-1])
        self.assertEqual(tuple(scene.surface.get_at((0, 16)))[:3], BORDER_COLORS[-2])

    def test_the_border_rows_are_drawn_during_vblank(self) -> None:
        self.scene.set_display_aspect(WIDE_SCREEN)
        drawn = []
        draw = self.scene.draw_border_rows
        self.scene.draw_border_rows = lambda blank_line: (
            drawn.append(blank_line),
            draw(blank_line),
        )
        self.scene.run_frame()
        self.assertEqual(drawn, list(range(38)))
        # Every row has been drawn: the frame's in gray (on a wide screen
        # the frame spans the whole line), the others in a border color.
        for row in self.scene.border_rows:
            colors = (FRAME_COLOR,) if row in self.scene.frame_rows else BORDER_COLORS
            self.assertIn(self.pixel(row, 0), colors)

    def test_a_new_canvas_is_drawn_whole_at_once(self) -> None:
        # When the window changes size: no row stays black until the beam
        # goes over it, and each has the color it has in every frame.
        poke(self.scene.cpu, 0x2400, [0xFF] * 0x20)  # line 0: all ink
        self.scene.set_display_aspect(WIDE_SCREEN)
        drawn = bytes(self.scene.framebuffer)
        self.scene.run_frame()
        self.assertEqual(drawn, bytes(self.scene.framebuffer))
        self.assertEqual(self.pixel(85, 0), INK)

    def test_without_a_border_nothing_is_drawn_in_vblank(self) -> None:
        self.scene.draw_border_rows = unittest.mock.Mock()
        self.scene.run_frame()
        self.scene.draw_border_rows.assert_not_called()


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
