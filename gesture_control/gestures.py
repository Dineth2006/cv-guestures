"""Turns hand landmarks into mouse actions.

This module knows nothing about cameras, threads or the UI, so it can be tested
with made-up landmarks and a fake mouse. To add a gesture, extend
`GestureEngine.update`.

Landmark indices are documented at
https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker
"""

import math
from enum import Enum

WRIST = 0
THUMB_TIP = 4
INDEX_MCP, INDEX_PIP, INDEX_TIP = 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_MCP, PINKY_PIP, PINKY_TIP = 17, 18, 20

# The part of the camera image that maps to the whole screen. The margin lets
# the fingertip reach the screen edges without the hand leaving the frame.
ACTIVE_MIN, ACTIVE_MAX = 0.2, 0.8

# Thumb-to-fingertip distance as a fraction of hand size. Release is higher than
# engage so that a pinch hovering near the threshold doesn't click repeatedly.
PINCH_ENGAGE = 0.25
PINCH_RELEASE = 0.38

# How far a pinched hand must move to drag instead of click, in hand sizes.
DRAG_DEADZONE = 0.15
# How long the hand may vanish before a held mouse button is released.
LOST_HAND_GRACE_SECONDS = 0.3

# How much further from the wrist a fingertip is than its middle joint.
EXTENDED_RATIO = 1.1

# Wheel notches produced by moving the hand the full height of the image.
SCROLL_NOTCHES = 25
SCROLL_DEADZONE = 0.01

# Time constant of the cursor filter, in seconds, at full smoothing.
MAX_SMOOTHING_SECONDS = 0.3


class Gesture(Enum):
    NONE = "No gesture"
    MOVE = "Moving cursor"
    LEFT_CLICK = "Left click"
    DRAG = "Dragging"
    RIGHT_CLICK = "Right click"
    SCROLL = "Scrolling"


_PINCH_TIPS = {Gesture.LEFT_CLICK: INDEX_TIP, Gesture.RIGHT_CLICK: MIDDLE_TIP}


class Hand:
    """Measurements of one hand, independent of its distance from the camera."""

    def __init__(self, landmarks, aspect):
        # Landmarks are normalised per axis; undo that so distances are square.
        self._points = [(p.x * aspect, p.y) for p in landmarks]
        # Palm length shrinks when the hand tilts forward and palm width when it
        # turns sideways, so use whichever is currently more visible.
        self.size = max(
            self._distance(WRIST, MIDDLE_MCP),
            self._distance(INDEX_MCP, PINKY_MCP),
            1e-6,
        )

    def _distance(self, a, b):
        return math.dist(self._points[a], self._points[b])

    def is_extended(self, tip, pip):
        return self._distance(WRIST, tip) > EXTENDED_RATIO * self._distance(WRIST, pip)

    def is_curled(self, tip):
        """Whether a fingertip is nearer the wrist than its knuckle."""
        return self._distance(WRIST, tip) < self._distance(WRIST, tip - 3)

    def gap(self, tip):
        """Distance between the thumb and a fingertip, in hand sizes."""
        return self._distance(THUMB_TIP, tip) / self.size

    def is_open(self):
        return all(
            self.is_extended(tip, pip)
            for tip, pip in (
                (INDEX_TIP, INDEX_PIP),
                (MIDDLE_TIP, MIDDLE_PIP),
                (RING_TIP, RING_PIP),
                (PINKY_TIP, PINKY_PIP),
            )
        )


