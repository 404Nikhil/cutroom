#!/usr/bin/env python3
"""Build a contact sheet of the moments that decide whether the edit works.

Usage:
    python scripts/stills.py <workspace> [--plan plan.json] [--file out/name.mp4]
                              [--at 1.2,4.5] [--cols 4] [--out out/stills.jpg]

By default it samples every beat, type event and scene boundary and labels each frame with its
time and stage. Open the sheet and check text over the face, empty plates, cramped layouts and
cards that do not match the line.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from common import ffmpeg, json_load, timecode

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = ImageDraw = ImageFont = None


def font(size: int):
    for path in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_path(workspace: Path, plan: dict, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        return path if path.is_absolute() else workspace / path
    name = plan.get("name") or workspace.name
    for candidate in (workspace / "out" / f"{name}.mp4", workspace / "out" / f"{name}_draft.mp4"):
        if candidate.exists():
            return candidate
    candidates = sorted((workspace / "out").glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if candidates:
        return candidates[0]
    raise SystemExit("no render found in out/")


def main() -> None:
    parser = argparse.ArgumentParser(description="Make a labelled contact sheet.")
    parser.add_argument("workspace")
    parser.add_argument("--plan", default="plan.json")
    parser.add_argument("--file", default=None)
    parser.add_argument("--at", default=None, help="comma-separated seconds")
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    if Image is None:
        raise SystemExit("stills.py needs Pillow. Run `sh setup.sh` in the cutroom folder.")

    workspace = Path(args.workspace).expanduser().resolve()
    plan_path = Path(args.plan)
    if not plan_path.is_absolute():
        plan_path = workspace / plan_path
    plan = json_load(plan_path) if plan_path.exists() else {}
    render = render_path(workspace, plan, args.file)
    out_path = Path(args.out) if args.out else workspace / "out" / "stills.jpg"
    if not out_path.is_absolute():
        out_path = workspace / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    moments = []
    if args.at:
        for value in args.at.split(","):
            moments.append((float(value.strip()), "manual"))
    else:
        for beat in plan.get("beats") or []:
            moments.append((float(beat.get("at", 0)) + 0.25, str(beat.get("stage", "face"))))
            if beat.get("until"):
                moments.append((max(0.0, float(beat["until"]) - 0.15), str(beat.get("stage", "face")) + " end"))
        for event in plan.get("type") or []:
            moments.append((float(event.get("at", 0)) + 0.10, "type:" + str(event.get("style", "slam"))))
    seen = set()
    unique = []
    for at, label in moments:
        key = round(at, 2)
        if key not in seen:
            seen.add(key)
            unique.append((at, label))
    if not unique:
        unique = [(0.5, "start")]

    thumb_w = 360
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        frames = []
        for index, (at, label) in enumerate(unique):
            frame = tmp_path / f"{index:03d}.png"
            subprocess.run(
                [ffmpeg(), "-v", "error", "-y", "-ss", f"{max(0.0, at):.3f}", "-i", str(render), "-frames:v", "1", str(frame)],
                check=True,
            )
            if frame.exists():
                frames.append((frame, at, label))
        if not frames:
            raise SystemExit("could not extract any stills")

        first = Image.open(frames[0][0]).convert("RGB")
        aspect = first.height / first.width
        thumb_h = max(2, round(thumb_w * aspect))
        label_h = 34
        cols = max(1, args.cols)
        rows = (len(frames) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * thumb_w, rows * (thumb_h + label_h)), (16, 18, 22))
        draw = ImageDraw.Draw(sheet)
        label_font = font(16)
        for index, (frame_path, at, label) in enumerate(frames):
            image = Image.open(frame_path).convert("RGB").resize((thumb_w, thumb_h))
            x = (index % cols) * thumb_w
            y = (index // cols) * (thumb_h + label_h)
            sheet.paste(image, (x, y))
            draw.rectangle((x, y + thumb_h, x + thumb_w, y + thumb_h + label_h), fill=(16, 18, 22))
            draw.text((x + 8, y + thumb_h + 7), f"{timecode(at)}  {label}", font=label_font, fill=(230, 230, 225))
        sheet.save(out_path, quality=90)
    print(f"wrote {out_path} ({len(frames)} frames)")


if __name__ == "__main__":
    main()
