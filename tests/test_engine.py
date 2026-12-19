"""
Test class for Bus.
"""

import unittest
import unittest.mock

import pygame
from faker import Faker

from xpire import engine
from xpire.engine import (
    BG_COLOR,
    SCANLINE_SHADE,
    FramePacer,
    GameManager,
    GameScene,
    fit,
)

fake = Faker()


def setUpModule():
    # The tests mock pygame.init and set_mode: there is no video system for
    # the mouse cursor.
    patcher = unittest.mock.patch("pygame.mouse.set_visible")
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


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


class TestScaling(unittest.TestCase):
    def test_fit_fills_the_height_of_a_wide_area(self):
        self.assertEqual(fit((224, 256), (1920, 1080)), pygame.Rect(487, 0, 945, 1080))

    def test_fit_fills_the_width_of_a_tall_area(self):
        self.assertEqual(fit((224, 256), (448, 1000)), pygame.Rect(0, 244, 448, 512))

    def test_fit_shrinks_too(self):
        self.assertEqual(fit((224, 256), (112, 128)), pygame.Rect(0, 0, 112, 128))


class TestFullscreen(unittest.TestCase):
    def setUp(self):
        patcher = unittest.mock.patch("pygame.display.set_mode")
        self.set_mode = patcher.start()
        self.addCleanup(patcher.stop)
        self.set_mode.side_effect = lambda size, flags=0: pygame.Surface(
            size if size != (0, 0) else (1920, 1080)
        )
        patcher = unittest.mock.patch("pygame.init")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.frame = pygame.Surface((224, 256))
        self.scene = DebuggableScene(self.frame)

    def press(self, engine, key):
        event = pygame.event.Event(pygame.KEYDOWN, key=key)
        with unittest.mock.patch("pygame.event.get", return_value=[event]):
            engine.handle_events()

    def test_the_window_opens_at_the_real_size_and_is_resizable(self):
        self.scene = DebuggableScene(pygame.Surface((240, 300)))
        engine = GameManager(self.scene)
        self.set_mode.assert_called_once_with((240, 300), pygame.RESIZABLE)
        self.assertFalse(engine.fullscreen)

    def test_scale_multiplies_the_real_size(self):
        engine = GameManager(self.scene, scale=4)
        self.set_mode.assert_called_once_with((896, 1024), pygame.RESIZABLE)
        self.assertEqual(engine.window_size, (896, 1024))

    def test_a_scene_without_frames_gets_the_default_window(self):
        GameManager(MockScene(pygame.Surface((10, 10))))
        self.set_mode.assert_called_once_with(engine.DEFAULT_FRAME, pygame.RESIZABLE)

    def test_start_in_full_screen(self):
        with unittest.mock.patch("pygame.mouse.set_visible") as set_visible:
            engine = GameManager(self.scene, fullscreen=True)
        self.set_mode.assert_called_once_with((0, 0), pygame.FULLSCREEN)
        set_visible.assert_called_once_with(False)
        self.assertTrue(engine.fullscreen)

    def test_f_toggles_full_screen_and_back_to_the_last_window_size(self):
        engine = GameManager(self.scene)
        engine.screen = pygame.Surface((500, 600))  # resized by the user

        self.press(engine, pygame.K_f)
        self.assertTrue(engine.fullscreen)
        self.set_mode.assert_called_with((0, 0), pygame.FULLSCREEN)

        self.press(engine, pygame.K_F11)
        self.assertFalse(engine.fullscreen)
        self.set_mode.assert_called_with((500, 600), pygame.RESIZABLE)

    def test_escape_leaves_full_screen_only(self):
        engine = GameManager(self.scene, fullscreen=True)
        self.press(engine, pygame.K_ESCAPE)
        self.assertFalse(engine.fullscreen)

        self.press(engine, pygame.K_ESCAPE)
        self.assertFalse(engine.fullscreen)
        self.assertEqual(self.set_mode.call_count, 2)

    def test_draw_scales_the_frame_to_the_screen(self):
        engine = GameManager(self.scene, fullscreen=True)
        self.frame.fill((255, 0, 0))
        with unittest.mock.patch("pygame.display.get_surface", return_value=None):
            engine.draw(self.frame)

        screen = engine.screen
        self.assertEqual(screen.get_at((487, 0))[:3], (255, 0, 0))
        self.assertEqual(screen.get_at((1431, 1079))[:3], (255, 0, 0))
        self.assertEqual(screen.get_at((486, 500))[:3], (0, 0, 0))  # black bars
        self.assertEqual(screen.get_at((1432, 500))[:3], (0, 0, 0))

    def test_draw_in_a_window_uses_its_background(self):
        manager = GameManager(self.scene)
        window = pygame.Surface((1000, 768))
        with unittest.mock.patch("pygame.display.get_surface", return_value=window):
            manager.draw(self.frame)
        self.assertIs(manager.screen, window)
        self.assertEqual(window.get_at((0, 0))[:3], engine.BG_COLOR)


class CanvasScene(DebuggableScene):
    """A scene whose canvas takes the proportions it is given."""

    def __init__(self):
        super().__init__(pygame.Surface((394, 256)))
        self.aspects = []

    def set_display_aspect(self, aspect):
        self.aspects.append(aspect)
        width, height = aspect
        self.surface = pygame.Surface((round(256 * width / height), 256))


