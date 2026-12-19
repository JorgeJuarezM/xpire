"""
Tests for the command-line interface (issue #57).
"""

import contextlib
import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

from click.testing import CliRunner

import xpire.cli as cli
from xpire.exceptions import UnknownOpcode

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestCli(unittest.TestCase):

    def setUp(self):
        self.runner = CliRunner()
        self.directory = tempfile.TemporaryDirectory()
        self.rom = os.path.join(self.directory.name, "rom.bin")
        with open(self.rom, "wb") as f:
            f.write(bytes([0x00, 0x76]))  # NOP ; HLT
        # Never open the real audio device in tests.
        patcher = unittest.mock.patch("xpire.cli.SoundPlayer")
        self.sound_player = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.directory.cleanup()

    def invoke(self, *args):
        return self.runner.invoke(cli.xpire, list(args))

    def test_machines_lists_every_machine(self):
        result = self.invoke("machines")

        self.assertEqual(result.exit_code, 0, result.output)
        for name, info in cli.MACHINES.items():
            self.assertIn(name, result.output)
            self.assertIn(info.description, result.output)
        self.assertIn("(default)", result.output)

    def test_run_help_references_existing_command(self):
        result = self.invoke("run", "--help")

        self.assertEqual(result.exit_code, 0, result.output)
        # Click wraps the help text, so compare with normalized whitespace.
        self.assertIn("`xpire machines`", " ".join(result.output.split()))
        self.assertIn("machines", cli.xpire.commands)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_uses_default_machine(self, game_manager):
        result = self.invoke("run", self.rom)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.assertIsInstance(scene, cli.MACHINES[cli.DEFAULT_MACHINE].scene)
        game_manager.return_value.start.assert_called_once()

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_machine_is_case_insensitive(self, game_manager):
        result = self.invoke("run", "--machine", "xpire", self.rom)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.assertIsInstance(scene, cli.MACHINES["XPIRE"].scene)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_plays_sound_by_default(self, game_manager):
        result = self.invoke("run", self.rom)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.sound_player.assert_called_once_with()
        self.assertIs(scene.sound_board.player, self.sound_player.return_value)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_no_sound(self, game_manager):
        result = self.invoke("run", "--no-sound", self.rom)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.sound_player.assert_not_called()
        self.assertIsNone(scene.sound_board.player)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_titles_the_window(self, game_manager):
        self.invoke("run", "-m", "xpire", self.rom)
        self.assertEqual(
            game_manager.call_args.kwargs["title"], "xpire · XPIRE · rom.bin"
        )

    @unittest.mock.patch("xpire.frontend.main")
    def test_without_a_command_it_opens_the_frontend(self, main):
        result = self.invoke()
        self.assertEqual(result.exit_code, 0, result.output)
        main.assert_called_once_with(cli.DEFAULT_ROMS)

    @unittest.mock.patch("xpire.frontend.main")
    def test_frontend_with_another_roms_folder(self, main):
        result = self.invoke("frontend", "--roms", self.directory.name)
        self.assertEqual(result.exit_code, 0, result.output)
        main.assert_called_once_with(self.directory.name)

    @unittest.mock.patch("xpire.frontend.main")
    def test_frontend_roms_folder_from_the_environment(self, main):
        result = self.runner.invoke(
            cli.xpire, ["frontend"], env={"XPIRE_ROMS": self.directory.name}
        )
        self.assertEqual(result.exit_code, 0, result.output)
        main.assert_called_once_with(self.directory.name)

    def test_frontend_without_tkinter(self):
        with unittest.mock.patch.dict(sys.modules, {"xpire.frontend": None}):
            result = self.invoke("frontend")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("The frontend needs tkinter", result.output)

    def test_help_still_works(self):
        result = self.invoke("--help")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("frontend", result.output)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_scale(self, game_manager):
        self.invoke("run", self.rom)
        self.assertEqual(game_manager.call_args.kwargs["scale"], 1)
        self.invoke("run", "--scale", "4", self.rom)
        self.assertEqual(game_manager.call_args.kwargs["scale"], 4)
        result = self.invoke("run", "--scale", "0", self.rom)
        self.assertEqual(result.exit_code, 2)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_fullscreen(self, game_manager):
        self.invoke("run", self.rom)
        self.assertFalse(game_manager.call_args.kwargs["fullscreen"])
        self.invoke("run", "--fullscreen", self.rom)
        self.assertTrue(game_manager.call_args.kwargs["fullscreen"])

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_scanlines(self, game_manager):
        self.invoke("run", self.rom)
        self.assertFalse(game_manager.call_args.kwargs["scanlines"])
        self.invoke("run", "--scanlines", self.rom)
        self.assertTrue(game_manager.call_args.kwargs["scanlines"])

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_debug(self, game_manager):
        result = self.invoke("run", "--debug", self.rom)

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertTrue(game_manager.call_args.kwargs["debug"])

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_without_debug(self, game_manager):
        self.invoke("run", self.rom)
        self.assertFalse(game_manager.call_args.kwargs["debug"])

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_ozma_wars_from_a_directory(self, game_manager):
        for name in ("mw01", "mw02", "mw03", "mw04", "mw05", "mw06"):
            with open(os.path.join(self.directory.name, name), "wb") as f:
                f.write(bytes(0x800))

        result = self.invoke("run", "--machine", "ozmawars", self.directory.name)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.assertIsInstance(scene, cli.MACHINES["OZMAWARS"].scene)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_lunar_rescue_from_a_directory(self, game_manager):
        for index in range(1, 7):
            with open(os.path.join(self.directory.name, f"lrescue.{index}"), "wb") as f:
                f.write(bytes(0x800))

        result = self.invoke("run", "--machine", "lrescue", self.directory.name)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.assertIsInstance(scene, cli.MACHINES["LRESCUE"].scene)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_space_phantoms_from_a_directory(self, game_manager):
        for index in range(1, 13):
            with open(
                os.path.join(self.directory.name, f"sv{index:02}.bin"), "wb"
            ) as f:
                f.write(bytes(0x400))

        result = self.invoke("run", "--machine", "spaceph", self.directory.name)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.assertIsInstance(scene, cli.MACHINES["SPACEPH"].scene)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_solar_fight_from_a_directory(self, game_manager):
        for name in ("m", "n", "p", "r", "t"):
            with open(os.path.join(self.directory.name, f"solfight.{name}"), "wb") as f:
                f.write(bytes(0x800))
        with open(os.path.join(self.directory.name, "mw05"), "wb") as f:
            f.write(bytes(0x800))

        result = self.invoke("run", "--machine", "solfight", self.directory.name)

        self.assertEqual(result.exit_code, 0, result.output)
        scene = game_manager.call_args.args[0]
        self.assertIsInstance(scene, cli.MACHINES["SOLFIGHT"].scene)

    def test_run_directory_on_a_single_file_machine(self):
        result = self.invoke("run", self.directory.name)

        self.assertEqual(result.exit_code, 1)
        self.assertIn("Error: ROM is a directory", result.output)

    def test_pygame_banner_is_hidden(self):
        env = {k: v for k, v in os.environ.items() if k != "PYGAME_HIDE_SUPPORT_PROMPT"}
        completed = subprocess.run(
            [sys.executable, "-m", "xpire", "machines"],
            capture_output=True,
            text=True,
            env=env,
            cwd=REPO_ROOT,
            check=True,
        )
        self.assertNotIn("pygame", completed.stdout + completed.stderr)

    def test_run_unknown_machine(self):
        result = self.invoke("run", "--machine", "NES", self.rom)

        self.assertEqual(result.exit_code, 2)
        self.assertIn("Invalid value", result.output)

    def test_run_missing_file(self):
        result = self.invoke("run", os.path.join(self.directory.name, "missing.bin"))

        self.assertEqual(result.exit_code, 2)
        self.assertIn("does not exist", result.output)

    def test_run_rom_too_large_shows_message_without_traceback(self):
        with open(self.rom, "wb") as f:
            f.write(bytes(0x10001))

        result = self.invoke("run", self.rom)

        self.assertEqual(result.exit_code, 1)
        self.assertIn("Error: ROM is too large", result.output)
        self.assertNotIn("Traceback", result.output)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_emulator_error_shows_message(self, game_manager):
        game_manager.return_value.start.side_effect = UnknownOpcode(0x100)

        result = self.invoke("run", self.rom)

        self.assertEqual(result.exit_code, 1)
        self.assertIn("Error: Unknown opcode: 0x100", result.output)

    @unittest.mock.patch("xpire.cli.GameManager")
    def test_run_unexpected_error_is_not_hidden(self, game_manager):
        game_manager.return_value.start.side_effect = RuntimeError("bug")

        result = self.invoke("run", self.rom)

        self.assertEqual(result.exit_code, 1)
        self.assertIsInstance(result.exception, RuntimeError)


class TestModuleEntryPoint(unittest.TestCase):

    def test_python_dash_m_xpire_runs_the_cli(self):
        """``python -m xpire machines``, executed in-process."""
        output = io.StringIO()
        with unittest.mock.patch.object(sys, "argv", ["xpire", "machines"]):
            with contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as context:
                    runpy.run_module("xpire", run_name="__main__")

        self.assertEqual(context.exception.code, 0)
        for name in cli.MACHINES:
            self.assertIn(name, output.getvalue())


class TestPackageAssets(unittest.TestCase):

    def test_font_is_bundled_in_the_package(self):
        from xpire.assets import font_path

        path = font_path()
        self.assertTrue(os.path.isfile(path), path)
        self.assertTrue(path.startswith(os.path.dirname(cli.__file__)), path)

    def test_font_loads_from_any_working_directory(self):
        import pygame

        from xpire.assets import font_path

        pygame.font.init()
        with tempfile.TemporaryDirectory() as directory:
            previous = os.getcwd()
            os.chdir(directory)
            try:
                font = pygame.font.Font(font_path(), 20)
            finally:
                os.chdir(previous)
        self.assertGreater(font.get_height(), 0)
