# Hornbill Flight — native edition (Raspberry Pi game box)

A proof of concept of Hornbill Flight running on a small box with a USB webcam:
no browser, no keyboard and no internet once it's installed. It's built to run
on a **Raspberry Pi 3 Model B**, and the same code runs unchanged (and faster)
on a Pi 4, a Pi 5 or an ordinary Linux mini PC.

It's the same game as the web version's `/demo`:
- **Rules:** a 60 second clock, 3 stars buy 10 more seconds, and flying into
  the canopy ends the run.
- **Gestures:** flap, lean and divebomb, with a T-pose to launch.
- **Flight model:** the same, constant for constant.

The graphics are much simpler, and there's no sound and no leaderboard.

## Why it isn't the web game

The web game needs WebGL2, for both Three.js and MediaPipe's GPU mode. The
Pi 3's graphics chip only does OpenGL ES 2.0, so in a browser it can't run.
This version keeps the parts that matter and swaps the rest:

| | Web game | This version |
|---|---|---|
| Pose tracking | MediaPipe in the browser (WebAssembly + GPU) | MediaPipe's Python package, **same `pose_landmarker_lite` model**, on the CPU |
| Gestures | `src/pose/GestureMapper.ts` | `hornbill/gestures.py`: a line-for-line port with identical thresholds |
| Rules and physics | `src/game/*.ts` | `hornbill/flight.py`, `stars.py`, `world.py`, `game.py`: line-for-line ports |
| Drawing | Three.js, WebGL2 | raylib, OpenGL ES 2.0 / GL 2.1 |

Because it's the same pose model, the same 33 body points come back, so the
gesture thresholds carry over without retuning.

### How the camera control works

The pose thread runs this loop:
1. OpenCV grabs a 320×240 frame from the webcam (`/dev/video0`, MJPG).
2. MediaPipe's `PoseLandmarker` finds the 33 body points on the CPU, in video
   mode, which tracks you between frames rather than searching from scratch.
3. The gesture mapper measures everything in shoulder-widths, so it works near
   or far from the camera. It turns the points into:
   - **flap:** wrists swinging down past a travel threshold
   - **steer:** shoulder tilt plus head lean
   - **dive:** hands together
   - **start:** a T-pose held for 1 second
4. Flaps and T-poses are latched until the game reads them, so none is missed
   or counted twice.

All of this runs on its own thread, so slow pose frames never stall the
drawing.

## What you need

- Raspberry Pi 3 Model B (or better), with a good 2.5A power supply
- A microSD card with **Raspberry Pi OS (Legacy, 64-bit) Lite**, which is
  Bookworm with Python 3.11. In Raspberry Pi Imager it's under *Raspberry Pi
  OS (other)*. Two things to avoid:
  - The 32-bit OS won't work.
  - The newest Raspberry Pi OS (Trixie) ships Python 3.13, which the Pi 3's
    pose tracker isn't built for (see below). `install.sh` checks this and
    stops with a message.
- A USB webcam (any Logitech UVC webcam is fine)
- An HDMI screen
- Internet **during installation only**

**Lite or desktop?** On a Pi 3, use the **Lite** version. Without
a desktop running, the game gets the whole 1GB of RAM and all of the CPU, and
draws straight to the screen. The desktop version works too, but leaves less
for the game.

### Why MediaPipe 0.10.18, not the latest

MediaPipe 1.x is built to require the ARMv8 AES instructions. The Pi 3 and
Pi 4 processors don't have them, so on those boards it dies at startup with:

```
FATAL ERROR: This binary was compiled with aes enabled, but this feature is
not available on this processor (go/sigill-fail-fast)
Illegal instruction
```

MediaPipe 0.10.18 is the last release built without that requirement, and it
runs the same `pose_landmarker_lite` model. It's installed without its declared
extra dependencies (jax, jaxlib, sentencepiece, sounddevice): only its LLM
converter and audio helpers use those, and jaxlib alone is a huge download.
0.10.18 only exists for Python 3.9–3.12, hence Bookworm.

A Pi 5 has the AES instructions and can run either version.

## Install

Copy this `pi/` folder onto the Pi (or `git clone` the repo), then:

```bash
cd hornbill-flight/pi
```

```bash
./install.sh
```

