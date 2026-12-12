"""Ports of the checks in src/starTest.ts."""
import math
import random

from hornbill.flight import Flight, GROUND_Y, START_ALTITUDE
from hornbill.game import ROUND_SECONDS
from hornbill.mathutil import Vec3, clamp
from hornbill.stars import Stars


def new_stars(seed=1):
    s = Stars(random.Random(seed), clock=lambda: 0.0)
    s.reset(Vec3(0, START_ALTITUDE, 0), 0)
    return s


def off(p, dx):
    return Vec3(p.x + dx, p.y, p.z)


def test_collect_and_miss():
    s = new_stars()
    assert s.update(1 / 60, s.positions[0].copy(), 0) == 1
    s = new_stars()
    assert s.update(1 / 60, off(s.positions[0], 20), 0) == 0


def test_collected_star_respawns_ahead():
    s = new_stars()
    before = s.positions[0].copy()
    s.update(1 / 60, before.copy(), 0)
    after = s.positions[0]
    assert after.z > before.z or after.dist(before) > 50


def test_magnet():
    s = new_stars()
    bird = off(s.positions[0], 14)
    before = s.positions[0].dist(bird)
    for _ in range(30):
        s.update(1 / 60, bird, 0)
    after = s.positions[0].dist(bird)
    assert 0 < after < before - 1

    s = new_stars()
    bird = off(s.positions[0], 12)
    for _ in range(120):
        s.update(1 / 60, bird, 0)
    assert s.positions[0].dist(bird) > 100  # pulled in, collected, respawned

    s = new_stars()
    bird = off(s.positions[0], 30)
    before = s.positions[0].dist(bird)
    for _ in range(60):
        s.update(1 / 60, bird, 0)
    assert abs(s.positions[0].dist(bird) - before) < 1


def test_magnet_is_frame_rate_independent():
    slow, fast = new_stars(), new_stars()
    fast.positions[0].set_from(slow.positions[0])
    bird = off(slow.positions[0], 14)
    for _ in range(12):
        slow.update(1 / 30, bird, 0)
    for _ in range(48):
        fast.update(1 / 120, bird, 0)
    a, b = slow.positions[0].dist(bird), fast.positions[0].dist(bird)
    assert a < 18 and b < 18 and abs(a - b) < 0.5


def test_spawn_band_and_recycling():
    s = Stars(random.Random(2), clock=lambda: 0.0)
    s.reset(Vec3(0, 125, 0), 0)
    assert max(abs(p.y - 125) for p in s.positions) < 120
    s = new_stars()
    far = Vec3(0, START_ALTITUDE, 1200)
    s.update(1 / 60, far, 0)
    assert not [p for p in s.positions if p.z < far.z - 95]


def test_an_aiming_player_can_score():
    stars = Stars(random.Random(3), clock=lambda: 0.0)
    f = Flight()
    stars.reset(f.position, f.heading)
    DT = 1 / 60
    score, since_flap, target, age = 0, 0.0, 0, 0.0
    for _ in range(int(ROUND_SECONDS / DT)):
        age += DT
        pos = stars.positions
        if age > 6 or pos[target].dist(f.position) > 420:
            best = math.inf
            fx, fz = math.sin(f.heading), math.cos(f.heading)
            for i, p in enumerate(pos):
                dx, dy, dz = p.x - f.position.x, p.y - f.position.y, p.z - f.position.z
                if dx * fx + dz * fz < 20:
                    continue
                cost = math.sqrt(dx * dx + dy * dy + dz * dz) + abs(dy) * 1.5
                if cost < best:
                    best, target = cost, i
            age = 0
        t = pos[target]
        diff = math.atan2(t.x - f.position.x, t.z - f.position.z) - f.heading
        while diff > math.pi:
            diff -= 2 * math.pi
        while diff < -math.pi:
            diff += 2 * math.pi
        steer = clamp(-diff * 2, -1, 1)
        since_flap += DT
        wants = t.y > f.position.y - 4 or f.position.y < 45
        flap = 0.9 if wants and since_flap > 0.25 and f.vy < 8 else 0
        if flap:
            since_flap = 0
        f.update(DT, flap, steer, 0)
        got = stars.update(DT, f.position, f.heading)
        if got:
            score += got
            age = 99
    assert score >= 8, score


def run_flight(dive, seconds):
    f = Flight()
    for _ in range(int(seconds * 60)):
        f.update(1 / 60, 0, 0, dive)
    return START_ALTITUDE - f.position.y, f.position.z


def test_divebomb_physics_and_floor():
    glide, dive = run_flight(0, 1.5), run_flight(1, 1.5)
    assert dive[0] > glide[0] * 1.8 and dive[1] > glide[1] * 1.2
    f = Flight()
    lowest = math.inf
    for _ in range(20 * 60):
        f.update(1 / 60, 0, 0, 1)
        lowest = min(lowest, f.position.y)
    assert GROUND_Y - 0.001 <= lowest < GROUND_Y + 1


def test_reticle_prediction_matches_real_flight():
    f = Flight()
    for _ in range(30):
        f.update(1 / 60, 0, 0.7, 0)
    predicted = f.predict_path(1.6, 16)[-1].copy()
    steer = f.steer
    for _ in range(16):
        f.update(1.6 / 16, 0, steer, 0)
    assert predicted.dist(f.position) < 0.5
