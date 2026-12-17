"""
Tests for the debugger session (the emulator's side of the pipe).
"""

import multiprocessing
import unittest
import unittest.mock

from tests.test_debugger.base import make_scene
from xpire.debugger import session as session_module
from xpire.debugger.protocol import STATE, Commands
from xpire.debugger.session import (
    SAMPLE_LINES,
    SNAPSHOT_EVERY_FRAMES,
    DebuggerSession,
    is_debuggable,
    open_debugger,
)


class TestSession(unittest.TestCase):

    def setUp(self):
        self.scene = make_scene()
        self.ours, self.window = multiprocessing.Pipe()
        patcher = unittest.mock.patch("pygame.mixer.get_init", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.session = DebuggerSession(self.scene, self.ours)
        self.addCleanup(self.window.close)
        self.addCleanup(self.session.close)

    def receive_all(self):
        """Read every state sent so far, reading while the sender finishes."""
        states = []
        while True:
            while self.window.poll(0.01):
                kind, state = self.window.recv()
                self.assertEqual(kind, STATE)
                states.append(state)
            if self.session.sender.flush(timeout=0) and not self.window.poll():
                return states

    def command(self, *message):
        self.window.send(message)
        self.session.tick()
        return self.receive_all()

    def test_sends_the_state_when_it_starts(self):
        states = self.receive_all()
        self.assertEqual(len(states), 1)
        self.assertTrue(states[0]["paused"])

    def test_step_command(self):
        self.receive_all()
        states = self.command(Commands.STEP)
        self.assertEqual(states[-1]["registers"]["PC"], 0x0003)
        self.assertEqual(states[-1]["reason"], "step")

    def test_every_command(self):
        self.receive_all()
        self.assertEqual(self.command(Commands.FRAME)[-1]["frame"], 1)
        self.assertEqual(
            self.command(Commands.BREAKPOINT, 0x0006)[-1]["breakpoints"], [0x0006]
        )
        self.assertEqual(
            self.command(Commands.MEMORY, 0x2400)[-1]["memory"]["start"], 0x2400
        )
        self.assertEqual(
            self.command(Commands.INTERRUPT, 1)[-1]["reason"],
            "interrupt ignored (IE off)",
        )
        self.assertTrue(self.command(Commands.REFRESH)[-1]["paused"])
        self.command(Commands.BREAKPOINT, 0x0006)  # remove it
        self.command(Commands.RESUME)
        self.assertFalse(self.session.paused)
        self.assertTrue(self.command(Commands.PAUSE)[-1]["paused"])

    def test_unknown_command(self):
        with self.assertRaises(ValueError):
            self.session.apply("nope")

    def test_running_sends_the_state_every_few_frames(self):
        self.receive_all()
        self.command(Commands.RESUME)
        states = []
        for _ in range(SNAPSHOT_EVERY_FRAMES * 2):
            self.session.tick()
            states += self.receive_all()
        self.assertEqual(len(states), 2)
        self.assertFalse(states[-1]["paused"])

    def test_running_snapshots_are_taken_at_different_lines(self):
        self.receive_all()
        self.command(Commands.RESUME)
        states = []
        for _ in range(SNAPSHOT_EVERY_FRAMES * 4):
            self.session.tick()
            states += self.receive_all()

        lines = [state["line"] for state in states]
        self.assertEqual(len(lines), 4)
        self.assertEqual(len(set(lines)), 4)
        self.assertTrue(all(1 <= line < 224 for line in lines))
        self.assertTrue(all(not state["paused"] for state in states))
        # Each sampled frame is finished after the snapshot (+1: the tick
        # that applied RESUME also ran a frame).
        self.assertEqual(self.scene.frame_count, SNAPSHOT_EVERY_FRAMES * 4 + 1)

    def test_sample_lines_visit_every_line(self):
        lines = {self.session._next_sample_line() for _ in range(SAMPLE_LINES)}
        self.assertEqual(lines, set(range(1, SAMPLE_LINES + 1)))

    def test_breakpoint_hit_sends_the_state(self):
        self.command(Commands.BREAKPOINT, 0x0006)
        # The same tick applies the command and runs until the breakpoint.
        # Only the latest state is sent: the one at the breakpoint.
        states = self.command(Commands.RESUME)
        self.assertEqual(states[-1]["reason"], "breakpoint")
        self.assertEqual(states[-1]["registers"]["PC"], 0x0006)

    def test_paused_tick_runs_nothing(self):
        self.session.tick()
        self.assertEqual(self.scene.cpu.PC, 0x0000)

    def test_closing_the_window_lets_the_game_run(self):
        self.receive_all()  # the first state was sent before closing
        self.window.close()
        self.session.tick()

        self.assertTrue(self.session.closed)
        self.assertFalse(self.session.paused)
        self.session.tick()  # no-op once closed
        self.session.send_state()

    def test_broken_pipe_on_send_closes_the_session(self):
        connection = unittest.mock.Mock()
        connection.send.side_effect = BrokenPipeError
        connection.poll.return_value = False
        session = DebuggerSession(self.scene, connection)
        session.sender.flush()

        self.assertTrue(session.sender.failed)
        session.tick()
        self.assertTrue(session.closed)

    def test_the_game_does_not_wait_for_a_window_that_is_not_reading(self):
        self.command(Commands.RESUME)
        # Nobody reads the window's end: far more data than the pipe holds.
        for _ in range(SNAPSHOT_EVERY_FRAMES * 50):
            self.session.tick()
        self.assertEqual(self.scene.frame_count, SNAPSHOT_EVERY_FRAMES * 50 + 1)

    def test_close_terminates_the_window_process(self):
        process = unittest.mock.Mock()
        process.is_alive.return_value = True
        session = DebuggerSession(self.scene, multiprocessing.Pipe()[0], process)

        session.close()
        session.close()  # idempotent
        process.terminate.assert_called_once()

    @unittest.mock.patch("pygame.mixer.unpause")
    @unittest.mock.patch("pygame.mixer.pause")
    @unittest.mock.patch("pygame.mixer.get_init", return_value=(22050, -16, 1))
    def test_sound_pauses_with_the_game(self, get_init, pause, unpause):
        self.session.apply(Commands.RESUME)
        unpause.assert_called_once()
        self.session.apply(Commands.PAUSE)
        pause.assert_called_once()


class TestOpenDebugger(unittest.TestCase):

    @unittest.mock.patch("pygame.mixer.get_init", return_value=None)
    @unittest.mock.patch.object(session_module.multiprocessing, "get_context")
    def test_starts_the_window_in_a_new_process(self, get_context, get_init):
        context = get_context.return_value
        ours, theirs = unittest.mock.Mock(), unittest.mock.Mock()
        context.Pipe.return_value = (ours, theirs)
        ours.poll.return_value = False

        session = open_debugger(make_scene())

        from xpire.debugger import window

        get_context.assert_called_once_with("spawn")
        kwargs = context.Process.call_args.kwargs
        self.assertIs(kwargs["target"], window.main)
        self.assertEqual(kwargs["args"], (theirs,))
        self.assertTrue(kwargs["daemon"])
        context.Process.return_value.start.assert_called_once()
        theirs.close.assert_called_once()
        self.assertIs(session.connection, ours)
        self.assertTrue(session.paused)

    def test_is_debuggable(self):
        self.assertTrue(is_debuggable(make_scene()))
        self.assertFalse(is_debuggable(object()))