This:
- checks the OS has Python 3.9–3.12
- installs a few system libraries
- creates a Python environment in `.venv/`
- installs raylib (the console build when there's no desktop), OpenCV, numpy
  and MediaPipe 0.10.18
- downloads the 6MB pose model into `models/`

On a Pi 3 it takes a while, mostly downloading MediaPipe; pip shows its
progress. Running it again is safe: it rebuilds `.venv/` from scratch, which
also clears out a MediaPipe 1.x left behind by an earlier version of this
script.

On the console (Lite) build, log out and back in once afterwards so the new
`video`/`render`/`input` groups apply.

## Play

```bash
./run.sh --show-fps
```

Stand back until your head, both hands and your hips are in frame. The
skeleton in the top-right corner shows what the game can see.

| Gesture | What it does |
|---|---|
| **T-pose**, arms straight out for 1s | Starts a run; on the result screen, flies again |
| **Flap**, swing both arms down | Lift. Stop flapping and you sink into the trees |
| **Lean**, tilt your shoulders | Turn |
| **Hands together** in front of you | Divebomb: fast drop, extra speed |

A keyboard works too, for testing: Space to flap, arrow keys to steer, Down to
dive, Enter to start, Esc to quit.

`--show-fps` prints two rates at the bottom:
- **render:** frames drawn per second, capped at 30.
- **pose:** frames the camera tracker analysed per second. **This is the one
  that matters on a Pi 3.** Around 6 or more is playable; the tests check
  that flaps still register at 6 per second.

### Options

| Option | Default | |
|---|---|---|
| `--render-scale 0.5` | 0.5 | 3D resolution as a fraction of the screen. Lower is faster; use 1.0 on a Pi 5 or mini PC |
| `--fps 30` | 30 | Render frame cap. Lower leaves more CPU for pose tracking |
| `--camera 0` | 0 | Which `/dev/videoN` to use |
| `--windowed` | off | 960×540 window instead of fullscreen |
| `--no-camera` | off | Keyboard only |
| `--show-fps` | off | Show render and pose rates |

If the Pi 3 struggles, try `./run.sh --show-fps --render-scale 0.4 --fps 24`.
If the pose rate is still very low, a 1080p TV can also help: set the screen to
720p in `/boot/firmware/config.txt`, as there are fewer pixels to fill.

## Make it a game box (boot straight into the game)

```bash
./install.sh --autostart
```

This installs a systemd service. From the next boot, the Pi starts the game
on the console with no login, and restarts it if it ever exits.

To stop it:

```bash
sudo systemctl stop hornbill-flight
```

To turn autostart off:

```bash
sudo systemctl disable hornbill-flight
```

## Trying it on a laptop

It runs on any 64-bit Linux, macOS or Windows machine with Python 3.9–3.12:

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/pip install --no-deps mediapipe==0.10.18
```

```bash
curl -fL -o models/pose_landmarker_lite.task https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
```

```bash
.venv/bin/python -m hornbill --windowed --show-fps
```

## Tests

```bash
.venv/bin/pip install pytest
```

```bash
.venv/bin/python -m pytest tests
```

The tests port the web game's own checks (`src/gestureTest.ts`,
`src/starTest.ts`):
- gesture signs and thresholds
- flap counting at 30 and at Pi-3-like 6–8 pose frames a second
- star pickup and the magnet
- a 60-second autopilot proving the game is winnable
- the reticle prediction
- tree collision against a brute-force check of the web game's wrapping

`tests/test_pose_pipeline.py` runs real frames through the camera thread and
MediaPipe. Point `HORNBILL_TEST_IMAGE` at a photo of a person to enable it.

## How it's kept fast

- **Forest:** baked once into 16 vertex-coloured chunks, and only the chunks
  in view are drawn, a few dozen draw calls in all. The web game draws two
  instanced meshes of 900 trees each.
- **Tree collision:** uses a grid, so each check looks at a handful of trees
  rather than all 900. The tree shapes and positions are the web game's own
  (same seeded generator), and a test checks the answers match.
- **Lighting:** baked into the vertex colours, so no lights are computed while
  playing.
- **Fog:** computed per vertex in a tiny shader.
- **Resolution:** the 3D scene renders at half resolution and is scaled up.
  The HUD stays sharp.
- **Camera:** captures at 320×240.
- **Pose preview:** a skeleton, not the camera image.
