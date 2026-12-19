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


class GameScene:
    # Frames per second of the emulated machine.
    FRAME_RATE = 60.0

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
        # The scene's monitor (xpire.devices.screen.Screen), if it has one:
        # it makes the picture for the window. Without one the engine
        # scales the scene's frame itself.
        self.display = getattr(scene, "screen", None)
        if self.display is not None:
            self.display.scanlines = scanlines
        # The size the monitor's canvas was made for (see fit_canvas).
        self.canvas_area = None
        if self.display is not None:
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
        """Turn the monitor's scanlines on or off, if the scene has one."""
        if self.display is not None:
            self.display.scanlines = not self.display.scanlines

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
        Give the monitor's canvas the proportions of ``area`` if they
        changed (a border fills the rest). Returns True if it changed.
        """
        if self.display is None or area == self.canvas_area:
            return False
        self.canvas_area = area
        self.display.set_aspect(area)
        return True

    def draw(self, frame: Surface) -> None:
        """Draw the frame as large as the window or screen allows."""
        self.screen = pygame.display.get_surface() or self.screen
        size = self.screen.get_size()
        if self.display is not None:
            # The monitor fills the window: its canvas takes the window's
            # proportions whenever they change.
            self.fit_canvas(size)
            self.screen.blit(self.display.render(size), (0, 0))
            return
        # Black bars around the game in full screen, as on a cabinet.
        self.screen.fill(FULLSCREEN_COLOR if self.fullscreen else BG_COLOR)
        rect = fit(frame.get_size(), size)
        self.screen.blit(pygame.transform.scale(frame, rect.size), rect)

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
