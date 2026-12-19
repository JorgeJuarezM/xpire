"""
Settings of the frontend kept between runs, in a small JSON file.

The file lives in the user's configuration directory: XPIRE_CONFIG if set,
else %APPDATA%\\xpire on Windows, else $XDG_CONFIG_HOME/xpire or
~/.config/xpire. A missing or broken file gives the defaults.
"""

import json
import os
import sys
from typing import Any, Dict

SCALES = (1, 2, 4)
DEFAULTS: Dict[str, Any] = {"scale": 1}
FILE_NAME = "settings.json"


def config_dir() -> str:
    if os.environ.get("XPIRE_CONFIG"):
        return os.environ["XPIRE_CONFIG"]
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return os.path.join(os.environ["APPDATA"], "xpire")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
        os.path.expanduser("~"), ".config"
    )
    return os.path.join(base, "xpire")


def settings_path() -> str:
    return os.path.join(config_dir(), FILE_NAME)


def load(path: str = "") -> Dict[str, Any]:
    """The saved settings, with the defaults for what is missing or invalid."""
    settings = dict(DEFAULTS)
    try:
        with open(path or settings_path(), encoding="utf-8") as file:
            saved = json.load(file)
    except (OSError, ValueError):
        return settings
    if isinstance(saved, dict) and saved.get("scale") in SCALES:
        settings["scale"] = saved["scale"]
    return settings


def save(settings: Dict[str, Any], path: str = "") -> None:
    path = path or settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(settings, file, indent=2)
