"""
The flip-flop that drives the CPU's INT line.

On the Space Invaders board a D flip-flop (E3) raises INT: the video logic
clocks it, and on a rising edge of its clock it sets, asserting INT. It
keeps INT asserted until the CPU acknowledges the interrupt, which clears it
(through one of the CPU's memory access control signals), so an interrupt
raised while the CPU has interrupts disabled waits for it to enable them.
"""


class InterruptFlipFlop:
    """
    A flip-flop that sets on the rising edges of its clock and drives the
    INT line of ``cpu`` (its ``int_line`` attribute) until it is cleared.
    """

    def __init__(self, cpu) -> None:
        self.cpu = cpu
        self.clock_level = False
        self.clear()

    def clock(self, level: bool) -> None:
        """Present a new level of the clock signal: a rising edge sets."""
        if level and not self.clock_level:
            self.set()
        self.clock_level = level

    def set(self) -> None:
        """Set the flip-flop: assert INT."""
        self.output = True
        self.cpu.int_line = True

    def clear(self) -> None:
        """Clear the flip-flop: release INT."""
        self.output = False
        self.cpu.int_line = False
