"""
Test class for Bus.
"""

import unittest
import unittest.mock

import pygame
from faker import Faker

from xpire import engine
from xpire.engine import GameManager

fake = Faker()


class MockScene:
    def __init__(self, surface):
        self.surface = surface

    def update(self):
        return self.surface


class TestEngine(unittest.TestCase):

    @unittest.mock.patch("pygame.init")
    @unittest.mock.patch("pygame.display.set_mode")
    def setUp(self, mock_set_mode, mock_init) -> None:
        self.surface = pygame.Surface((800, 600))

        mock_set_mode.return_value = self.surface
        mock_init.return_value = None

        self.engine = GameManager(scene=MockScene(surface=self.surface))

    @unittest.mock.patch("pygame.event.get")
    @unittest.mock.patch("pygame.display.update")
    def test_start(self, mock_update, mock_get):
        mock_update.return_value = None
        mock_get.return_value = []

        self.engine.scene.is_finished = unittest.mock.Mock()
        self.engine.scene.is_finished.return_value = True

        self.engine.start()

        mock_update.assert_called_once()
        mock_get.assert_called_once()

    def test_print_debug_info_creates_the_font_once(self):
        pygame.font.init()

        with unittest.mock.patch(
            "pygame.font.Font", wraps=pygame.font.Font
        ) as font_class:
            self.engine.print_debug_info()
            self.engine.print_debug_info()

        font_class.assert_called_once()

    def test_print_debug_info_uses_bundled_font(self):
        pygame.font.init()
        self.surface.fill((0, 0, 0))

        with unittest.mock.patch(
            "xpire.engine.font_path", wraps=engine.font_path
        ) as font_path:
            self.engine.print_debug_info()

        font_path.assert_called()
        # Something was drawn where the debug text goes.
        text_area = self.surface.subsurface((30, 500, 200, 100))
        self.assertGreater(pygame.transform.average_color(text_area)[0], 0)
