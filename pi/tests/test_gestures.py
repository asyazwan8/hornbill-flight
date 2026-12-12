"""Ports of the checks in src/gestureTest.ts, same synthetic bodies."""
import math
from types import SimpleNamespace as P

from hornbill.gestures import GestureMapper, L_HIP, L_SHOULDER, L_WRIST, NOSE, R_HIP, R_SHOULDER, R_WRIST, L_ELBOW, R_ELBOW

FPS = 30
DT = 1 / FPS


def body(tilt=0.0, wrist_y=0.4, reach=0.18, nose_x=0.5, together=False):
    lm = [P(x=0.5, y=0.5, visibility=1.0) for _ in range(33)]
    lm[NOSE] = P(x=nose_x, y=0.28, visibility=1)
    lm[L_SHOULDER] = P(x=0.6, y=0.4 + tilt, visibility=1)
    lm[R_SHOULDER] = P(x=0.4, y=0.4 - tilt, visibility=1)
    lm[L_ELBOW] = P(x=0.6 + reach / 2, y=0.45, visibility=1)
    lm[R_ELBOW] = P(x=0.4 - reach / 2, y=0.45, visibility=1)
    lm[L_WRIST] = P(x=0.6 + reach, y=wrist_y + tilt, visibility=1)
    lm[R_WRIST] = P(x=0.4 - reach, y=wrist_y - tilt, visibility=1)
    lm[L_HIP] = P(x=0.57, y=0.7, visibility=1)
    lm[R_HIP] = P(x=0.43, y=0.7, visibility=1)
    if together:
        lm[L_WRIST] = P(x=0.515, y=wrist_y, visibility=1)
        lm[R_WRIST] = P(x=0.485, y=wrist_y, visibility=1)
    return lm


def test_tpose_completes_once_after_one_second():
    m = GestureMapper()
    done = []
    for i in range(FPS * 2):
        if m.update(body(wrist_y=0.4, reach=0.2), DT).tpose_complete:
            done.append(i + 1)
    assert len(done) == 1 and abs(done[0] / FPS - 1.0) < 0.15


def test_held_tpose_counts_again_only_when_rearmed():
    m = GestureMapper()
    pose = body(wrist_y=0.4, reach=0.2)
    assert any(m.update(pose, DT).tpose_complete for _ in range(FPS * 2))
    assert not any(m.update(pose, DT).tpose_complete for _ in range(FPS * 2))
    m.rearm_tpose()
    assert sum(m.update(pose, DT).tpose_complete for _ in range(FPS * 2)) == 1


def test_arms_down_is_not_a_tpose():
    m = GestureMapper()
    assert not any(m.update(body(wrist_y=0.68, reach=0.05), DT).tpose_complete for _ in range(FPS * 3))


def flaps_for(transform=lambda lm: lm, fps=FPS, seconds=3, hz=1.5):
    m = GestureMapper()
    dt = 1 / fps
    n = 0
    for i in range(int(fps * seconds)):
        wy = 0.4 + math.sin(i * dt * math.pi * 2 * hz) * 0.12
        if m.update(transform(body(wrist_y=wy, reach=0.2)), dt).flap > 0:
            n += 1
    return n


def test_flapping_fires_once_per_stroke():
    assert abs(flaps_for() - 4.5) <= 1


def test_flapping_still_reads_at_pi3_pose_rates():
    # The Pi 3 may only analyse 6-10 frames a second; the detector is
    # time-based, so the same strokes must still count.
    assert abs(flaps_for(fps=8) - 4.5) <= 1.5
    assert abs(flaps_for(fps=6) - 4.5) <= 1.5


def test_standing_still_does_not_flap():
    m = GestureMapper()
    assert not any(m.update(body(wrist_y=0.55), DT).flap > 0 for _ in range(FPS * 3))


def settle_steer(tilt, nose_x):
    m = GestureMapper()
    s = 0
    for _ in range(FPS * 2):
        s = m.update(body(tilt=tilt, nose_x=nose_x), DT).steer
    return s


def test_steering_signs():
    assert settle_steer(0.04, 0.56) < -0.2   # lean left -> steer left
    assert settle_steer(-0.04, 0.44) > 0.2   # lean right -> steer right
    assert abs(settle_steer(0, 0.5)) < 0.02


def settle(**kw):
    m = GestureMapper()
    last = None
    for _ in range(FPS + 1):
        last = m.update(body(**kw), DT)
    return last


def test_dive():
    assert settle(together=True, wrist_y=0.45).dive > 0.9
    assert settle(wrist_y=0.45, reach=0.2).dive == 0
    assert settle(wrist_y=0.4, reach=0.2).dive == 0  # a T-pose is never a dive
    assert settle(together=True, wrist_y=0.45).status == "dive"


def test_diving_suppresses_flaps_and_starts_once():
    m = GestureMapper()
    flaps = starts = 0
    for i in range(FPS * 3):
        wy = 0.45 + math.sin(i * DT * math.pi * 2 * 1.5) * 0.12
        g = m.update(body(together=True, wrist_y=wy), DT)
        flaps += g.flap > 0
        starts += g.dive_started
    assert flaps == 0 and starts == 1


def test_no_pose_is_neutral():
    g = GestureMapper().update(None, DT)
    assert g.flap == 0 and g.steer == 0 and g.dive == 0 and not g.tpose_complete


def test_small_distant_figure_still_flaps():
    def shrink(lm):
        return [P(x=0.5 + (p.x - 0.5) * 0.4, y=0.5 + (p.y - 0.5) * 0.4, visibility=p.visibility) for p in lm]
    assert abs(flaps_for(shrink) - 4.5) <= 1.5
