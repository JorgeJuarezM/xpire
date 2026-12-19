import sys
import time
from typing import Callable, Tuple

import pygame
from pygame.surface import Surface

from xpire.assets import font_path
from xpire.constants import Colors
from xpire.debugger.session import is_debuggable, open_debugger

BG_COLOR = (0x20, 0x22, 0x2E)
FULLSCREEN_COLOR = (0, 0, 0)
# Scanlines: the gap between two lines of the beam takes this part of a
# line's thickness on screen, and darkens the picture to this shade
# (multiplied: 0x50 leaves about a third of the light).
SCANLINE_GAP = 1 / 3
SCANLINE_SHADE = (0x50, 0x50, 0x50)


class GameScene:
    # Frames per second of the emulated machine.
    FRAME_RATE = 60.0
    # Whether the beam's lines are vertical on screen (a rotated monitor)
    # or horizontal: the direction of the scanlines.
    LINES_ARE_VERTICAL = False

    def __init__(self):
        self.is_finished = False

    def update(self) -> pygame.surface.Surface:
        """Update the game state."""

    def get_background_color(self) -> tuple[int, int, int]:
        return Colors.BLACK

    def get_ink_color(self) -> tuple[int, int, int]:
        return Colors.WHITE


class FramePacer:
    """
    Keep the frames at the machine's rate (e.g. 59.54 Hz), not at a rounded
    number of milliseconds: each frame is due a fixed period after the
    previous one, so the rate does not drift.

    If the emulator falls behind by more than a frame, it continues from now
    instead of running fast to catch up.
    """

    def __init__(
        self,
        rate: float,
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.period = 1.0 / rate
        self.clock = clock
        self.sleep = sleep
        self.deadline = None

    def wait(self) -> None:
        """Wait until the next frame is due."""
        now = self.clock()
        if self.deadline is None or now - self.deadline > self.period:
            self.deadline = now  # first frame, or too far behind
        elif now < self.deadline:
            self.sleep(self.deadline - now)
        self.deadline += self.period


DEFAULT_FRAME = (224, 256)  # the rotated screen of the Space Invaders board


def fit(frame: Tuple[int, int], area: Tuple[int, int]) -> pygame.Rect:
    """The largest rect with the frame's aspect ratio, centered in the area."""
    frame_width, frame_height = frame
    area_width, area_height = area
    scale = min(area_width / frame_width, area_height / frame_height)
    width, height = int(frame_width * scale), int(frame_height * scale)
    return pygame.Rect(
        (area_width - width) // 2, (area_height - height) // 2, width, height
    )


class GameManager:

    def __init__(
        self,
        scene: GameScene,
        debug: bool = False,
        title: str = "xpire",
        fullscreen: bool = False,
        scale: int = 1,
        scanlines: bool = False,
    ):
        pygame.init()
        pygame.font.init()

        self.scene = scene
        self.clock = pygame.time.Clock()  # measures the fps (debug info)
        self.pacer = FramePacer(getattr(scene, "FRAME_RATE", GameScene.FRAME_RATE))
        # Scanlines: a dark gap between the beam's lines (see
        # scanline_mask), and the mask for the last size drawn.
        self.scanlines = scanlines
        self._scanline_mask = None
        # The size the scene's canvas was made for (see fit_canvas).
        self.canvas_area = None
        if hasattr(scene, "set_display_aspect"):
            # The window opens with the proportions of the screen.
            self.fit_canvas(pygame.display.get_desktop_sizes()[0])
        width, height = self.first_window_size()
        self.window_size = (width * scale, height * scale)
        self.fullscreen = fullscreen
        self.screen = self.set_mode()
        pygame.display.set_caption(title)
        self.debug_font = None  # created on first use, then reused
        self.debug_session = None
        if debug:
            self.open_debugger()

    def first_window_size(self) -> Tuple[int, int]:
        """The real size of the game: one window pixel per pixel of the board."""
        get_frame = getattr(self.scene, "get_frame", None)
        return get_frame().get_size() if get_frame else DEFAULT_FRAME

    def set_mode(self) -> Surface:
        """Open the window, or the full screen, as self.fullscreen says."""
        if self.fullscreen:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            screen = pygame.display.set_mode(self.window_size, pygame.RESIZABLE)
        pygame.mouse.set_visible(not self.fullscreen)
        return screen

    def toggle_scanlines(self) -> None:
        self.scanlines = not self.scanlines

    def scanline_mask(self, lines: int, size: Tuple[int, int]) -> Surface:
        """
        A mask to multiply over a picture of ``lines`` beam lines drawn at
        ``size``: white, with a dark gap at the end of each line, a third
        of its thickness on screen (at least 1 pixel), so that every line
        of the game is still seen, as on a CRT. Lines thinner than 2 pixels
        have no room for a gap: then every other line is darkened instead.
        """
        vertical = getattr(self.scene, "LINES_ARE_VERTICAL", False)
        key = (lines, size, vertical)
        if self._scanline_mask is not None and self._scanline_mask[0] == key:
            return self._scanline_mask[1]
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

    def toggle_fullscreen(self) -> None:
        if not self.fullscreen:
            # Back from the full screen, the window keeps the size it had.
            self.window_size = self.screen.get_size()
        self.fullscreen = not self.fullscreen
        self.screen = self.set_mode()

    def open_debugger(self) -> None:
        """Open the debugger window (paused) unless it is already open."""
        if self.debug_session is not None and not self.debug_session.closed:
            return
        if not is_debuggable(self.scene):
            return
        self.debug_session = open_debugger(self.scene, paused=True)

    def close_debugger(self) -> None:
        if self.debug_session is not None:
            self.debug_session.close()

    def next_frame(self) -> Surface:
        """Run the scene for one frame, through the debugger if it is open."""
        session = self.debug_session
        if session is None or session.closed:
            return self.scene.update()
        session.tick()
        return self.scene.get_frame()

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.close_debugger()
                pygame.quit()
                sys.exit(0)
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_f, pygame.K_F11):
                    self.toggle_fullscreen()
                elif event.key == pygame.K_ESCAPE and self.fullscreen:
                    self.toggle_fullscreen()
                elif event.key == pygame.K_d:
                    self.open_debugger()
                elif event.key == pygame.K_s:
                    self.toggle_scanlines()

    def print_debug_info(self) -> None:
        if self.debug_font is None:
            self.debug_font = pygame.font.Font(font_path(), 20)
        my_font = self.debug_font
        offset = 500

        time_surface = my_font.render(
            f"FPS: {self.clock.get_fps():.0f}", False, (0xFF, 0xFF, 0xFF)
        )
        self.screen.blit(time_surface, (30, 0 + offset))

        time_surface = my_font.render(
            f"Time: {self.clock.get_time()}", False, (0xFF, 0xFF, 0xFF)
        )
        self.screen.blit(time_surface, (30, 50 + offset))

    def fit_canvas(self, area: Tuple[int, int]) -> bool:
        """
        Give the scene's canvas the proportions of ``area``, if the scene
        can (a border fills the rest) and they changed. Returns True if the
        canvas changed.
        """
        set_display_aspect = getattr(self.scene, "set_display_aspect", None)
        if set_display_aspect is None or area == self.canvas_area:
            return False
        self.canvas_area = area
        set_display_aspect(area)
        return True

    def draw(self, frame: Surface) -> None:
        """Draw the frame as large as the window or screen allows."""
        self.screen = pygame.display.get_surface() or self.screen
        size = self.screen.get_size()
        if self.fit_canvas(size):
            # Resized: the canvas takes the new proportions, so the border
            # fills the window or the screen.
            frame = self.scene.get_frame()
        # Black bars around the game in full screen, as on a cabinet, if
        # the scene has no border to fill them.
        self.screen.fill(FULLSCREEN_COLOR if self.fullscreen else BG_COLOR)
        rect = fit(frame.get_size(), size)
        if self.canvas_area is not None:
            rect = self.screen.get_rect()  # the canvas has its proportions
        picture = pygame.transform.scale(frame, rect.size)
        if self.scanlines:
            vertical = getattr(self.scene, "LINES_ARE_VERTICAL", False)
            lines = frame.get_width() if vertical else frame.get_height()
            mask = self.scanline_mask(lines, rect.size)
            picture.blit(mask, (0, 0), special_flags=pygame.BLEND_MULT)
        self.screen.blit(picture, rect)

    def start(self):
        running = True
        while running:
            self.pacer.wait()
            self.clock.tick()
            frame: Surface = self.next_frame()

            self.handle_events()
            self.draw(frame)

            # self.print_debug_info()
            pygame.display.update()

            running = not self.scene.is_finished
