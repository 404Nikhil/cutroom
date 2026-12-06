#!/usr/bin/env python3
"""Write the upload copy for a cutroom edit.

Usage:
    python scripts/chapters.py <workspace> [--plan plan.json] [--min 90]

For a film it writes YouTube chapters, a description skeleton, tags and a thumbnail prompt.
For a reel it writes a caption, cover-frame note and handle. Nothing is invented: chapter titles
come from the creator's own lines.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import json_load, timecode


def short(text: str, count: int = 7) -> str:
    words = [word for word in re.split(r"\s+", str(text or "").strip()) if word]
    return " ".join(words[:count]).strip(".,!?;:")


def stamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Write chapters and upload copy.")
    parser.add_argument("workspace")
    parser.add_argument("--plan", default="plan.json")
    parser.add_argument("--min", type=float, default=90, help="minimum chapter length in seconds")
    args = parser.parse_args()

    workspace = Path(args.workspace).expanduser().resolve()
    plan_path = Path(args.plan)
    if not plan_path.is_absolute():
        plan_path = workspace / plan_path
    plan = json_load(plan_path)
    beats = plan.get("beats") or []
    title = plan.get("title") or plan.get("name") or workspace.name
    handle = plan.get("handle") or "@yourhandle"
    lines = [f"# Upload copy — {title}", ""]

    if str(plan.get("format", "reel")) == "reel":
        hook = short(beats[0]["text"], 12) if beats else title
        lines += [
            "## Caption",
            "",
            hook,
            "",
            f"Handle: {handle}",
            f"Cover frame: {timecode(float(beats[0].get('at', 0)) + 0.4) if beats else '0:00.40'}",
            "",
            "## Cover note",
            "",
            "Use a finished frame, not a title card. The creator's face, one object and 2–4 words.",
            "",
        ]
    else:
        chapters = []
        if beats:
            chapters.append((0.0, short(beats[0]["text"], 8)))
        last_at = -10_000
        for beat in beats[1:]:
            at = float(beat.get("at", 0))
            if at - last_at < args.min:
                continue
            props = beat.get("props") or {}
            if str(props.get("kind", "")).lower() == "chapter":
                chapters.append((at, short(props.get("title") or beat.get("text", ""), 8)))
                last_at = at
            elif at - (chapters[-1][0] if chapters else 0) >= args.min:
                chapters.append((at, short(beat.get("text", ""), 8)))
                last_at = at
        hook = " ".join(short(beat.get("text", ""), 12) for beat in beats[:2]).strip()
        lines += [
            "## Title",
            "",
            title,
            "",
            "## Description",
            "",
            hook,
            "",
            "In this video:",
        ]
        for _, chapter_title in chapters[1:6]:
            lines.append(f"- {chapter_title}")
        lines += ["", "## Chapters", ""]
        for at, chapter_title in chapters:
            lines.append(f"{stamp(at)} {chapter_title}")
        stop = {
            "this", "that", "with", "from", "your", "video", "here", "there", "what", "when",
            "have", "just", "like", "they", "them", "then", "the", "and", "for", "you", "are",
            "was", "were", "will", "can", "not", "but", "all", "our", "his", "her", "its",
        }
        tags = sorted(
            {
                word.lower()
                for word in re.findall(
                    r"[A-Za-z][A-Za-z0-9+-]{2,}",
                    " ".join(beat.get("text", "") for beat in beats),
                )
                if word.lower() not in stop
            }
        )[:20]
        lines += [
            "",
            "## Tags",
            "",
            ", ".join(tags),
            "",
            "## Thumbnail prompt",
            "",
            "Use the creator's real face, one big expression, one object and 2–4 words. Keep the same accent colour as the edit.",
            "",
            "## Credits",
            "",
            "- Music: <!-- name / licence / link -->",
            "- Pages or screenshots shown: <!-- list -->",
            "",
        ]
    output = workspace / "out" / "upload.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
