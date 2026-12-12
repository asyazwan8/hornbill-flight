"""Port of src/game/Stars.ts: the same pool, radii, magnet and spawn rules."""
import math
import random
import time

from .mathutil import Vec3, clamp

STAR_COUNT = 16
COLLECT_RADIUS = 8.0
MAGNET_RADIUS = 18.0
MAGNET_RATE = 1.2
SPAWN_AHEAD_MIN = 110
SPAWN_AHEAD_MAX = 320
SPAWN_SIDE = 120
SPAWN_BELOW = 30
SPAWN_ABOVE = 30
SPAWN_Y_MIN = 38
SPAWN_Y_MAX = 125
RECYCLE_BEHIND = 90

BURST_COUNT = 6


class Stars:
    def __init__(self, rng=None, clock=time.perf_counter):
        self.rng = rng or random.Random()
        self.clock = clock
        self.positions = [Vec3() for _ in range(STAR_COUNT)]
        self.spin = [self.rng.random() * math.pi * 2 for _ in range(STAR_COUNT)]
        # Purely visual: the collect effect, [x, y, z, life].
        self.bursts = [[0.0, 0.0, 0.0, 0.0] for _ in range(BURST_COUNT)]

    def reset(self, bird, heading):
        for i, p in enumerate(self.positions):
            self._place_ahead(p, bird, heading, i / STAR_COUNT)
        for b in self.bursts:
            b[3] = 0.0

    def _place_ahead(self, star, bird, heading, bias=None):
        if bias is None:
            bias = self.rng.random()
        fx, fz = math.sin(heading), math.cos(heading)
        rx, rz = fz, -fx
        ahead = SPAWN_AHEAD_MIN + bias * (SPAWN_AHEAD_MAX - SPAWN_AHEAD_MIN)
        side = (self.rng.random() - 0.5) * 2 * SPAWN_SIDE
        y = clamp(bird.y - SPAWN_BELOW + self.rng.random() * (SPAWN_BELOW + SPAWN_ABOVE),
                  SPAWN_Y_MIN, SPAWN_Y_MAX)
        star.set(bird.x + fx * ahead + rx * side, y, bird.z + fz * ahead + rz * side)

    def _spawn_burst(self, at):
        burst = next((b for b in self.bursts if b[3] <= 0), self.bursts[0])
        burst[0], burst[1], burst[2], burst[3] = at.x, at.y, at.z, 1.0

    def update(self, dt, bird, heading):
        """Advance the stars; returns how many were collected this frame."""
        collected = 0
        fx, fz = math.sin(heading), math.cos(heading)
        t = self.clock()
        for i, star in enumerate(self.positions):
            star.y += math.sin(t * 1.5 + i * 2.1) * dt * 2.2

            dx, dy, dz = star.x - bird.x, star.y - bird.y, star.z - bird.z
            distance = math.sqrt(dx * dx + dy * dy + dz * dz)

            if COLLECT_RADIUS < distance < MAGNET_RADIUS:
                strength = 1 - (distance - COLLECT_RADIUS) / (MAGNET_RADIUS - COLLECT_RADIUS)
                k = 1 - math.exp(-MAGNET_RATE * strength * dt)
                star.x += (bird.x - star.x) * k
                star.y += (bird.y - star.y) * k
                star.z += (bird.z - star.z) * k
                dx, dy, dz = star.x - bird.x, star.y - bird.y, star.z - bird.z
                distance = math.sqrt(dx * dx + dy * dy + dz * dz)

            if distance < COLLECT_RADIUS:
                collected += 1
                self._spawn_burst(star)
                self._place_ahead(star, bird, heading)
                continue

            along = dx * fx + dz * fz
            if (along < -RECYCLE_BEHIND or distance > SPAWN_AHEAD_MAX + 220
                    or abs(star.y - bird.y) > 90):
                self._place_ahead(star, bird, heading)

        for b in self.bursts:
            if b[3] > 0:
                b[3] = max(0.0, b[3] - dt * 1.8)
        return collected

    def spin_at(self, i, t):
        return self.spin[i] + t * 1.2
