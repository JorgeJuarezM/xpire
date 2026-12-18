"""
Command-line interface of the Xpire package.

Installed as the ``xpire`` command; also available as ``python -m xpire``.
It loads and runs programs on the emulated machines.
"""

import os
from typing import NamedTuple, Type

# Hide pygame's banner; it must be set before pygame is imported.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import click  # noqa: E402

from xpire.audio import SoundPlayer  # noqa: E402
from xpire.engine import GameManager, GameScene  # noqa: E402
from xpire.exceptions import XpireError  # noqa: E402
from xpire.scenes.lunar_rescue import LunarRescueScene  # noqa: E402
from xpire.scenes.ozma_wars import OzmaWarsScene  # noqa: E402
from xpire.scenes.solar_fight import SolarFightScene  # noqa: E402
from xpire.scenes.space_invaders import SpaceInvadersScene  # noqa: E402
from xpire.scenes.space_phantoms import SpacePhantomsScene  # noqa: E402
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
    "OZMAWARS": MachineInfo(
        OzmaWarsScene,
        "SNK Ozma Wars: Space Invaders hardware with 4 KB more ROM at 0x4000. "
        "FILE may be the directory of the ROM chips.",
    ),
    "LRESCUE": MachineInfo(
        LunarRescueScene,
        "Taito Lunar Rescue: Space Invaders hardware with 4 KB more ROM at "
        "0x4000 and a color PROM. FILE may be the directory of the ROM chips.",
    ),
    "SPACEPH": MachineInfo(
        SpacePhantomsScene,
        "Zilec Space Phantoms: Ozma Wars with other graphics, black and white. "
        "FILE may be the directory of the ROM chips.",
    ),
    "SOLFIGHT": MachineInfo(
        SolarFightScene,
        "Solar Fight: a bootleg of Ozma Wars, black and white. "
        "FILE may be the directory of the ROM chips.",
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
    type=click.Path(exists=True, dir_okay=True, resolve_path=True),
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
@click.option(
    "--sound/--no-sound",
    default=True,
    show_default=True,
    help="Play the machine's sound effects.",
)
@click.option(
    "--debug",
    is_flag=True,
    help="Open the debugger, paused at the first instruction. "
    "Press D while the game runs to open it later.",
)
def run(program_file: str, machine: str, sound: bool, debug: bool) -> None:
    """Run an Intel 8080 program from a file."""
    try:
        scene = MACHINES[machine.upper()].scene()
        scene.load_rom(program_file)
        if sound:
            scene.sound_board.player = SoundPlayer()
        GameManager(scene, debug=debug).start()
    except XpireError as error:
        # Expected emulator errors (invalid ROM, unknown opcode, ...) are
        # shown as a message. Anything else is a bug and keeps its traceback.
        raise click.ClickException(error.message) from error
