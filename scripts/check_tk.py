"""
Warn if this Python's Tk cannot run the debugger window (needs Tk 8.6+).

Used by `make venv`; it always exits with status 0.
"""

import sys

MINIMUM = 8.6


def main() -> int:
    try:
        import tkinter
    except ImportError:
        print(
            "Warning: this Python has no tkinter; the debugger window will not "
            "open (on Homebrew: brew install python-tk).",
            file=sys.stderr,
        )
        return 0
    if tkinter.TkVersion < MINIMUM:
        print(
            f"Warning: Tk {tkinter.TkVersion} is too old for the debugger window "
            f"(needs {MINIMUM}+); use Python from uv, python.org or Homebrew.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
