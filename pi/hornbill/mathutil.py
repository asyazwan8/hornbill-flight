"""The helpers from src/game/types.ts, plus a minimal 3-vector."""
import math


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def damp(a, b, rate, dt):
    """Frame-rate independent smoothing, exactly as types.ts damp()."""
    return lerp(a, b, 1 - math.exp(-rate * dt))


class Vec3:
    __slots__ = ("x", "y", "z")

    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z

    def copy(self):
        return Vec3(self.x, self.y, self.z)

    def set(self, x, y, z):
        self.x, self.y, self.z = x, y, z
        return self

    def set_from(self, o):
        self.x, self.y, self.z = o.x, o.y, o.z
        return self

    def dist2(self, o):
        dx, dy, dz = self.x - o.x, self.y - o.y, self.z - o.z
        return dx * dx + dy * dy + dz * dz

    def dist(self, o):
        return math.sqrt(self.dist2(o))

    def __repr__(self):
        return f"Vec3({self.x:.2f}, {self.y:.2f}, {self.z:.2f})"
