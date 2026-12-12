#!/usr/bin/env bash
# Set up Hornbill Flight on a Raspberry Pi (or any Linux box).
#
#   ./install.sh              detect desktop vs console automatically
#   ./install.sh --drm        force the console build (Raspberry Pi OS Lite)
#   ./install.sh --desktop    force the desktop build
#   ./install.sh --autostart  also boot straight into the game (console build)
set -euo pipefail
cd "$(dirname "$0")"
HERE="$(pwd)"

MODE=auto
AUTOSTART=0
for arg in "$@"; do
  case "$arg" in
    --drm) MODE=drm ;;
    --desktop) MODE=desktop ;;
    --autostart) AUTOSTART=1 ;;
    *) echo "unknown option: $arg" >&2; exit 1 ;;
  esac
done
if [ "$MODE" = auto ]; then
  if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then MODE=desktop; else MODE=drm; fi
fi

if [ "$(uname -m)" != "aarch64" ] && [ "$(uname -m)" != "x86_64" ]; then
  echo "This needs a 64-bit OS (found $(uname -m)). Flash Raspberry Pi OS (64-bit)." >&2
  exit 1
fi

PYV="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
case "$PYV" in
  3.9|3.10|3.11|3.12) ;;
  *)
    echo "This OS has Python $PYV, but the pose tracker for the Pi 3/4 (MediaPipe 0.10.18)" >&2
    echo "only exists for Python 3.9-3.12. Flash 'Raspberry Pi OS (Legacy, 64-bit) Lite'" >&2
    echo "(Bookworm, Python 3.11) with Raspberry Pi Imager and run this again." >&2
    exit 1 ;;
esac

echo "==> System packages"
sudo apt-get update -q
# libEGL/GLES: MediaPipe loads them even on the CPU. libgl1/libglib: raylib, OpenCV.
sudo apt-get install -y -q python3-venv python3-pip libegl1 libgles2 libgl1 libglib2.0-0 v4l-utils

echo "==> Python packages (this takes a while on a Pi 3)"
python3 -m venv --clear .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -r requirements.txt
# Without its declared dependencies: see requirements.txt for why.
.venv/bin/pip install --no-deps mediapipe==0.10.18
if [ "$MODE" = drm ]; then
  .venv/bin/pip uninstall -q -y raylib
  .venv/bin/pip install -q raylib_drm==6.2.0.0
  # Drawing straight to the screen needs these groups.
  sudo usermod -aG video,render,input "$USER"
fi

echo "==> Pose model"
mkdir -p models
if [ ! -s models/pose_landmarker_lite.task ]; then
  curl -fL -o models/pose_landmarker_lite.task \
    https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
fi

if [ "$AUTOSTART" = 1 ]; then
  echo "==> Autostart on boot"
  sed -e "s|@USER@|$USER|g" -e "s|@DIR@|$HERE|g" hornbill-flight.service \
    | sudo tee /etc/systemd/system/hornbill-flight.service >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl enable hornbill-flight.service
  echo "   It starts on the next boot. Stop it with: sudo systemctl stop hornbill-flight"
fi

echo
echo "Done ($MODE build). Plug in the webcam and run: ./run.sh --show-fps"
if [ "$MODE" = drm ]; then echo "Log out and back in first, so the new groups apply."; fi
