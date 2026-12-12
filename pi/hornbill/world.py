"""Port of the forest in src/game/World.ts.

The web game keeps each of its 900 trees within one tile (+-620) of the bird by
wrapping it, which makes the forest periodic with a 1240 period. So the trees
are generated once, exactly as World.ts generates them (same seeded RNG, same
scales), and the bird's position is wrapped into that one tile to test against
them. A grid over the tile means each test looks at a handful of trees, not 900.
"""
import math

TILE = 620
SPAN = TILE * 2
TREE_COUNT = 900
CROWN_RADIUS = 5.2
CROWN_BASE_Y = 8
CROWN_APEX_Y = 24
TREE_BASE_OFFSET = -2

CELL = 40
CELLS = int(math.ceil(SPAN / CELL))


def make_rng(seed):
    """The LCG from World.ts makeRng, bit for bit."""
    s = seed & 0xFFFFFFFF

    def rng():
        nonlocal s
        s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
        return s / 0x100000000

    return rng


class Forest:
    def __init__(self):
        rng = make_rng(1337)
        self.x, self.z = [], []
        self.apex, self.crown_base, self.radius = [], [], []
        self.scale, self.y_scale, self.color = [], [], []
        for i in range(TREE_COUNT):
            x = (rng() - 0.5) * TILE * 2
            z = (rng() - 0.5) * TILE * 2
            s = 0.6 + rng() * 0.55
            h = 0.26 + rng() * 0.08
            sat = 0.38 + rng() * 0.22
            light = 0.32 + rng() * 0.16
            y_scale = s * (0.85 + (i % 7) * 0.05)
            self.x.append(x)
            self.z.append(z)
            self.scale.append(s)
            self.y_scale.append(y_scale)
            self.apex.append(TREE_BASE_OFFSET + CROWN_APEX_Y * y_scale)
            self.crown_base.append(TREE_BASE_OFFSET + CROWN_BASE_Y * y_scale)
            self.radius.append(CROWN_RADIUS * s)
            self.color.append(hsl_to_rgb(h, sat, light))

        # Each tree is filed under every cell its crown (plus a body margin)
        # can reach, in tile-local coordinates with wrap-around.
        self.grid = [[] for _ in range(CELLS * CELLS)]
        reach = CROWN_RADIUS * 1.15 + 6
        for i in range(TREE_COUNT):
            for cx in _cells_covering(self.x[i], reach):
                for cz in _cells_covering(self.z[i], reach):
                    self.grid[cz * CELLS + cx].append(i)

        self.tallest = max(self.apex)

    @staticmethod
    def wrap(v):
        """Map a world coordinate into the tile [-TILE, TILE)."""
        return (v + TILE) % SPAN - TILE

    def hits_tree(self, p, body_radius):
        """World.hitsTree: trees are cones, not cylinders."""
        if p.y > self.tallest + body_radius:
            return False
        lx, lz = self.wrap(p.x), self.wrap(p.z)
        cx = int((lx + TILE) // CELL) % CELLS
        cz = int((lz + TILE) // CELL) % CELLS
        for i in self.grid[cz * CELLS + cx]:
            apex = self.apex[i]
            if p.y > apex + body_radius:
                continue
            dx = _wrapped_delta(lx - self.x[i])
            dz = _wrapped_delta(lz - self.z[i])
            d2 = dx * dx + dz * dz
            widest = self.radius[i] + body_radius
            if d2 > widest * widest:
                continue
            base = self.crown_base[i]
            frac = 1.0 if p.y <= base else (apex - p.y) / (apex - base)
            r = self.radius[i] * max(0.0, frac) + body_radius
            if d2 < r * r:
                return True
        return False


def _wrapped_delta(d):
    if d > TILE:
        d -= SPAN
    elif d < -TILE:
        d += SPAN
    return d


def _cells_covering(v, reach):
    lo = int(math.floor((v - reach + TILE) / CELL))
    hi = int(math.floor((v + reach + TILE) / CELL))
    return {c % CELLS for c in range(lo, hi + 1)}


def hsl_to_rgb(h, s, l):
    """Three.js Color.setHSL, returned as 0..1 floats (sRGB as authored)."""
    def hue(p, q, t):
        if t < 0:
            t += 1
        if t > 1:
            t -= 1
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * 6 * (2 / 3 - t)
        return p

    if s == 0:
        return (l, l, l)
    q = l * (1 + s) if l <= 0.5 else l + s - l * s
    p = 2 * l - q
    return (hue(p, q, h + 1 / 3), hue(p, q, h), hue(p, q, h - 1 / 3))
