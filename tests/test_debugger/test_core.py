"""
Tests for the debugger core.
"""

import unittest

from tests.memory import poke
from tests.test_debugger.base import make_scene
from xpire.debugger.core import MEMORY_ROWS, STACK_WORDS, Debugger, Reason


class TestDebuggerControl(unittest.TestCase):

    def setUp(self):
        self.scene = make_scene()
        self.cpu = self.scene.cpu
        self.debugger = Debugger(self.scene)

    def test_starts_paused_and_run_does_nothing(self):
        self.assertTrue(self.debugger.paused)
        self.assertFalse(self.debugger.run())
        self.assertEqual(self.cpu.PC, 0x0000)
        self.scene.handle_events.assert_not_called()

    def test_can_start_running(self):
        debugger = Debugger(self.scene, paused=False)
        self.assertEqual(debugger.reason, Reason.RUNNING)
        self.assertFalse(debugger.run())
        self.assertEqual(self.scene.frame_count, 1)

    def test_step_executes_one_instruction(self):
        self.debugger.step()
        self.assertEqual(self.cpu.PC, 0x0003)
        self.assertEqual(self.cpu.SP, 0x2400)
        self.assertEqual(self.debugger.reason, Reason.STEP)

    def test_step_frame_runs_to_the_end_of_the_frame(self):
        self.debugger.step()
        self.debugger.step_frame()
        self.assertEqual(self.scene.frame_count, 1)
        self.assertEqual(self.scene.line, 0)
        self.assertEqual(self.debugger.reason, Reason.FRAME)
        self.scene.handle_events.assert_called_once()

    def test_step_frame_ignores_breakpoints(self):
        self.debugger.toggle_breakpoint(0x0005)
        self.debugger.step_frame()
        self.assertEqual(self.scene.frame_count, 1)

    def test_run_stops_at_a_breakpoint(self):
        self.debugger.toggle_breakpoint(0x0006)
        self.debugger.resume()

        self.assertTrue(self.debugger.run())
        self.assertEqual(self.cpu.PC, 0x0006)
        self.assertTrue(self.debugger.paused)
        self.assertEqual(self.debugger.reason, Reason.BREAKPOINT)

    def test_resume_does_not_stop_again_on_the_same_breakpoint(self):
        self.debugger.toggle_breakpoint(0x0006)
        self.debugger.resume()
        self.debugger.run()
        cycles = self.cpu.cycles

        self.debugger.resume()
        self.assertTrue(self.debugger.run())  # the loop comes back to it
        self.assertEqual(self.cpu.PC, 0x0006)
        self.assertGreater(self.cpu.cycles, cycles)

    def test_run_resumes_the_frame_where_it_stopped(self):
        self.debugger.toggle_breakpoint(0x0006)
        self.debugger.resume()
        self.debugger.run()
        self.assertEqual(self.scene.frame_count, 0)  # stopped mid-frame

        self.debugger.toggle_breakpoint(0x0006)  # remove it
        self.debugger.resume()
        self.assertFalse(self.debugger.run())
        # The same frame was completed, not a new one started.
        self.assertEqual(self.scene.frame_count, 1)

    def test_run_until_a_line_keeps_running(self):
        self.debugger.resume()

        self.assertFalse(self.debugger.run(until_line=100))
        self.assertEqual(self.scene.line, 100)
        self.assertEqual(self.scene.frame_count, 0)
        self.assertFalse(self.debugger.paused)

        self.assertFalse(self.debugger.run())  # finishes the same frame
        self.assertEqual(self.scene.frame_count, 1)
        self.scene.handle_events.assert_called_once()  # once per frame

    def test_run_until_a_line_still_stops_at_breakpoints(self):
        self.debugger.toggle_breakpoint(0x0006)
        self.debugger.resume()
        self.assertTrue(self.debugger.run(until_line=100))
        self.assertEqual(self.debugger.reason, Reason.BREAKPOINT)

    def test_toggle_breakpoint(self):
        self.debugger.toggle_breakpoint(0x10005)
        self.assertEqual(self.debugger.breakpoints, {0x0005})
        self.debugger.toggle_breakpoint(0x0005)
        self.assertEqual(self.debugger.breakpoints, set())

    def test_pause(self):
        self.debugger.resume()
        self.debugger.pause()
        self.assertTrue(self.debugger.paused)
        self.assertEqual(self.debugger.reason, Reason.PAUSED)

    def test_interrupt_is_ignored_while_interrupts_are_disabled(self):
        self.assertFalse(self.debugger.interrupt(1))
        self.assertEqual(self.cpu.PC, 0x0000)
        self.assertEqual(self.debugger.reason, Reason.INTERRUPT_IGNORED)

    def test_interrupt_runs_the_rst(self):
        self.cpu.interrupts_enabled = True
        self.cpu.SP = 0x2400
        self.assertTrue(self.debugger.interrupt(2))
        self.assertEqual(self.cpu.PC, 0x0010)
        self.assertEqual(self.debugger.reason, Reason.INTERRUPT)


