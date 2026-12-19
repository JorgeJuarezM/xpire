"""The board's speaker: audio rendered on the board's timeline."""

import array
import unittest
import unittest.mock

from tests.memory import poke
from xpire.devices.clock import Oscillator
from xpire.devices.scheduler import Scheduler
from xpire.devices.speaker import MAX_LEVEL, SAMPLE_RATE, Speaker
from xpire.scenes.space_invaders import SpaceInvadersScene

TICKS_PER_SAMPLE = 832  # 19.968 MHz / 24 kHz


class Constant:
    """A source that always gives the same sample, and logs its calls."""

    def __init__(self, value: float) -> None:
        self.value = value
        self.calls = []

    def render(self, count):
        self.calls.append(count)
        return [self.value] * count


class Output:
    def __init__(self) -> None:
        self.written = []

    def write(self, pcm: bytes) -> None:
        self.written.append(list(array.array("h", pcm)))


class TestSpeaker(unittest.TestCase):
    def setUp(self) -> None:
        self.scheduler = Scheduler(Oscillator(19_968_000))
        self.speaker = Speaker(self.scheduler)
        self.output = Output()
        self.speaker.output = self.output

    def test_24_khz_divides_the_master_clock(self) -> None:
        self.assertEqual(SAMPLE_RATE, 24_000)
        self.assertEqual(self.speaker.sample_period, TICKS_PER_SAMPLE)

    def test_renders_the_samples_up_to_now(self) -> None:
        source = Constant(0.5)
        self.speaker.sources.append(source)
        self.scheduler.advance(10 * TICKS_PER_SAMPLE + 100)
        self.speaker.update()
        self.assertEqual(source.calls, [10])
        self.speaker.update()  # nothing new
        self.assertEqual(source.calls, [10])
        self.scheduler.advance(11 * TICKS_PER_SAMPLE)
        self.speaker.update()
        self.assertEqual(source.calls, [10, 1])

    def test_mixes_its_sources_and_scales_them_to_16_bits(self) -> None:
        self.speaker.sources += [Constant(0.25), Constant(0.25)]
        self.scheduler.advance(3 * TICKS_PER_SAMPLE)
        self.speaker.flush()
        self.assertEqual(self.output.written, [[int(0.5 * MAX_LEVEL)] * 3])

    def test_clips_what_does_not_fit(self) -> None:
        self.speaker.sources += [Constant(5.0), Constant(-0.0)]
        self.scheduler.advance(2 * TICKS_PER_SAMPLE)
        self.speaker.flush()
        self.assertEqual(self.output.written, [[MAX_LEVEL, MAX_LEVEL]])

    def test_a_silent_source_adds_nothing(self) -> None:
        silent = unittest.mock.Mock()
        silent.render.return_value = []
        self.speaker.sources.append(silent)
        self.scheduler.advance(2 * TICKS_PER_SAMPLE)
        self.speaker.flush()
        self.assertEqual(self.output.written, [[0, 0]])

    def test_flush_hands_each_sample_once(self) -> None:
        self.speaker.sources.append(Constant(0.0))
        self.scheduler.advance(2 * TICKS_PER_SAMPLE)
        self.speaker.flush()
        self.speaker.flush()  # nothing new: nothing written
        self.assertEqual(len(self.output.written), 1)

    def test_without_an_output_nothing_is_rendered(self) -> None:
        source = Constant(0.5)
        self.speaker.sources.append(source)
        self.speaker.output = None
        self.scheduler.advance(10 * TICKS_PER_SAMPLE)
        self.speaker.flush()
        self.assertEqual(source.calls, [])
        self.assertEqual(self.speaker.time, 10 * TICKS_PER_SAMPLE)  # kept up


class TestTheBoardsSpeaker(unittest.TestCase):
    """The sound starts at the tick the program writes to the port."""

    def setUp(self) -> None:
        self.scene = SpaceInvadersScene()
        self.scene.handle_events = unittest.mock.Mock()
        self.output = Output()
        self.scene.speaker.output = self.output
        self.writes = []
        write = self.scene.sound_board.write

        def spy(value, port=None):
            write(value, port)
            self.writes.append(
                (port, value, self.scene.speaker.time, self.scene.scheduler.time)
            )

        self.scene.sound_board.write = spy

    def test_an_effect_starts_at_the_sample_of_its_write(self) -> None:
        # Busy loop of NOPs, then at 0x0100: MVI A,0x22; OUT 3 (amplifier
        # on and shot); then NOPs again.
        cpu = self.scene.cpu
        poke(cpu, 0x0000, [0xC3, 0x00, 0x01])  # JMP 0x0100
        poke(cpu, 0x0100, bytes(0x200))
        poke(cpu, 0x0180, [0x3E, 0x22, 0xD3, 0x03])
        self.scene.run_frame()
        (port, value, speaker_time, board_time), *_ = self.writes
        self.assertEqual((port, value), (3, 0x22))
        # The speaker had rendered up to the write, within a sample: not up
        # to the end of a line or of the frame.
        self.assertLessEqual(board_time - speaker_time, TICKS_PER_SAMPLE)
        self.assertLess(board_time, self.scene.frame_ticks // 10)

    def test_each_frame_sends_its_samples(self) -> None:
        self.scene.run_frame()
        self.scene.run_frame()
        per_frame = [len(samples) for samples in self.output.written]
        self.assertEqual(len(per_frame), 2)
        # 335,360 ticks per frame / 832: 403 samples, and one more now and
        # then to keep up.
        self.assertTrue(all(count in (403, 404) for count in per_frame))
