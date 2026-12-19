# Technical debt

Known differences between xpire and the original hardware, and other work
left to do, with what it would take to fix each one. Each entry says how
it was found and how to check a fix.

## The INT line is not held until the CPU takes the interrupt

**Where:** `xpire/scenes/space_invaders.py`, `handle_interrupts`;
`xpire/cpus/cpu.py`, `execute_interrupt`.

**On the board.** The INT line of the 8080 is driven by a D flip-flop at E3,
clocked by `!(64V | !128V) | VBLANK` (lines 96 and 224). Once set, the
flip-flop keeps INT asserted until the CPU acknowledges the interrupt, which
clears it through a memory access control signal. The 8080 samples INT at
the end of each instruction and accepts it only while interrupts are enabled
(`EI`), so an interrupt raised while they are disabled waits: if the program
is running with interrupts disabled at line 96 and executes `EI` at line
100, it takes `RST 1` at line 100. MAME models it so
(`src/mame/midw8080/mw8080bw.cpp`: `interrupt_trigger` asserts the line and
`interrupt_vector` clears it when the CPU takes it).

**In xpire.** The interrupt is requested once, when the beam starts line 96
or 224: `execute_interrupt` returns `False` and the request is lost if
interrupts are disabled at that moment. Also, the vector is fixed when the
interrupt is raised, while on the board it is read from the vertical
counter when the CPU acknowledges it.

**Found** while moving the board's timing to its clock and sync chain
devices (`xpire/devices/clock.py`, `xpire/devices/sync_chain.py`), by
comparing with MAME's interrupt code. No game is known to depend on it: the
games enable interrupts early and keep them enabled, and they run as
expected.

**To fix it:**

1. Model the flip-flop as a device that the sync chain sets on the rising
   edges of its clock signal, and that holds the INT line.
2. Have the CPU sample the line after each instruction (only while
   interrupts are enabled), read the vector from the board when it accepts
   it, and clear the flip-flop then.
3. Keep the per-line loop: checking the line after each instruction costs
   a comparison, which the benchmark (`scripts/benchmark.py`) must confirm.

**To check it:** a test where the program disables interrupts across line
96 and enables them a few lines later must take `RST 1` then, with the
vector of the line where it is accepted. Then run each game for 3000
frames with the same inputs before and after: any game whose frames change
is one that relied on the old behavior, and its change must be explained.
