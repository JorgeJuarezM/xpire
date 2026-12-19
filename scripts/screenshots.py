"""
Render the screenshots of the README (docs/screenshots) from the ROMs in
ROMS/, without opening a window.

Each game runs with scripted inputs (a coin, start, then moving and firing)
and a frame is saved at given moments: its attract mode and a game.

Usage: python scripts/screenshots.py [ROMS] [OUTPUT]
"""

import os
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from xpire.cli import MACHINES  # noqa: E402

COIN, START, FIRE, LEFT, RIGHT = 0x01, 0x04, 0x10, 0x20, 0x40
COIN_FRAME = 1000  # after the boot of every game
START_FRAME = 1100
PLAY_FRAME = 1200
SCALE = 2

# (name, machine, path in ROMS, {screenshot: frame})
GAMES = (
    ("invaders", "SI", "invaders/invaders.rom", {"attract": 600, "game": 1900}),
    ("ozmawars", "OZMAWARS", "ozmawars", {"attract": 700, "game": 2000}),
    ("ozmawars2", "OZMAWARS", "ozmawars2", {"attract": 700, "game": 2000}),
    ("ozmawars3", "OZMAWARS", "ozmawars3", {"attract": 700, "game": 2000}),
    ("ozmawarsmr", "OZMAWARS", "ozmawarsmr", {"attract": 700, "game": 2000}),
    ("lrescue", "LRESCUE", "lrescue", {"attract": 900, "game": 2000}),
    ("spaceph", "SPACEPH", "spaceph", {"attract": 700, "game": 2000}),
    ("solfight", "SOLFIGHT", "solfight", {"attract": 700, "game": 2000}),
    ("schaser", "SCHASER", "schaser", {"attract": 300, "game": 1500}),
)

# Machines whose controls are not on the bits of Space Invaders: the bit of
# each of its buttons.
BUTTON_BITS = {
    "SCHASER": {COIN: 0x80, START: 0x40, FIRE: 0x10, LEFT: 0x02, RIGHT: 0x08},
}


def translate(machine: str, value: int) -> int:
    bits = BUTTON_BITS.get(machine)
    if bits is None:
        return value
    return sum(bit for button, bit in bits.items() if value & button)


def buttons(frame: int) -> int:
    if COIN_FRAME <= frame < COIN_FRAME + 10:
        return COIN
    if START_FRAME <= frame < START_FRAME + 10:
        return START
    if frame >= PLAY_FRAME:
        return FIRE | (LEFT if frame // 40 % 2 else RIGHT)
    return 0


def capture(machine: str, rom: str, shots: dict) -> dict:
    scene = MACHINES[machine].scene()
    scene.load_rom(rom)
    frame = 0

    # Space Chaser reads its controls from its own port (scene.controls).
    controls = getattr(scene, "controls", None) or scene.p1_controller

    def handle_events() -> None:
        controls.reset()
        controls.write(translate(machine, buttons(frame)))

    scene.handle_events = handle_events
    images = {}
    wanted = {at: name for name, at in shots.items()}
    for frame in range(max(wanted) + 1):
        scene.update()
        if frame in wanted:
            images[wanted[frame]] = pygame.transform.scale_by(scene.get_frame(), SCALE)
    return images


def main(roms: str = "ROMS", output: str = "docs/screenshots") -> None:
    os.makedirs(output, exist_ok=True)
    for name, machine, path, shots in GAMES:
        rom = os.path.join(roms, path)
        if not os.path.exists(rom):
            print(f"skipped {name}: {rom} not found")
            continue
        for shot, image in capture(machine, rom, shots).items():
            target = os.path.join(output, f"{name}-{shot}.png")
            pygame.image.save(image, target)
            print(target)


if __name__ == "__main__":
    main(*sys.argv[1:3])
