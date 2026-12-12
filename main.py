"""
Main module for the Xpire package.

This module contains the main entry point for the Xpire package.
It provides a command-line interface for loading and running
programs on the Intel 8080 CPU.
"""

import os
from typing import NamedTuple, Type

# Hide pygame's banner; it must be set before pygame is imported.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import click  # noqa: E402

from xpire.engine import GameManager, GameScene  # noqa: E402
from xpire.exceptions import BaseException as XpireError  # noqa: E402
from xpire.scenes.space_invaders import SpaceInvadersScene  # noqa: E402
from xpire.scenes.xpire import XpireScene  # noqa: E402


class MachineInfo(NamedTuple):
    scene: Type[GameScene]
    description: str


MACHINES = {
    "SI": MachineInfo(
        SpaceInvadersScene,
        "Taito Space Invaders arcade hardware (Intel 8080, 2 MHz).",
    ),
    "XPIRE": MachineInfo(
        XpireScene,
        "Space Invaders hardware with a background color palette "
        "selected by the program.",
    ),
}

DEFAULT_MACHINE = "SI"


@click.group()
def xpire():
    """
    Xpire is a Python package for emulating hardware on the Intel 8080 CPU.
    Provide an environment for running Intel 8080 programs.

    This package is intended for educational and development use only.
    """


@xpire.command()
def machines() -> None:
    """List the available machines."""
    width = max(len(name) for name in MACHINES)
    for name, info in MACHINES.items():
        default = " (default)" if name == DEFAULT_MACHINE else ""
        click.echo(f"{name:<{width}}  {info.description}{default}")


@xpire.command()
@click.argument(
    "program_file",
    type=click.Path(exists=True, dir_okay=False, resolve_path=True),
    required=True,
    metavar="FILE",
)
@click.option(
    "-m",
    "--machine",
    "machine",
    type=click.Choice(list(MACHINES), case_sensitive=False),
    default=DEFAULT_MACHINE,
    show_default=True,
    help="The machine to run the program on. "
    "Run `xpire machines` for a list of available machines.",
)
def run(program_file: str, machine: str) -> None:
    """Run an Intel 8080 program from a file."""
    try:
        scene = MACHINES[machine.upper()].scene()
        scene.load_rom(program_file)
        GameManager(scene).start()
    except XpireError as error:
        # Expected emulator errors (invalid ROM, unknown opcode, ...) are
        # shown as a message. Anything else is a bug and keeps its traceback.
        raise click.ClickException(error.message) from error


if __name__ == "__main__":
    xpire()
