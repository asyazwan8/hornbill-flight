"""Run with:  python -m hornbill  (from the pi/ folder)."""
import argparse
import json
import os
import time

import pyray as rl

from .game import Game
from .hud import Hud
from .keyboard import KeyboardInput
from .pose import CombinedInput, NoInput, PoseInput
from .render import Renderer

BEST_FILE = os.path.join(os.path.dirname(__file__), "..", "best.json")


def load_best():
    try:
        with open(BEST_FILE) as f:
            return int(json.load(f).get("best", 0))
    except (OSError, ValueError):
        return 0


def save_best(best):
    try:
        with open(BEST_FILE, "w") as f:
            json.dump({"best": best}, f)
    except OSError:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hornbill", description="Hornbill Flight, native edition")
    ap.add_argument("--windowed", action="store_true", help="960x540 window instead of fullscreen")
    ap.add_argument("--size", default="960x540", help="window size with --windowed")
    ap.add_argument("--render-scale", type=float, default=0.5,
                    help="3D resolution as a fraction of the screen (default 0.5; try 1.0 on a Pi 5)")
    ap.add_argument("--fps", type=int, default=30, help="render frame cap (default 30)")
    ap.add_argument("--camera", type=int, default=0, help="camera index (/dev/videoN)")
    ap.add_argument("--no-camera", action="store_true", help="keyboard only")
    ap.add_argument("--video", help="read poses from a video file instead of the camera")
    ap.add_argument("--show-fps", action="store_true", help="show render and pose rates")
    ap.add_argument("--screenshot-after", type=float, default=0,
                    help="testing: save a screenshot after N seconds and quit")
    ap.add_argument("--autoplay", action="store_true", help="testing: start a run and flap on a timer")
    args = ap.parse_args(argv)

    rl.set_trace_log_level(rl.LOG_WARNING)
    if args.windowed:
        w, h = (int(v) for v in args.size.lower().split("x"))
        rl.init_window(w, h, "Hornbill Flight")
    else:
        rl.set_config_flags(rl.FLAG_FULLSCREEN_MODE)
        rl.init_window(0, 0, "Hornbill Flight")
        rl.hide_cursor()
    rl.set_target_fps(args.fps)
    rl.set_exit_key(rl.KEY_ESCAPE)

    sw, sh = rl.get_screen_width(), rl.get_screen_height()
    rw = max(160, int(sw * args.render_scale))
    rh = max(90, int(sh * args.render_scale))

    if args.no_camera:
        pose = NoInput()
    elif args.video:
        import cv2
        pose = PoseInput(source=cv2.VideoCapture(args.video))
    else:
        pose = PoseInput(camera=args.camera)
    pose.start()

    keyboard = KeyboardInput()
    inputs = CombinedInput(pose, keyboard)
    game = Game()
    renderer = Renderer(game, rw, rh)
    hud = Hud(game, pose, show_fps=args.show_fps)
    hud.best = load_best()

    started = time.monotonic()
    last = started
    auto_flap = 0.0
    shot_taken = False
    prev_phase = game.phase
    while not rl.window_should_close():
        now = time.monotonic()
        elapsed = now - last
        last = now

        inputs.poll_keyboard()
        if args.autoplay:
            if game.phase == "title":
                keyboard._start = True
            auto_flap += elapsed
            if auto_flap > 0.7:
                auto_flap = 0.0
                f, s, d = inputs._kb
                inputs._kb = (0.9, 0.6, d)

        game.tick(elapsed, inputs)
        if prev_phase != game.phase:
            if game.phase == "gameover" and game.score > hud.best:
                hud.best = game.score
                save_best(hud.best)
            if game.phase == "playing":
                pose.reset()
            prev_phase = game.phase
        hud.update(elapsed)

        renderer.draw_scene(min(elapsed, 0.05), now - started)
        rl.begin_drawing()
        renderer.blit(sw, sh)
        hud.draw(sw, sh, renderer, rl.get_fps())
        rl.end_drawing()

        if args.screenshot_after and not shot_taken and now - started >= args.screenshot_after:
            rl.take_screenshot("hornbill-screenshot.png")
            shot_taken = True
            break

    pose.stop()
    rl.close_window()


if __name__ == "__main__":
    main()
