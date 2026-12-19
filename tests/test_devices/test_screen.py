"""The monitor: the canvas, its border and frame, and the scanlines."""

import unittest
import unittest.mock

from tests.memory import poke
from xpire.devices.screen import (
    BORDER_COLORS,
    BORDER_LINES,
    FRAME_COLOR,
    FRAME_SIZE,
    SCANLINE_SHADE,
    Screen,
)
from xpire.scenes.space_invaders import SpaceInvadersScene

LINE_LENGTH, LINES, BLANK_LINES = 256, 224, 38  # the Space Invaders board
WIDE_SCREEN = (1800, 1169)  # 394 lines of 256 pixels, rotated 394 x 256
TALL_SCREEN = (1000, 1600)  # 224 lines of 358 pixels
INK = (0xFF, 0xFF, 0xFF)
BLACK = (0, 0, 0)


def line_of(color) -> bytes:
    return bytes(color) * LINE_LENGTH


class ScreenTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = Screen(LINE_LENGTH, LINES, BLANK_LINES, rotated=True)

    def pixel(self, row: int, x: int) -> tuple:
        """A pixel of the canvas as the beam draws it: row = line."""
        return tuple(self.screen.surface.get_at((x, row)))[:3]

    def border(self, index: int) -> tuple:
        return self.screen.palette[index]

    def beam_frame(self, line=lambda number: line_of(BLACK)) -> None:
        """Go over a whole frame, as the board would: lines, then VBLANK."""
        for number in range(LINES):
            self.screen.draw_line(number, line(number))
        for blank_line in range(BLANK_LINES):
            self.screen.blank_line(blank_line)

    def stripes(self) -> list:
        """The width of each stripe of the left edge of the canvas."""
        column = [self.pixel(row, 0) for row in range(self.screen.canvas_size[1])]
        widths = [1]
        for above, below in zip(column, column[1:]):
            if below == above:
                widths[-1] += 1
            else:
                widths.append(1)
        return widths


class TestCanvas(ScreenTestCase):
    def test_without_an_aspect_the_canvas_is_the_game(self) -> None:
        self.assertEqual(self.screen.canvas_size, (LINE_LENGTH, LINES))
        self.assertFalse(self.screen.has_border)
        self.assertEqual(self.screen.get_frame().get_size(), (224, 256))

    def test_a_monitor_that_is_not_rotated(self) -> None:
        screen = Screen(LINE_LENGTH, LINES, BLANK_LINES)
        self.assertEqual(screen.get_frame().get_size(), (256, 224))
        screen.set_aspect((1600, 900))  # wider: the lines get longer
        self.assertEqual(screen.canvas_size, (398, 224))
        screen.set_aspect((800, 800))  # taller: lines before and after
        self.assertEqual(screen.canvas_size, (256, 256))

    def test_a_wide_screen_adds_lines_on_both_sides(self) -> None:
        self.screen.set_aspect(WIDE_SCREEN)
        self.assertEqual(self.screen.canvas_size, (256, 394))
        self.assertEqual(self.screen.first_game_row, 85)
        self.assertEqual(len(self.screen.border_rows), 394 - LINES)
        width, height = self.screen.get_frame().get_size()
        self.assertAlmostEqual(width / height, 1800 / 1169, places=2)

    def test_a_tall_screen_makes_the_lines_longer(self) -> None:
        self.screen.set_aspect(TALL_SCREEN)
        self.assertEqual(self.screen.canvas_size, (358, 224))
        self.assertEqual(self.screen.border_rows, [])
        self.assertEqual(self.screen.game_offset, 51 * 3)

    def test_the_game_is_centered(self) -> None:
        for aspect in (WIDE_SCREEN, TALL_SCREEN, (1920, 1080), (2560, 1080)):
            self.screen.set_aspect(aspect)
            line_length, lines = self.screen.canvas_size
            first = self.screen.first_game_row
            self.assertEqual(first, lines - first - LINES, aspect)
            start = self.screen.game_offset // 3
            self.assertEqual(start, line_length - start - LINE_LENGTH, aspect)

    def test_a_line_is_drawn_without_a_border(self) -> None:
        self.screen.draw_line(5, line_of(INK))
        self.assertEqual(self.pixel(5, 0), INK)
        self.assertEqual(self.pixel(5, 255), INK)
        self.assertEqual(self.pixel(6, 0), BLACK)

    def test_a_new_canvas_is_drawn_whole_at_once(self) -> None:
        # When the window changes size: no row stays black until the beam
        # goes over it, and each line keeps the last pixels it was sent.
        self.screen.draw_line(0, line_of(INK))
        self.screen.set_aspect(WIDE_SCREEN)
        drawn = bytes(self.screen.framebuffer)
        self.beam_frame(lambda number: line_of(INK if number == 0 else BLACK))
        self.assertEqual(drawn, bytes(self.screen.framebuffer))
        self.assertEqual(self.pixel(85, 0), INK)


