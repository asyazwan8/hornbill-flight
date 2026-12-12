"""Port of the rules in src/game/Game.ts, with no rendering in it.

Phases follow the web game's /demo: the title waits for a T-pose (or Enter),
a run lasts 60 seconds plus 10 for every 3 stars, and the result screen goes
back to the title after 10 seconds unless someone flies again.
"""
import math
import random

from .flight import Flight, GROUND_Y, MAX_ALTITUDE
from .mathutil import clamp
from .stars import Stars
from .world import Forest

ROUND_SECONDS = 60
STREAK_WINDOW = 2.5
STARS_PER_BONUS = 3
BONUS_SECONDS = 10
BIRD_RADIUS = 3.4
AIM_SECONDS = 1.6
AIM_SAMPLES = 16
RESTART_ARM_DELAY = 2.5
STAR_LOCK_RADIUS = 10
RESULT_IDLE_SECONDS = 10  # the demo's result screen returns to the title


class Game:
    def __init__(self, rng=None, forest=None):
        self.rng = rng or random.Random()
        self.flight = Flight()
        self.stars = Stars(self.rng)
        self.forest = forest or Forest()
        self.phase = "title"  # title | playing | gameover
        self.score = 0
        self.time_left = float(ROUND_SECONDS)
        self.run_seconds = 0.0
        self.streak = 0
        self.since_collect = 99.0
        self.best_combo = 1
        self.toward_bonus = 0
        self.crashed = False
        self.since_game_over = 0.0
        self.idle_timer = 0.0
        self.aim_path = []
        self.aim_locked = False
        self.last_flap = 0.0
        # Things the HUD shows briefly: list of (kind, value), drained by the HUD.
        self.events = []
        self.stars.reset(self.flight.position, self.flight.heading)

    @property
    def altitude_fraction(self):
        return clamp((self.flight.position.y - GROUND_Y) / (MAX_ALTITUDE - GROUND_Y), 0, 1)

    def start_run(self):
        self.score = 0
        self.time_left = float(ROUND_SECONDS)
        self.run_seconds = 0.0
        self.streak = 0
        self.since_collect = 99.0
        self.best_combo = 1
        self.toward_bonus = 0
        self.crashed = False
        self.flight.reset()
        self.stars.reset(self.flight.position, self.flight.heading)
        self.events.append(("start", 0))
        self.phase = "playing"

    def _end_run(self, crashed, inputs):
        self.crashed = crashed
        self.since_game_over = 0.0
        # Drain anything latched mid-run: arms go wide often enough in flight
        # that a T-pose can complete in the air, and that must not restart.
        inputs.start_requested()
        if crashed:
            self.events.append(("crash", 0))
        self.phase = "gameover"

    def _idle_flap(self, dt):
        self.idle_timer += dt
        if self.idle_timer > 0.85:
            self.idle_timer = 0.0
            return 0.75
        return 0.0

    def tick(self, elapsed, inputs):
        """Advance one frame. `elapsed` is wall-clock seconds since the last one.

        `inputs` has sample() -> (flap, steer, dive) and start_requested().
        """
        # Cap the simulation step so a slow frame cannot teleport the bird
        # through a star; the clock uses the uncapped delta, as in Game.ts.
        dt = min(elapsed, 0.05)
        self.last_flap = 0.0

        if self.phase in ("title", "gameover"):
            self.flight.update(dt, self._idle_flap(dt), 0.32, 0)
            if self.phase == "gameover":
                self.since_game_over += elapsed
            armed = self.phase == "title" or self.since_game_over >= RESTART_ARM_DELAY
            if armed and inputs.start_requested():
                self.start_run()
            elif self.phase == "gameover" and self.since_game_over >= RESULT_IDLE_SECONDS:
                self.phase = "title"
            self.stars.update(dt, self.flight.position, self.flight.heading)
            return

        flap, steer, dive = inputs.sample()
        flapped = self.flight.update(dt, flap, steer, dive)
        self.last_flap = flapped

        self.since_collect += dt
        got = self.stars.update(dt, self.flight.position, self.flight.heading)
        if got > 0:
            self.score += got
            self.streak = self.streak + got if self.since_collect < STREAK_WINDOW else got - 1
            self.since_collect = 0.0
            self.events.append(("collect", self.streak))
            self.best_combo = max(self.best_combo, self.streak + 1)
            self.toward_bonus += got
            while self.toward_bonus >= STARS_PER_BONUS:
                self.toward_bonus -= STARS_PER_BONUS
                self.time_left += BONUS_SECONDS
                self.events.append(("bonus", BONUS_SECONDS))

        p = self.flight.position
        if p.y <= GROUND_Y + 1 or self.forest.hits_tree(p, BIRD_RADIUS):
            self._end_run(True, inputs)
            return

        self.run_seconds += elapsed
        self.time_left = max(0.0, self.time_left - elapsed)
        if self.time_left <= 0:
            self._end_run(False, inputs)
            return

        self._update_aim()

    def _update_aim(self):
        """Game.updateReticle without the projection, which the renderer does."""
        path = self.flight.predict_path(AIM_SECONDS, AIM_SAMPLES, self.aim_path)
        lock2 = STAR_LOCK_RADIUS * STAR_LOCK_RADIUS
        stars = self.stars.positions
        self.aim_locked = any(pt.dist2(s) < lock2 for pt in path for s in stars)
