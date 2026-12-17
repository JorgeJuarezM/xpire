import sys

import pygame
from pygame.surface import Surface

from xpire.assets import font_path
from xpire.constants import Colors
from xpire.debugger.session import is_debuggable, open_debugger

BG_COLOR = (0x20, 0x22, 0x2E)


class GameScene:
    def __init__(self):
        self.is_finished = False

    def update(self) -> pygame.surface.Surface:
        """Update the game state."""

    def get_background_color(self) -> tuple[int, int, int]:
        return Colors.BLACK

    def get_ink_color(self) -> tuple[int, int, int]:
        return Colors.WHITE


class GameManager:

    def __init__(self, scene: GameScene, debug: bool = False):
        pygame.init()
        pygame.font.init()

        self.screen_size = (800, 600)

        self.scene = scene
        self.clock = pygame.time.Clock()
        self.screen = pygame.display.set_mode(self.screen_size)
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
            self.clock.tick(60)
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
