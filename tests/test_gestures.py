import unittest
from types import SimpleNamespace

from gesture_control.gestures import Gesture, GestureEngine

FRAME = 1 / 30


class FakeMouse:
    scroll_units_per_notch = 120

    def __init__(self):
        self.pos = (0, 0)
        self.clicks = []
        self.held = False
        self.scrolled = []

    def screen_size(self):
        return (1920, 1080)

    def position(self):
        return self.pos

    def move_to(self, x, y):
        self.pos = (x, y)

    def click(self, button):
        self.clicks.append(button)

    def press(self):
        assert not self.held
        self.held = True

    def release(self):
        assert self.held
        self.held = False
        self.clicks.append("left")

    def scroll(self, units):
        self.scrolled.append(units)


def make_hand(extended="", thumb=(-0.15, -0.1), at=(0.5, 0.7), scale=1.0):
    """An upright hand with its wrist at `at`; `thumb` is relative to the wrist.

    `extended` holds the initials of the straight fingers: i, m, r, p.
    Index and middle fingertips are at (-0.06, -0.4) and (-0.02, -0.4) when
    straight, (-0.06, -0.12) and (-0.02, -0.12) when curled.
    """
    points = [(0.0, 0.0)] * 21
    points[4] = thumb
    for name, mcp, x in (("i", 5, -0.06), ("m", 9, -0.02), ("r", 13, 0.02), ("p", 17, 0.06)):
        points[mcp] = (x, -0.2)
        points[mcp + 1] = (x, -0.28)
        points[mcp + 2] = (x, -0.34 if name in extended else -0.2)
        points[mcp + 3] = (x, -0.4 if name in extended else -0.12)
    return [
        SimpleNamespace(x=at[0] + x * scale, y=at[1] + y * scale) for x, y in points
    ]


POINTING = dict(extended="i")
OPEN = dict(extended="imrp")
LEFT_PINCH = dict(extended="imrp", thumb=(-0.07, -0.39))
RIGHT_PINCH = dict(extended="imrp", thumb=(-0.01, -0.39))


