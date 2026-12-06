#!/usr/bin/env python3
"""Proof pass: did the words survive the cut, and does the file meet the format?

Usage:
    python scripts/verify.py <workspace> [--v 2] [--file out/custom.mp4] [--skip-words] [--lang en]

Checks:
- sound test: a cut that lands while the voice is still going;
- missing words: expected but not heard;
- unexpected words: a filler or retake leaking through;
- mishearings: the transcripts disagree, usually mumbling;
- technical: duration, frame, fps, loudness, black and frozen stretches.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from difflib import SequenceMatcher
from pathlib import Path

from common import ffmpeg, json_load, load_wav, norm_word, probe, timecode, Voice

NUMBERS = {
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
SKIP = {"dollar", "dollars", "percent", "rupee", "rupees"}


def render_path(workspace: Path, plan: dict, args) -> Path:
    if args.file:
        path = Path(args.file)
        return path if path.is_absolute() else workspace / path
    name = plan.get("name") or workspace.name
    if args.v:
        return workspace / "out" / f"{name}_v{args.v}.mp4"
    final = workspace / "out" / f"{name}.mp4"
    if final.exists():
        return final
    draft = workspace / "out" / f"{name}_draft.mp4"
    if draft.exists():
        return draft
    candidates = sorted((workspace / "out").glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if candidates:
        return candidates[0]
    raise SystemExit("no render found in out/")


def expected_words(workspace: Path, plan: dict):
    words_path = workspace / "audio" / "words.json"
    words_by_clip = json_load(words_path) if words_path.exists() else {}
    keep = plan.get("keep") or []
    speed = float(plan.get("speed", 1.0))
    expected = []
    cuts = []
    cursor = 0.0
    for piece in keep:
        start, end = float(piece["in"]), float(piece["out"])
        duration = max(0.0, (end - start) / speed)
        for word in words_by_clip.get(piece["clip"], []):
            text = str(word[2])
            key = number_word(norm_word(text))
            if not key or key in SKIP:
                continue
            midpoint = (float(word[0]) + float(word[1])) / 2
            if start + 0.03 < midpoint < end - 0.03:
                expected.append(
                    {
                        "key": key,
                        "time": cursor + (midpoint - start) / speed,
                        "clip": piece["clip"],
                        "source": float(word[0]),
                        "text": text,
                    }
                )
        cursor += duration
        cuts.append(cursor)
    return expected, cuts


def number_word(word: str) -> str:
    return NUMBERS.get(word, word)


def sound_test(workspace: Path, plan: dict):
    keep = plan.get("keep") or []
    voices: dict[str, Voice] = {}
    inside = []
    for index, piece in enumerate(keep):
        clip = piece["clip"]
        wav = workspace / "audio" / f"{Path(clip).stem}.wav"
        if not wav.exists() or clip not in voices:
            if not wav.exists():
                continue
            voices[clip] = Voice(load_wav(wav))
        voice = voices[clip]
        previous = keep[index - 1] if index else None
        following = keep[index + 1] if index + 1 < len(keep) else None
        joined_before = (
            previous
            and previous["clip"] == clip
            and abs(float(previous["out"]) - float(piece["in"])) < 0.02
        )
        joined_after = (
            following
            and following["clip"] == clip
            and abs(float(following["in"]) - float(piece["out"])) < 0.02
        )
        # The first start and the last end are output boundaries: speech outside them is not
        # heard, so a breath there cannot clip a word.
        if (
            index > 0
            and not joined_before
            and voice.is_on(float(piece["in"]) - 0.03)
            and voice.is_on(float(piece["in"]) + 0.03)
        ):
            inside.append((clip, float(piece["in"]), "start", str(piece.get("text", "")).split()[:1]))
        if (
            index + 1 < len(keep)
            and not joined_after
            and voice.is_on(float(piece["out"]) - 0.03)
            and voice.is_on(float(piece["out"]) + 0.03)
        ):
            inside.append((clip, float(piece["out"]), "end", str(piece.get("text", "")).split()[-1:]))
    return inside


def heard_words(workspace: Path, render: Path, cuts: list[float], lang: str | None, model: str | None):
    windows = [[round(a, 3), round(b, 3)] for a, b in zip([0.0] + cuts[:-1], cuts) if b - a > 0.05]
    cuts_dir = workspace / "cuts"
    cuts_dir.mkdir(exist_ok=True)
    windows_path = cuts_dir / ".verify_windows.json"
    out_path = cuts_dir / ".verify_words.json"
    windows_path.write_text(json.dumps(windows), encoding="utf-8")
    cmd = [
        sys.executable,
        str(Path(__file__).with_name("transcribe.py")),
        "--file",
        str(render),
        "--out",
        str(out_path),
        "--windows",
        str(windows_path),
    ]
    if lang:
        cmd += ["--lang", lang]
    if model:
        cmd += ["--model", model]
    result = subprocess.run(cmd, capture_output=True, text=True)
    windows_path.unlink(missing_ok=True)
    if result.returncode != 0:
        out_path.unlink(missing_ok=True)
        return None, (result.stderr or result.stdout or "transcription failed").strip().splitlines()[-1]
    words = json_load(out_path)
    out_path.unlink(missing_ok=True)
    heard = []
    for word in words:
        key = number_word(norm_word(str(word[2])))
        if key and key not in SKIP:
            heard.append({"key": key, "time": (float(word[0]) + float(word[1])) / 2, "text": str(word[2])})
    return heard, None


def compare(expected: list[dict], heard: list[dict], cuts: list[float]):
    expected_keys = [item["key"] for item in expected]
    heard_keys = [item["key"] for item in heard]
    digits = {value: key for key, value in NUMBERS.items()}
    canon = lambda text: "".join(digits.get(char, char) for char in text)
    alike = lambda a, b: a == b or SequenceMatcher(None, a, b).ratio() >= 0.6
    missing, extra, unclear = [], [], []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, expected_keys, heard_keys, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op == "replace" and i2 - i1 == j2 - j1 and all(
            alike(expected_keys[i], heard_keys[j]) for i, j in zip(range(i1, i2), range(j1, j2))
        ):
            continue
        if op == "replace" and SequenceMatcher(None, canon(expected_keys[i1:i2]), canon(heard_keys[j1:j2])).ratio() >= 0.45:
            unclear.append((expected[i1], " ".join(item["text"] for item in expected[i1:i2]), " ".join(item["text"] for item in heard[j1:j2])))
            continue
        missing += expected[i1:i2]
        extra += heard[j1:j2]
    return missing, extra, unclear


def technical(render: Path):
    info = probe(render)
    loudness = None
    black = []
    freeze = []
    stderr = subprocess.run(
        [
            ffmpeg(),
            "-hide_banner",
            "-nostats",
            "-i",
            str(render),
            "-af",
            "ebur128=framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    match = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", stderr)
    if match:
        loudness = float(match[-1])
    detect = subprocess.run(
        [
            ffmpeg(),
            "-hide_banner",
            "-i",
            str(render),
            "-vf",
            "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=0.003:d=0.5",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    for line in detect.splitlines():
        if "black_start" in line:
            black.append(line.strip())
        if "freeze_start" in line:
            freeze.append(line.strip())
    return info, loudness, black, freeze


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify a cutroom render.")
    parser.add_argument("workspace")
    parser.add_argument("--v", type=int, default=None)
    parser.add_argument("--file", default=None)
    parser.add_argument("--skip-words", action="store_true")
    parser.add_argument("--lang", default=None)
    parser.add_argument("--model", default=None, help="Whisper model for the word check")
    args = parser.parse_args()

    workspace = Path(args.workspace).expanduser().resolve()
    plan_path = workspace / "plan.json"
    edl_path = workspace / "cuts" / "edl.json"
    if plan_path.exists():
        plan = json_load(plan_path)
    elif edl_path.exists():
        plan = json_load(edl_path)
        plan.setdefault("name", workspace.name)
    else:
        raise SystemExit("missing plan.json and cuts/edl.json")

    render = render_path(workspace, plan, args)
    if not render.exists():
        raise SystemExit(f"render not found: {render}")
    info = probe(render)
    expected, cuts = expected_words(workspace, plan)
    inside = sound_test(workspace, plan)
    missing, extra, unclear = [], [], []
    heard = None
    word_error = None
    if not args.skip_words and expected:
        heard, word_error = heard_words(workspace, render, cuts, args.lang, args.model)
        if heard is not None:
            missing, extra, unclear = compare(expected, heard, cuts)
    tech_info, loudness, black, freeze = technical(render)

    # A static type card is intentionally frozen. Do not report it as a defect.
    card_intervals = [
        (float(beat.get("at", 0)), float(beat.get("until", 0)))
        for beat in (plan.get("beats") or [])
        if str(beat.get("stage", "face")).lower() != "face"
    ]

    def on_card(line: str) -> bool:
        match = re.search(r"(?:freeze_start|black_start):\s*([\d.]+)", line)
        if not match or not card_intervals:
            return False
        at = float(match.group(1))
        return any(a - 0.25 <= at <= b + 0.25 for a, b in card_intervals)

    freeze = [line for line in freeze if not on_card(line)]
    black = [line for line in black if not on_card(line)]

    format_name = plan.get("format", "reel")
    warnings = []
    duration = tech_info["duration"]
    if format_name == "reel" and not (15 <= duration <= 95):
        warnings.append(f"Reel runtime is {timecode(duration)}; the 20-90 s window is the target.")
    if format_name == "film" and duration < 150:
        warnings.append(f"Film runtime is {timecode(duration)}; under 2:30 usually wants to be a reel.")
    if loudness is not None and not (-16 <= loudness <= -12):
        warnings.append(f"Integrated loudness is {loudness:.1f} LUFS; target is -14 ±2.")
    if black:
        warnings.append(f"{len(black)} black stretch(es) over 0.5 s.")
    if freeze:
        warnings.append(f"{len(freeze)} frozen stretch(es) over 0.5 s.")

    lines = [
        f"# Proof — {render.name}",
        "",
        f"**{timecode(duration)} · {tech_info['w']}×{tech_info['h']} · {tech_info['fps']:.2f} fps**",
        "",
    ]
    if heard is None and word_error:
        lines += [f"Word check skipped: {word_error}", ""]
    elif heard is not None:
        present = 100 * (1 - len(missing) / max(1, len(expected)))
        lines += [
            f"**{present:.1f}% of kept words heard** · "
            f"**{len(inside)} cut(s) inside sound** · "
            f"**{len(extra)} unexpected word(s)** · "
            f"**{len(unclear)} mishearing(s)**",
            "",
        ]
    else:
        lines += [f"**{len(inside)} cut(s) inside sound** (word check skipped)", ""]

    if inside:
        lines += ["## Cuts that land inside sound", ""]
        for clip, at, side, word in inside:
            lines.append(f"- {clip} {timecode(at)} at the {side} of a piece ({' '.join(word) or 'word'})")
        lines.append("")
    if missing:
        lines += ["## Missing (expected but not heard)", ""]
        for item in missing:
            near = " <- at a cut" if min((abs(item["time"] - cut) for cut in cuts), default=9) < 0.4 else ""
            lines.append(f"- render {timecode(item['time'])} (source {item['clip']} {timecode(item['source'])}): \"{item['text']}\"{near}")
        lines.append("")
    if extra:
        lines += ["## Heard but not in the cut", ""]
        for item in extra:
            lines.append(f"- render {timecode(item['time'])}: \"{item['text']}\"")
        lines.append("")
    if unclear:
        lines += ["## Mishearings (usually mumbling, not a cut problem)", ""]
        for item, expected_text, heard_text in unclear:
            lines.append(f"- render {timecode(item[1])}: cut \"{expected_text}\" / heard \"{heard_text}\"")
        lines.append("")
    lines += ["## Technical", ""]
    lines.append(f"- Duration: {timecode(duration)}")
    lines.append(f"- Frame: {tech_info['w']}×{tech_info['h']} at {tech_info['fps']:.2f} fps")
    lines.append(f"- Loudness: {f'{loudness:.1f} LUFS' if loudness is not None else 'not measured'}")
    lines.append(f"- Black stretches over 0.5 s: {len(black)}")
    lines.append(f"- Frozen stretches over 0.5 s: {len(freeze)}")
    lines.append("")
    if warnings:
        lines += ["## Warnings", ""] + [f"- {warning}" for warning in warnings] + [""]
    if heard is not None and not (missing or extra or inside or warnings):
        lines += ["**Clean:** every kept word is present, nothing extra got in, no cut lands inside the voice.", ""]
    lines += [
        "## Read this against the frames",
        "",
        "- [ ] Text over the face, eyes or hands.",
        "- [ ] Empty plates or cramped layouts.",
        "- [ ] A context scene that does not match the line.",
        "- [ ] The first 3 s without sound.",
        "- [ ] The last 2 s for a dead tail.",
        "",
    ]

    cuts_dir = workspace / "cuts"
    cuts_dir.mkdir(exist_ok=True)
    report = cuts_dir / f"verify_{render.stem}.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:4]))
    print(f"See {report}")


if __name__ == "__main__":
    main()
