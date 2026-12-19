"""Shared setup for the debugger tests: a Space Invaders scene with a tiny program."""

import unittest.mock

from tests.memory import poke
from xpire.scenes.space_invaders import SpaceInvadersScene

# 0000  LXI SP,0x2400
# 0003  MVI A,0x42
# 0005  NOP
# 0006  JMP 0x0005
PROGRAM = bytes([0x31, 0x00, 0x24, 0x3E, 0x42, 0x00, 0xC3, 0x05, 0x00])


def make_scene() -> SpaceInvadersScene:
    scene = SpaceInvadersScene()
    poke(scene.cpu, 0, PROGRAM)
    scene.handle_events = unittest.mock.Mock()  # no keyboard in tests
    return scene
