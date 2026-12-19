import os
import sys
import tempfile
import unittest

from xpire.games import GAMES, FoundGame, find_games, identify, run_command
from xpire.scenes.lunar_rescue import LunarRescueScene
from xpire.scenes.ozma_wars import OzmaWarsScene


def game(id: str):
    return next(g for g in GAMES if g.id == id)


class TestGames(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.roms = self.directory.name

    def make(self, folder: str, files) -> str:
        path = os.path.join(self.roms, folder)
        os.makedirs(path, exist_ok=True)
        for name in files:
            with open(os.path.join(path, name), "wb") as f:
                f.write(b"\x00")
        return path

    def test_catalog(self):
        ids = [g.id for g in GAMES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(game("invaders").rom, "invaders.rom")
        self.assertEqual(game("ozmawars").files[0], "mw01")
        self.assertEqual(game("ozmawars").color_proms, OzmaWarsScene.COLOR_PROMS)
        self.assertEqual(game("lrescue").color_proms, LunarRescueScene.COLOR_PROMS)
        self.assertEqual(game("spaceph").color_proms, ())

    def test_identifies_a_game_by_its_files_not_its_folder(self):
        path = self.make("my game", game("lrescue").files)

        found = identify(path)

        self.assertEqual(found.game.id, "lrescue")
        self.assertEqual(found.path, path)
        self.assertFalse(found.color)

    def test_color_needs_the_proms(self):
        path = self.make("ozma", game("ozmawars").files + ("01.1", "02.2"))
        self.assertTrue(identify(path).color)

    def test_an_incomplete_folder_is_not_a_game(self):
        self.assertIsNone(identify(self.make("partial", game("ozmawars").files[:-1])))

    def test_ozmawarsmr_is_not_taken_for_ozmawars2(self):
        path = self.make("mr", game("ozmawarsmr").files)
        self.assertEqual(identify(path).game.id, "ozmawarsmr")

    def test_space_invaders_runs_its_rom_file(self):
        path = self.make("invaders", ("invaders.rom",))
        self.assertEqual(identify(path).path, os.path.join(path, "invaders.rom"))

    def test_find_games_in_catalog_order(self):
        self.make("z-invaders", ("invaders.rom",))
        self.make("a-lunar", game("lrescue").files)
        self.make("empty", ())
        with open(os.path.join(self.roms, "README.txt"), "w") as f:
            f.write("not a folder")

        found = find_games(self.roms)

        self.assertEqual([f.game.id for f in found], ["invaders", "lrescue"])

    def test_find_games_without_the_roms_folder(self):
        self.assertEqual(find_games(os.path.join(self.roms, "missing")), [])

    def test_run_command(self):
        found = FoundGame(game("ozmawars"), "ROMS/ozmawars", True)

        command = run_command(found)
        self.assertEqual(command[:3], [sys.executable, "-m", "xpire"])
        self.assertEqual(
            command[3:],
            [
                "run",
                "--machine",
                "OZMAWARS",
                "--sound",
                "--scale",
                "1",
                "ROMS/ozmawars",
            ],
        )
        quiet = run_command(found, sound=False, debug=True, fullscreen=True, scale=4)
        self.assertEqual(
            quiet[-6:],
            ["--no-sound", "--debug", "--fullscreen", "--scale", "4", "ROMS/ozmawars"],
        )
        crt = run_command(found, scanlines=True)
        self.assertEqual(crt[-4:], ["--scanlines", "--scale", "1", "ROMS/ozmawars"])
