"""
A bot that plays Space Invaders on the xpire emulator.

It inserts a coin, starts a one-player game and plays until the first wave
is cleared or the game is over. Each frame it reads the game state from the
emulated RAM and drives input port 1, the same port the keyboard uses:

- Aim: move under the closest column of aliens that is still alive.
- Dodge: find falling bombs in video memory, in the band right above the
  player, and stay in the safe position closest to the aim.
- Fire in short taps (the game needs the button released between shots).

RAM addresses follow the Computer Archeology disassembly of Space Invaders.

Usage:
    python scripts/invaders_bot.py ROM [--headless] [--no-sound] [--max-frames N]
        [--shots DIR]

Exit status: 0 wave cleared, 1 game over, 2 window closed, 3 frame limit.
"""

import argparse
import os
import sys

# Hide pygame's banner; it must be set before pygame is imported.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from xpire.audio import SoundPlayer  # noqa: E402
from xpire.scenes.space_invaders import (  # noqa: E402
    SCREEN_HEIGHT,
    SCREEN_LINE_SIZE,
    SCREEN_WIDTH,
    VIDEO_MEMORY_BASE,
    SpaceInvadersScene,
)

# Input port 1 bits.
COIN, START, FIRE, LEFT, RIGHT = 0x01, 0x04, 0x10, 0x20, 0x40

# Game RAM.
REF_ALIEN_X = 0x200A  # x of the reference alien (bottom left of the rack)
PLAYER_X = 0x201B
NUM_ALIENS = 0x2082
GAME_MODE = 0x20EF  # 1 while a game is running
ALIEN_RACK = 0x2100  # 55 bytes: 5 rows x 11 columns, non-zero = alive
SHIPS_P1 = 0x21FF  # ships left, player 1

# Video memory geometry. Each screen line holds 32 bytes; byte n covers
# rows 8n..8n+7 counted from the bottom. The player is drawn in byte 4 and
# the shields in bytes 6 and 7.
SHIELD_BYTES = (6, 7)
BOMB_BYTES = range(5, 11)  # rows 40..87, right above the player
PLAYER_LINE_OFFSET = 30  # player left edge (screen line) = PLAYER_X - 30
PLAYER_WIDTH = 13
PLAYER_MIN, PLAYER_MAX = 8, 200
MIN_SHIELD_LINES = 80  # the four shields are drawn once this many lines

WINDOW_SIZE = (SCREEN_HEIGHT * 2, SCREEN_WIDTH * 2)
FPS = 60


