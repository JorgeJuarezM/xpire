"""
The monitor: what the board's video signal becomes on screen.

The board does not have a screen. Its video circuit sends, line by line as
the beam goes, the pixels of each line and the blanking signals down a cable
to a CRT monitor, a separate unit of the cabinet. ``Screen`` is that
monitor: the board hands it each line when the beam has drawn it
(``draw_line``) and tells it about each line of the vertical blank
(``blank_line``); it knows nothing of the board's memory or CPU.

It keeps the picture as the beam draws it, before the monitor's rotation
(see ``get_frame``): its rows are the beam's lines. Around the game it can
draw what no board has, but makes the picture fit the window:

- A border, so that the canvas has the proportions of the window or the
  screen (``set_aspect``). It is drawn by the beam too: the beam goes over
  each row at the same moment of every frame, and the border changes color
  every ``BORDER_LINES`` rows, through a TV's color bars in an order chosen
  when the monitor is made.
- A thin gray frame next to the game, drawn on the border.
- Scanlines: a thin dark gap between the beam's lines, as on a CRT, drawn
  when the picture is scaled to the window (``render``).

Without an aspect (screenshots, tests) the canvas is only the game.
"""

import random
from typing import List, Optional, Tuple

import pygame
from pygame.surface import Surface

BYTES_PER_PIXEL = 3  # RGB

# The colors of a TV's color bars (EBU and SMPTE, at 75%). Each monitor
# shuffles them once, when it is made (see Screen.palette).
BORDER_COLORS = (
    (0xBF, 0xBF, 0xBF),  # white
    (0xBF, 0xBF, 0x00),  # yellow
    (0x00, 0xBF, 0xBF),  # cyan
    (0x00, 0xBF, 0x00),  # green
    (0xBF, 0x00, 0xBF),  # magenta
    (0xBF, 0x00, 0x00),  # red
    (0x00, 0x00, 0xBF),  # blue
    (0x00, 0x00, 0x00),  # black
)
BORDER_LINES = 16
# A frame between the border and the game, so that the game stands out
# whatever the colors next to it: FRAME_SIZE pixels of gray, a color none
# of the bars has. It is drawn on the border, next to the game, so it does
# not change the size of the canvas.
FRAME_SIZE = 2
FRAME_COLOR = (0x80, 0x80, 0x80)
# Scanlines: the gap between two lines of the beam takes this part of a
# line's thickness on screen, and darkens the picture to this shade
# (multiplied: 0x50 leaves about a third of the light).
SCANLINE_GAP = 1 / 3
SCANLINE_SHADE = (0x50, 0x50, 0x50)


def even(size: float) -> int:
    """The nearest even number to size."""
    return 2 * round(size / 2)


def border_color_of(row: int) -> int:
    """The border color of a row of the canvas: its index in the palette."""
    return row // BORDER_LINES % len(BORDER_COLORS)


