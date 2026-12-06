#!/usr/bin/env python3
"""Tiny self-contained SFX library for cutroom.

They are synthesised, not sampled: a hit, a whoosh, a pop, a click and a static burst. The
renderer creates them on demand so a reel or film never needs an extra asset pack.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 48000


def _norm(signal: np.ndarray, peak: float = 0.82) -> np.ndarray:
    signal = signal.astype(np.float32)
    maximum = float(np.max(np.abs(signal))) if signal.size else 0.0
    if maximum > 0:
        signal = signal / maximum * peak
    return signal


def _write(path: Path, signal: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(signal, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SR)
        handle.writeframes(pcm.tobytes())
    return path


def hit(duration: float = 0.38) -> np.ndarray:
    n = int(SR * duration)
    t = np.arange(n) / SR
    freq = 58 * np.exp(-t * 6) + 32
    body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 9)
    click = np.random.default_rng(7).normal(0, 1, n) * np.exp(-t * 90) * 0.5
    return _norm(body * 0.9 + click * 0.35)


def whoosh(duration: float = 0.46) -> np.ndarray:
    n = int(SR * duration)
    t = np.arange(n) / SR
    rng = np.random.default_rng(11)
    noise = rng.normal(0, 1, n)
    # A cheap moving-average low-pass with a moving window gives the airy sweep.
    window = max(2, int(SR * 0.008))
    kernel = np.ones(window) / window
    smooth = np.convolve(noise, kernel, mode="same")
    high = noise - smooth
    envelope = np.sin(np.pi * np.clip(t / duration, 0, 1)) ** 2
    sweep = np.sin(2 * np.pi * (180 + 900 * t / duration) * t) * 0.12
    return _norm((smooth * 0.8 + high * 0.35 + sweep) * envelope)


def pop(duration: float = 0.14) -> np.ndarray:
    n = int(SR * duration)
    t = np.arange(n) / SR
    freq = 1100 * np.exp(-t * 18) + 260
    tone = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 26)
    return _norm(tone)


def click(duration: float = 0.06) -> np.ndarray:
    n = int(SR * duration)
    t = np.arange(n) / SR
    rng = np.random.default_rng(19)
    noise = rng.normal(0, 1, n) * np.exp(-t * 150)
    tone = np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 120) * 0.5
    return _norm(noise + tone, peak=0.65)


def static(duration: float = 0.30) -> np.ndarray:
    n = int(SR * duration)
    t = np.arange(n) / SR
    rng = np.random.default_rng(23)
    noise = rng.normal(0, 1, n)
    gate = (np.sin(2 * np.pi * 17 * t) > -0.2).astype(np.float32)
    return _norm(noise * gate * np.exp(-t * 3), peak=0.55)


GENERATORS = {"hit": hit, "whoosh": whoosh, "pop": pop, "click": click, "static": static}


def ensure(out_dir: Path, names) -> dict[str, Path]:
    out_dir = Path(out_dir)
    paths = {}
    for name in names:
        if name not in GENERATORS:
            continue
        path = out_dir / f"{name}.wav"
        if not path.exists():
            _write(path, GENERATORS[name]())
        paths[name] = path
    return paths


def main() -> None:
    import sys

    out = Path(sys.argv[1] if len(sys.argv) > 1 else "assets/sfx")
    paths = ensure(out, GENERATORS)
    for name, path in sorted(paths.items()):
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
