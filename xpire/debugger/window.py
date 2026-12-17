"""
Debugger window (Tk).

It runs in its own process, started by xpire.debugger.session.open_debugger,
and never imports pygame. It shows the snapshots the emulator sends and
sends commands back (see xpire.debugger.protocol).

The formatting lives in xpire.debugger.view; this module only builds the
widgets and wires them, so it is exercised by hand rather than by the tests.
"""

import sys
import tkinter as tk
from tkinter import font as tkfont
from typing import Dict, Optional

from xpire.debugger import view
from xpire.debugger.protocol import STATE, Commands

POLL_MS = 30
DISASSEMBLY_COLUMNS = 38
TEXT_PADDING = 8
MEMORY_LINES = 12

BACKGROUND = "#202020"
PANEL = "#2a2a2a"
FOREGROUND = "#e6e6e6"
DIM = "#8a8a8a"
CURRENT = "#5dd62c"  # the line at PC, as in the first debugger prototype
RUNNING = "#5a5a5a"  # the line at PC in a snapshot taken while running
BREAKPOINT = "#e5484d"
SELECTED = "#3a3a3a"

HELP = (
    "F5 continue/pause · F10 step · F11 frame · F9 breakpoint (or double-click)"
    " · F7 RST 1 · F8 RST 2"
)