class Screen:
    """
    A monitor for a picture of ``lines`` visible lines of ``line_length``
    pixels, with ``blank_lines`` lines of vertical blank per frame. A
    ``rotated`` monitor is mounted turned 90 degrees, as in many cabinets:
    its lines are vertical on screen.
    """

    def __init__(
        self, line_length: int, lines: int, blank_lines: int, rotated: bool = False
    ) -> None:
        self.line_length = line_length
        self.lines = lines
        self.blank_lines = blank_lines
        self.rotated = rotated
        self.line_size = line_length * BYTES_PER_PIXEL
        # The border's colors, in a random order (see BORDER_COLORS).
        self.palette = random.sample(BORDER_COLORS, len(BORDER_COLORS))
        self.scanlines = False
        self._scanline_mask = None  # (key, mask) for the last size
        # The last pixels the board sent for each line, to redraw the
        # picture at once when the canvas changes (see set_aspect).
        self._line_pixels: List[Optional[bytes]] = [None] * lines
        self.set_aspect(None)

    def set_aspect(self, aspect: Optional[Tuple[int, int]]) -> None:
        """
        Size the canvas for a display of ``aspect`` (width, height): a border
        around the game makes it as wide, in proportion, as the display, and
        a frame is drawn on the border, next to the game. With None the
        canvas is only the game.

        The border adds pixels to each line and lines before and after the
        game's: on a rotated monitor the canvas is ``lines`` wide.
        """
        line_length, lines = self.line_length, self.lines
        if aspect is not None:
            width, height = aspect
            if self.rotated:
                width, height = height, width
            # Sizes are kept even, as the game's, so that the border has the
            # same size on both sides and the game is centered.
            if width * self.lines >= height * self.line_length:
                line_length = max(line_length, even(self.lines * width / height))
            else:
                lines = max(lines, even(self.line_length * height / width))
        self.canvas_size = (line_length, lines)
        self.row_size = line_length * BYTES_PER_PIXEL
        game_start = (line_length - self.line_length) // 2
        self.game_offset = game_start * BYTES_PER_PIXEL
        top = (lines - self.lines) // 2
        self.first_game_row = top
        bottom = top + self.lines
        # Rows with no game line, in the order the beam reaches them during
        # VBLANK: after the last game line, then before the first. The
        # nearest to the game are the frame's, as many as the border has.
        self.border_rows = list(range(bottom, lines)) + list(range(top))
        self.frame_rows = set(range(max(0, top - FRAME_SIZE), top)) | set(
            range(bottom, min(lines, bottom + FRAME_SIZE))
        )
        self.has_border = aspect is not None
        # Each row as the beam draws it, in each color of the border: the
        # border, and over it the frame across the game, as far as the
        # border reaches (the game's pixels go over the frame later, leaving
        # its ends).
        frame = min(FRAME_SIZE, game_start)
        frame_pixels = bytes(FRAME_COLOR) * (self.line_length + 2 * frame)
        frame_start = (game_start - frame) * BYTES_PER_PIXEL
        self._border_lines = []
        self._framed_lines = []
        for color in self.palette:
            row = bytearray(bytes(color) * line_length)
            self._border_lines.append(bytes(row))
            row[frame_start : frame_start + len(frame_pixels)] = frame_pixels
            self._framed_lines.append(bytes(row))
        # RGB framebuffer shared with self.surface: writing a line of bytes
        # updates the surface without per-pixel calls.
        self.framebuffer = bytearray(lines * self.row_size)
        self.surface = pygame.image.frombuffer(
            self.framebuffer, (line_length, lines), "RGB"
        )
        if self.has_border:
            self.redraw()

    def redraw(self) -> None:
        """
        Draw the whole canvas at once, as the beam would over a frame, with
        the last pixels of each line. Used when the canvas changes size, so
        that it does not stay black until the beam goes over it.
        """
        for line, pixels in enumerate(self._line_pixels):
            if pixels is not None:
                self.draw_line(line, pixels)
        for blank_line in range(self.blank_lines):
            self.blank_line(blank_line)

    def draw_line(self, line: int, pixels: bytes) -> None:
        """
        The beam has drawn a visible line with these RGB pixels: draw it on
        the canvas, first the whole row in its border color with the frame,
        then the pixels over it.
        """
        self._line_pixels[line] = pixels
        row = self.first_game_row + line
        start = row * self.row_size
        framebuffer = self.framebuffer
        if self.has_border:
            framebuffer[start : start + self.row_size] = self._framed_lines[
                border_color_of(row)
            ]
        start += self.game_offset
        framebuffer[start : start + self.line_size] = pixels

    def blank_line(self, blank_line: int) -> None:
        """
        The beam has gone over a line of the vertical blank: draw the share
        of the border rows (the canvas rows with no game line) that falls to
        it, each in its border color.
        """
        if not self.has_border:
            return
        rows = self.border_rows
        first = blank_line * len(rows) // self.blank_lines
        last = (blank_line + 1) * len(rows) // self.blank_lines
        frame_rows = self.frame_rows
        size = self.row_size
        for row in rows[first:last]:
            lines = self._framed_lines if row in frame_rows else self._border_lines
            self.framebuffer[row * size : (row + 1) * size] = lines[
                border_color_of(row)
            ]

    def get_frame(self) -> Surface:
        """The picture as it is seen: turned if the monitor is rotated."""
        if self.rotated:
            return pygame.transform.rotate(self.surface, 90)
        return self.surface

    def render(self, size: Tuple[int, int]) -> Surface:
        """The picture scaled to ``size``, with the scanlines if they are on."""
        picture = pygame.transform.scale(self.get_frame(), size)
        if self.scanlines:
            mask = self.scanline_mask(self.canvas_size[1], size)
            picture.blit(mask, (0, 0), special_flags=pygame.BLEND_MULT)
        return picture

    def scanline_mask(self, lines: int, size: Tuple[int, int]) -> Surface:
        """
        A mask to multiply over a picture of ``lines`` beam lines drawn at
        ``size``: white, with a dark gap at the end of each line, a third
        of its thickness on screen (at least 1 pixel), so that every line
        of the game is still seen, as on a CRT. Lines thinner than 2 pixels
        have no room for a gap: then every other line is darkened instead.
        On a rotated monitor the lines are vertical.
        """
        key = (lines, size, self.rotated)
        if self._scanline_mask is not None and self._scanline_mask[0] == key:
            return self._scanline_mask[1]
        vertical = self.rotated
        mask = Surface(size)
        mask.fill((0xFF, 0xFF, 0xFF))
        length = size[0] if vertical else size[1]
        across = size[1] if vertical else size[0]
        for line in range(lines):
            start = length * line // lines
            end = length * (line + 1) // lines
            thickness = end - start
            if thickness >= 2:
                gap = max(1, round(thickness * SCANLINE_GAP))
                start = end - gap
            elif line % 2 == 0:
                continue
            gap_rect = (
                (start, 0, end - start, across)
                if vertical
                else (0, start, across, end - start)
            )
            mask.fill(SCANLINE_SHADE, gap_rect)
        self._scanline_mask = (key, mask)
        return mask
