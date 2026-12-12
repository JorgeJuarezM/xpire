"""
Static files shipped with the xpire package (fonts, ...).
"""

from importlib import resources

FONT_FILE = "space_invaders.ttf"


def asset_path(name: str) -> str:
    """Filesystem path of an asset bundled in this package."""
    return str(resources.files(__name__).joinpath(name))


def font_path() -> str:
    """Path of the font used for on-screen text."""
    return asset_path(FONT_FILE)
