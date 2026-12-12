"""Port of src/input/Keyboard.ts, read through raylib.

Space / Up / W flap, Left/Right or A/D steer, Down / S / Shift divebomb,
Enter / R start.
"""
import pyray as rl


class KeyboardInput:
    def __init__(self):
        self._start = False

    def poll(self):
        """Call once per frame; returns (flap, steer, dive) and latches start."""
        flap = 0.85 if (rl.is_key_pressed(rl.KEY_SPACE) or rl.is_key_pressed(rl.KEY_UP)
                        or rl.is_key_pressed(rl.KEY_W)) else 0.0
        steer = 0.0
        if rl.is_key_down(rl.KEY_LEFT) or rl.is_key_down(rl.KEY_A):
            steer -= 1
        if rl.is_key_down(rl.KEY_RIGHT) or rl.is_key_down(rl.KEY_D):
            steer += 1
        diving = (rl.is_key_down(rl.KEY_DOWN) or rl.is_key_down(rl.KEY_S)
                  or rl.is_key_down(rl.KEY_LEFT_SHIFT) or rl.is_key_down(rl.KEY_RIGHT_SHIFT))
        if rl.is_key_pressed(rl.KEY_ENTER) or rl.is_key_pressed(rl.KEY_R):
            self._start = True
        return flap, steer, 1.0 if diving else 0.0

    def start_requested(self):
        r = self._start
        self._start = False
        return r