class TestFrame(ScreenTestCase):
    def test_the_frame_does_not_change_the_size_of_the_canvas(self) -> None:
        sizes = {}
        for frame_size in (0, FRAME_SIZE):
            with unittest.mock.patch("xpire.devices.screen.FRAME_SIZE", frame_size):
                self.screen.set_aspect(WIDE_SCREEN)
                sizes[frame_size] = self.screen.canvas_size
        self.assertEqual(sizes[0], sizes[FRAME_SIZE])

    def test_a_line_is_drawn_over_the_border_and_the_frame(self) -> None:
        self.screen.set_aspect(TALL_SCREEN)  # game from pixel 51
        self.screen.draw_line(17, line_of(INK))  # row 17: the second stripe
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
        self.screen.set_aspect(WIDE_SCREEN)
        self.beam_frame()
        first, last = 85, 85 + LINES - 1
        for row in (first - 2, first - 1, last + 1, last + 2):
            for x in (0, 128, 255):
                self.assertEqual(self.pixel(row, x), FRAME_COLOR, (row, x))
        for row in (first - 3, last + 3):
            self.assertIn(self.pixel(row, 0), BORDER_COLORS)
        self.assertEqual(self.pixel(first, 0), BLACK)  # the game's


class TestBorder(ScreenTestCase):
    def test_the_border_color_changes_every_16_rows(self) -> None:
        self.assertEqual(BORDER_LINES, 16)
        self.screen.set_aspect(WIDE_SCREEN)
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
            self.screen.set_aspect(aspect)
            for row in self.screen.border_rows:
                if row not in self.screen.frame_rows:
                    color = self.border(row // BORDER_LINES % 8)
                    self.assertEqual(self.pixel(row, 0), color, (aspect, row))
            # Whole stripes up to the one cut by the frame.
            whole = (self.screen.first_game_row - FRAME_SIZE) // BORDER_LINES
            stripes = self.stripes()[:whole]
            self.assertEqual(stripes, [BORDER_LINES] * whole, aspect)

    def test_the_border_rows_have_the_same_color_every_frame(self) -> None:
        self.screen.set_aspect(WIDE_SCREEN)
        frames = []
        for _ in range(3):
            self.beam_frame()
            frames.append([self.pixel(row, 0) for row in self.screen.border_rows])
        self.assertEqual(frames[0], frames[1])
        self.assertEqual(frames[1], frames[2])
        self.assertGreater(len(set(frames[0])), 1)  # stripes, not one color

    def test_the_colors_are_the_bars_in_an_order_chosen_when_made(self) -> None:
        self.assertCountEqual(self.screen.palette, BORDER_COLORS)
        with unittest.mock.patch(
            "random.sample", side_effect=lambda colors, k: list(reversed(colors))
        ):
            screen = Screen(LINE_LENGTH, LINES, BLANK_LINES, rotated=True)
        self.assertEqual(screen.palette, list(reversed(BORDER_COLORS)))
        screen.set_aspect(WIDE_SCREEN)
        self.assertEqual(tuple(screen.surface.get_at((0, 0)))[:3], BORDER_COLORS[-1])
        self.assertEqual(tuple(screen.surface.get_at((0, 16)))[:3], BORDER_COLORS[-2])

    def test_each_blank_line_draws_its_share_of_the_border_rows(self) -> None:
        # The palette is random and has black: mark the rows not yet drawn
        # with a color none of the bars has.
        unseen = (0x12, 0x34, 0x56)
        self.screen.set_aspect(WIDE_SCREEN)
        self.screen.framebuffer[:] = bytes(unseen) * (len(self.screen.framebuffer) // 3)
        self.screen.blank_line(0)  # the first rows after the game
        rows = self.screen.border_rows
        share = len(rows) // BLANK_LINES
        self.assertEqual(self.pixel(rows[0], 0), FRAME_COLOR)
        last = rows[share - 1]
        self.assertEqual(self.pixel(last, 0), self.border(last // BORDER_LINES % 8))
        self.assertEqual(self.pixel(rows[share + 1], 0), unseen)  # not yet

    def test_without_a_border_blank_lines_draw_nothing(self) -> None:
        drawn = bytes(self.screen.framebuffer)
        self.screen.blank_line(0)
        self.assertEqual(bytes(self.screen.framebuffer), drawn)


class TestScanlines(ScreenTestCase):
    def gaps(self, surface, vertical=False):
        """The dark pixels across the lines, as a string: # dark, . lit."""
        if vertical:
            pixels = [surface.get_at((x, 0)) for x in range(surface.get_width())]
        else:
            pixels = [surface.get_at((0, y)) for y in range(surface.get_height())]
        return "".join("#" if p[:3] == SCANLINE_SHADE else "." for p in pixels)

    def flat_screen(self) -> Screen:
        return Screen(LINE_LENGTH, LINES, BLANK_LINES)

    def test_thick_lines_get_a_thin_gap(self):
        # 4 lines of 6 pixels: a gap of 2 at the end of each one.
        mask = self.flat_screen().scanline_mask(4, (10, 24))
        self.assertEqual(self.gaps(mask), "....##" * 4)

    def test_the_gap_is_at_least_a_pixel(self):
        mask = self.flat_screen().scanline_mask(3, (10, 6))
        self.assertEqual(self.gaps(mask), ".#.#.#")

    def test_thin_lines_darken_every_other_line(self):
        mask = self.flat_screen().scanline_mask(6, (10, 6))
        self.assertEqual(self.gaps(mask), ".#.#.#")
        mask = self.flat_screen().scanline_mask(8, (10, 4))  # under a pixel
        self.assertIn("#", self.gaps(mask))

    def test_a_rotated_monitor_has_vertical_lines(self):
        mask = self.screen.scanline_mask(2, (8, 3))
        self.assertEqual(self.gaps(mask, vertical=True), "...#...#")
        self.assertEqual(self.gaps(mask), "...")  # down the first column

    def test_the_mask_is_made_once_per_size(self):
        screen = self.flat_screen()
        mask = screen.scanline_mask(4, (10, 24))
        self.assertIs(screen.scanline_mask(4, (10, 24)), mask)
        self.assertIsNot(screen.scanline_mask(4, (10, 48)), mask)

    def test_render_scales_the_picture(self):
        self.screen.draw_line(0, line_of(INK))
        picture = self.screen.render((448, 512))  # x2, rotated
        self.assertEqual(picture.get_size(), (448, 512))
        self.assertEqual(self.gaps(picture, vertical=True), "." * 448)

    def test_render_darkens_the_gaps_when_they_are_on(self):
        screen = Screen(1, 2, BLANK_LINES)  # 2 lines of a pixel
        screen.draw_line(0, line_of(INK)[:3])
        screen.draw_line(1, line_of(INK)[:3])
        screen.scanlines = True
        self.assertEqual(self.gaps(screen.render((4, 8))), "...#...#")


class TestTheBoardsMonitor(unittest.TestCase):
    """The Space Invaders board sends its lines to its monitor."""

    def setUp(self) -> None:
        self.scene = SpaceInvadersScene()
        self.scene.handle_events = unittest.mock.Mock()
        self.screen = self.scene.screen

    def test_the_monitor_is_rotated(self) -> None:
        self.assertTrue(self.screen.rotated)
        self.assertEqual(self.scene.get_frame().get_size(), (224, 256))

    def test_each_line_is_sent_when_hblank_begins(self) -> None:
        sent = []
        self.screen.draw_line = lambda line, pixels: sent.append(
            (line, self.scene.scheduler.now)
        )
        self.scene.run_frame()
        self.assertEqual([line for line, _ in sent], list(range(LINES)))
        # After the 256 visible pixels of the line (1,024 ticks), or the
        # instruction that reaches them.
        _, now = sent[1]
        self.assertTrue(1280 + 1024 <= now < 1280 + 1024 + 18 * 10)

    def test_the_monitor_sees_each_line_of_the_vertical_blank(self) -> None:
        blank = []
        self.screen.blank_line = blank.append
        self.scene.run_frame()
        self.assertEqual(blank, list(range(BLANK_LINES)))

    def test_the_pixels_come_from_video_memory(self) -> None:
        poke(self.scene.cpu, 0x2400, [0xFF] * 0x20)  # line 0: all ink
        self.scene.run_frame()
        self.assertEqual(tuple(self.screen.surface.get_at((0, 0)))[:3], INK)
        self.assertEqual(tuple(self.screen.surface.get_at((0, 1)))[:3], BLACK)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
