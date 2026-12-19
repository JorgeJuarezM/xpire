"""
Tests for the scheduler: the timeline of a board.
"""

import unittest

from xpire.devices.clock import ClockDivider, Oscillator
from xpire.devices.scheduler import Scheduler


class FakeCPU:
    """Executes instructions of a fixed number of cycles, and logs them."""

    def __init__(self, scheduler: Scheduler, cycles=(4,)) -> None:
        self.scheduler = scheduler
        self.cycles = 0
        self.lengths = list(cycles)
        self.log = []

    def execute_instruction(self) -> None:
        length = self.lengths[len(self.log) % len(self.lengths)]
        self.log.append(("instruction", self.cycles))
        self.cycles += length


class TestScheduler(unittest.TestCase):

    def setUp(self) -> None:
        self.master = Oscillator(19_968_000)
        self.scheduler = Scheduler(self.master)
        self.fired = []

    def record(self, name):
        return lambda time: self.fired.append((name, time, self.scheduler.now))

    def test_period_of_a_divided_clock(self) -> None:
        self.assertEqual(self.scheduler.period(ClockDivider(self.master, 10)), 10)
        self.assertEqual(self.scheduler.period(self.master), 1)

    def test_period_must_be_whole(self) -> None:
        with self.assertRaises(ValueError):
            self.scheduler.period(Oscillator(3_000_000))

    def test_events_fire_in_time_order(self) -> None:
        self.scheduler.schedule_at(30, self.record("c"))
        self.scheduler.schedule_at(10, self.record("a"))
        self.scheduler.schedule_in(20, self.record("b"))
        self.assertEqual(self.scheduler.next_time, 10)

        self.scheduler.advance(25)

        self.assertEqual(self.fired, [("a", 10, 10), ("b", 20, 20)])
        self.assertEqual(self.scheduler.now, 25)
        self.assertEqual(self.scheduler.next_time, 30)

    def test_events_at_the_same_time_fire_in_the_order_scheduled(self) -> None:
        for name in "xyz":
            self.scheduler.schedule_at(5, self.record(name))
        self.scheduler.advance(5)
        self.assertEqual([name for name, _, _ in self.fired], list("xyz"))

    def test_cancelled_events_do_not_fire(self) -> None:
        event = self.scheduler.schedule_at(5, self.record("a"))
        self.scheduler.schedule_at(8, self.record("b"))
        event.cancel()
        self.assertEqual(self.scheduler.next_time, 8)
        self.scheduler.advance(10)
        self.assertEqual([name for name, _, _ in self.fired], ["b"])
        self.assertIsNone(self.scheduler.next_time)

    def test_a_cancelled_event_still_queued_is_skipped(self) -> None:
        self.scheduler.schedule_at(5, self.record("a")).cancel()
        self.scheduler.now = 5
        self.scheduler._fire_due()
        self.assertEqual(self.fired, [])

    def test_an_event_can_schedule_the_next_one(self) -> None:
        def tick(time):
            self.fired.append(time)
            self.scheduler.schedule_at(time + 10, tick)

        self.scheduler.schedule_at(0, tick)
        self.scheduler.advance(35)
        self.assertEqual(self.fired, [0, 10, 20, 30])

    def test_an_event_in_the_past_fires_at_the_next_chance(self) -> None:
        self.scheduler.advance(50)
        self.scheduler.schedule_at(40, self.record("late"))
        self.scheduler.advance(50)
        self.assertEqual(self.fired, [("late", 40, 50)])

    def test_cannot_advance_into_the_past(self) -> None:
        self.scheduler.advance(10)
        with self.assertRaises(ValueError):
            self.scheduler.advance(5)