class GestureEngineTest(unittest.TestCase):
    def setUp(self):
        self.mouse = FakeMouse()
        self.engine = GestureEngine(self.mouse)
        self.now = 0.0

    def show(self, smoothing=0.0, step=FRAME, **hand):
        self.now += step
        return self.engine.update(make_hand(**hand), 1.0, self.now, smoothing)

    def test_pointing_moves_cursor_to_fingertip(self):
        self.assertIs(self.show(**POINTING, at=(0.56, 0.9)), Gesture.MOVE)
        self.assertAlmostEqual(self.mouse.pos[0], 960, delta=1)
        self.assertAlmostEqual(self.mouse.pos[1], 540, delta=1)

    def test_cursor_stays_on_screen(self):
        self.show(**POINTING, at=(1.0, 1.4))
        self.assertEqual(self.mouse.pos, (1919, 1079))

    def test_smoothing_does_not_depend_on_frame_rate(self):
        ends = []
        for steps in (10, 40):
            self.setUp()
            self.show(smoothing=0.5, **POINTING, at=(0.26, 0.6))
            for _ in range(steps):
                self.show(0.5, 0.4 / steps, **POINTING, at=(0.7, 0.9))
            ends.append(self.mouse.pos[0])
        self.assertAlmostEqual(ends[0], ends[1], delta=2)

    def test_more_smoothing_is_slower(self):
        distances = []
        for smoothing in (0.1, 0.9):
            self.setUp()
            self.show(smoothing, **POINTING)
            distances.append(self.mouse.pos[0])
        self.assertGreater(distances[0], distances[1])

    def test_pinch_clicks_once_and_holds_cursor(self):
        self.show(**POINTING)
        before = self.mouse.pos
        for x in (0.5, 0.51, 0.52):
            self.assertIs(self.show(**LEFT_PINCH, at=(x, 0.7)), Gesture.LEFT_CLICK)
        self.assertTrue(self.mouse.held)
        self.assertEqual(self.mouse.pos, before)
        self.show(**OPEN)
        self.assertEqual(self.mouse.clicks, ["left"])
        self.show(**LEFT_PINCH)
        self.show(**OPEN)
        self.assertEqual(self.mouse.clicks, ["left", "left"])

    def drag(self, *xs):
        for x in xs:
            gesture = self.show(**LEFT_PINCH, at=(x, 0.7))
        return gesture

    def test_moving_a_pinch_drags_without_a_jump(self):
        self.mouse.pos = (400, 300)
        self.assertIs(self.drag(0.5, 0.55), Gesture.DRAG)
        self.assertEqual(self.mouse.pos, (400, 300))
        self.drag(0.65)
        self.assertAlmostEqual(self.mouse.pos[0], 400 + 1919 / 6, delta=1)
        self.assertEqual(self.mouse.pos[1], 300)
        self.assertTrue(self.mouse.held)
        self.show(**OPEN, at=(0.65, 0.7))
        self.assertFalse(self.mouse.held)

    def test_drag_stays_on_screen(self):
        self.mouse.pos = (1800, 300)
        self.drag(0.3, 0.4, 0.9)
        self.assertEqual(self.mouse.pos[0], 1919)

    def test_drag_survives_a_brief_loss_of_the_hand(self):
        self.drag(0.5, 0.55)
        self.engine.hand_lost(self.now + 0.1)
        self.engine.hand_lost(self.now + 0.2)
        self.assertIs(self.drag(0.6), Gesture.DRAG)
        self.assertTrue(self.mouse.held)

    def test_button_is_released_when_the_hand_is_gone(self):
        self.drag(0.5, 0.55)
        self.engine.hand_lost(self.now + 0.1)
        self.engine.hand_lost(self.now + 0.5)
        self.assertFalse(self.mouse.held)
        self.engine.hand_lost(self.now + 1.5)

    def test_reset_releases_the_button(self):
        self.drag(0.5, 0.55)
        self.engine.reset()
        self.assertFalse(self.mouse.held)
        self.engine.reset()

    def test_right_pinch(self):
        self.assertIs(self.show(**RIGHT_PINCH), Gesture.RIGHT_CLICK)
        self.assertEqual(self.mouse.clicks, ["right"])

    def test_wobbling_pinch_does_not_click_again(self):
        for gap in (0.02, 0.06, 0.02, 0.06):
            self.show(extended="imrp", thumb=(-0.06 - gap, -0.4))
        self.show(**OPEN)
        self.assertEqual(self.mouse.clicks, ["left"])

    def test_pinch_works_at_any_distance_from_camera(self):
        for scale in (0.3, 1.0, 1.5):
            self.setUp()
            self.show(**OPEN, scale=scale)
            self.assertEqual(self.mouse.clicks, [])
            self.show(**LEFT_PINCH, scale=scale)
            self.show(**OPEN, scale=scale)
            self.assertEqual(self.mouse.clicks, ["left"])

    def test_thumb_resting_on_curled_fingers_does_not_click(self):
        self.assertIs(self.show(extended="i", thumb=(-0.02, -0.12)), Gesture.MOVE)
        self.assertIs(self.show(extended="", thumb=(-0.04, -0.12)), Gesture.NONE)
        self.assertEqual(self.mouse.clicks, [])

    def test_open_hand_scrolls_without_moving_cursor(self):
        self.show(**OPEN, at=(0.5, 0.7))
        self.assertIs(self.show(**OPEN, at=(0.5, 0.6)), Gesture.SCROLL)
        self.assertAlmostEqual(sum(self.mouse.scrolled), 300, delta=1)
        self.show(**OPEN, at=(0.5, 0.7))
        self.assertAlmostEqual(sum(self.mouse.scrolled), 0, delta=1)
        self.assertEqual(self.mouse.pos, (0, 0))

    def test_slow_scrolling_adds_up(self):
        for step in range(51):
            self.show(**OPEN, at=(0.5, 0.7 - step * 0.002))
        self.assertAlmostEqual(sum(self.mouse.scrolled), 300, delta=30)

    def test_losing_the_hand_does_not_cause_a_scroll_jump(self):
        self.show(**OPEN, at=(0.5, 0.9))
        self.engine.hand_lost(self.now)
        self.show(**OPEN, at=(0.5, 0.5))
        self.assertEqual(self.mouse.scrolled, [])


if __name__ == "__main__":
    unittest.main()
