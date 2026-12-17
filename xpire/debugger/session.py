"""
Debugger session: the emulator's side of the debugger.

The debugger window runs in its own process (see ``open_debugger``): on
macOS, Tk and SDL (pygame) cannot share a process, and a separate process
also keeps the game responsive. Both sides talk through a
``multiprocessing`` pipe:

- The window sends commands: ``(name, *arguments)``, see ``Commands``.
- The session answers with ``("state", snapshot)`` after each command, when
  a breakpoint is hit, and every few frames while the game runs.

The emulator calls ``tick()`` once per displayed frame. It never blocks.
"""

import multiprocessing

import pygame

from xpire.debugger.core import Debugger
from xpire.debugger.protocol import STATE, Commands

SNAPSHOT_EVERY_FRAMES = 6  # about 10 updates per second while running


class DebuggerSession:
    def __init__(self, scene, connection, process=None, paused: bool = True):
        self.debugger = Debugger(scene, paused=paused)
        self.connection = connection
        self.process = process
        self.closed = False
        self._frames = 0
        self._sync_sound()
        self.send_state()

    @property
    def paused(self) -> bool:
        return self.debugger.paused

    def tick(self) -> None:
        """Handle pending commands and run one frame unless paused."""
        if self.closed:
            return
        if self._handle_commands():
            self.send_state()
        if self.closed:
            return

        was_paused = self.paused
        stopped = self.debugger.run()
        self._frames += 1
        if stopped:
            self._sync_sound()
            self.send_state()
        elif not was_paused and self._frames % SNAPSHOT_EVERY_FRAMES == 0:
            self.send_state()

    def _handle_commands(self) -> bool:
        """Apply every pending command. Return True if there was any."""
        handled = False
        try:
            while self.connection.poll():
                self.apply(*self.connection.recv())
                handled = True
        except (EOFError, OSError):
            # The window was closed: let the game run on its own.
            self.close()
        return handled

    def apply(self, name: str, *arguments) -> None:
        debugger = self.debugger
        if name == Commands.PAUSE:
            debugger.pause()
        elif name == Commands.RESUME:
            debugger.resume()
        elif name == Commands.STEP:
            debugger.step()
        elif name == Commands.FRAME:
            debugger.step_frame()
        elif name == Commands.INTERRUPT:
            debugger.interrupt(arguments[0])
        elif name == Commands.BREAKPOINT:
            debugger.toggle_breakpoint(arguments[0])
        elif name == Commands.MEMORY:
            debugger.set_memory_start(arguments[0])
        elif name != Commands.REFRESH:
            raise ValueError(f"Unknown debugger command: {name}")
        self._sync_sound()

    def send_state(self) -> None:
        if self.closed:
            return
        try:
            self.connection.send((STATE, self.debugger.snapshot()))
        except (OSError, EOFError):
            self.close()

    def _sync_sound(self) -> None:
        """Silence the sound effects (e.g. the UFO loop) while paused."""
        if pygame.mixer.get_init() is None:
            return
        if self.paused:
            pygame.mixer.pause()
        else:
            pygame.mixer.unpause()

    def close(self) -> None:
        """Stop debugging; the game keeps running without the debugger."""
        if self.closed:
            return
        self.closed = True
        self.debugger.resume()
        self._sync_sound()
        try:
            self.connection.close()
        except OSError:  # pragma: no cover
            pass
        if self.process is not None and self.process.is_alive():
            self.process.terminate()


def open_debugger(scene, paused: bool = True) -> DebuggerSession:
    """Open the debugger window in a new process and attach it to scene."""
    from xpire.debugger import window

    context = multiprocessing.get_context("spawn")
    ours, theirs = context.Pipe()
    process = context.Process(
        target=window.main, args=(theirs,), daemon=True, name="xpire-debugger"
    )
    process.start()
    theirs.close()
    return DebuggerSession(scene, ours, process, paused=paused)


def is_debuggable(scene) -> bool:
    return hasattr(scene, "run_frame") and hasattr(scene, "step_instruction")
