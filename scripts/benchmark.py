"""
Measure how fast the emulator runs a machine, without a window.

It runs the Space Invaders attract mode (the game plays its own demo) for a
number of frames and prints the frames per second. The real machine runs at
60 frames per second.

Usage:
    python scripts/benchmark.py ROM [--frames N] [--machine SI|XPIRE] [--profile]
"""

import argparse
import cProfile
import os
import pstats
import sys
import time

# No window: this measures the emulator, not the display.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from xpire.cli import MACHINES  # noqa: E402


def run(scene, frames: int) -> float:
    start = time.perf_counter()
    for _ in range(frames):
        scene.update()
    return time.perf_counter() - start


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("rom", help="path to the Space Invaders ROM")
    parser.add_argument("--frames", type=int, default=600)
    parser.add_argument("--machine", default="SI", choices=list(MACHINES))
    parser.add_argument(
        "--profile", action="store_true", help="print the top functions by time"
    )
    args = parser.parse_args(argv)

    pygame.init()
    scene = MACHINES[args.machine].scene()
    scene.load_rom(args.rom)

    if args.profile:
        profiler = cProfile.Profile()
        elapsed = profiler.runcall(run, scene, args.frames)
        pstats.Stats(profiler).sort_stats("tottime").print_stats(15)
    else:
        elapsed = run(scene, args.frames)

    fps = args.frames / elapsed
    print(f"{args.machine}: {args.frames} frames in {elapsed:.2f} s -> {fps:.1f} fps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
