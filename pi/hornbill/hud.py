"""Screens and the in-flight HUD, drawn at full screen resolution.

Sizes are written against a 960x540 design, like the web game's stylesheet,
and scaled to the real screen.
"""
import math

import pyray as rl

from .flight import GROUND_Y
from .game import RESTART_ARM_DELAY, RESULT_IDLE_SECONDS

GOLD = rl.Color(255, 212, 59, 255)
CREAM = rl.Color(255, 246, 224, 255)
BROWN = rl.Color(58, 35, 20, 255)
JUNGLE = rl.Color(30, 77, 43, 255)
RED = rl.Color(226, 59, 46, 255)
SHADE = rl.Color(0, 0, 0, 150)
PANEL = rl.Color(20, 32, 24, 220)

BONES = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24)]


class Hud:
    def __init__(self, game, pose, show_fps=False):
        self.game = game
        self.pose = pose
        self.show_fps = show_fps
        self.best = 0
        self.shout = ""
        self.shout_t = 0.0
        self.toast = ""
        self.toast_t = 0.0
        self.crash_t = 0.0

    # --- helpers ---

    def _s(self, v):
        return int(v * self.k)

    def text(self, s, x, y, size, color, center=False, shadow=True):
        size = max(8, self._s(size))
        x, y = self._s(x), self._s(y)
        if center:
            x -= rl.measure_text(s, size) // 2
        if shadow:
            rl.draw_text(s, x + max(1, size // 12), y + max(1, size // 12), size, BROWN)
        rl.draw_text(s, x, y, size, color)

    def pill(self, x, y, w, h, color):
        rl.draw_rectangle_rounded(rl.Rectangle(self._s(x), self._s(y), self._s(w), self._s(h)), 0.5, 6, color)

    def bar(self, x, y, w, h, frac, color):
        self.pill(x, y, w, h, SHADE)
        if frac > 0:
            self.pill(x, y, max(h, w * frac), h, color)

    # --- per frame ---

    def update(self, dt):
        for kind, value in self.game.events:
            if kind == "collect" and value > 0:
                self.shout, self.shout_t = f"x{value + 1} COMBO!", 1.2
            elif kind == "bonus":
                self.toast, self.toast_t = f"+{value} SECONDS!", 1.8
            elif kind == "crash":
                self.crash_t = 0.6
            elif kind == "start":
                self.shout_t = self.toast_t = 0.0
        self.game.events.clear()
        self.shout_t = max(0.0, self.shout_t - dt)
        self.toast_t = max(0.0, self.toast_t - dt)
        self.crash_t = max(0.0, self.crash_t - dt)

    def draw(self, sw, sh, renderer, render_fps):
        self.k = min(sw / 960, sh / 540)
        self.sw, self.sh = sw, sh
        g = self.game
        if g.phase == "playing":
            self.draw_flight(renderer)
        elif g.phase == "title":
            self.draw_title()
        else:
            self.draw_result()
        self.draw_pose_preview()
        if self.crash_t > 0:
            rl.draw_rectangle(0, 0, sw, sh, rl.Color(255, 255, 255, int(200 * self.crash_t / 0.6)))
        if self.show_fps:
            self.text(f"render {render_fps:2d} fps   pose {self.pose.fps:4.1f} fps", 10, 520, 12, CREAM)

    def _w(self):
        return self.sw / self.k

    def draw_title(self):
        cx = self._w() / 2
        self.text("HORNBILL", cx, 50, 72, GOLD, center=True)
        self.text("FLIGHT", cx, 122, 72, GOLD, center=True)
        rows = [("FLAP", "swing both arms down"), ("LEAN", "tilt your shoulders to turn"),
                ("DIVE", "bring your hands together"), ("FLY", "hold a T-pose for 1 second")]
        rl.draw_rectangle_rounded(rl.Rectangle(self._s(cx - 230), self._s(212), self._s(460), self._s(156)),
                                  0.15, 8, PANEL)
        for i, (a, b) in enumerate(rows):
            y = 226 + i * 34
            self.text(a, cx - 210, y, 22, GOLD)
            self.text(b, cx - 110, y + 2, 20, CREAM, shadow=False)
        p = self.pose.tpose_progress
        self.text("HOLD A T-POSE TO FLY", cx, 392, 30, CREAM, center=True)
        self.bar(cx - 160, 432, 320, 16, p, GOLD)
        self.text("or press Enter", cx, 456, 14, CREAM, center=True, shadow=False)
        if self.best:
            self.text(f"BEST  {self.best} stars", cx, 482, 18, GOLD, center=True)

    def draw_result(self):
        g = self.game
        cx = self._w() / 2
        rl.draw_rectangle_rounded(rl.Rectangle(self._s(cx - 260), self._s(70), self._s(520), self._s(380)),
                                  0.1, 8, PANEL)
        self.text("CRASHED!" if g.crashed else "TIME'S UP!", cx, 90, 56, RED if g.crashed else GOLD, center=True)
        tiles = [("STARS", str(g.score)), ("AIRTIME", f"{int(g.run_seconds)}s"), ("BEST COMBO", f"x{g.best_combo}")]
        for i, (label, value) in enumerate(tiles):
            x = cx - 165 + i * 165
            self.text(value, x, 182, 48, GOLD, center=True)
            self.text(label, x, 238, 16, CREAM, center=True, shadow=False)
        if g.score > 0 and g.score >= self.best:
            self.text("NEW BEST!", cx, 274, 24, GOLD, center=True)
        else:
            self.text(f"best {self.best}", cx, 278, 18, CREAM, center=True, shadow=False)
        wait = RESTART_ARM_DELAY - g.since_game_over
        if wait > 0:
            self.text("get ready...", cx, 330, 26, CREAM, center=True)
        else:
            self.text("T-POSE TO FLY AGAIN", cx, 324, 30, CREAM, center=True)
            self.bar(cx - 160, 364, 320, 14, self.pose.tpose_progress, GOLD)
        left = max(0, RESULT_IDLE_SECONDS - g.since_game_over)
        self.text(f"back to title in {math.ceil(left)}", cx, 412, 14, CREAM, center=True, shadow=False)

    def draw_flight(self, renderer):
        g = self.game
        # Stars and clock.
        self.pill(16, 14, 150, 46, PANEL)
        self.text(f"* {g.score}", 30, 22, 34, GOLD)
        secs = math.ceil(g.time_left)
        self.pill(self._w() / 2 - 60, 14, 120, 46, PANEL)
        self.text(f"{secs}", self._w() / 2, 22, 34, RED if secs <= 10 else CREAM, center=True)

        # Altitude meter on the left edge.
        frac = g.altitude_fraction
        low = frac < 0.22
        x, y, h = 24, 120, 260
        self.pill(x, y, 18, h, SHADE)
        fill = h * frac
        col = RED if low and int(rl.get_time() * 6) % 2 == 0 else (RED if low else GOLD)
        self.pill(x, y + h - fill, 18, max(18, fill), col)
        self.text("ALT", x - 4, y + h + 8, 14, CREAM, shadow=False)
        if low:
            self.text("PULL UP!", x + 30, y + h - 30, 22, RED)

        # Reticle: where the bird will be in 1.6 s.
        if g.aim_path:
            p = renderer.project(g.aim_path[-1], self.sw, self.sh)
            if p:
                col = GOLD if g.aim_locked else CREAM
                r = self._s(14)
                rl.draw_circle_lines(int(p[0]), int(p[1]), r, col)
                rl.draw_line(int(p[0]) - r - 6, int(p[1]), int(p[0]) - r // 2, int(p[1]), col)
                rl.draw_line(int(p[0]) + r // 2, int(p[1]), int(p[0]) + r + 6, int(p[1]), col)
                rl.draw_line(int(p[0]), int(p[1]) - r - 6, int(p[0]), int(p[1]) - r // 2, col)
                rl.draw_line(int(p[0]), int(p[1]) + r // 2, int(p[0]), int(p[1]) + r + 6, col)

        if self.shout_t > 0:
            self.text(self.shout, self._w() / 2, 120, 40, GOLD, center=True)
        if self.toast_t > 0:
            self.text(self.toast, self._w() / 2, 170, 32, CREAM, center=True)

    def draw_pose_preview(self):
        """The skeleton the game is reading, in the corner, mirrored like a selfie."""
        w, h = 168, 126
        x0, y0 = self._w() - w - 14, 14
        rl.draw_rectangle_rounded(rl.Rectangle(self._s(x0), self._s(y0), self._s(w), self._s(h)), 0.12, 6, PANEL)
        lm = self.pose.landmarks
        status = self.pose.status
        if lm:
            def pt(i):
                return (self._s(x0 + (1 - lm[i][0]) * w), self._s(y0 + lm[i][1] * h))
            col = GOLD if status == "tpose" else (rl.Color(120, 200, 255, 255) if status == "dive" else CREAM)
            for a, b in BONES:
                if lm[a][2] > 0.5 and lm[b][2] > 0.5:
                    pa, pb = pt(a), pt(b)
                    rl.draw_line_ex(rl.Vector2(*pa), rl.Vector2(*pb), max(2, self._s(3)), col)
            nx, ny = pt(0)
            rl.draw_circle(nx, ny, max(3, self._s(6)), col)
        ok = status in ("tracking", "tpose", "dive")
        label = "TRACKING" if ok else ("NO CAMERA" if status == "off" or self.pose.error else "STEP BACK")
        self.pill(x0 + 8, y0 + h - 26, 92, 18, JUNGLE if ok else RED)
        self.text(label, x0 + 14, y0 + h - 23, 12, CREAM, shadow=False)
        msg = self.pose.error or self.pose.message
        self.text(msg[:40], x0, y0 + h + 6, 13, CREAM)
