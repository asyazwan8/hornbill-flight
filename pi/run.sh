#!/usr/bin/env bash
# Start the game fullscreen. Extra options are passed through, e.g.
#   ./run.sh --show-fps
#   ./run.sh --render-scale 1.0     (sharper, for a Pi 4/5 or a mini PC)
#   ./run.sh --windowed --no-camera (try it on a laptop with the keyboard)
cd "$(dirname "$0")"
exec .venv/bin/python -m hornbill "$@"
