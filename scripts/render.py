#!/usr/bin/env python3
"""Render cutroom's plan.json to a video.

Usage:
    python scripts/render.py <workspace> --draft
    python scripts/render.py <workspace> [--v 2] [--width 1080] [--no-captions] [--no-music]

The cut is rendered piece by piece with exact frame counts and uncompressed audio, then joined by
decoding. Captions, music and loudness are applied in one final pass.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path

import scenes
import sfx as sfxlib
from common import ffmpeg, json_load, probe

NUMBER_WORDS = {
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "hundred",
    "thousand",
    "million",
    "billion",
    "lakh",
    "crore",
    "percent",
}
KEY_WORDS = NUMBER_WORDS | {
    "but",
    "actually",
    "instead",
    "never",
    "always",
    "wrong",
    "mistake",
    "truth",
    "secret",
    "stop",
    "best",
    "worst",
    "first",
    "last",
}


def hex_to_ass(value: str) -> str:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        value = "FFFFFF"
    r, g, b = value[0:2], value[2:4], value[4:6]
    return f"&H00{b}{g}{r}&"


def ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


def source_path(workspace: Path, clip: str) -> Path:
    return workspace / "raw" / clip


def output_size(plan: dict, draft: bool, override: int | None) -> tuple[int, int]:
    base_w = int(plan.get("width") or 1080)
    base_h = int(plan.get("height") or 1920)
    if override:
        width = override
    elif draft:
        width = 640
    else:
        width = base_w
    height = max(2, round(width * base_h / base_w / 2) * 2)
    return width, height


def fit_filter(sw: int, sh: int, W: int, H: int, zoom: float, focus: float) -> str:
    """Return a filter that fits one source frame into W x H without distortion."""
    target_ar = W / H
    source_ar = sw / sh if sh else target_ar
    zoom = max(1.0, float(zoom))
    focus = min(1.0, max(0.0, float(focus)))
    if source_ar > target_ar:
        crop_h = max(2, round(sh / zoom))
        crop_w = max(2, round(crop_h * target_ar))
        crop_w = min(sw, crop_w)
        crop_h = min(sh, crop_h)
        x = round((sw - crop_w) * focus)
        y = round((sh - crop_h) * 0.5)
        return (
            f"crop={crop_w}:{crop_h}:{x}:{y},"
            f"scale={W}:{H}:flags=lanczos,setsar=1"
        )
    if source_ar < target_ar:
        # Taller than the target: put a blurred fill behind the real frame instead of black bars.
        return (
            "split=2[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=22:2[bg2];"
            f"[fg]scale={round(W * zoom)}:{round(H * zoom)}:force_original_aspect_ratio=decrease:flags=lanczos[fg2];"
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    crop_w = max(2, round(sw / zoom))
    crop_h = max(2, round(sh / zoom))
    x = round((sw - crop_w) * focus)
    y = round((sh - crop_h) * 0.5)
    return f"crop={crop_w}:{crop_h}:{x}:{y},scale={W}:{H}:flags=lanczos,setsar=1"


def grade_filter(grade: str) -> str:
    if grade == "warm":
        return "eq=contrast=1.03:saturation=1.06:gamma_r=1.03:gamma_b=0.98"
    if grade == "punchy":
        return "eq=contrast=1.08:saturation=1.10"
    if grade == "none":
        return ""
    return "eq=contrast=1.03:saturation=1.04:brightness=0.004"


def audio_filter(duration: float, speed: float, has_audio: bool) -> str:
    source = "[0:a]" if has_audio else "[1:a]"
    chain = f"{source}aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    if abs(speed - 1.0) > 0.001:
        chain += f",atempo={speed:.4f}"
    fade_out = max(0.0, duration - 0.02)
    chain += (
        f",apad,atrim=0:{duration:.4f},"
        f"afade=t=in:st=0:d=0.012,afade=t=out:st={fade_out:.4f}:d=0.02[au]"
    )
    return chain


def render_piece(
    source: Path,
    start: float,
    end: float,
    out: Path,
    W: int,
    H: int,
    fps: int,
    speed: float,
    zoom: float,
    focus: float,
    grade: str,
    has_audio: bool,
    info: dict,
) -> int:
    duration = max(0.02, (end - start) / speed)
    frames = max(1, round(duration * fps))
    actual = frames / fps
    video = f"[0:v]trim=start=0:end={end - start:.4f},setpts=(PTS-STARTPTS)/{speed:.6f},fps={fps}"
    video += "," + fit_filter(info["w"], info["h"], W, H, zoom, focus)
    if grade_filter(grade):
        video += "," + grade_filter(grade)
    video += ",format=yuv420p[v]"
    filter_complex = video + ";" + audio_filter(actual, speed, has_audio)

    cmd = [ffmpeg(), "-v", "error", "-y", "-ss", f"{start:.4f}", "-t", f"{end - start + 0.05:.4f}", "-i", str(source)]
    if not has_audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    cmd += [
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[au]",
        "-frames:v",
        str(frames),
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    return frames


def join_parts(parts: list[Path], out: Path, fps: int, crf: int, preset: str, final_audio: bool) -> None:
    inputs = [item for part in parts for item in ("-i", str(part))]
    graph = "".join(f"[{i}:v]setsar=1[v{i}];" for i in range(len(parts)))
    graph += "".join(f"[v{i}][{i}:a]" for i in range(len(parts)))
    graph += f"concat=n={len(parts)}:v=1:a=1[v][a]"
    cmd = [
        ffmpeg(),
        "-v",
        "error",
        "-y",
        *inputs,
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-crf",
        str(crf),
        "-preset",
        preset,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "pcm_s16le" if not final_audio else "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(out),
    ]
    subprocess.run(cmd, check=True)


def build_ass(workspace: Path, plan: dict, W: int, H: int) -> Path | None:
    settings = plan.get("captions") or {}
    mode = settings.get("mode", "off")
    type_events = plan.get("type") or []
    if mode == "off" and not type_events:
        return None

    words_by_clip = {}
    words_path = workspace / "audio" / "words.json"
    if words_path.exists():
        words_by_clip = json_load(words_path)
    keep = plan.get("keep") or []
    speed = float(plan.get("speed", 1.0))
    max_words = int(settings.get("max_words", 3))
    output_words: list[dict] = []
    cursor = 0.0
    for piece_index, piece in enumerate(keep):
        duration = max(0.0, (piece["out"] - piece["in"]) / speed)
        clip_words = words_by_clip.get(piece["clip"], [])
        for word in clip_words:
            start, end, text = float(word[0]), float(word[1]), str(word[2])
            midpoint = (start + end) / 2
            if not (piece["in"] + 0.02 <= midpoint <= piece["out"] - 0.02):
                continue
            out_start = cursor + max(0.0, (start - piece["in"]) / speed)
            out_end = cursor + min(duration, (end - piece["in"]) / speed)
            if out_end > out_start:
                output_words.append(
                    {
                        "start": out_start,
                        "end": out_end,
                        "text": text,
                        "piece": piece_index,
                        "source": piece["clip"],
                    }
                )
        cursor += duration

    card_intervals = [
        (float(beat.get("at", 0)), float(beat.get("until", 0)))
        for beat in (plan.get("beats") or [])
        if str(beat.get("stage", "face")).lower() != "face"
    ]
    groups: list[list[dict]] = []
    if mode != "off":
        current: list[dict] = []
        for word in output_words:
            flush = False
            if current:
                gap = word["start"] - current[-1]["end"]
                if (
                    word["piece"] != current[0]["piece"]
                    or gap > 0.55
                    or len(current) >= max_words
                    or word["start"] - current[0]["start"] > 3.8
                    or re.search(r"[.?!]$", current[-1]["text"])
                ):
                    flush = True
            if flush:
                groups.append(current)
                current = []
            current.append(word)
        if current:
            groups.append(current)

        # A card already carries the line. Do not stack captions on top of its own text.
        if card_intervals:
            def on_card(group):
                start = min(word["start"] for word in group)
                end = max(word["end"] for word in group)
                return any(min(end, b) - max(start, a) > 0.05 for a, b in card_intervals)

            groups = [group for group in groups if not on_card(group)]

        if mode == "key":
            include = [item.lower() for item in settings.get("include", [])]
            keyed: list[list[dict]] = []
            for group in groups:
                text = " ".join(word["text"] for word in group)
                lower = re.sub(r"[^\w\s']", " ", text.lower())
                words = set(lower.split())
                if (
                    words.intersection(KEY_WORDS)
                    or re.search(r"\d", text)
                    or any(term and term in lower for term in include)
                ):
                    keyed.append(group)
            groups = keyed

    if not groups and not type_events:
        return None

    scale = W / float(plan.get("width") or W)
    font = settings.get("font", "Arial")
    size = max(18, round(int(settings.get("size", 64)) * scale))
    margin = max(12, round(int(settings.get("margin", 220)) * scale))
    outline = max(2, round(4 * scale))
    accent = hex_to_ass(settings.get("accent", "#F0412B"))
    white = "&H00FFFFFF&"
    slam_size = max(34, round(size * 1.8))
    pop_size = max(24, round(size * 0.9))
    kicker_size = max(16, round(size * 0.55))
    marker_size = max(28, round(size * 1.0))

    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Base,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},0,2,{margin},{margin},{margin},1",
        f"Style: Slam,{font},{slam_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline + 2},0,5,40,40,{max(12, round(H * 0.08))},1",
        f"Style: Pop,{font},{pop_size},&H00FFFFFF,&H00FFFFFF,&H00000000,{accent},-1,0,0,0,100,100,0,0,3,0,0,8,30,30,{max(12, round(H * 0.10))},1",
        f"Style: Kicker,{font},{kicker_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,8,30,30,{max(12, round(H * 0.07))},1",
        f"Style: Marker,{font},{marker_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},0,2,40,40,{max(12, round(H * 0.12))},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def stamp(seconds: float) -> str:
        seconds = max(0.0, seconds)
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        rest = seconds % 60
        return f"{hours}:{minutes:02d}:{rest:05.2f}"

    def rich(text: str) -> str:
        parts = str(text or "").split("*")
        out = []
        for index, part in enumerate(parts):
            if not part:
                continue
            escaped = ass_escape(part)
            if index % 2 == 1:
                out.append(f"{{\\c{accent}}}{escaped}{{\\c{white}}}")
            else:
                out.append(escaped)
        return "".join(out)

    events: list[str] = []
    for group in groups:
        group_end = max(word["end"] for word in group) + 0.10
        for index, word in enumerate(group):
            start = word["start"]
            end = group[index + 1]["start"] if index + 1 < len(group) else group_end
            if end <= start:
                end = start + 0.12
            pieces = []
            for other_index, other in enumerate(group):
                text = ass_escape(other["text"])
                if other_index == index:
                    pieces.append(f"{{\\c{accent}\\b1}}{text}{{\\c{white}\\b0}}")
                else:
                    pieces.append(text)
            events.append(
                f"Dialogue: 0,{stamp(start)},{stamp(end)},Base,,0,0,0,,{' '.join(pieces)}"
            )

    for event in type_events:
        style = str(event.get("style", "slam")).lower()
        text = str(event.get("text", ""))
        if not text:
            continue
        start = float(event.get("at", 0))
        end = float(event.get("until", start + 1.5))
        if end <= start:
            continue
        if any(min(end, b) - max(start, a) > 0.05 for a, b in card_intervals):
            continue
        pos = str(event.get("pos", "center")).lower()
        align = {"center": 5, "top": 8, "upper": 8, "bottom": 2, "lower": 2, "left": 4, "right": 6}.get(pos, 5)
        if style == "pop":
            ass_style = "Pop"
        elif style == "kicker":
            ass_style = "Kicker"
        elif style == "marker":
            ass_style = "Marker"
        else:
            ass_style = "Slam"
        body = rich(text.upper() if style == "slam" else text)
        if style == "slam":
            body = "{\\fscx70\\fscy70\\t(0,120,\\fscx100\\fscy100)}" + body
        if style == "marker":
            body = "{\\u1}" + body + "{\\u0}"
        events.append(
            f"Dialogue: 1,{stamp(start)},{stamp(end)},{ass_style},,0,0,0,,{{\\an{align}}}{body}"
        )

    path = workspace / ".overlays.ass"
    path.write_text("\n".join(header + events) + "\n", encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a cutroom plan.")
    parser.add_argument("workspace")
    parser.add_argument("--plan", default="plan.json")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--v", type=int, default=None)
    parser.add_argument("--no-captions", action="store_true")
    parser.add_argument("--no-music", action="store_true")
    parser.add_argument("--no-cards", action="store_true")
    parser.add_argument("--no-sfx", action="store_true")
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--preset", default="medium")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    workspace = Path(args.workspace).expanduser().resolve()
    plan_path = Path(args.plan)
    if not plan_path.is_absolute():
        plan_path = workspace / plan_path
    if plan_path.exists():
        plan = json_load(plan_path)
    else:
        edl_path = workspace / "cuts" / "edl.json"
        if not edl_path.exists():
            raise SystemExit(f"missing {plan_path} and {edl_path}")
        edl = json_load(edl_path)
        plan = {
            "name": workspace.name,
            "format": edl.get("format", "reel"),
            "width": 1080,
            "height": 1920 if edl.get("format") == "reel" else 1080,
            "fps": 30,
            "speed": edl.get("speed", 1.0),
            "keep": edl.get("keep", []),
            "captions": {"mode": "off"},
            "music": None,
        }

    keep = plan.get("keep") or []
    if not keep:
        raise SystemExit("plan has no keep pieces")
    sources = [source_path(workspace, piece["clip"]) for piece in keep]
    for source in sources:
        if not source.exists():
            raise SystemExit(f"missing source: {source}")

    first = probe(sources[0])
    fps = int(round(float(plan.get("fps") or first["fps"] or 30)))
    W, H = output_size(plan, args.draft, args.width)
    speed = float(plan.get("speed", 1.0))
    name = plan.get("name") or workspace.name
    out_dir = workspace / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.out:
        final = Path(args.out)
        if not final.is_absolute():
            final = workspace / final
    elif args.v:
        final = out_dir / f"{name}_v{args.v}.mp4"
    elif args.draft:
        final = out_dir / f"{name}_draft.mp4"
    else:
        final = out_dir / f"{name}.mp4"

    work = workspace / ".work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    parts: list[Path] = []
    info_cache: dict[str, dict] = {}

    for index, (piece, source) in enumerate(zip(keep, sources)):
        part = work / f"{index:04d}.mov"
        info = info_cache.setdefault(str(source), probe(source))
        render_piece(
            source,
            float(piece["in"]),
            float(piece["out"]),
            part,
            W,
            H,
            fps,
            speed,
            float(piece.get("zoom", 1.0)),
            float(piece.get("focus", 0.5)),
            str(plan.get("grade", "clean")),
            bool(info.get("audio")),
            info,
        )
        parts.append(part)
        print(f"\r{index + 1}/{len(keep)} pieces", end="", flush=True)
    print()

    batch = 100
    if len(parts) > batch:
        middles = []
        for start in range(0, len(parts), batch):
            middle = work / f"batch_{start // batch:03d}.mov"
            join_parts(parts[start : start + batch], middle, fps, 12 if W <= 854 else 15, "veryfast", False)
            middles.append(middle)
        parts = middles

    concat = work / "concat.mov"
    join_parts(parts, concat, fps, 14 if W <= 854 else 16, "veryfast", False)

    ass_plan = dict(plan)
    if args.no_captions:
        ass_plan["captions"] = {"mode": "off"}
    ass_file = build_ass(workspace, ass_plan, W, H)
    try:
        ff = ffmpeg(need_ass=bool(ass_file))
    except SystemExit as exc:
        if ass_file:
            print(f"{exc}\nRendering without burned type/captions.")
            ass_file = None
            ff = ffmpeg()
        else:
            raise

    cards = [] if args.no_cards else scenes.render_cards(plan, W, H, work / "cards", workspace)
    music = plan.get("music") if not args.no_music else None
    has_music = bool(music and music.get("file"))
    music_path = None
    if has_music:
        music_path = Path(music["file"])
        if not music_path.is_absolute():
            music_path = workspace / music_path
        if not music_path.exists():
            print(f"music not found: {music_path}; rendering without it")
            has_music = False

    # Inputs: 0 = base, then music, SFX, B-roll and cards.
    inputs: list[tuple[Path, list[str]]] = []
    input_index = 1
    music_index = None
    if has_music and music_path:
        inputs.append((music_path, ["-stream_loop", "-1"]))
        music_index = input_index
        input_index += 1

    sfx_events = [] if args.no_sfx else (plan.get("sfx") or [])
    sfx_paths = sfxlib.ensure(work / "sfx", {str(event.get("name", "")) for event in sfx_events if not event.get("file")})
    sfx_inputs = []
    for event in sfx_events:
        if event.get("file"):
            path = Path(event["file"])
            if not path.is_absolute():
                path = workspace / path
        else:
            path = sfx_paths.get(str(event.get("name", "")))
        if not path or not path.exists():
            continue
        inputs.append((path, []))
        sfx_inputs.append((event, input_index))
        input_index += 1

    brolls = []
    for beat in plan.get("beats") or []:
        if str(beat.get("stage", "")).lower() != "broll":
            continue
        props = beat.get("props") or {}
        clip = props.get("clip")
        if not clip:
            continue
        path = Path(clip)
        if not path.is_absolute():
            path = workspace / path
        if not path.exists():
            print(f"broll not found: {path}; skipping")
            continue
        inputs.append((path, ["-stream_loop", "-1"]))
        brolls.append((beat, input_index, path))
        input_index += 1

    for card in cards:
        inputs.append((Path(card["path"]), ["-loop", "1"]))
        card["input"] = input_index
        input_index += 1

    duration = float(probe(concat)["duration"])
    filters: list[str] = []

    # Video: base -> B-roll overlays -> cards -> type/captions.
    current = "[0:v]"
    video_steps = 0
    for beat, idx, path in brolls:
        start = float(beat.get("at", 0))
        end = float(beat.get("until", start + 3))
        info = probe(path)
        chain = fit_filter(info["w"], info["h"], W, H, 1.0, 0.5)
        label = f"[broll{video_steps}]"
        filters.append(
            f"[{idx}:v]trim=start=0:end={max(0.05, end - start):.3f},setpts=PTS-STARTPTS,"
            f"fps={fps},{chain},format=yuv420p{label}"
        )
        out_label = f"[vb{video_steps}]"
        filters.append(f"{current}{label}overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'{out_label}")
        current = out_label
        video_steps += 1

    for card in cards:
        idx = card["input"]
        label = f"[card{video_steps}]"
        fade_start = max(0.0, card["start"])
        fade_end = max(fade_start, card["end"] - 0.15)
        filters.append(
            f"[{idx}:v]format=rgba,"
            f"fade=t=in:st={fade_start:.3f}:d=0.15:alpha=1,"
            f"fade=t=out:st={fade_end:.3f}:d=0.15:alpha=1{label}"
        )
        out_label = f"[vc{video_steps}]"
        filters.append(
            f"{current}{label}overlay={card['x']}:{card['y']}:"
            f"enable='between(t,{card['start']:.3f},{card['end']:.3f})'{out_label}"
        )
        current = out_label
        video_steps += 1

    if ass_file:
        filters.append(f"{current}ass=filename=.overlays.ass[vout]")
        video_map = "[vout]"
    elif video_steps:
        video_map = current
    else:
        video_map = "0:v"

    # Audio: voice -> optional music duck -> SFX -> loudness.
    voice_filter = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    if plan.get("clean_audio"):
        voice_filter = "highpass=f=70,lowpass=f=15000," + voice_filter
    labels: list[str] = []
    if has_music and music_index is not None:
        db = float(music.get("db", -12))
        duck = bool(music.get("duck", True))
        filters.append(f"[0:a]{voice_filter},asplit=2[voice][side]")
        filters.append(
            f"[{music_index}:a]volume={db}dB,aresample=48000,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo[bed]"
        )
        if duck:
            filters.append("[bed][side]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[ducked]")
            labels += ["[voice]", "[ducked]"]
        else:
            labels += ["[voice]", "[bed]"]
    else:
        filters.append(f"[0:a]{voice_filter}[voice]")
        labels.append("[voice]")

    for sfx_index, (event, idx) in enumerate(sfx_inputs):
        db = float(event.get("db", -14))
        delay_ms = max(0, round(float(event.get("at", 0)) * 1000))
        label = f"[sfx{sfx_index}]"
        filters.append(
            f"[{idx}:a]volume={db}dB,aresample=48000,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},atrim=0:{duration:.3f}{label}"
        )
        labels.append(label)

    if len(labels) > 1:
        filters.append(
            "".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
    else:
        filters.append(f"{labels[0]}loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    cmd = [ff, "-v", "error", "-y", "-i", str(concat)]
    for path, options in inputs:
        cmd += [*options, "-i", str(path)]
    cmd += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        video_map,
        "-map",
        "[aout]",
        "-t",
        f"{duration:.3f}",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-crf",
        str(23 if args.draft else args.crf),
        "-preset",
        "veryfast" if args.draft else args.preset,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(final),
    ]
    subprocess.run(cmd, cwd=workspace, check=True)
    shutil.rmtree(work, ignore_errors=True)
    overlay_path = workspace / ".overlays.ass"
    if overlay_path.exists():
        overlay_path.unlink()
    print(f"wrote {final} ({W}x{H}, {fps} fps, {len(cards)} cards)")


if __name__ == "__main__":
    main()
