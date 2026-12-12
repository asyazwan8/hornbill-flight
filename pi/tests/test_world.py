"""Tree collision: the grid and wrapping must agree with a brute-force sweep
over the trees wrapped the way World.ts wraps them."""
import random

from hornbill.mathutil import Vec3
from hornbill.world import SPAN, TREE_COUNT, Forest, make_rng

FOREST = Forest()


def brute(p, r):
    f = FOREST
    for i in range(TREE_COUNT):
        # World.layoutTrees: move each tree by whole tiles to sit near the bird.
        x = f.x[i] + round((p.x - f.x[i]) / SPAN) * SPAN
        z = f.z[i] + round((p.z - f.z[i]) / SPAN) * SPAN
        apex = f.apex[i]
        if p.y > apex + r:
            continue
        d2 = (p.x - x) ** 2 + (p.z - z) ** 2
        if d2 > (f.radius[i] + r) ** 2:
            continue
        base = f.crown_base[i]
        frac = 1 if p.y <= base else (apex - p.y) / (apex - base)
        rr = f.radius[i] * max(0, frac) + r
        if d2 < rr * rr:
            return True
    return False


def test_rng_matches_world_ts():
    # First outputs of World.ts makeRng(1337), computed with the same LCG.
    rng = make_rng(1337)
    s = 1337
    for _ in range(5):
        s = (s * 1664525 + 1013904223) % 2**32
        assert rng() == s / 2**32


def test_grid_matches_brute_force():
    rnd = random.Random(5)
    hits = 0
    for _ in range(20000):
        p = Vec3(rnd.uniform(-5000, 5000), rnd.uniform(0, 30), rnd.uniform(-5000, 5000))
        a = FOREST.hits_tree(p, 3.4)
        assert a == brute(p, 3.4), p
        hits += a
    assert hits > 100  # the sample actually exercised collisions


def test_above_canopy_is_clear():
    assert not FOREST.hits_tree(Vec3(0, 40, 0), 3.4)
