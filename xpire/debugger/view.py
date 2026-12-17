"""
Text formatting for the debugger window.

Pure functions from a snapshot (see Debugger.snapshot) to the lines the
window shows, kept apart from Tk so they can be tested without a display.
"""

from typing import Dict, List, NamedTuple, Optional

BREAKPOINT_MARK = "●"
CURRENT_MARK = "▶"


class DisassemblyView(NamedTuple):
    lines: List[str]
    addresses: List[int]
    current: Optional[int]  # index of the line at PC
    breakpoints: List[int]  # indexes of lines with a breakpoint


def format_disassembly(rows: List[Dict]) -> DisassemblyView:
    lines, addresses, breakpoints = [], [], []
    current = None
    for index, row in enumerate(rows):
        mark = BREAKPOINT_MARK if row["breakpoint"] else " "
        arrow = CURRENT_MARK if row["current"] else " "
        lines.append(
            f"{mark}{arrow} {row['address']:04X}  {row['bytes']:<8}  {row['text']}"
        )
        addresses.append(row["address"])
        if row["current"]:
            current = index
        if row["breakpoint"]:
            breakpoints.append(index)
    return DisassemblyView(lines, addresses, current, breakpoints)


def format_disassembly_title(state: Dict) -> str:
    if state["paused"]:
        return "Disassembly"
    # Short: it must fit the disassembly pane (the frame is in the status bar).
    return f"Disassembly · running · line {state['line']}"


def format_registers(registers: Dict[str, int]) -> List[str]:
    """Two registers per line: AF BC / DE HL / PC SP."""
    pairs = (("AF", "BC"), ("DE", "HL"), ("PC", "SP"))
    return [
        "   ".join(f"{name} {registers[name]:04X}" for name in pair) for pair in pairs
    ]


def format_flags(flags: Dict[str, bool]) -> str:
    return "  ".join(f"{name}={int(value)}" for name, value in flags.items())


def format_stack(stack: List[Dict]) -> List[str]:
    return [
        f"{'SP' if index == 0 else '  '} {entry['address']:04X}: {entry['value']:04X}"
        for index, entry in enumerate(stack)
    ]


def format_memory(memory: Dict) -> List[str]:
    return [
        f"{row['address']:04X}  {row['bytes']}  {row['text']}" for row in memory["rows"]
    ]


def format_status(state: Dict) -> str:
    if not state["paused"]:
        run_state = "Running"
    elif state["reason"] == "paused":
        run_state = "Paused"
    else:
        run_state = f"Paused ({state['reason']})"
    parts = [
        run_state,
        f"frame {state['frame']}",
        f"line {state['line']}",
        f"cycles {state['cycles']}",
        "IE on" if state["interrupts_enabled"] else "IE off",
    ]
    if state["halted"]:
        parts.append("HALT")
    return " · ".join(parts)


def format_breakpoints(breakpoints: List[int]) -> str:
    if not breakpoints:
        return "Breakpoints: none"
    return "Breakpoints: " + " ".join(f"{address:04X}" for address in breakpoints)


def parse_address(text: str) -> Optional[int]:
    """
    Parse an address typed by the user: hexadecimal, with or without a
    0x / $ prefix or an h suffix (2000, 0x2000, $2000, 2000h).
    """
    text = text.strip().lower()
    if text.startswith("0x"):
        text = text[2:]
    elif text.startswith("$"):
        text = text[1:]
    elif text.endswith("h"):
        text = text[:-1]
    try:
        value = int(text, 16)
    except ValueError:
        return None
    return value if 0 <= value <= 0xFFFF else None