class TestSnapshot(unittest.TestCase):

    def setUp(self):
        self.scene = make_scene()
        self.cpu = self.scene.cpu
        self.debugger = Debugger(self.scene)

    def test_registers_and_flags(self):
        self.cpu.registers.A = 0x12
        self.cpu.registers.BC = 0x3456
        self.cpu.flags.set_flags(0x80 | 0x40 | 0x01)
        state = self.debugger.snapshot()

        self.assertEqual(state["registers"]["AF"] >> 8, 0x12)
        self.assertEqual(state["registers"]["AF"] & 0xFF, self.cpu.flags.get_flags())
        self.assertEqual(state["registers"]["BC"], 0x3456)
        self.assertEqual(
            state["flags"], {"S": True, "Z": True, "AC": False, "P": False, "C": True}
        )
        self.assertTrue(state["paused"])
        self.assertEqual(state["frame"], 0)
        self.assertFalse(state["halted"])

    def test_disassembly_marks_pc_and_breakpoints(self):
        self.debugger.step()
        self.debugger.toggle_breakpoint(0x0006)
        rows = self.debugger.snapshot()["disassembly"]

        current = [row for row in rows if row["current"]]
        self.assertEqual(current[0]["address"], 0x0003)
        self.assertEqual(current[0]["text"], "MVI A,0x42")
        self.assertEqual(current[0]["bytes"], "3E 42")
        self.assertEqual(
            [row["address"] for row in rows if row["breakpoint"]], [0x0006]
        )
        self.assertEqual(self.debugger.snapshot()["breakpoints"], [0x0006])

    def test_stack_reads_words_from_sp(self):
        self.cpu.SP = 0x23FC
        poke(self.cpu, 0x23FC, bytes([0xDA, 0x0A, 0x34, 0x12]))
        stack = self.debugger.stack()

        self.assertEqual(len(stack), STACK_WORDS)
        self.assertEqual(stack[0], {"address": 0x23FC, "value": 0x0ADA})
        self.assertEqual(stack[1], {"address": 0x23FE, "value": 0x1234})

    def test_memory_rows_with_text(self):
        poke(self.cpu, 0x2400, b"HI\x00")
        self.debugger.set_memory_start(0x2405)
        memory = self.debugger.memory()

        self.assertEqual(memory["start"], 0x2400)
        self.assertEqual(len(memory["rows"]), MEMORY_ROWS)
        first = memory["rows"][0]
        self.assertEqual(first["address"], 0x2400)
        self.assertTrue(first["bytes"].startswith("48 49 00"))
        self.assertTrue(first["text"].startswith("HI."))
        self.assertEqual(memory["rows"][1]["address"], 0x2410)

    def test_memory_follows_the_machine_mirror(self):
        poke(self.cpu, 0x2000, 0x7E)
        self.assertTrue(
            self.debugger.memory(0x6000)["rows"][0]["bytes"].startswith("7E")
        )
