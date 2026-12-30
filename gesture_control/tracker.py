"""Reads the camera on a background thread and feeds the gesture engine."""

import logging
import sys
import threading
import time
from enum import Enum
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from .gestures import ACTIVE_MAX, ACTIVE_MIN, Gesture, GestureEngine
from .mouse import SystemMouse

log = logging.getLogger(__name__)

MODEL_PATH = Path(__file__).resolve().parent.parent / "hand_landmarker.task"
PREVIEW_WIDTH = 480
CONFIDENCE = 0.7
READ_RETRY_SECONDS = 0.1
MAX_READ_FAILURES = 30


class TrackerError(Exception):
    """A problem worth explaining to the user."""


class State(Enum):
    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"


class Tracker(threading.Thread):
    """One tracking session on one camera. Create a new one to start again.

    Other threads read and set the public attributes; each is replaced as a
    whole, never modified in place.
    """

    def __init__(self, camera_index, smoothing, show_preview, paused=False, previous=None):
        super().__init__(name="tracker", daemon=True)
        self.smoothing = smoothing
        self.show_preview = show_preview
        self.paused = paused
        self.state = State.STARTING
        self.error = ""
        self.gesture = None  # None when no hand is visible.
        self.preview = None  # BGR image.
        self._camera_index = camera_index
        self._previous = previous
        self._stop_requested = threading.Event()

    def stop(self):
        self._stop_requested.set()

    def run(self):
        # Two sessions must never hold the camera or drive the mouse at once.
        if self._previous is not None:
            self._previous.join()
            self._previous = None
        try:
            self._track()
            self.state = State.STOPPED
        except TrackerError as error:
            log.error("%s", error)
            self.error = str(error)
            self.state = State.FAILED
        except Exception as error:
            log.exception("Tracking stopped unexpectedly")
            self.error = f"Tracking stopped unexpectedly: {error}"
            self.state = State.FAILED

    def _track(self):
        if self._stop_requested.is_set():
            return
        with _create_landmarker() as landmarker:
            camera = _open_camera(self._camera_index)
            try:
                self._process_frames(camera, landmarker)
            finally:
                camera.release()

    def _process_frames(self, camera, landmarker):
        engine = GestureEngine(SystemMouse())
        try:
            self._run_engine(camera, landmarker, engine)
        finally:
            # Never leave the mouse button held down.
            engine.reset()

    def _run_engine(self, camera, landmarker, engine):
        failures = 0
        timestamp_ms = 0

        while not self._stop_requested.is_set():
            ok, frame = camera.read()
            if not ok:
                failures += 1
                engine.hand_lost(time.monotonic())
                if failures >= MAX_READ_FAILURES:
                    raise TrackerError(
                        "The camera stopped sending images. Check that it is "
                        "connected and not used by another app."
                    )
                self._stop_requested.wait(READ_RETRY_SECONDS)
                continue
            failures = 0
            self.state = State.RUNNING

            frame = cv2.flip(frame, 1)
            now = time.monotonic()
            if self.paused:
                engine.reset()
                self.gesture = None
                self._show(frame, None)
                continue

            # MediaPipe requires strictly increasing timestamps.
            timestamp_ms = max(timestamp_ms + 1, int(now * 1000))
            image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
            )
            hands = landmarker.detect_for_video(image, timestamp_ms).hand_landmarks

            # Stop or pause may have been pressed during detection.
            if self._stop_requested.is_set() or self.paused:
                continue

            landmarks = hands[0] if hands else None
            if landmarks:
                height, width = frame.shape[:2]
                self.gesture = engine.update(
                    landmarks, width / height, now, self.smoothing
                )
            else:
                engine.hand_lost(now)
                self.gesture = None
            self._show(frame, landmarks)

    def _show(self, frame, landmarks):
        self.preview = (
            _draw_preview(frame, landmarks, self.gesture) if self.show_preview else None
        )


def _create_landmarker():
    try:
        model = MODEL_PATH.read_bytes()
    except OSError as error:
        raise TrackerError(
            f"Can't read the hand model {MODEL_PATH.name}. See the README for "
            "where to download it."
        ) from error
    return vision.HandLandmarker.create_from_options(
        vision.HandLandmarkerOptions(
            # Passed as bytes because MediaPipe mishandles some Windows paths.
            base_options=BaseOptions(model_asset_buffer=model),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=CONFIDENCE,
            min_hand_presence_confidence=CONFIDENCE,
            min_tracking_confidence=CONFIDENCE,
        )
    )


def _open_camera(index):
    backends = [cv2.CAP_ANY]
    if sys.platform == "win32":
        # Some virtual cameras only work through DirectShow.
        backends.append(cv2.CAP_DSHOW)
    for backend in backends:
        camera = cv2.VideoCapture(index, backend)
        if camera.isOpened():
            return camera
        camera.release()
    raise TrackerError(
        f"Can't open camera {index}. Check that it is connected and not used by "
        "another app, or pick a different one."
    )


def _draw_preview(frame, landmarks, gesture):
    height, width = frame.shape[:2]
    size = (PREVIEW_WIDTH, round(PREVIEW_WIDTH * height / width))
    image = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)

    def pixel(x, y):
        return round(x * size[0]), round(y * size[1])

    cv2.rectangle(
        image,
        pixel(ACTIVE_MIN, ACTIVE_MIN),
        pixel(ACTIVE_MAX, ACTIVE_MAX),
        (200, 200, 200),
        1,
    )
    if landmarks:
        color = (170, 170, 170) if gesture is Gesture.NONE else (120, 200, 60)
        points = [pixel(p.x, p.y) for p in landmarks]
        for bone in vision.HandLandmarksConnections.HAND_CONNECTIONS:
            cv2.line(
                image, points[bone.start], points[bone.end], color, 2, cv2.LINE_AA
            )
        for point in points:
            cv2.circle(image, point, 3, (255, 255, 255), -1, cv2.LINE_AA)
    return image