class BotScene(SpaceInvadersScene):
    def __init__(self):
        super().__init__()
        self.frame = 0
        self.keys = 0
        self.shields = set()
        self.previous_bombs = {}

    def handle_events(self):
        """Feed the keys chosen by the bot instead of the keyboard."""
        self.p1_controller.reset()
        if self.keys:
            self.p1_controller.write(self.keys)

    def peek(self, address: int) -> int:
        return self.cpu.memory_bus.read(address)

    def video_byte(self, line: int, byte: int) -> int:
        return self.peek(VIDEO_MEMORY_BASE + line * SCREEN_LINE_SIZE + byte)

    def game_running(self) -> bool:
        return self.peek(GAME_MODE) == 1

    def decide(self) -> int:
        """Return the input port bits for the next frame."""
        fire = FIRE if self.frame % 4 < 2 else 0
        if not self.game_running():
            # Attract mode: insert a coin, then press start.
            step = self.frame % 240
            if 60 <= step < 66:
                return COIN
            if 150 <= step < 156:
                return START
            return 0

        if len(self.shields) < MIN_SHIELD_LINES:
            self.shields = {
                line
                for line in range(SCREEN_HEIGHT)
                if any(self.video_byte(line, b) for b in SHIELD_BYTES)
            }
            if len(self.shields) < MIN_SHIELD_LINES:
                return fire

        rack = [self.peek(ALIEN_RACK + i) for i in range(55)]
        alive_columns = [
            column
            for column in range(11)
            if any(rack[row * 11 + column] for row in range(5))
        ]
        if not alive_columns:
            return 0

        player_x = self.peek(PLAYER_X)
        left = player_x - PLAYER_LINE_OFFSET
        danger = self.find_bombs()

        def is_safe(position: int) -> bool:
            return not any(
                line in danger
                for line in range(position - 1, position + PLAYER_WIDTH + 1)
            )

        # Aim at the alive column closest to the player.
        ref_x = self.peek(REF_ALIEN_X)
        targets = [ref_x + column * 16 for column in alive_columns]
        aim_x = min(targets, key=lambda x: abs(x - player_x))
        aim = min(max(aim_x - PLAYER_LINE_OFFSET, PLAYER_MIN), PLAYER_MAX)

        if is_safe(left):
            # Stay inside the safe stretch around the player.
            low = left
            while low - 1 >= PLAYER_MIN and is_safe(low - 1):
                low -= 1
            high = left
            while high + 1 <= PLAYER_MAX and is_safe(high + 1):
                high += 1
            goal = min(max(aim, low), high)
        else:
            candidates = [p for p in range(PLAYER_MIN, PLAYER_MAX + 1) if is_safe(p)]
            goal = (
                min(candidates, key=lambda p: (abs(p - left), abs(p - aim)))
                if candidates
                else aim
            )

        keys = fire
        if goal < left - 1:
            keys |= LEFT
        elif goal > left + 1:
            keys |= RIGHT
        return keys

    def find_bombs(self) -> set:
        """Return the screen lines a falling bomb is about to hit."""
        lowest = {}
        for line in range(SCREEN_HEIGHT):
            for byte in BOMB_BYTES:
                if byte in SHIELD_BYTES and line in self.shields:
                    continue
                value = self.video_byte(line, byte)
                if value:
                    lowest[line] = byte * 8 + (value & -value).bit_length() - 1
                    break

        previous, self.previous_bombs = self.previous_bombs, lowest
        danger = set()
        for line, row in lowest.items():
            # The player's own shot moves up; bombs do not.
            if line in previous and row > previous[line]:
                continue
            danger.update(range(line - 2, line + 3))
        return danger


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("rom", help="path to the Space Invaders ROM")
    parser.add_argument(
        "--headless", action="store_true", help="run without a window, at full speed"
    )
    parser.add_argument(
        "--no-sound", action="store_true", help="mute the sound effects"
    )
    parser.add_argument("--max-frames", type=int, default=20000)
    parser.add_argument("--shots", help="save a screenshot every 600 frames here")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"

    pygame.init()
    scene = BotScene()
    scene.load_rom(args.rom)
    if not args.headless and not args.no_sound:
        scene.sound_board.player = SoundPlayer()
    clock = pygame.time.Clock()
    screen = None
    if not args.headless:
        screen = pygame.display.set_mode(WINDOW_SIZE)
        pygame.display.set_caption("xpire - Space Invaders bot")
    if args.shots:
        os.makedirs(args.shots, exist_ok=True)

    def step(keys: int) -> bool:
        """Run one frame. Return False if the window was closed."""
        scene.keys = keys
        frame = scene.update()
        scene.frame += 1
        if args.shots and scene.frame % 600 == 0:
            pygame.image.save(frame, os.path.join(args.shots, f"{scene.frame:05d}.png"))
        if screen is None:
            return True
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
        screen.blit(pygame.transform.scale(frame, WINDOW_SIZE), (0, 0))
        pygame.display.update()
        clock.tick(FPS)
        return True

    started = False
    last_report = None
    while scene.frame < args.max_frames:
        if not step(scene.decide()):
            return 2

        report = (scene.peek(NUM_ALIENS), scene.peek(SHIPS_P1))
        if scene.game_running() and report != last_report:
            print(f"frame {scene.frame}: aliens={report[0]} ships={report[1]}")
            last_report = report

        if scene.game_running():
            started = True
            if scene.peek(NUM_ALIENS) == 0:
                print(f"Wave cleared at frame {scene.frame}")
                # Keep going for a few seconds to show the next wave.
                for _ in range(4 * FPS):
                    if not step(0):
                        return 2
                return 0
        elif started:
            print(f"Game over at frame {scene.frame}")
            return 1

    print("Frame limit reached")
    return 3


if __name__ == "__main__":
    sys.exit(main())
