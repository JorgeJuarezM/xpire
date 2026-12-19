"""
Catalog of the supported games and their detection in a ROMs directory.

A game is recognized by its files, not by the name of its directory: each
subdirectory of the ROMs directory (e.g. ROMS/) is matched against the
catalog, and the first game whose files are all there is used.
"""

import os
import sys
from typing import List, NamedTuple, Optional, Tuple

from xpire.scenes.color_board import ColorBoardScene
from xpire.scenes.lunar_rescue import LunarRescueScene
from xpire.scenes.ozma_wars import OzmaWarsScene
from xpire.scenes.solar_fight import SolarFightScene
from xpire.scenes.space_chaser import SpaceChaserScene
from xpire.scenes.space_phantoms import SpacePhantomsScene


class Game(NamedTuple):
    id: str  # also the name of its screenshots (docs/screenshots/<id>-*.png)
    title: str
    machine: str
    files: Tuple[str, ...]  # all of them must be in the directory
    rom: str = ""  # file to run, relative to the directory; "" = the directory
    color_proms: Tuple[str, ...] = ()


def _chips(scene: type, index: int) -> Tuple[str, ...]:
    lower, upper = scene.CHIP_SETS[index]
    return tuple(lower) + tuple(upper)


def _board_game(id: str, title: str, machine: str, scene: type, index: int = 0) -> Game:
    assert issubclass(scene, ColorBoardScene)
    return Game(id, title, machine, _chips(scene, index), "", scene.COLOR_PROMS)


GAMES: Tuple[Game, ...] = (
    Game(
        "invaders",
        "Space Invaders (Taito, 1978)",
        "SI",
        ("invaders.rom",),
        "invaders.rom",
    ),
    _board_game("ozmawars", "Ozma Wars (SNK, 1979)", "OZMAWARS", OzmaWarsScene, 0),
    _board_game("ozmawars2", "Ozma Wars, set 2", "OZMAWARS", OzmaWarsScene, 1),
    _board_game("ozmawars3", "Ozma Wars, set 3", "OZMAWARS", OzmaWarsScene, 2),
    _board_game("ozmawarsmr", 'Ozma Wars, "mr" bootleg', "OZMAWARS", OzmaWarsScene, 3),
    _board_game("lrescue", "Lunar Rescue (Taito, 1979)", "LRESCUE", LunarRescueScene),
    _board_game(
        "spaceph", "Space Phantoms (Zilec, 1979)", "SPACEPH", SpacePhantomsScene
    ),
    _board_game(
        "solfight", "Solar Fight (Ozma Wars bootleg)", "SOLFIGHT", SolarFightScene
    ),
    _board_game(
        "schaser", "Space Chaser (Taito, 1979)", "SCHASER", SpaceChaserScene, 0
    ),
    _board_game("schaserc", "Space Chaser, set 4", "SCHASER", SpaceChaserScene, 1),
    _board_game("schasera", "Space Chaser, set 2", "SCHASER", SpaceChaserScene, 2),
    _board_game("schaserb", "Space Chaser, set 3", "SCHASER", SpaceChaserScene, 3),
)


class FoundGame(NamedTuple):
    game: Game
    directory: str
    color: bool  # its color PROMs are in the directory

    @property
    def path(self) -> str:
        """What to give to `xpire run`: the ROM file or the directory."""
        if self.game.rom:
            return os.path.join(self.directory, self.game.rom)
        return self.directory


def identify(directory: str) -> Optional[FoundGame]:
    """The game whose files are all in the directory, if any."""
    for game in GAMES:
        if all(os.path.isfile(os.path.join(directory, f)) for f in game.files):
            color = bool(game.color_proms) and all(
                os.path.isfile(os.path.join(directory, f)) for f in game.color_proms
            )
            return FoundGame(game, directory, color)
    return None


def find_games(roms: str) -> List[FoundGame]:
    """The games in the subdirectories of `roms`, in the catalog's order."""
    if not os.path.isdir(roms):
        return []
    found = []
    for name in sorted(os.listdir(roms)):
        directory = os.path.join(roms, name)
        if os.path.isdir(directory):
            game = identify(directory)
            if game is not None:
                found.append(game)
    order = {game.id: index for index, game in enumerate(GAMES)}
    found.sort(key=lambda found_game: (order[found_game.game.id], found_game.directory))
    return found


def run_command(
    found: FoundGame,
    sound: bool = True,
    debug: bool = False,
    fullscreen: bool = False,
    scale: int = 1,
    scanlines: bool = False,
) -> List[str]:
    """The command that runs a game in its own process."""
    command = [sys.executable, "-m", "xpire", "run", "--machine", found.game.machine]
    command.append("--sound" if sound else "--no-sound")
    if debug:
        command.append("--debug")
    if fullscreen:
        command.append("--fullscreen")
    if scanlines:
        command.append("--scanlines")
    command += ["--scale", str(scale)]
    command.append(found.path)
    return command
