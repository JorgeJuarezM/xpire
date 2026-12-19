import unittest

from tests.base.base import ColorBaseTest
from xpire.constants import Colors
from xpire.scenes.xpire import BACKGROUND_COLOR_PORT, COLOR_PALETTE, XpireScene


class TestXpireScene(ColorBaseTest):
    def setUp(self):
        self.scene = XpireScene()

    def test_draw_line(self):
        self.scene.get_background_color = unittest.mock.Mock()
        self.scene.get_background_color.return_value = Colors.RED

        self.scene.draw_line(0)
        for i in range(self.scene.screen.surface.get_width()):
            self.assertEqual(self.scene.screen.surface.get_at((i, 0)), Colors.RED)
            self.assertNotEqual(self.scene.screen.surface.get_at((i, 1)), Colors.RED)

        self.scene.get_background_color.assert_called_once()

    def test_background_color_can_change_between_lines(self):
        self.scene.cpu.bus.write(BACKGROUND_COLOR_PORT, 0x01)
        self.scene.draw_line(0)
        self.scene.cpu.bus.write(BACKGROUND_COLOR_PORT, 0x03)
        self.scene.draw_line(1)

        self.assertEqual(self.scene.screen.surface.get_at((0, 0)), Colors.RED)
        self.assertEqual(self.scene.screen.surface.get_at((0, 1)), Colors.BLUE)

    def test_get_ink_color(self):
        color = self.scene.get_ink_color()
        self._test_colors(color)

    def test_get_background_color(self):
        color = self.scene.get_background_color()
        self._test_colors(color)

    def test_get_background_color__out_of_bounds(self):
        self.scene.cpu.bus.write(BACKGROUND_COLOR_PORT, 0xFF)
        color = self.scene.get_background_color()
        self._test_colors(color)

    def test_background_color_is_selected_with_out(self):
        self.scene.cpu.bus.write(BACKGROUND_COLOR_PORT, 0x02)
        self.assertEqual(self.scene.get_background_color(), COLOR_PALETTE[2])

    def test_memory_0x4000_does_not_select_background_color(self):
        # 0x4000 mirrors the ROM at 0x0000; it is no longer a color register.
        self.scene.cpu.write_memory_byte(0x4000, 0x02)
        self.assertEqual(self.scene.background_color.read(), 0x00)
