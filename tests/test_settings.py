import json
import os
import tempfile
import unittest
import unittest.mock

from xpire import settings


class TestSettings(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = os.path.join(self.directory.name, "xpire", "settings.json")

    def write(self, text: str) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as file:
            file.write(text)

    def test_defaults_without_a_file(self):
        self.assertEqual(settings.load(self.path), {"scale": 1})

    def test_save_and_load(self):
        settings.save({"scale": 4}, self.path)  # creates the directory
        self.assertEqual(settings.load(self.path), {"scale": 4})
        with open(self.path, encoding="utf-8") as file:
            self.assertEqual(json.load(file), {"scale": 4})

    def test_a_broken_file_gives_the_defaults(self):
        self.write("{not json")
        self.assertEqual(settings.load(self.path), {"scale": 1})

    def test_invalid_values_give_the_defaults(self):
        for text in ('{"scale": 3}', '{"scale": "x2"}', "[2]", "{}"):
            with self.subTest(text=text):
                self.write(text)
                self.assertEqual(settings.load(self.path), {"scale": 1})

    def test_scales(self):
        self.assertEqual(settings.SCALES, (1, 2, 4))

    def test_xpire_config_wins(self):
        with unittest.mock.patch.dict(os.environ, {"XPIRE_CONFIG": "/somewhere"}):
            self.assertEqual(
                settings.settings_path(), os.path.join("/somewhere", "settings.json")
            )

    def test_xdg_config_home(self):
        environ = {"XDG_CONFIG_HOME": "/xdg"}
        with unittest.mock.patch.dict(os.environ, environ, clear=True):
            with unittest.mock.patch.object(settings.sys, "platform", "darwin"):
                self.assertEqual(settings.config_dir(), os.path.join("/xdg", "xpire"))

    def test_home_config(self):
        with unittest.mock.patch.dict(os.environ, {"HOME": "/home/me"}, clear=True):
            with unittest.mock.patch.object(settings.sys, "platform", "linux"):
                self.assertEqual(
                    settings.config_dir(),
                    os.path.join(os.path.expanduser("~"), ".config", "xpire"),
                )

    def test_windows_appdata(self):
        environ = {"APPDATA": "C:\\Users\\me\\AppData\\Roaming"}
        with unittest.mock.patch.dict(os.environ, environ, clear=True):
            with unittest.mock.patch.object(settings.sys, "platform", "win32"):
                self.assertEqual(
                    settings.config_dir(), os.path.join(environ["APPDATA"], "xpire")
                )

    def test_default_path_is_used(self):
        with unittest.mock.patch.dict(
            os.environ, {"XPIRE_CONFIG": os.path.dirname(self.path)}
        ):
            settings.save({"scale": 2})
            self.assertEqual(settings.load(), {"scale": 2})
