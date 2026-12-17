import pygame

from xpire.constants import Colors
from xpire.devices.bus import Bus
from xpire.devices.device import Device
from xpire.scenes.space_invaders import SCREEN_WIDTH, SpaceInvadersScene

# Output port that selects the background color (an index into
# COLOR_PALETTE). Space Invaders does not use it.
BACKGROUND_COLOR_PORT = 0x07

COLOR_PALETTE = [
    Colors.BLACK,
    Colors.RED,
    Colors.GREEN,
    Colors.BLUE,
    Colors.BLACK,
]


class XpireScene(SpaceInvadersScene):
    def __init__(self):
        super().__init__()
        self.background_color = Device()
        self.cpu.bus.add_device(Bus.Address.BACKGROUND_COLOR, self.background_color)
        self.cpu.bus.write_mapping[BACKGROUND_COLOR_PORT] = Bus.Address.BACKGROUND_COLOR

    def get_background_color(self):
        color_index = self.background_color.read()
        try:
            return COLOR_PALETTE[color_index]
        except IndexError:
            return super().get_background_color()

    def get_ink_color(self):
        return Colors.BLACK

    def draw_line(self, line):
        pygame.draw.line(
            self.surface,
            self.get_background_color(),
            (0, line),
            (SCREEN_WIDTH, line),
        )
        return super().draw_line(line)

    def clear_screen(self):
        """Clear the screen (Skip)."""
