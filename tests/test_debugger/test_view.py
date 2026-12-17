"""
Tests for the debugger window's text formatting.
"""

import unittest

from tests.test_debugger.base import make_scene
from xpire.debugger import view
from xpire.debugger.core import Debugger


class TestView(unittest.TestCase):

    def setUp(self):
        self.debugger = Debugger(make_scene())
        self.debugger.toggle_breakpoint(0x0003)
        self.state = self.debugger.snapshot()

    def test_disassembly_lines(self):
        result = view.format_disassembly(self.state["disassembly"])

        self.assertEqual(result.current, 0)
        self.assertEqual(result.addresses[:3], [0x0000, 0x0003, 0x0005])
        self.assertEqual(result.breakpoints, [1])
        self.assertEqual(result.lines[0], " ▶ 0000  31 00 24  LXI SP,0x2400")
        self.assertEqual(result.lines[1], "●  0003  3E 42     MVI A,0x42")

    def test_disassembly_title(self):
        self.assertEqual(view.format_disassembly_title(self.state), "Disassembly")
        running = dict(self.state, paused=False, frame=5617, line=140)
        self.assertEqual(
            view.format_disassembly_title(running),
            "Disassembly (running · frame 5617 · line 140)",
        )

    def test_registers(self):
        lines = view.format_registers(self.state["registers"])
        self.assertEqual(lines[0], "AF 0002   BC 0000")
        self.assertEqual(lines[2], "PC 0000   SP 0000")

    def test_flags(self):
        flags = {"S": True, "Z": False, "AC": False, "P": True, "C": False}
        self.assertEqual(view.format_flags(flags), "S=1  Z=0  AC=0  P=1  C=0")

    def test_stack(self):
        lines = view.format_stack(
            [{"address": 0x23FC, "value": 0x0ADA}, {"address": 0x23FE, "value": 1}]
        )
        self.assertEqual(lines, ["SP 23FC: 0ADA", "   23FE: 0001"])

    def test_memory(self):
        line = view.format_memory(self.state["memory"])[0]
        self.assertTrue(line.startswith("2000  00 00"))
        self.assertTrue(line.endswith("................"))

    def test_status(self):
        self.assertEqual(
            view.format_status(self.state),
            "Paused · frame 0 · line 0 · cycles 0 · IE off",
        )
        running = dict(
            self.state, paused=False, interrupts_enabled=True, halted=True, frame=3
        )
        self.assertEqual(
            view.format_status(running),
            "Running · frame 3 · line 0 · cycles 0 · IE on · HALT",
        )
        stopped = dict(self.state, reason="breakpoint")
        self.assertTrue(view.format_status(stopped).startswith("Paused (breakpoint)"))

    def test_breakpoints(self):
        self.assertEqual(view.format_breakpoints([]), "Breakpoints: none")
        self.assertEqual(
            view.format_breakpoints([0x0008, 0x18D4]), "Breakpoints: 0008 18D4"
        )

    def test_parse_address(self):
        for text in ("2000", "0x2000", "$2000", "2000h", " 2000H "):
            with self.subTest(text=text):
                self.assertEqual(view.parse_address(text), 0x2000)
        for text in ("", "zz", "10000", "-1"):
            with self.subTest(text=text):
                self.assertIsNone(view.parse_address(text))