class TestRunCPU(unittest.TestCase):

    def setUp(self) -> None:
        self.scheduler = Scheduler(Oscillator(19_968_000))
        self.cpu = FakeCPU(self.scheduler)
        self.fired = []

    def record(self, name):
        return lambda time: self.fired.append(
            (name, time, self.scheduler.now, self.cpu.cycles)
        )

    def test_runs_whole_instructions_until_the_end(self) -> None:
        # 4-cycle instructions, 10 ticks per cycle: 40 ticks each.
        self.assertTrue(self.scheduler.run_cpu(self.cpu, 10, until=100))
        self.assertEqual(len(self.cpu.log), 3)  # 0, 40, 80: the last ends at 120
        self.assertEqual(self.scheduler.now, 120)

    def test_events_fire_after_the_instruction_that_reaches_them(self) -> None:
        self.scheduler.schedule_at(50, self.record("event"))
        self.scheduler.run_cpu(self.cpu, 10, until=200)
        # Instructions start at ticks 0, 40, 80...: the one at 40 reaches 50.
        self.assertEqual(self.fired, [("event", 50, 80, 8)])

    def test_an_event_on_an_instruction_boundary_fires_there(self) -> None:
        self.scheduler.schedule_at(80, self.record("event"))
        self.scheduler.run_cpu(self.cpu, 10, until=200)
        self.assertEqual(self.fired, [("event", 80, 80, 8)])

    def test_an_event_due_now_fires_before_any_instruction(self) -> None:
        self.scheduler.schedule_at(0, self.record("event"))
        self.scheduler.run_cpu(self.cpu, 10, until=40)
        self.assertEqual(self.fired, [("event", 0, 0, 0)])

    def test_an_event_can_stop_at_the_end_of_the_run(self) -> None:
        self.scheduler.schedule_at(120, self.record("event"))
        self.scheduler.run_cpu(self.cpu, 10, until=120)
        self.assertEqual(self.fired, [("event", 120, 120, 12)])

    def test_should_stop_pauses_and_resumes(self) -> None:
        self.scheduler.schedule_at(100, self.record("event"))

        done = self.scheduler.run_cpu(
            self.cpu, 10, until=200, should_stop=lambda: len(self.cpu.log) == 2
        )

        self.assertFalse(done)
        self.assertEqual((len(self.cpu.log), self.scheduler.now), (2, 80))
        self.assertEqual(self.fired, [])

        self.assertTrue(self.scheduler.run_cpu(self.cpu, 10, until=200))
        self.assertEqual(self.fired, [("event", 100, 120, 12)])
        self.assertEqual(self.scheduler.now, 200)

    def test_should_stop_is_not_called_after_the_target(self) -> None:
        calls = []

        def should_stop():
            calls.append(self.cpu.cycles)
            return False

        self.assertTrue(
            self.scheduler.run_cpu(self.cpu, 10, until=80, should_stop=should_stop)
        )
        self.assertEqual(calls, [0, 4])

    def test_the_cpu_keeps_its_cycle_count(self) -> None:
        self.cpu = FakeCPU(self.scheduler, cycles=(4, 7, 10))
        self.scheduler.run_cpu(self.cpu, 10, until=300)
        self.assertEqual(self.scheduler.now, self.cpu.cycles * 10)


class TestTimeWhileTheCPURuns(unittest.TestCase):
    """scheduler.time: the tick the board is at, between two events."""

    def setUp(self) -> None:
        self.scheduler = Scheduler(Oscillator(19_968_000))
        self.cpu = FakeCPU(self.scheduler)
        self.seen = []
        execute = self.cpu.execute_instruction

        def execute_and_look() -> None:
            self.seen.append((self.scheduler.now, self.scheduler.time))
            execute()

        self.cpu.execute_instruction = execute_and_look

    def test_time_counts_the_cycles_run_since_the_last_event(self) -> None:
        self.scheduler.run_cpu(self.cpu, 10, until=200)
        # 4-cycle instructions, 40 ticks each; now stays at 0 meanwhile.
        self.assertEqual(self.seen[:3], [(0, 0), (0, 40), (0, 80)])
        self.assertEqual(self.scheduler.time, self.scheduler.now)

    def test_time_restarts_at_each_event(self) -> None:
        self.scheduler.schedule_at(100, lambda time: None)
        self.scheduler.run_cpu(self.cpu, 10, until=200)
        self.assertIn((120, 160), self.seen)  # 40 ticks after the event's stop

    def test_outside_run_cpu_time_is_now(self) -> None:
        self.scheduler.advance(500)
        self.assertEqual(self.scheduler.time, 500)

    def test_a_pause_leaves_time_at_now(self) -> None:
        self.scheduler.run_cpu(self.cpu, 10, until=200, should_stop=lambda: True)
        self.assertEqual(self.scheduler.time, self.scheduler.now)