class DebuggerWindow:
    def __init__(self, root: tk.Tk, connection):
        self.root = root
        self.connection = connection
        self.state: Optional[Dict] = None
        self.addresses = []
        self.selected: Optional[int] = None

        root.title("xpire debugger")
        root.configure(background=BACKGROUND)
        root.geometry("1180x800")
        self.font = tkfont.nametofont("TkFixedFont").copy()
        self.font.configure(size=13)

        self._build_toolbar()
        # Pack the status lines before the body so it cannot squeeze them out.
        self._build_status()
        self._build_body()
        self._bind_keys()

        root.protocol("WM_DELETE_WINDOW", self.close)
        self.send(Commands.REFRESH)
        root.after(POLL_MS, self.poll)

    # Layout -------------------------------------------------------------

    def _button(self, parent, text, command):
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=self.font,
            highlightbackground=BACKGROUND,
        )

    def _text(self, parent, height, width=None):
        widget = tk.Text(
            parent,
            height=height,
            width=width,
            font=self.font,
            background=PANEL,
            foreground=FOREGROUND,
            insertbackground=FOREGROUND,
            borderwidth=0,
            highlightthickness=0,
            padx=TEXT_PADDING,
            pady=6,
            wrap="none",
            cursor="arrow",
        )
        widget.configure(state="disabled")
        return widget

    def _label(self, parent, text=""):
        return tk.Label(
            parent,
            text=text,
            font=self.font,
            background=BACKGROUND,
            foreground=DIM,
            anchor="w",
        )

    def _build_toolbar(self):
        bar = tk.Frame(self.root, background=BACKGROUND)
        bar.pack(side="top", fill="x", padx=8, pady=6)
        self.run_button = self._button(bar, "Continue", self.toggle_run)
        self.run_button.pack(side="left")
        for text, command in (
            ("Step", lambda: self.send(Commands.STEP)),
            ("Frame", lambda: self.send(Commands.FRAME)),
            ("RST 1", lambda: self.send(Commands.INTERRUPT, 1)),
            ("RST 2", lambda: self.send(Commands.INTERRUPT, 2)),
        ):
            self._button(bar, text, command).pack(side="left", padx=(6, 0))

        self.breakpoint_entry = tk.Entry(bar, width=8, font=self.font)
        self.breakpoint_entry.pack(side="right")
        self.breakpoint_entry.bind("<Return>", lambda _: self.breakpoint_from_entry())
        self._button(bar, "Breakpoint", self.breakpoint_from_entry).pack(
            side="right", padx=(0, 6)
        )

    def _build_body(self):
        body = tk.Frame(self.root, background=BACKGROUND)
        body.pack(side="top", fill="both", expand=True, padx=8)

        # Fixed width in pixels: the panes must not move when a label or the
        # disassembly title changes length (it read as the window shaking).
        left = tk.Frame(
            body,
            background=BACKGROUND,
            width=self.font.measure("0" * DISASSEMBLY_COLUMNS) + 2 * TEXT_PADDING,
        )
        left.pack_propagate(False)
        left.pack(side="left", fill="y")
        self.disassembly_title = self._label(left, "Disassembly")
        self.disassembly_title.pack(fill="x")
        self.disassembly = self._text(left, height=37, width=DISASSEMBLY_COLUMNS)
        self.disassembly.pack(fill="both", expand=True)
        self.disassembly.tag_configure(
            "current", background=CURRENT, foreground="#000000"
        )
        self.disassembly.tag_configure(
            "running", background=RUNNING, foreground=FOREGROUND
        )
        self.disassembly.tag_configure("breakpoint", foreground=BREAKPOINT)
        self.disassembly.tag_configure("selected", background=SELECTED)
        self.disassembly.bind("<Button-1>", self.on_click)
        self.disassembly.bind("<Double-Button-1>", self.on_double_click)

        right = tk.Frame(body, background=BACKGROUND)
        right.pack(side="left", fill="both", expand=True, padx=(8, 0))

        self._label(right, "Registers").pack(fill="x")
        self.registers = self._text(right, height=3, width=24)
        self.registers.pack(fill="x")
        self._label(right, "Flags").pack(fill="x", pady=(6, 0))
        self.flags = self._text(right, height=1, width=24)
        self.flags.pack(fill="x")
        self._label(right, "Stack").pack(fill="x", pady=(6, 0))
        self.stack = self._text(right, height=8, width=24)
        self.stack.pack(fill="x")
        self.breakpoints = self._label(right, "Breakpoints: none")
        self.breakpoints.pack(fill="x", pady=(6, 0))

        memory_bar = tk.Frame(right, background=BACKGROUND)
        memory_bar.pack(fill="x", pady=(6, 0))
        self._label(memory_bar, "Memory").pack(side="left")
        self.memory_entry = tk.Entry(memory_bar, width=8, font=self.font)
        self.memory_entry.insert(0, "2000")
        self.memory_entry.pack(side="right")
        self.memory_entry.bind("<Return>", lambda _: self.go_to_memory())
        self._button(memory_bar, "Go", self.go_to_memory).pack(
            side="right", padx=(0, 6)
        )
        self.memory = self._text(right, height=MEMORY_LINES, width=72)
        self.memory.pack(fill="both", expand=True)

    def _build_status(self):
        self.status = self._label(self.root)
        self.status.configure(foreground=FOREGROUND)
        self.status.pack(side="bottom", fill="x", padx=8, pady=(0, 2))
        self._label(self.root, HELP).pack(side="bottom", fill="x", padx=8)

    def _bind_keys(self):
        keys = {
            "<F5>": self.toggle_run,
            "<F10>": lambda: self.send(Commands.STEP),
            "<F11>": lambda: self.send(Commands.FRAME),
            "<F9>": self.breakpoint_at_selection,
            "<F7>": lambda: self.send(Commands.INTERRUPT, 1),
            "<F8>": lambda: self.send(Commands.INTERRUPT, 2),
        }
        for key, action in keys.items():
            self.root.bind(key, lambda _, action=action: action())

    # Commands -----------------------------------------------------------

    def send(self, *message):
        try:
            self.connection.send(message)
        except (OSError, EOFError):
            self.close()

    def toggle_run(self):
        paused = self.state is None or self.state["paused"]
        self.send(Commands.RESUME if paused else Commands.PAUSE)

    def breakpoint_from_entry(self):
        address = view.parse_address(self.breakpoint_entry.get())
        if address is None:
            self.root.bell()
            return
        self.send(Commands.BREAKPOINT, address)

    def breakpoint_at_selection(self):
        if self.selected is not None:
            self.send(Commands.BREAKPOINT, self.selected)

    def go_to_memory(self):
        address = view.parse_address(self.memory_entry.get())
        if address is None:
            self.root.bell()
            return
        self.send(Commands.MEMORY, address)

    def _line_address(self, event) -> Optional[int]:
        index = int(self.disassembly.index(f"@{event.x},{event.y}").split(".")[0])
        if 1 <= index <= len(self.addresses):
            return self.addresses[index - 1]
        return None

    def on_click(self, event):
        self.selected = self._line_address(event)
        self.render()
        return "break"

    def on_double_click(self, event):
        address = self._line_address(event)
        if address is not None:
            self.send(Commands.BREAKPOINT, address)
        return "break"

    # Updates ------------------------------------------------------------

    def poll(self):
        try:
            changed = False
            while self.connection.poll():
                kind, payload = self.connection.recv()
                if kind == STATE:
                    self.state = payload
                    changed = True
            if changed:  # redraw only when a new state arrived
                self.render()
        except (EOFError, OSError):
            # The emulator is gone.
            self.close()
            return
        self.root.after(POLL_MS, self.poll)

    @staticmethod
    def _fill(widget, lines):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", "\n".join(lines))
        widget.configure(state="disabled")

    def render(self):
        state = self.state
        if state is None:
            return
        disassembly = view.format_disassembly(state["disassembly"])
        self.addresses = disassembly.addresses
        self._fill(self.disassembly, disassembly.lines)
        for index in disassembly.breakpoints:
            self.disassembly.tag_add("breakpoint", f"{index + 1}.0", f"{index + 1}.2")
        if self.selected in disassembly.addresses:
            line = disassembly.addresses.index(self.selected) + 1
            self.disassembly.tag_add("selected", f"{line}.0", f"{line}.end")
        if disassembly.current is not None:
            line = disassembly.current + 1
            tag = "current" if state["paused"] else "running"
            self.disassembly.tag_add(tag, f"{line}.0", f"{line}.end")
            self.disassembly.see(f"{line}.0")

        self.disassembly_title.configure(text=view.format_disassembly_title(state))
        self._fill(self.registers, view.format_registers(state["registers"]))
        self._fill(self.flags, [view.format_flags(state["flags"])])
        self._fill(self.stack, view.format_stack(state["stack"]))
        self._fill(self.memory, view.format_memory(state["memory"]))
        self.breakpoints.configure(text=view.format_breakpoints(state["breakpoints"]))
        self.status.configure(text=view.format_status(state))
        self.run_button.configure(text="Continue" if state["paused"] else "Pause")

    def close(self):
        try:
            self.connection.close()
        except OSError:
            pass
        self.root.destroy()


def main(connection) -> None:
    """Entry point of the debugger process."""
    if tk.TkVersion < 8.6:
        # e.g. the Python 3.9 bundled with Xcode on macOS (Tk 8.5): its
        # windows show the buttons but leave labels and text blank.
        print(
            f"Warning: Tk {tk.TkVersion} is too old for the debugger window; "
            "use a Python with Tk 8.6 or newer.",
            file=sys.stderr,
        )
    root = tk.Tk()
    DebuggerWindow(root, connection)
    root.mainloop()
