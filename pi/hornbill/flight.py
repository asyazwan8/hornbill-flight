"""Port of src/game/Flight.ts. Every constant and step is unchanged."""
import math

from .mathutil import Vec3, clamp, damp, lerp

FORWARD_SPEED = 32
GRAVITY = 11
FLAP_IMPULSE = 10
VY_MAX = 15
VY_MIN = -18
AIR_DRAG = 0.9

DIVE_ACCEL = 46
DIVE_SPEED_BONUS = 0.7
DIVE_VY_MIN = -44

TURN_RATE = 1.5
DIVE_TURN_SCALE = 0.55
MAX_BANK = 0.62
MAX_PITCH = 0.42
MAX_PITCH_DIVE = 0.95

START_ALTITUDE = 55
GROUND_Y = 5
MAX_ALTITUDE = 135

GLIDE_AFTER = 0.55


class Flight:
    """Arcade flight: constant forward speed, gravity you beat by flapping,
    steering that banks into the turn."""

    def __init__(self):
        self.position = Vec3(0, START_ALTITUDE, 0)
        self.reset()

    def reset(self):
        self.position.set(0, START_ALTITUDE, 0)
        self.heading = 0.0
        self.vy = 0.0
        self.bank = 0.0
        self.pitch = 0.0
        self.steer = 0.0
        self.dive = 0.0
        self.since_flap = 99.0

    @property
    def gliding(self):
        return self.since_flap > GLIDE_AFTER

    @property
    def is_diving(self):
        return self.dive > 0.35

    def update(self, dt, flap, steer, dive):
        """Advance one step. Returns the flap strength applied this frame."""
        self.since_flap += dt
        self.dive = damp(self.dive, clamp(dive, 0, 1), 9, dt)

        flapped = 0.0
        if flap > 0 and self.dive < 0.5:
            self.vy += FLAP_IMPULSE * flap
            self.since_flap = 0.0
            flapped = flap

        self.vy -= (GRAVITY + DIVE_ACCEL * self.dive) * dt
        self.vy -= self.vy * AIR_DRAG * dt
        self.vy = clamp(self.vy, lerp(VY_MIN, DIVE_VY_MIN, self.dive), VY_MAX)

        self.steer = damp(self.steer, clamp(steer, -1, 1), 7, dt)
        self.heading -= self.steer * TURN_RATE * (1 - self.dive * (1 - DIVE_TURN_SCALE)) * dt

        p = self.position
        p.y += self.vy * dt
        speed = FORWARD_SPEED * (1 + DIVE_SPEED_BONUS * self.dive) * dt
        p.x += math.sin(self.heading) * speed
        p.z += math.cos(self.heading) * speed

        if p.y < GROUND_Y:
            p.y = GROUND_Y
            self.vy = max(self.vy, 0.0)
        if p.y > MAX_ALTITUDE:
            self.vy -= (p.y - MAX_ALTITUDE) * 4 * dt

        self.bank = self.steer * MAX_BANK
        pitch_range = lerp(MAX_PITCH, MAX_PITCH_DIVE, self.dive)
        self.pitch = clamp(self.vy / VY_MAX, -1, 1) * pitch_range
        return flapped

    def predict_path(self, seconds, samples, into=None):
        """Where the bird will be holding this course without flapping. Runs the
        real update() on a ghost copy, as Flight.predictPath does."""
        g = _GHOST
        g.position.set_from(self.position)
        g.vy = self.vy
        g.heading = self.heading
        g.steer = self.steer
        g.dive = self.dive
        g.since_flap = 99.0
        if into is None:
            into = []
        dt = seconds / samples
        for i in range(samples):
            g.update(dt, 0, self.steer, self.dive)
            if i < len(into):
                into[i].set_from(g.position)
            else:
                into.append(g.position.copy())
        del into[samples:]
        return into


_GHOST = Flight()
