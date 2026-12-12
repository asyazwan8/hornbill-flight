"""Port of src/pose/GestureMapper.ts: flap, steer, dive and T-pose.

Landmarks are MediaPipe's 33-point pose, the same model the web game runs, so
every threshold below is the web game's value unchanged. Each landmark is an
object with x, y (0..1 image coordinates, y down) and visibility.

The web game's hands-up and pointer gestures only drive the leaderboard, which
this version does not have, so they are left out.
"""
import math
from dataclasses import dataclass

from .mathutil import clamp, damp

NOSE, L_SHOULDER, R_SHOULDER = 0, 11, 12
L_ELBOW, R_ELBOW, L_WRIST, R_WRIST = 13, 14, 15, 16
L_HIP, R_HIP = 23, 24

TPOSE_HOLD = 1.0
TPOSE_Y_TOLERANCE = 0.45
TPOSE_X_REACH = 0.7

FLAP_MIN_TRAVEL = 0.3
FLAP_VEL_EPSILON = 0.35
FLAP_SPEED_WEAK = 1.0
FLAP_SPEED_STRONG = 5.0
FLAP_REFRACTORY = 0.18

DIVE_GAP_FULL = 0.35
DIVE_GAP_NONE = 0.7

STEER_DEADZONE = 0.09
STEER_GAIN = 2.6
STEER_SIGN = -1
STEER_LEAN_WEIGHT = 0.35

MIN_VISIBILITY = 0.5


def _sign(v):
    return (v > 0) - (v < 0)


@dataclass
class GestureState:
    flap: float = 0.0
    steer: float = 0.0
    dive: float = 0.0
    tpose_progress: float = 0.0
    tpose_complete: bool = False
    dive_started: bool = False
    status: str = "no-pose"
    message: str = "Step into view"


