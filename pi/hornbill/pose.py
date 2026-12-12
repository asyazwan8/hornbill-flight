"""Webcam + MediaPipe pose on a background thread.

This is PoseTracker.ts and PoseInput.ts in one. MediaPipe's Python package runs
the same pose_landmarker_lite model as the web game, on the CPU, so no GPU or
browser is involved. Both OpenCV and MediaPipe release the GIL while they
work, so the render loop keeps running while a frame is being analysed.

Flaps and completed T-poses are latched until the game reads them, so a
gesture that lands between two game frames is never missed or counted twice.
"""
import os
import threading
import time

from .gestures import GestureMapper

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "models", "pose_landmarker_lite.task")


class PoseInput:
    def __init__(self, camera=0, width=320, height=240, model_path=MODEL_PATH, source=None):
        """`source` overrides the camera: anything with read() -> (ok, bgr_frame),
        such as cv2.VideoCapture on a file. Used for testing."""
        self.camera, self.width, self.height = camera, width, height
        self.model_path = os.path.abspath(model_path)
        self.source = source
        self.mapper = GestureMapper()
        self.lock = threading.Lock()
        self._flap = 0.0
        self._steer = 0.0
        self._dive = 0.0
        self._start = False
        self.status = "no-pose"
        self.message = "Starting camera..."
        self.tpose_progress = 0.0
        self.landmarks = None  # last pose, as a list of (x, y, visibility)
        self.fps = 0.0
        self.error = None
        self._running = False
        self._thread = None

    # --- InputSource, called from the game thread ---

    def sample(self):
        with self.lock:
            flap, self._flap = self._flap, 0.0
            return flap, self._steer, self._dive

    def start_requested(self):
        with self.lock:
            r, self._start = self._start, False
            return r

    def rearm_tpose(self):
        with self.lock:
            self.mapper.rearm_tpose()

    def reset(self):
        with self.lock:
            self.mapper.reset()
            self._flap = 0.0
            self._start = False

    # --- the worker ---

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, name="pose", daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)

    def _open_camera(self):
        import cv2

        if self.source is not None:
            return self.source
        cap = cv2.VideoCapture(self.camera, cv2.CAP_V4L2) if os.name == "posix" else cv2.VideoCapture(self.camera)
        # MJPG keeps USB bandwidth and decode cost down on Logitech UVC cameras.
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, 30)
        # Always analyse the newest frame, never a queued stale one.
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            raise RuntimeError(f"Could not open camera {self.camera}")
        return cap

    def _make_landmarker(self):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        if not os.path.exists(self.model_path):
            raise RuntimeError(f"Pose model missing: {self.model_path}. Run install.sh.")
        options = vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=self.model_path),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        return mp, vision.PoseLandmarker.create_from_options(options)

    def _run(self):
        try:
            import cv2

            mp, landmarker = self._make_landmarker()
            cap = self._open_camera()
        except Exception as e:  # surfaced on screen; keyboard still works
            self.error = str(e)
            self.message = "Camera unavailable"
            return

        self.message = "Step into view"
        t0 = time.monotonic()
        last = t0
        frames, fps_since = 0, t0
        last_ts = -1
        while self._running:
            ok, frame = cap.read()
            if not ok:
                if self.source is not None:
                    break
                time.sleep(0.05)
                continue
            if frame.shape[1] > self.width * 1.5:
                frame = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            now = time.monotonic()
            ts = int((now - t0) * 1000)
            if ts <= last_ts:
                ts = last_ts + 1
            last_ts = ts
            result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
            lm = result.pose_landmarks[0] if result.pose_landmarks else None

            dt = min(now - last, 0.1)
            last = now
            with self.lock:
                g = self.mapper.update(lm, dt)
                if g.flap > 0:
                    self._flap = max(self._flap, g.flap)
                if g.tpose_complete:
                    self._start = True
                self._steer = g.steer
                self._dive = g.dive
                self.status = g.status
                self.message = g.message
                self.tpose_progress = g.tpose_progress
                self.landmarks = [(p.x, p.y, p.visibility) for p in lm] if lm else None

            frames += 1
            if now - fps_since >= 1.0:
                self.fps = frames / (now - fps_since)
                frames, fps_since = 0, now
        landmarker.close()


class NoInput:
    """Stands in for the camera with --no-camera."""
    status = "off"
    message = "Camera off: keyboard only"
    tpose_progress = 0.0
    landmarks = None
    fps = 0.0
    error = None

    def sample(self):
        return 0.0, 0.0, 0.0

    def start_requested(self):
        return False

    def rearm_tpose(self):
        pass

    def reset(self):
        pass

    def start(self):
        pass

    def stop(self):
        pass


class CombinedInput:
    """Pose and keyboard together, merged as main.ts CombinedInput does."""

    def __init__(self, pose, keyboard):
        self.pose, self.keyboard = pose, keyboard
        self._kb = (0.0, 0.0, 0.0)

    def poll_keyboard(self):
        self._kb = self.keyboard.poll()

    def sample(self):
        pf, ps, pd = self.pose.sample()
        kf, ks, kd = self._kb
        return max(pf, kf), (ks if abs(ks) > abs(ps) else ps), max(pd, kd)

    def start_requested(self):
        a = self.pose.start_requested()
        b = self.keyboard.start_requested()
        return a or b
