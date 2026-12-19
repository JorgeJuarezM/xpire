"""
Test class for Bus.
"""

import unittest
import unittest.mock

import pygame
from faker import Faker

from xpire import engine
from xpire.engine import FramePacer, GameManager, GameScene

fake = Faker()


class MockScene:
    def __init__(self, surface):
        self.surface = surface

    def update(self):
        return self.surface


class DebuggableScene(MockScene):
    def __init__(self, surface):
        super().__init__(surface)
        self.update = unittest.mock.Mock(return_value=surface)

    def run_frame(self):
        pass  # pragma: no cover

    def step_instruction(self):
        pass  # pragma: no cover

    def get_frame(self):
        return self.surface


class TestEngine(unittest.TestCase):

    @unittest.mock.patch("pygame.init")
    @unittest.mock.patch("pygame.display.set_mode")
    def setUp(self, mock_set_mode, mock_init) -> None:
        self.surface = pygame.Surface((800, 600))

        mock_set_mode.return_value = self.surface
        mock_init.return_value = None

        self.engine = GameManager(scene=MockScene(surface=self.surface))

    @unittest.mock.patch("pygame.event.get")
    @unittest.mock.patch("pygame.display.update")
    def test_start(self, mock_update, mock_get):
        mock_update.return_value = None
        mock_get.return_value = []

        self.engine.scene.is_finished = unittest.mock.Mock()
        self.engine.scene.is_finished.return_value = True

        self.engine.start()

        mock_update.assert_called_once()
        mock_get.assert_called_once()

    def test_print_debug_info_creates_the_font_once(self):
        pygame.font.init()

        with unittest.mock.patch(
            "pygame.font.Font", wraps=pygame.font.Font
        ) as font_class:
            self.engine.print_debug_info()
            self.engine.print_debug_info()

        font_class.assert_called_once()

    def test_print_debug_info_uses_bundled_font(self):
        pygame.font.init()
        self.surface.fill((0, 0, 0))

        with unittest.mock.patch(
            "xpire.engine.font_path", wraps=engine.font_path
        ) as font_path:
            self.engine.print_debug_info()

        font_path.assert_called()
        # Something was drawn where the debug text goes.
        text_area = self.surface.subsurface((30, 500, 200, 100))
        self.assertGreater(pygame.transform.average_color(text_area)[0], 0)


class TestEngineDebugger(unittest.TestCase):

    @unittest.mock.patch("pygame.init")
    @unittest.mock.patch("pygame.display.set_mode")
    def make_engine(self, scene, mock_set_mode, mock_init, debug=False):
        mock_set_mode.return_value = pygame.Surface((800, 600))
        return GameManager(scene=scene, debug=debug)

    def setUp(self):
        self.surface = pygame.Surface((10, 10))
        self.scene = DebuggableScene(self.surface)
        patcher = unittest.mock.patch("xpire.engine.open_debugger")
        self.open_debugger = patcher.start()
        self.addCleanup(patcher.stop)
        self.session = self.open_debugger.return_value
        self.session.closed = False

    def test_without_debugger_the_scene_updates_itself(self):
        engine = self.make_engine(self.scene)
        self.assertIs(engine.next_frame(), self.surface)
        self.scene.update.assert_called_once()
        self.open_debugger.assert_not_called()

    def test_debug_opens_the_debugger_paused(self):
        engine = self.make_engine(self.scene, debug=True)
        self.open_debugger.assert_called_once_with(self.scene, paused=True)
        self.assertIs(engine.debug_session, self.session)

    def test_frames_go_through_the_debugger(self):
        engine = self.make_engine(self.scene, debug=True)
        self.assertIs(engine.next_frame(), self.surface)
        self.session.tick.assert_called_once()
        self.scene.update.assert_not_called()

    def test_closed_debugger_gives_control_back_to_the_scene(self):
        engine = self.make_engine(self.scene, debug=True)
        self.session.closed = True
        engine.next_frame()
        self.scene.update.assert_called_once()

    def test_open_debugger_only_once(self):
        engine = self.make_engine(self.scene, debug=True)
        engine.open_debugger()
        self.open_debugger.assert_called_once()

        self.session.closed = True
        engine.open_debugger()
        self.assertEqual(self.open_debugger.call_count, 2)

    def test_scene_without_debugger_support(self):
        engine = self.make_engine(MockScene(self.surface), debug=True)
        self.open_debugger.assert_not_called()
        self.assertIsNone(engine.debug_session)
        engine.close_debugger()

    @unittest.mock.patch("pygame.event.get")
    def test_key_d_opens_the_debugger(self, mock_get):
        engine = self.make_engine(self.scene)
        mock_get.return_value = [
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d),
        ]
        engine.handle_events()
        self.open_debugger.assert_called_once_with(self.scene, paused=True)

    @unittest.mock.patch("pygame.quit")
    @unittest.mock.patch("pygame.event.get")
    def test_quit_closes_the_debugger(self, mock_get, mock_quit):
        engine = self.make_engine(self.scene, debug=True)
        mock_get.return_value = [pygame.event.Event(pygame.QUIT)]
        with self.assertRaises(SystemExit):
            engine.handle_events()
        self.session.close.assert_called_once()


