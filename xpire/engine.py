import sys
import time
from typing import Callable

import pygame
from pygame.surface import Surface

from xpire.assets import font_path
from xpire.constants import Colors
from xpire.debugger.session import is_debuggable, open_debugger

BG_COLOR = (0x20, 0x22, 0x2E)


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


class GameManager:

    def __init__(self, scene: GameScene, debug: bool = False, title: str = "xpire"):
        pygame.init()
        pygame.font.init()

        self.screen_size = (800, 600)

        self.scene = scene
        self.clock = pygame.time.Clock()  # measures the fps (debug info)
        self.pacer = FramePacer(getattr(scene, "FRAME_RATE", GameScene.FRAME_RATE))
        self.screen = pygame.display.set_mode(self.screen_size)
        pygame.display.set_caption(title)
        self.debug_font = None  # created on first use, then reused
        self.debug_session = None
        if debug:
            self.open_debugger()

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
                if event.key == pygame.K_f:
                    pygame.display.toggle_fullscreen()
                elif event.key == pygame.K_d:
                    self.open_debugger()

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

    def start(self):
        running = True
        while running:
            self.pacer.wait()
            self.clock.tick()
            self.screen.fill(BG_COLOR)
            frame: Surface = self.next_frame()

            self.handle_events()
            surface = pygame.transform.scale(
                frame,
                (frame.get_width() * 2, frame.get_height() * 2),
            )

            x_position = self.screen.get_width() // 2 - surface.get_width() // 2
            y_position = self.screen.get_height() // 2 - surface.get_height() // 2
            self.screen.blit(surface, (x_position, y_position))

            # self.print_debug_info()
            pygame.display.update()

            running = not self.scene.is_finished
