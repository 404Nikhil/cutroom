#!/usr/bin/env python3
"""One command for the whole cutroom baseline.

Usage:
    python scripts/run.py <workspace> --format reel|film [--target 45] [--handle @you]
                            [--lang en] [--model NAME] [--music assets/bed.mp3]
                            [--final] [--skip-word-check] [--retranscribe]

It runs transcribe -> assemble -> plan -> render -> verify -> stills -> chapters. This is the
baseline, not the final judgement: read `cuts/cut_sheet.md` and `plan.md`, fix the lines and the
cards, then run the render again. Every stage can be run on its own; see PIPELINE.md.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def step(args: list[str], label: str) -> None:
    print(f"\n== {label} ==", flush=True)
    result = subprocess.run([sys.executable, *args], cwd=HERE)
    if result.returncode != 0:
        raise SystemExit(f"{label} failed with exit {result.returncode}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the complete cutroom baseline.")
    parser.add_argument("workspace")
    parser.add_argument("--format", choices=["reel", "film"], required=True)
    parser.add_argument("--target", type=float, default=None)
    parser.add_argument("--handle", default="@yourhandle")
    parser.add_argument("--lang", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--music", default=None)
    parser.add_argument("--final", action="store_true", help="render the final instead of a draft")
    parser.add_argument("--retranscribe", action="store_true")
    parser.add_argument("--skip-word-check", action="store_true")
    args = parser.parse_args()

    workspace = Path(args.workspace).expanduser().resolve()
    if not (workspace / "raw").exists():
        raise SystemExit(f"{workspace} has no raw/ folder; run new_workspace.sh first")

    if args.retranscribe or not (workspace / "audio" / "words.json").exists():
        cmd = [str(HERE / "transcribe.py"), str(workspace)]
        if args.lang:
            cmd += ["--lang", args.lang]
        if args.model:
            cmd += ["--model", args.model]
        step(cmd, "transcribe")
    else:
        print("== transcribe ==\nusing existing audio/words.json")

    step([str(HERE / "assemble.py"), str(workspace), "--format", args.format], "assemble")
    plan_cmd = [str(HERE / "plan.py"), str(workspace), "--format", args.format, "--handle", args.handle]
    if args.target:
        plan_cmd += ["--target", str(args.target)]
    step(plan_cmd, "direct")

    if args.music:
        plan_path = workspace / "plan.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        plan["music"] = {
            "file": args.music,
            "db": -12 if args.format == "reel" else -18,
            "duck": True,
        }
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"music: {args.music}")

    render_cmd = [str(HERE / "render.py"), str(workspace)]
    if not args.final:
        render_cmd.append("--draft")
    step(render_cmd, "render")

    plan_data = json.loads((workspace / "plan.json").read_text(encoding="utf-8"))
    name = plan_data.get("name") or workspace.name
    render_file = workspace / "out" / (f"{name}.mp4" if args.final else f"{name}_draft.mp4")

    verify_cmd = [str(HERE / "verify.py"), str(workspace), "--file", str(render_file)]
    if args.model:
        verify_cmd += ["--model", args.model]
    if args.lang:
        verify_cmd += ["--lang", args.lang]
    if args.skip_word_check:
        verify_cmd.append("--skip-words")
    step(verify_cmd, "proof")

    step([str(HERE / "stills.py"), str(workspace), "--file", str(render_file)], "stills")
    step([str(HERE / "chapters.py"), str(workspace)], "upload copy")

    print("\n== done ==")
    print(f"workspace: {workspace}")
    print(f"video:     {workspace / 'out'}")
    print(f"brief:     {workspace / 'plan.md'}")
    print(f"proof:     {workspace / 'cuts'}")
    print(f"sheet:     {workspace / 'out' / 'stills.jpg'}")
    print(f"upload:    {workspace / 'out' / 'upload.md'}")
    print("\nNow read cuts/cut_sheet.md and plan.md, fix the words and cards, then render the final.")


if __name__ == "__main__":
    main()
