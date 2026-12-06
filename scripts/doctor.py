#!/usr/bin/env python3
"""Check that this machine has what cutroom needs.

Usage: python scripts/doctor.py
"""
from __future__ import annotations

import shutil
import sys

from common import ffmpeg, ffprobe


def yes(label: str, detail: str = "") -> None:
    print(f"  ok    {label}{('  ' + detail) if detail else ''}")


def no(label: str, detail: str = "") -> None:
    print(f"  MISS  {label}{('  ' + detail) if detail else ''}")


def main() -> None:
    print("cutroom doctor")
    problems = 0

    try:
        path = ffmpeg()
        yes("ffmpeg", path)
    except SystemExit as exc:
        no("ffmpeg", str(exc))
        problems += 1
        path = None

    try:
        path = ffmpeg(need_ass=True)
        yes("ffmpeg with libass", path)
    except SystemExit as exc:
        no("ffmpeg with libass", "captions and type need `brew install ffmpeg-full`")
        problems += 1

    probe = ffprobe()
    if probe:
        yes("ffprobe", probe)
    else:
        no("ffprobe", "metadata falls back to ffmpeg parsing")
        problems += 1

    try:
        import numpy

        yes("numpy", numpy.__version__)
    except ImportError:
        no("numpy", "run `sh setup.sh`")
        problems += 1

    try:
        import PIL

        yes("Pillow", getattr(PIL, "__version__", "installed"))
    except ImportError:
        no("Pillow", "run `sh setup.sh`")
        problems += 1

    whisper = None
    try:
        import mlx_whisper  # type: ignore

        whisper = "mlx-whisper"
        yes("Whisper", "mlx-whisper")
    except ImportError:
        try:
            import faster_whisper  # type: ignore

            whisper = "faster-whisper"
            yes("Whisper", "faster-whisper")
        except ImportError:
            no("Whisper", "run `sh setup.sh`, or import captions with --transcript")
            problems += 1

    print()
    if problems:
        print(f"{problems} issue(s). Cutroom can still render a base cut if only Whisper is missing.")
        return 1
    print("Ready. Run `python scripts/run.py <workspace> --format reel|film`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