class GestureMapper:
    def __init__(self):
        self.smooth_wrist_y = 0.0
        self.prev_wrist_y = 0.0
        self.has_history = False
        self.stroke_direction = "up"
        self.stroke_top = 0.0
        self.stroke_fired = False
        self.since_flap = 99.0
        self.steer = 0.0
        self.tpose_held = 0.0
        self.tpose_was_complete = False
        self.was_diving = False
        self.pending_flap = 0.0

    def reset(self):
        self.tpose_held = 0.0
        self.tpose_was_complete = False
        self.was_diving = False
        self.pending_flap = 0.0
        self.steer = 0.0
        self.has_history = False

    def rearm_tpose(self):
        self.tpose_held = 0.0
        self.tpose_was_complete = False

    def update(self, lm, dt):
        if not lm or len(lm) < 25 or dt <= 0:
            self.tpose_held = 0.0
            self.has_history = False
            self.was_diving = False
            return GestureState()

        ls, rs = lm[L_SHOULDER], lm[R_SHOULDER]
        lw, rw = lm[L_WRIST], lm[R_WRIST]
        nose, lh, rh = lm[NOSE], lm[L_HIP], lm[R_HIP]

        if not (ls.visibility > MIN_VISIBILITY and rs.visibility > MIN_VISIBILITY):
            self.tpose_held = 0.0
            self.has_history = False
            self.was_diving = False
            return GestureState(status="partial", message="Show your shoulders")

        shoulder_width = abs(ls.x - rs.x)
        shoulder_mid_y = (ls.y + rs.y) / 2
        hip_mid_y = (lh.y + rh.y) / 2
        torso = abs(hip_mid_y - shoulder_mid_y)
        unit = max(shoulder_width, torso * 0.6, 0.06)

        wrists_seen = lw.visibility > MIN_VISIBILITY and rw.visibility > MIN_VISIBILITY

        # Steering: shoulder tilt plus head lean.
        shoulder_tilt = (ls.y - rs.y) / unit
        shoulder_mid_x = (ls.x + rs.x) / 2
        head_lean = (nose.x - shoulder_mid_x) / unit
        raw = shoulder_tilt * (1 - STEER_LEAN_WEIGHT) + head_lean * STEER_LEAN_WEIGHT
        magnitude = max(0.0, abs(raw) - STEER_DEADZONE)
        target = clamp(_sign(raw) * magnitude * STEER_GAIN, -1, 1) * STEER_SIGN
        self.steer = damp(self.steer, target, 12, dt)

        # T-pose.
        is_tpose = False
        if wrists_seen:
            arms_level = (abs(lw.y - ls.y) < unit * TPOSE_Y_TOLERANCE
                          and abs(rw.y - rs.y) < unit * TPOSE_Y_TOLERANCE)
            arms_out = (abs(lw.x - ls.x) > unit * TPOSE_X_REACH
                        and abs(rw.x - rs.x) > unit * TPOSE_X_REACH)
            not_crossed = (_sign(lw.x - shoulder_mid_x) == _sign(ls.x - shoulder_mid_x)
                           and _sign(rw.x - shoulder_mid_x) == _sign(rs.x - shoulder_mid_x))
            is_tpose = arms_level and arms_out and not_crossed

        self.tpose_held = self.tpose_held + dt if is_tpose else 0.0
        tpose_progress = clamp(self.tpose_held / TPOSE_HOLD, 0, 1)
        complete = tpose_progress >= 1
        tpose_complete = complete and not self.tpose_was_complete
        self.tpose_was_complete = complete

        # Divebomb: hands brought together.
        dive = 0.0
        if wrists_seen:
            gap = math.hypot(lw.x - rw.x, lw.y - rw.y) / unit
            dive = clamp((DIVE_GAP_NONE - gap) / (DIVE_GAP_NONE - DIVE_GAP_FULL), 0, 1)
        is_diving = dive > 0.5
        dive_started = is_diving and not self.was_diving
        self.was_diving = is_diving

        # Flapping: a peak-and-trough detector on wrist height.
        self.since_flap += dt
        if wrists_seen and not is_diving:
            wrist_y = (lw.y + rw.y) / 2
            if not self.has_history:
                self.smooth_wrist_y = wrist_y
                self.prev_wrist_y = wrist_y
                self.stroke_top = wrist_y
                self.has_history = True
            self.smooth_wrist_y = damp(self.smooth_wrist_y, wrist_y, 26, dt)

            velocity = (self.smooth_wrist_y - self.prev_wrist_y) / dt / unit
            self.prev_wrist_y = self.smooth_wrist_y

            if velocity < -FLAP_VEL_EPSILON:
                if self.stroke_direction != "up":
                    self.stroke_direction = "up"
                    self.stroke_fired = False
                self.stroke_top = min(self.stroke_top, self.smooth_wrist_y)
            elif velocity > FLAP_VEL_EPSILON:
                if self.stroke_direction != "down":
                    self.stroke_direction = "down"
                    self.stroke_top = min(self.stroke_top, self.smooth_wrist_y)
                travel = (self.smooth_wrist_y - self.stroke_top) / unit
                if (not self.stroke_fired and travel > FLAP_MIN_TRAVEL
                        and self.since_flap > FLAP_REFRACTORY):
                    t = clamp((velocity - FLAP_SPEED_WEAK) / (FLAP_SPEED_STRONG - FLAP_SPEED_WEAK), 0, 1)
                    self.pending_flap = 0.55 + t * 0.45
                    self.stroke_fired = True
                    self.since_flap = 0.0
                    self.stroke_top = self.smooth_wrist_y
        else:
            self.has_history = False

        flap = self.pending_flap
        self.pending_flap = 0.0

        status, message = "tracking", "Flap to fly"
        if is_tpose:
            status, message = "tpose", ("Go!" if complete else "Hold it...")
        elif is_diving:
            status, message = "dive", "Divebomb!"
        elif not wrists_seen:
            status, message = "partial", "Show both hands"

        return GestureState(flap, self.steer, dive, tpose_progress, tpose_complete,
                            dive_started, status, message)