class GestureEngine:
    def __init__(self, mouse):
        self._mouse = mouse
        self._screen = mouse.screen_size()
        self._pinch = None  # The click gesture being held, if any.
        self._pinch_start = None  # Where the hand was when it pinched.
        self._drag_origin = None  # Hand and cursor position when a drag began.
        self._lost_since = None
        self._cursor = None  # Unrounded cursor position and its time.
        self._scroll_y = None

    def reset(self):
        """Forget the current gesture and let go of the mouse button."""
        self._end_pinch()
        self._cursor = None
        self._scroll_y = None

    def hand_lost(self, now):
        """Call for each frame without a visible hand."""
        self._cursor = None
        self._scroll_y = None
        # Fast movement blurs the image, so don't drop a drag straight away.
        if self._lost_since is None:
            self._lost_since = now
        elif now - self._lost_since > LOST_HAND_GRACE_SECONDS:
            self._end_pinch()

    def update(self, landmarks, aspect, now, smoothing):
        """Act on one frame and return the gesture it contains.

        aspect is image width / height, now is in seconds, and smoothing goes
        from 0 (raw) to 1 (smoothest, slowest).
        """
        hand = Hand(landmarks, aspect)

        self._lost_since = None
        # Unlike the fingertips, the knuckle stays put while a pinch opens.
        knuckle = landmarks[INDEX_MCP]

        gesture = self._update_pinch(hand, knuckle)
        if gesture is Gesture.LEFT_CLICK and self._is_dragging(hand, knuckle, aspect):
            gesture = Gesture.DRAG
        if gesture is None:
            if hand.is_open():
                gesture = Gesture.SCROLL
            elif hand.is_extended(INDEX_TIP, INDEX_PIP):
                gesture = Gesture.MOVE
            else:
                gesture = Gesture.NONE

        if gesture is Gesture.MOVE:
            tip = landmarks[INDEX_TIP]
            width, height = self._screen
            self._glide(_to_screen(tip.x, width), _to_screen(tip.y, height), now, smoothing)
        elif gesture is Gesture.DRAG:
            self._drag(knuckle, now, smoothing)
        else:
            self._cursor = None

        if gesture is Gesture.SCROLL:
            self._scroll(landmarks[WRIST].y)
        else:
            self._scroll_y = None

        return gesture

    def _update_pinch(self, hand, knuckle):
        """Return the click gesture, NONE while a pinch is forming, or None."""
        if self._pinch and hand.gap(_PINCH_TIPS[self._pinch]) < PINCH_RELEASE:
            return self._pinch
        self._end_pinch()

        # A finger curled into the palm can't start a pinch: the thumb naturally
        # rests on curled fingers while pointing or making a fist.
        gaps = {
            gesture: hand.gap(tip)
            for gesture, tip in _PINCH_TIPS.items()
            if not hand.is_curled(tip)
        }
        if not gaps:
            return None
        closest = min(gaps, key=gaps.get)
        if gaps[closest] < PINCH_ENGAGE:
            self._pinch = closest
            if closest is Gesture.LEFT_CLICK:
                self._pinch_start = (knuckle.x, knuckle.y)
                self._mouse.press()
            else:
                self._mouse.click("right")
            return closest
        if gaps[closest] < PINCH_RELEASE:
            # Hold still so closing the fingers doesn't drag the cursor off target.
            return Gesture.NONE
        return None

    def _end_pinch(self):
        if self._pinch is Gesture.LEFT_CLICK:
            self._mouse.release()
        self._pinch = None
        self._pinch_start = None
        self._drag_origin = None
        self._lost_since = None

    def _is_dragging(self, hand, knuckle, aspect):
        if self._drag_origin is None:
            start_x, start_y = self._pinch_start
            travel = math.hypot((knuckle.x - start_x) * aspect, knuckle.y - start_y)
            if travel < DRAG_DEADZONE * hand.size:
                return False
            # Drag relative to here, so the cursor doesn't jump to the hand.
            self._drag_origin = (knuckle.x, knuckle.y, *self._mouse.position())
        return True

    def _drag(self, knuckle, now, smoothing):
        hand_x, hand_y, cursor_x, cursor_y = self._drag_origin
        width, height = self._screen
        span = ACTIVE_MAX - ACTIVE_MIN
        x = cursor_x + (knuckle.x - hand_x) / span * (width - 1)
        y = cursor_y + (knuckle.y - hand_y) / span * (height - 1)
        self._glide(
            min(width - 1, max(0, x)), min(height - 1, max(0, y)), now, smoothing
        )

    def _glide(self, target_x, target_y, now, smoothing):
        """Move the cursor smoothly towards a point on the screen."""
        if self._cursor is None:
            # Continue from the real cursor: the physical mouse may have moved it.
            x, y = self._mouse.position()
            elapsed = 1 / 30
        else:
            x, y, previous = self._cursor
            elapsed = max(0.0, now - previous)

        # Based on elapsed time so it feels the same at any camera frame rate.
        time_constant = smoothing * MAX_SMOOTHING_SECONDS
        weight = 1 - math.exp(-elapsed / time_constant) if time_constant > 0 else 1.0
        x += (target_x - x) * weight
        y += (target_y - y) * weight

        self._cursor = (x, y, now)
        self._mouse.move_to(round(x), round(y))

    def _scroll(self, y):
        if self._scroll_y is None:
            self._scroll_y = y
            return
        travel = self._scroll_y - y  # Positive when the hand moves up.
        if abs(travel) < SCROLL_DEADZONE:
            return
        units_per_height = SCROLL_NOTCHES * self._mouse.scroll_units_per_notch
        units = int(travel * units_per_height)
        if units:
            self._mouse.scroll(units)
            # Keep the unsent remainder so slow movement still adds up.
            self._scroll_y -= units / units_per_height


def _to_screen(value, size):
    fraction = (value - ACTIVE_MIN) / (ACTIVE_MAX - ACTIVE_MIN)
    return min(1.0, max(0.0, fraction)) * (size - 1)
