"""
Messages between the emulator (DebuggerSession) and the debugger window.

The window sends ``(command, *arguments)``; the emulator sends
``("state", snapshot)``. This module has no dependencies, so the window's
process does not need pygame.
"""

STATE = "state"


class Commands:
    PAUSE = "pause"
    RESUME = "resume"
    STEP = "step"
    FRAME = "frame"
    INTERRUPT = "interrupt"  # (number,)
    BREAKPOINT = "breakpoint"  # (address,): toggle
    MEMORY = "memory"  # (address,): start of the memory view
    REFRESH = "refresh"
