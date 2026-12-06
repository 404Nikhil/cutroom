#!/usr/bin/env python3
"""Word-timed, verbatim transcription for cutroom.

Workspace mode:
    python scripts/transcribe.py <workspace> [--lang en] [--model NAME] [--transcript subs.srt]

Single-file mode (used by verify.py):
    python scripts/transcribe.py --file render.mp4 --out words.json [--windows windows.json]

Why it is built this way:
- each utterance is transcribed on its own, split at pauses of 0.5 s or more. A whole-file pass
  writes a line said five times only once, so the extra takes have no words and cannot be cut;
- fillers are prompted back in, because Whisper drops "um" and "uh" by default;
- VAD trimming is off, because it eats soft word edges and fillers. Pauses are found from
  loudness in common.Voice instead;
- transcription loops are dropped: nobody says 7+ words a second.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from common import HOP, Voice, clips, ensure_dir, extract_wav, json_dump, load_wav, timecode

PROMPT = "Umm, so, uh, I was like, you know, hmm, I mean, uh, let me, umm, okay so, uh."


def _backend(model_name: str | None):
    """Return (name, model, runner) for the first installed Whisper backend."""
    try:
        import mlx_whisper  # type: ignore

        return "mlx", model_name or "mlx-community/whisper-large-v3-turbo", mlx_whisper
    except ImportError:
        pass

    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "No Whisper backend found. Run `sh setup.sh` in the cutroom folder, or pass "
            "`--transcript captions.srt` to import existing captions."
        ) from exc

    name = model_name or "medium"
    return "faster", name, WhisperModel(name, device="cpu", compute_type="int8")


def _segments(backend: str, runner, model_name: str, chunk, lang: str | None):
    if backend == "mlx":
        result = runner.transcribe(
            chunk,
            path_or_hf_repo=model_name,
            language=lang,
            word_timestamps=True,
            initial_prompt=PROMPT,
            condition_on_previous_text=False,
            verbose=None,
        )
        return [
            (
                seg["start"],
                seg["end"],
                seg["text"],
                [(w["start"], w["end"], w["word"], w.get("probability", 1.0)) for w in seg.get("words", [])],
            )
            for seg in result["segments"]
        ]

    segments, _ = runner.transcribe(
        chunk,
        language=lang,
        word_timestamps=True,
        initial_prompt=PROMPT,
        condition_on_previous_text=False,
        vad_filter=False,
        beam_size=5,
    )
    return [
        (
            seg.start,
            seg.end,
            seg.text,
            [(w.start, w.end, w.word, w.probability) for w in (seg.words or [])],
        )
        for seg in segments
    ]


def utterances(pcm, split: float = 0.5, pad: float = 0.2, longest: float = 28.0):
    """Split audio at pauses of `split` seconds or more: one window per take."""
    on = Voice(pcm).on
    regions: list[list[float]] = []
    start = None
    last = None
    for index, voiced in enumerate(on):
        if voiced:
            if start is None:
                start = index
            elif (index - last) * HOP >= split:
                regions.append([start * HOP, (last + 1) * HOP])
                start = index
            last = index
    if start is not None and last is not None:
        regions.append([start * HOP, (last + 1) * HOP])

    regions = [region for region in regions if region[1] - region[0] >= 0.12]
    windows: list[tuple[float, float]] = []
    for begin, end in regions:
        pieces = int((end - begin) // longest) + 1
        for k in range(pieces):
            windows.append((begin + k * (end - begin) / pieces, begin + (k + 1) * (end - begin) / pieces))
    duration = len(pcm) / 16000.0
    return [(max(0.0, a - pad), min(duration, b + pad)) for a, b in windows]


def transcribe_wav(wav: Path, backend: str, runner, model_name: str, lang: str | None, windows=None):
    pcm = load_wav(wav)
    words: list[list] = []
    lines: list[str] = []
    for begin, end in windows or utterances(pcm):
        chunk = pcm[int(begin * 16000) : int(end * 16000)]
        if chunk.size == 0:
            continue
        for seg_start, seg_end, text, seg_words in _segments(backend, runner, model_name, chunk, lang):
            seg_words = [w for w in seg_words if begin + w[0] < end]
            if len(seg_words) >= 6 and len(seg_words) / max(0.1, seg_words[-1][1] - seg_words[0][0]) > 7:
                lines.append(f"[{timecode(begin + seg_start)}] (dropped a transcription loop: {text.strip()[:60]}...)")
                continue
            for w_start, w_end, word, probability in seg_words:
                cleaned = word.strip()
                if cleaned:
                    words.append(
                        [
                            round(begin + w_start, 3),
                            round(min(begin + w_end, end), 3),
                            cleaned,
                            round(float(probability), 3),
                        ]
                    )
            if seg_words:
                lines.append(
                    f"[{timecode(begin + seg_start)} - {timecode(min(begin + seg_end, end))}] {text.strip()}"
                )
    return words, lines


def _parse_time(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    return float(value)


def parse_srt(path: Path) -> list[list]:
    """Import SRT/VTT. Word times are estimated by character share inside each caption."""
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    blocks = re.split(r"\n\s*\n", text.strip())
    words: list[list] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        stamp_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if stamp_index is None:
            continue
        start_raw, end_raw = lines[stamp_index].split("-->", 1)
        start = _parse_time(start_raw)
        end = _parse_time(end_raw.split()[0])
        body = re.sub(r"<[^>]+>", " ", " ".join(lines[stamp_index + 1 :]))
        body_words = [w for w in body.split() if w]
        if not body_words:
            continue
        total_chars = sum(len(w) for w in body_words) or 1
        cursor = start
        for word in body_words:
            share = (len(word) / total_chars) * max(0.01, end - start)
            words.append([round(cursor, 3), round(cursor + share, 3), word, 1.0])
            cursor += share
    return words


def import_transcript(path: Path, clip_name: str | None) -> dict:
    path = Path(path)
    if path.suffix.lower() in {".srt", ".vtt"}:
        words = parse_srt(path)
        return {clip_name or path.stem: words}
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if "words" in data and isinstance(data["words"], list):
            return {clip_name or path.stem: data["words"]}
        return data
    if isinstance(data, list):
        return {clip_name or path.stem: data}
    raise SystemExit("transcript JSON must be a list of words or a dict of clip -> words")


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcribe footage with word timings.")
    parser.add_argument("workspace", nargs="?", help="workspace folder")
    parser.add_argument("--file", help="single file to transcribe (verify mode)")
    parser.add_argument("--out", help="output JSON in --file mode")
    parser.add_argument("--windows", help="JSON list of [start, end] windows in --file mode")
    parser.add_argument("--lang", default=None, help="language code, for example en or hi")
    parser.add_argument("--model", default=None, help="Whisper model name")
    parser.add_argument("--transcript", help="import an existing .srt, .vtt or .json")
    parser.add_argument("--split", type=float, default=0.5, help="pause length that starts a new take")
    args = parser.parse_args()

    if args.file:
        if not args.out:
            raise SystemExit("--file requires --out")
        source = Path(args.file).expanduser()
        out = Path(args.out).expanduser()
        wav = out.with_suffix(".16k.wav")
        extract_wav(source, wav)
        windows = None
        if args.windows:
            windows = [tuple(pair) for pair in json.loads(Path(args.windows).read_text())]
        backend, model_name, runner = _backend(args.model)
        words, _ = transcribe_wav(wav, backend, runner, model_name, args.lang, windows)
        json_dump(out, words)
        wav.unlink(missing_ok=True)
        return

    if not args.workspace:
        raise SystemExit("usage: transcribe.py <workspace> [--lang en] [--transcript subs.srt]")
    workspace = Path(args.workspace).expanduser().resolve()
    raw = workspace / "raw"
    audio = ensure_dir(workspace / "audio")
    sources = clips(raw)
    if not sources:
        raise SystemExit(f"no video files in {raw}")

    if args.transcript:
        imported = import_transcript(Path(args.transcript).expanduser(), sources[0].name if len(sources) == 1 else None)
        json_dump(audio / "words.json", imported)
        lines = ["# imported transcript"]
        for clip, words in imported.items():
            lines.append(f"\n## {clip}")
            lines.append(" ".join(str(w[2]) for w in words))
        (audio / "transcript.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        print(f"imported {sum(len(v) for v in imported.values())} words -> {audio / 'words.json'}")
        return

    backend, model_name, runner = _backend(args.model)
    print(f"whisper: {backend} {model_name}")
    all_words: dict[str, list] = {}
    all_lines: list[str] = []
    for clip in sources:
        wav = audio / f"{clip.stem}.wav"
        extract_wav(clip, wav)
        words, lines = transcribe_wav(wav, backend, runner, model_name, args.lang)
        all_words[clip.name] = words
        all_lines.append(f"\n## {clip.name}")
        all_lines.extend(lines)
        print(f"{clip.name}: {len(words)} words")

    json_dump(audio / "words.json", all_words)
    (audio / "transcript.txt").write_text("\n".join(all_lines).strip() + "\n", encoding="utf-8")
    print(f"wrote {audio / 'words.json'} and {audio / 'transcript.txt'}")


if __name__ == "__main__":
    main()
