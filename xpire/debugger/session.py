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
import threading

import pygame

from xpire.debugger.core import Debugger
from xpire.debugger.protocol import STATE, Commands

SNAPSHOT_EVERY_FRAMES = 6  # about 10 updates per second while running
# Snapshots while running are taken at lines 1..223; the stride is coprime
# with 223, so consecutive snapshots jump around and visit every line.
SAMPLE_LINES = 223
SAMPLE_STRIDE = 89


class LatestSender:
    """
    Send messages from a background thread, keeping only the latest one.

    Connection.send blocks once the pipe's buffer is full, for example while
    the window is busy (being dragged on macOS) and not reading. The game
    must never wait for the window, so it only leaves the latest state here;
    a state that was not sent yet is replaced by the newer one.
    """

    def __init__(self, connection):
        self.connection = connection
        self.failed = False
        self._pending = None
        self._sending = False
        self._stopped = False
        self._condition = threading.Condition()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="xpire-debugger-sender"
        )
        self._thread.start()

    def publish(self, message) -> None:
        with self._condition:
            self._pending = message
            self._condition.notify_all()

    def _run(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: self._pending is not None or self._stopped
                )
                if self._stopped:
                    return
                message, self._pending = self._pending, None
                self._sending = True
            try:
                self.connection.send(message)
            except (OSError, EOFError, ValueError):
                with self._condition:
                    self.failed = True
                    self._sending = False
                    self._condition.notify_all()
                return
            with self._condition:
                self._sending = False
                self._condition.notify_all()

    def flush(self, timeout: float = 5.0) -> bool:
        """Wait until everything published was sent (or sending failed)."""
        with self._condition:
            return self._condition.wait_for(
                lambda: (self._pending is None and not self._sending)
                or self.failed
                or self._stopped,
                timeout,
            )

    def stop(self) -> None:
        with self._condition:
            self._stopped = True
            self._condition.notify_all()


class DebuggerSession:
    def __init__(self, scene, connection, process=None, paused: bool = True):
        self.debugger = Debugger(scene, paused=paused)
        self.connection = connection
        self.sender = LatestSender(connection)
        self.process = process
        self.closed = False
        self._frames = 0
        self._samples = 0
        self._sync_sound()
        self.send_state()

    @property
    def paused(self) -> bool:
        return self.debugger.paused

    def tick(self) -> None:
        """Handle pending commands and run one frame unless paused."""
        if self.closed:
            return
        if self.sender.failed:
            self.close()
            return
        if self._handle_commands():
            self.send_state()
        if self.closed:
            return

        self._frames += 1
        if not self.paused and self._frames % SNAPSHOT_EVERY_FRAMES == 0:
            # Snapshot in the middle of the frame, at a different line each
            # time; then finish the frame.
            stopped = self.debugger.run(until_line=self._next_sample_line())
            if not stopped:
                self.send_state()
                stopped = self.debugger.run()
        else:
            stopped = self.debugger.run()
        if stopped:
            self._sync_sound()
            self.send_state()

    def _next_sample_line(self) -> int:
        """Lines 1..SAMPLE_LINES in a scattered order that covers them all."""
        self._samples += 1
        return self._samples * SAMPLE_STRIDE % SAMPLE_LINES + 1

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
        """Queue the current state for the window (never blocks)."""
        if self.closed:
            return
        self.sender.publish((STATE, self.debugger.snapshot()))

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
        self.sender.stop()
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
