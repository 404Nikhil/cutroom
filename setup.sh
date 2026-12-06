#!/bin/sh
# One-time setup for cutroom: a local Python environment with Whisper and numpy.
# Run from the skill folder: sh setup.sh
set -eu
cd "$(dirname "$0")"

if [ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ]; then
  packages="mlx-whisper numpy pillow"
else
  packages="faster-whisper numpy pillow"
fi

if command -v uv >/dev/null 2>&1; then
  uv venv -q --python 3.12 .venv
  uv pip install -q --python .venv/bin/python $packages
else
  python3 -m venv .venv
  .venv/bin/pip install -q $packages
fi

if ! command -v ffmpeg >/dev/null 2>&1 && [ -z "${FFMPEG:-}" ]; then
  echo "ffmpeg not found: run \`brew install ffmpeg\`, or set FFMPEG to its path." >&2
fi

echo "ready: $(pwd)/.venv/bin/python"
