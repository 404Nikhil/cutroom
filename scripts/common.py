"""Shared helpers for cutroom: media probing, audio extraction and voice activity."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
HOP = 0.01  # 10 ms loudness frames


_FILTER_CACHE: dict[str, bool] = {}


def _has_filter(binary: str, name: str) -> bool:
    if binary not in _FILTER_CACHE:
        result = subprocess.run(
            [binary, "-hide_banner", "-filters"], capture_output=True, text=True
        )
        _FILTER_CACHE[binary] = f" {name} " in result.stdout
    return _FILTER_CACHE[binary]


def ffmpeg(need_ass: bool = False) -> str:
    """Find ffmpeg. Prefer an ffmpeg-full build when subtitles are needed."""
    candidates = [
        os.environ.get("FFMPEG"),
        shutil.which("ffmpeg-full"),
        "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",
        shutil.which("ffmpeg"),
        "/usr/local/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            if need_ass and not _has_filter(str(candidate), "ass"):
                continue
            return str(candidate)
    if need_ass:
        raise SystemExit(
            "No ffmpeg with the libass `ass` filter found. Install `ffmpeg-full` "
            "(`brew install ffmpeg-full`) or set FFMPEG to a build with libass."
        )
    raise SystemExit(
        "ffmpeg not found. Install it with `brew install ffmpeg`, or set FFMPEG=/path/to/ffmpeg."
    )


def ffprobe() -> str | None:
    for candidate in (os.environ.get("FFPROBE"), shutil.which("ffprobe")):
        if candidate and Path(candidate).exists():
            return str(candidate)
    return None


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, **kwargs)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _parse_fraction(value: str | None) -> float:
    if not value:
        return 0.0
    if "/" in value:
        a, b = value.split("/", 1)
        try:
            return float(a) / float(b) if float(b) else 0.0
        except ValueError:
            return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def probe(path: Path) -> dict:
    """Width, height, fps, duration, audio and rotation. Uses ffprobe, falls back to ffmpeg stderr."""
    path = Path(path)
    tool = ffprobe()
    if tool:
        result = subprocess.run(
            [tool, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            streams = data.get("streams", [])
            video = next(
                (s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")),
                None,
            )
            audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
            if video:
                width = int(video.get("width") or 0)
                height = int(video.get("height") or 0)
                rotation = 0
                for side in video.get("side_data_list", []) or []:
                    if "rotation" in side:
                        rotation = int(float(side["rotation"]))
                tags = video.get("tags") or {}
                if not rotation and tags.get("rotate"):
                    rotation = int(float(tags["rotate"]))
                if abs(rotation) % 180 == 90:
                    width, height = height, width
                fps = _parse_fraction(video.get("avg_frame_rate")) or _parse_fraction(video.get("r_frame_rate")) or 30.0
                duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0.0)
                return {
                    "duration": duration,
                    "w": width,
                    "h": height,
                    "fps": fps,
                    "rotation": rotation,
                    "audio": audio is not None,
                    "audio_rate": int(audio.get("sample_rate") or 48000) if audio else 0,
                }

    # fallback: parse ffmpeg's banner
    err = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    duration_match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    video_line = next((line for line in err.splitlines() if "Video:" in line and "attached pic" not in line), "")
    size_match = re.search(r", (\d{2,5})x(\d{2,5})", video_line)
    fps_match = re.search(r"([\d.]+) fps", video_line)
    rotation_match = re.search(r"rotation of (-?[\d.]+) degrees|rotate\s*:\s*(-?\d+)", err)
    width, height = (int(size_match.group(1)), int(size_match.group(2))) if size_match else (0, 0)
    rotation = int(float(rotation_match.group(1) or rotation_match.group(2))) if rotation_match else 0
    if abs(rotation) % 180 == 90:
        width, height = height, width
    duration = (
        int(duration_match.group(1)) * 3600 + int(duration_match.group(2)) * 60 + float(duration_match.group(3))
        if duration_match
        else 0.0
    )
    return {
        "duration": duration,
        "w": width,
        "h": height,
        "fps": float(fps_match.group(1)) if fps_match else 30.0,
        "rotation": rotation,
        "audio": "Audio:" in err,
        "audio_rate": 48000,
    }


def clips(raw_dir: Path) -> list[Path]:
    raw_dir = Path(raw_dir)
    if not raw_dir.exists():
        return []
    return sorted(p for p in raw_dir.iterdir() if p.suffix.lower() in VIDEO_EXT and not p.name.startswith("."))


def extract_wav(src: Path, wav: Path, sample_rate: int = 16000) -> Path:
    """16 kHz mono wav of the first audio track. Reuses an existing file."""
    wav = Path(wav)
    if wav.exists() and wav.stat().st_size > 0:
        return wav
    ensure_dir(wav.parent)
    run(
        [
            ffmpeg(),
            "-v",
            "error",
            "-y",
            "-i",
            str(src),
            "-map",
            "0:a:0",
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            str(wav),
        ]
    )
    return wav


def load_wav(wav: Path) -> np.ndarray:
    with wave.open(str(wav)) as handle:
        frames = handle.readframes(handle.getnframes())
        width = handle.getsampwidth()
    if width == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif width == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise SystemExit(f"unsupported wav sample width: {width} bytes")
    return data


class Voice:
    """Where the voice really is, from short-frame loudness.

    Whisper's word times can be 0.1-0.3 s off. Every cut is snapped to the sound itself. The
    threshold adapts to the room: 12 dB above the 10th-percentile frame, so a quiet studio and a
    noisy cafe both work.
    """

    def __init__(self, pcm: np.ndarray, sr: int = 16000, above_floor_db: float = 12.0):
        frame = max(1, int(sr * HOP))
        usable = pcm[: (len(pcm) // frame) * frame]
        if usable.size == 0:
            usable = np.zeros(frame, dtype=np.float32)
        frames = usable.reshape(-1, frame)
        self.db = 20.0 * np.log10(np.sqrt(np.mean(frames**2, axis=1)) + 1e-9)
        self.floor = float(np.percentile(self.db, 10))
        self.threshold = max(self.floor + above_floor_db, -60.0)
        on = self.db > self.threshold
        k = 4  # 40 ms: close consonant holes, drop clicks
        on = np.convolve(on, np.ones(k), "same") > 0
        on = np.convolve(~on, np.ones(k), "same") == 0
        self.on = on

    def _index(self, t: float) -> int:
        return int(np.clip(round(t / HOP), 0, max(0, len(self.on) - 1)))

    def is_on(self, t: float) -> bool:
        return bool(self.on[self._index(t)])

    def fraction(self, a: float, b: float) -> float:
        i = self._index(a)
        j = max(self._index(b), i + 1)
        return float(self.on[i:j].mean()) if j > i else 0.0

    def onset(self, t: float, back: float = 0.3, forward: float = 0.12) -> float:
        """Real start of sound near a word start. Moves later only a little."""
        i = self._index(t)
        if self.on[i]:
            low = self._index(t - back)
            while i > low and self.on[i - 1]:
                i -= 1
        else:
            high = self._index(t + forward)
            j = i
            while j < high and not self.on[j]:
                j += 1
            if j < high:
                i = j
        return i * HOP

    def offset(self, t: float, forward: float = 0.35, back: float = 0.12) -> float:
        """Real end of sound near a word end; soft endings run past Whisper's timestamp."""
        i = self._index(t)
        if self.on[i]:
            high = self._index(t + forward)
            while i < high and self.on[i + 1]:
                i += 1
        else:
            low = self._index(t - back)
            j = i
            while j > low and not self.on[j]:
                j -= 1
            if j > low:
                i = j
        return (i + 1) * HOP

    def quietest(self, a: float, b: float) -> float:
        """The quietest 10 ms point in a window: where an editor cuts when there is no gap."""
        i = self._index(a)
        j = max(self._index(b), i + 1)
        return (i + int(np.argmin(self.db[i:j]))) * HOP

    def silences(self, a: float, b: float, min_len: float) -> list[tuple[float, float]]:
        i, j = self._index(a), self._index(b)
        found: list[tuple[float, float]] = []
        start: int | None = None
        for k in range(i, j):
            if not self.on[k] and start is None:
                start = k
            elif self.on[k] and start is not None:
                if (k - start) * HOP >= min_len:
                    found.append((start * HOP, k * HOP))
                start = None
        return found


def timecode(t: float) -> str:
    minutes, seconds = divmod(max(0.0, float(t)), 60)
    return f"{int(minutes)}:{seconds:05.2f}"


def norm_word(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower())


_NUMBERS = {
    "0": "zero",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
    "10": "ten",
}


def number_word(word: str) -> str:
    return _NUMBERS.get(word, word)


def json_load(path: Path) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def json_dump(path: Path, data) -> None:
    ensure_dir(Path(path).parent)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def command_arg(name: str, default=None):
    """Tiny argv helper for scripts that do not need argparse."""
    import sys

    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
