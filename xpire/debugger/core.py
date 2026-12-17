"""
Debugger core: controls a machine (scene) and reports its state.

It has no user interface. The emulator calls ``run()`` once per displayed
frame; while paused that does nothing. ``snapshot()`` returns the state as
plain data (dicts, lists, ints, strings), so it can be sent to the debugger
window in another process.
"""

from typing import Dict, List, Optional, Set

from xpire.debugger.disassembler import disassemble_around

# Flag bits in the 8080 flags register: S Z 0 AC 0 P 1 C.
FLAG_BITS = (("S", 0x80), ("Z", 0x40), ("AC", 0x10), ("P", 0x04), ("C", 0x01))

DISASSEMBLY_BEFORE = 12
DISASSEMBLY_AFTER = 24
STACK_WORDS = 8
MEMORY_ROWS = 12
MEMORY_ROW_SIZE = 16


class Reason:
    PAUSED = "paused"
    STEP = "step"
    FRAME = "frame"
    BREAKPOINT = "breakpoint"
    INTERRUPT = "interrupt"
    INTERRUPT_IGNORED = "interrupt ignored (IE off)"
    RUNNING = "running"


class Debugger:
    """
    Pause, step and break a scene that supports resumable frames
    (``run_frame``, ``step_instruction``, ``handle_events``).
    """

    def __init__(self, scene, paused: bool = True):
        self.scene = scene
        self.cpu = scene.cpu
        self.paused = paused
        self.reason = Reason.PAUSED if paused else Reason.RUNNING
        self.breakpoints: Set[int] = set()
        self.memory_start = 0x2000
        self._skip_breakpoint = False

    # Execution control ----------------------------------------------------

    def pause(self) -> None:
        self.paused = True
        self.reason = Reason.PAUSED

    def resume(self) -> None:
        self.paused = False
        self.reason = Reason.RUNNING
        # Do not stop again on the breakpoint we are resuming from.
        self._skip_breakpoint = True

    def run(self, until_line: Optional[int] = None) -> bool:
        """
        Run to the end of the frame if not paused, stopping at breakpoints.

        With until_line, stop instead when the frame reaches that screen
        line (still running, not paused); a later call finishes the frame.
        This lets the session take snapshots at different points of the
        frame: at its end the game is almost always at the same instruction.

        Returns:
            True if execution stopped at a breakpoint during this call.
        """
        if self.paused:
            return False
        scene = self.scene
        if scene.line == 0 and not scene.line_started:
            scene.handle_events()  # once per frame, at its start
        hit = False

        def should_stop() -> bool:
            nonlocal hit
            if self._at_breakpoint():
                hit = True
                return True
            return until_line is not None and scene.line >= until_line

        scene.run_frame(should_stop=should_stop)
        if not hit:
            return False
        self.paused = True
        self.reason = Reason.BREAKPOINT
        return True

    def _at_breakpoint(self) -> bool:
        if self._skip_breakpoint:
            self._skip_breakpoint = False
            return False
        return self.cpu.PC in self.breakpoints

    def step(self) -> None:
        """Execute one instruction."""
        self.scene.step_instruction()
        self.paused = True
        self.reason = Reason.STEP

    def step_frame(self) -> None:
        """Run to the end of the current frame, ignoring breakpoints."""
        self.scene.handle_events()
        self.scene.run_frame()
        self.paused = True
        self.reason = Reason.FRAME

    def interrupt(self, number: int) -> bool:
        """
        Request interrupt RST number (0-7). Returns False if the CPU has
        interrupts disabled, as the hardware would ignore it.
        """
        accepted = self.cpu.execute_interrupt(0xC7 | (number & 7) << 3)
        self.reason = Reason.INTERRUPT if accepted else Reason.INTERRUPT_IGNORED
        return accepted

    def toggle_breakpoint(self, address: int) -> None:
        address &= 0xFFFF
        if address in self.breakpoints:
            self.breakpoints.remove(address)
        else:
            self.breakpoints.add(address)

    def set_memory_start(self, address: int) -> None:
        self.memory_start = address & 0xFFF0

    # State ------------------------------------------------------------------

    def snapshot(self) -> Dict:
        cpu = self.cpu
        registers = cpu.registers
        flags = cpu.flags.get_flags()
        return {
            "paused": self.paused,
            "reason": self.reason,
            "registers": {
                "AF": registers.A << 8 | flags,
                "BC": registers.BC,
                "DE": registers.DE,
                "HL": registers.HL,
                "SP": cpu.SP,
                "PC": cpu.PC,
            },
            "flags": {name: bool(flags & bit) for name, bit in FLAG_BITS},
            "interrupts_enabled": cpu.interrupts_enabled,
            "halted": cpu.halted,
            "cycles": cpu.cycles,
            "line": getattr(self.scene, "line", 0),
            "frame": getattr(self.scene, "frame_count", 0),
            "breakpoints": sorted(self.breakpoints),
            "disassembly": self.disassembly(),
            "stack": self.stack(),
            "memory": self.memory(),
        }

    def disassembly(self) -> List[Dict]:
        pc = self.cpu.PC
        return [
            {
                "address": instruction.address,
                "bytes": instruction.data.hex(" ").upper(),
                "text": instruction.text,
                "current": instruction.address == pc,
                "breakpoint": instruction.address in self.breakpoints,
            }
            for instruction in disassemble_around(
                self.cpu.read_memory_byte, pc, DISASSEMBLY_BEFORE, DISASSEMBLY_AFTER
            )
        ]

    def stack(self, words: int = STACK_WORDS) -> List[Dict]:
        sp = self.cpu.SP
        return [
            {
                "address": (sp + 2 * i) & 0xFFFF,
                "value": self.cpu.read_memory_word((sp + 2 * i) & 0xFFFF),
            }
            for i in range(words)
        ]

    def memory(self, start: Optional[int] = None) -> Dict:
        start = self.memory_start if start is None else start
        rows = []
        for row in range(MEMORY_ROWS):
            address = (start + row * MEMORY_ROW_SIZE) & 0xFFFF
            data = bytes(
                self.cpu.read_memory_byte((address + i) & 0xFFFF)
                for i in range(MEMORY_ROW_SIZE)
            )
            text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in data)
            rows.append(
                {"address": address, "bytes": data.hex(" ").upper(), "text": text}
            )
        return {"start": start, "rows": rows}
