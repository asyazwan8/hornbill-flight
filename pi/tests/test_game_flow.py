"""The /demo flow: title -> T-pose -> run -> result -> title or fly again."""
import random

from hornbill.game import BONUS_SECONDS, RESTART_ARM_DELAY, RESULT_IDLE_SECONDS, Game


class FakeInput:
    def __init__(self):
        self.start = False
        self.flap = 0.0

    def sample(self):
        f, self.flap = self.flap, 0.0
        return f, 0.0, 0.0

    def start_requested(self):
        r, self.start = self.start, False
        return r


def test_full_cycle():
    g, inp = Game(random.Random(1)), FakeInput()
    g.tick(1 / 30, inp)
    assert g.phase == "title"
    inp.start = True
    g.tick(1 / 30, inp)
    assert g.phase == "playing" and g.time_left == 60

    # Without flapping the bird sinks into the canopy and crashes.
    for _ in range(30 * 30):
        g.tick(1 / 30, inp)
        if g.phase != "playing":
            break
    assert g.phase == "gameover" and g.crashed

    # A start during the pause is held, then launches once it expires.
    inp.start = True
    g.tick(1 / 30, inp)
    assert g.phase == "gameover"
    for _ in range(int(RESTART_ARM_DELAY * 30) + 2):
        g.tick(1 / 30, inp)
    assert g.phase == "playing"


def test_result_returns_to_title():
    g, inp = Game(random.Random(1)), FakeInput()
    g.start_run()
    g.time_left = 0.01
    g.flight.position.y = 100
    g.tick(1 / 30, inp)
    assert g.phase == "gameover" and not g.crashed
    for _ in range(int(RESULT_IDLE_SECONDS * 30) + 2):
        g.tick(1 / 30, inp)
    assert g.phase == "title"


def test_three_stars_buy_ten_seconds():
    g, inp = Game(random.Random(1)), FakeInput()
    g.start_run()
    g.flight.position.y = 100
    before = g.time_left
    for i in range(3):
        s = g.stars.positions[i]
        g.flight.position.set(s.x, s.y, s.z)
        g.tick(0.001, inp)
    assert g.score == 3
    assert abs(g.time_left - (before + BONUS_SECONDS - 0.003)) < 1e-6