class FakeClock:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class TestFramePacer(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.pacer = FramePacer(50.0, clock=self.clock, sleep=self.clock.sleep)

    def test_first_frame_does_not_wait(self):
        self.pacer.wait()
        self.assertEqual(self.clock.sleeps, [])

    def test_waits_for_the_rest_of_the_period(self):
        self.pacer.wait()
        self.clock.now += 0.005  # the frame took 5 ms
        self.pacer.wait()
        self.assertAlmostEqual(self.clock.sleeps[0], 0.015)

    def test_keeps_the_rate_without_drift(self):
        self.pacer.wait()
        start = self.clock.now
        for _ in range(1000):
            self.clock.now += 0.0123  # frames of uneven length are fine
            self.pacer.wait()
        self.assertAlmostEqual(self.clock.now - start, 1000 / 50.0, places=6)

    def test_a_late_frame_does_not_wait(self):
        self.pacer.wait()
        self.clock.now += 0.03  # 10 ms late, less than a frame
        self.pacer.wait()
        self.assertEqual(self.clock.sleeps, [])
        self.clock.now += 0.005
        self.pacer.wait()  # catches up: the next frame is due 15 ms later
        self.assertAlmostEqual(self.clock.sleeps[0], 0.005)

    def test_far_behind_it_continues_from_now(self):
        self.pacer.wait()
        self.clock.now += 1.0  # e.g. the window was dragged
        self.pacer.wait()
        self.clock.now += 0.005
        self.pacer.wait()
        self.assertAlmostEqual(self.clock.sleeps[0], 0.015)


class TestEnginePacing(unittest.TestCase):
    @unittest.mock.patch("pygame.init")
    @unittest.mock.patch("pygame.display.set_mode")
    def test_uses_the_frame_rate_of_the_scene(self, mock_set_mode, mock_init):
        scene = MockScene(pygame.Surface((10, 10)))
        scene.FRAME_RATE = 59.5
        self.assertAlmostEqual(GameManager(scene).pacer.period, 1 / 59.5)

    @unittest.mock.patch("pygame.init")
    @unittest.mock.patch("pygame.display.set_mode")
    def test_defaults_to_60_fps(self, mock_set_mode, mock_init):
        manager = GameManager(MockScene(pygame.Surface((10, 10))))
        self.assertAlmostEqual(manager.pacer.period, 1 / GameScene.FRAME_RATE)


class TestEngineTitle(unittest.TestCase):
    @unittest.mock.patch("pygame.display.set_caption")
    @unittest.mock.patch("pygame.init")
    @unittest.mock.patch("pygame.display.set_mode")
    def test_window_title(self, mock_set_mode, mock_init, set_caption):
        GameManager(MockScene(pygame.Surface((10, 10))), title="xpire · SI · x.rom")
        set_caption.assert_called_once_with("xpire · SI · x.rom")