class TestDisplayAspect(unittest.TestCase):
    def setUp(self):
        for target, value in (
            ("pygame.display.get_desktop_sizes", [(1800, 1169)]),
            ("pygame.init", None),
        ):
            patcher = unittest.mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = unittest.mock.patch("pygame.display.set_mode")
        self.set_mode = patcher.start()
        self.addCleanup(patcher.stop)
        self.set_mode.side_effect = lambda size, flags=0: pygame.Surface(size)
        self.scene = CanvasScene()
        self.engine = GameManager(self.scene)

    def draw(self, window_size):
        window = pygame.Surface(window_size)
        with unittest.mock.patch("pygame.display.get_surface", return_value=window):
            self.engine.draw(self.scene.get_frame())
        return window

    def test_the_window_opens_with_the_aspect_of_the_screen(self):
        self.assertEqual(self.scene.aspects, [(1800, 1169)])
        self.assertEqual(self.engine.window_size, (394, 256))

    def test_a_resized_window_gets_a_canvas_of_its_proportions(self):
        window = self.draw((600, 600))
        self.assertEqual(self.scene.aspects[-1], (600, 600))
        self.assertEqual(self.scene.get_frame().get_size(), (256, 256))
        # The canvas fills the window: no bars of the background.
        self.assertNotEqual(window.get_at((300, 0))[:3], BG_COLOR)
        self.assertNotEqual(window.get_at((0, 300))[:3], BG_COLOR)

    def test_the_canvas_changes_only_when_the_size_does(self):
        self.draw((600, 600))
        self.draw((600, 600))
        self.assertEqual(self.scene.aspects, [(1800, 1169), (600, 600)])

    def test_a_scene_without_a_canvas_keeps_its_bars(self):
        engine = GameManager(DebuggableScene(pygame.Surface((224, 256))))
        window = pygame.Surface((600, 256))
        with unittest.mock.patch("pygame.display.get_surface", return_value=window):
            engine.draw(pygame.Surface((224, 256)))
        self.assertEqual(window.get_at((0, 0))[:3], BG_COLOR)


class TestScanlines(unittest.TestCase):
    def setUp(self):
        for target, value in (
            ("pygame.display.get_desktop_sizes", [(1800, 1169)]),
            ("pygame.init", None),
            ("pygame.display.set_mode", pygame.Surface((10, 10))),
        ):
            patcher = unittest.mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def engine(self, vertical=False, **options):
        scene = DebuggableScene(pygame.Surface((4, 4)))
        scene.LINES_ARE_VERTICAL = vertical
        return GameManager(scene, **options)

    def gaps(self, mask, vertical=False):
        """The dark pixels across the lines, as a string: # dark, . lit."""
        if vertical:
            pixels = [mask.get_at((x, 0)) for x in range(mask.get_width())]
        else:
            pixels = [mask.get_at((0, y)) for y in range(mask.get_height())]
        return "".join("#" if p[:3] == SCANLINE_SHADE else "." for p in pixels)

    def test_the_option_turns_them_on(self):
        self.assertFalse(self.engine().scanlines)
        self.assertTrue(self.engine(scanlines=True).scanlines)

    def test_s_toggles_them(self):
        engine = self.engine()
        key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s)
        with unittest.mock.patch("pygame.event.get", return_value=[key]):
            engine.handle_events()
            self.assertTrue(engine.scanlines)
            engine.handle_events()
            self.assertFalse(engine.scanlines)

    def test_thick_lines_get_a_thin_gap(self):
        # 4 lines of 6 pixels: a gap of 2 at the end of each one.
        mask = self.engine().scanline_mask(4, (10, 24))
        self.assertEqual(self.gaps(mask), "....##" * 4)

    def test_the_gap_is_at_least_a_pixel(self):
        mask = self.engine().scanline_mask(3, (10, 6))
        self.assertEqual(self.gaps(mask), ".#.#.#")

    def test_thin_lines_darken_every_other_line(self):
        mask = self.engine().scanline_mask(6, (10, 6))
        self.assertEqual(self.gaps(mask), ".#.#.#")
        mask = self.engine().scanline_mask(8, (10, 4))  # under a pixel each
        self.assertIn("#", self.gaps(mask))

    def test_a_rotated_monitor_has_vertical_lines(self):
        mask = self.engine(vertical=True).scanline_mask(2, (8, 3))
        self.assertEqual(self.gaps(mask, vertical=True), "...#...#")
        self.assertEqual(self.gaps(mask), "...")  # down the first column

    def test_the_mask_is_made_once_per_size(self):
        engine = self.engine()
        mask = engine.scanline_mask(4, (10, 24))
        self.assertIs(engine.scanline_mask(4, (10, 24)), mask)
        self.assertIsNot(engine.scanline_mask(4, (10, 48)), mask)

    def test_draw_darkens_the_gaps(self):
        engine = self.engine(scanlines=True)
        frame = pygame.Surface((1, 2))  # 2 lines, 4 pixels thick in the window
        frame.fill((0xFF, 0xFF, 0xFF))
        window = pygame.Surface((4, 8))
        with unittest.mock.patch("pygame.display.get_surface", return_value=window):
            engine.draw(frame)
        self.assertEqual(self.gaps(window), "...#...#")
