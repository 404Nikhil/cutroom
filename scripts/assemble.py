#!/usr/bin/env python3
"""Mechanical assembly: remove dead air, fillers, repeats, retakes and ghost words.

Usage:
    python scripts/assemble.py <workspace> --format reel|film [--gap 0.28] [--keep-fillers] [--speed 1.0]

Reads audio/words.json and audio/<clip>.wav.
Writes cuts/edl.json and cuts/cut_sheet.md.

This is the first pass, not the edit. Read the cut sheet and the transcript afterwards and make
the calls a script cannot: which take is best, which pause is a beat, which filler is a joke.
"""
from __future__ import annotations

import argparse
import re
from difflib import SequenceMatcher
from pathlib import Path

from common import Voice, clips, extract_wav, json_dump, json_load, load_wav, norm_word, number_word, timecode

FILLERS = {
    "um",
    "umm",
    "ummm",
    "uh",
    "uhh",
    "uhm",
    "erm",
    "er",
    "hmm",
    "hm",
    "mm",
    "mmm",
    "mhm",
    "ah",
    "ahh",
}
PRE_ROLL = 0.06
POST_ROLL = 0.10
PHRASE_GAP = 0.60
MIN_PIECE = 0.20

FORMAT_DEFAULTS = {
    "reel": {"gap": 0.28, "pace_low": 3.4, "pace_high": 4.2, "slow": 3.1},
    "film": {"gap": 0.38, "pace_low": 2.8, "pace_high": 3.6, "slow": 2.6},
}


def phrases_of(word_list, live, words):
    phrases: list[list[int]] = []
    current: list[int] = []
    for index in live:
        if current and words[index][0] - words[current[-1]][1] >= PHRASE_GAP:
            phrases.append(current)
            current = []
        current.append(index)
        if re.search(r"[.?!]$", words[index][2]):
            phrases.append(current)
            current = []
    if current:
        phrases.append(current)
    return phrases


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a tight first cut from word timings.")
    parser.add_argument("workspace")
    parser.add_argument("--format", choices=["reel", "film"], default="reel")
    parser.add_argument("--gap", type=float, default=None, help="longest pause kept inside a piece")
    parser.add_argument("--keep-fillers", action="store_true")
    parser.add_argument("--speed", type=float, default=1.0)
    args = parser.parse_args()

    workspace = Path(args.workspace).expanduser().resolve()
    words_path = workspace / "audio" / "words.json"
    if not words_path.exists():
        raise SystemExit(f"missing {words_path}; run transcribe.py first")
    data = json_load(words_path)
    defaults = FORMAT_DEFAULTS[args.format]
    gap = args.gap if args.gap is not None else defaults["gap"]

    edl: list[dict] = []
    sheet_rows: list[str] = []
    check_rows: list[str] = []
    total_in = 0.0
    total_out = 0.0
    total_words = 0

    for clip, raw_words in data.items():
        words = [[w[0], w[1], w[2], w[3] if len(w) > 3 else 1.0] for w in raw_words]
        if not words:
            sheet_rows += [f"## {clip}", "- no speech found. Add a visual moment by hand if it belongs.", ""]
            continue

        wav = workspace / "audio" / f"{Path(clip).stem}.wav"
        if not wav.exists():
            candidates = clips(workspace / "raw")
            source = next((p for p in candidates if p.name == clip), None)
            if source is None:
                raise SystemExit(f"missing {wav}; re-run transcribe.py")
            extract_wav(source, wav)
        voice = Voice(load_wav(wav))
        tokens = [norm_word(w[2]) for w in words]
        drop: dict[int, str] = {}

        # Ghost words: Whisper writes words into silence ("Thank you." at the end is the classic).
        for index, (start, end, _word, _probability) in enumerate(words):
            alone = (
                (index == 0 or start - words[index - 1][1] > 0.3)
                and (index + 1 == len(words) or words[index + 1][0] - end > 0.3)
            )
            if alone and voice.fraction(start - 0.1, end + 0.1) < 0.1:
                drop[index] = "ghost (no voice under it)"

        if not args.keep_fillers:
            for index, token in enumerate(tokens):
                if token in FILLERS:
                    drop.setdefault(index, "filler")

        # Repeated words or chunks ("I I", "so the so the"): keep the second.
        live = [i for i in range(len(words)) if i not in drop]
        for size in (4, 3, 2, 1):
            k = 0
            while k + 2 * size <= len(live):
                first = live[k : k + size]
                second = live[k + size : k + 2 * size]
                if (
                    all(tokens[i] for i in first)
                    and [tokens[i] for i in first] == [tokens[i] for i in second]
                    and words[second[0]][0] - words[first[-1]][1] < 1.0
                    and not any(i in drop for i in first)
                ):
                    for i in first:
                        drop[i] = "repeat"
                    k += size
                else:
                    k += 1
            live = [i for i in range(len(words)) if i not in drop]

        phrases = phrases_of(words, live, words)

        def phrase_words(phrase: list[int]) -> list[str]:
            return [number_word(tokens[i]) for i in phrase if tokens[i]]

        def similarity(a: list[str], b: list[str]) -> float:
            return SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()

        # Retakes, false starts and rephrases with the same ending: keep the later, complete take.
        # A phrase that is the keeper of an earlier retake is protected, so both takes cannot be
        # removed. Short phrases need a high match: "this is the first line" and "and this is the
        # final line" share too many words to be treated as the same take.
        protected: set[int] = set()
        for position, first in enumerate(phrases):
            if position in protected:
                continue
            first_words = phrase_words(first)
            if not first_words:
                continue
            for second_index, second in enumerate(phrases[position + 1 : position + 8], start=position + 1):
                if second_index in protected:
                    continue
                second_words = phrase_words(second)
                if not second_words:
                    continue
                distance = words[second[0]][0] - words[first[-1]][1]
                if distance > 20:
                    break
                reason = None
                if len(first_words) >= 3 and len(second_words) >= 3 and similarity(first_words, second_words) >= 0.86:
                    reason = "retake (same line again, kept the later take)"
                elif (
                    len(first_words) < len(second_words)
                    and (len(first_words) >= 2 or distance < 4)
                    and (
                        similarity(first_words, second_words[: len(first_words)]) >= 0.82
                        or (distance < 3 and len(first_words) >= 3 and similarity(first_words, second_words[: len(first_words)]) >= 0.75)
                    )
                ):
                    reason = "false start (stopped, then said it fully)"
                elif (
                    len(first_words) >= 3
                    and len(second_words) >= 3
                    and len(first_words) <= len(second_words)
                    and similarity(first_words[-3:], second_words[-3:]) >= 0.88
                    and distance < 15
                    and similarity(first_words, second_words) >= 0.55
                ):
                    reason = "rephrase (same ending, kept the later take)"
                if reason:
                    for index in first:
                        drop.setdefault(index, reason)
                    protected.add(second_index)
                    break

        kept = [i for i in range(len(words)) if i not in drop]
        runs: list[list[int]] = []
        for index in kept:
            if (
                runs
                and words[index][0] - words[runs[-1][-1]][1] < gap
                and all(j not in drop for j in range(runs[-1][-1] + 1, index))
            ):
                runs[-1].append(index)
            else:
                runs.append([index])

        pieces: list[dict] = []
        for run in runs:
            first, last = run[0], run[-1]
            lower_bound = words[first - 1][1] if first > 0 else 0.0
            upper_bound = words[last + 1][0] if last + 1 < len(words) else words[last][1] + 1.0
            start = max(voice.onset(words[first][0]) - PRE_ROLL, lower_bound, 0.0)
            end = min(voice.offset(words[last][1]) + POST_ROLL, upper_bound)

            # No real gap at an edge: cut at the quietest point instead of slicing a word.
            if voice.is_on(start) and first > 0:
                start = voice.quietest(max(lower_bound, start - 0.08), min(words[first][0] + 0.02, start + 0.06))
            if voice.is_on(end) and last + 1 < len(words):
                end = voice.quietest(max(words[last][1] - 0.02, end - 0.06), min(upper_bound, end + 0.08)) + 0.01
            if end <= start:
                start, end = words[first][0], words[last][1]

            # A pause hidden inside one long Whisper "word" still gets cut.
            segments: list[tuple[float, float]] = []
            cursor = start
            for silence_start, silence_end in voice.silences(start + PRE_ROLL, end - POST_ROLL, gap + 0.15):
                segments.append((cursor, silence_start + POST_ROLL))
                cursor = silence_end - PRE_ROLL
            segments.append((cursor, end))

            for begin, finish in segments:
                if finish - begin < MIN_PIECE:
                    continue
                text = " ".join(
                    word[2]
                    for word in words[run[0] : run[-1] + 1]
                    if begin <= (word[0] + word[1]) / 2 <= finish
                ).strip()
                if pieces and begin <= pieces[-1]["out"] + 0.02:
                    pieces[-1]["out"] = round(finish, 3)
                    pieces[-1]["text"] = (pieces[-1]["text"] + " " + text).strip()
                else:
                    pieces.append({"clip": clip, "in": round(begin, 3), "out": round(finish, 3), "text": text})

        edl.extend(pieces)

        span_in = words[-1][1] - words[0][0]
        span_out = sum(piece["out"] - piece["in"] for piece in pieces)
        kept_words = sum(1 for index in kept if tokens[index])
        total_in += span_in
        total_out += span_out
        total_words += kept_words

        rows: list[tuple[float, str]] = []
        index = 0
        while index < len(words):
            if index in drop:
                end_index = index
                while end_index + 1 < len(words) and drop.get(end_index + 1) == drop[index]:
                    end_index += 1
                rows.append(
                    (
                        words[index][0],
                        f"- {timecode(words[index][0])}  cut {drop[index]}: "
                        f"\"{' '.join(word[2] for word in words[index : end_index + 1])}\"",
                    )
                )
                index = end_index + 1
            else:
                index += 1
        for current, following in zip(pieces, pieces[1:]):
            if following["in"] - current["out"] >= 1.0:
                rows.append(
                    (
                        current["out"],
                        f"- {timecode(current['out'])}  cut {following['in'] - current['out']:.1f}s pause",
                    )
                )
        for index in kept:
            if tokens[index] and words[index][3] < 0.4:
                check_rows.append(
                    f"- {clip} {timecode(words[index][0])}: \"{words[index][2]}\" (low confidence; may be misheard)"
                )

        sheet_rows.append(
            f"## {clip}\n"
            f"{timecode(span_in)} of speech -> {timecode(span_out)}, {len(pieces)} pieces, "
            f"{(kept_words / span_out) if span_out else 0:.1f} words/sec after cuts\n"
        )
        sheet_rows.extend(row for _, row in sorted(rows))
        sheet_rows.append("")

    cuts_dir = workspace / "cuts"
    cuts_dir.mkdir(parents=True, exist_ok=True)
    json_dump(
        cuts_dir / "edl.json",
        {"format": args.format, "gap": gap, "speed": args.speed, "keep": edl},
    )

    pace = total_words / total_out if total_out else 0.0
    head = [
        f"# Cut sheet — {args.format.upper()}",
        "",
        f"**{timecode(total_in)} -> {timecode(total_out)}** "
        f"({100 * (1 - total_out / total_in) if total_in else 0:.0f}% removed), "
        f"{len(edl)} pieces, {pace:.1f} words/sec.",
        "",
    ]
    if pace and pace < defaults["slow"]:
        suggested = min(1.2, defaults["pace_low"] / pace) if pace else args.speed
        head += [
            f"Pace is below the {args.format} target ({defaults['pace_low']}-{defaults['pace_high']} w/s). "
            f"A speed of **{suggested:.2f}** would bring it to about {defaults['pace_low']:.1f}. "
            "Ask the creator before applying it.",
            "",
        ]
    elif pace > defaults["pace_high"] + 0.5:
        head += [
            f"Pace is above the {args.format} target ({defaults['pace_low']}-{defaults['pace_high']} w/s). "
            "Keep a pause or drop a minor line rather than slowing the voice.",
            "",
        ]

    if args.format == "reel":
        head += [
            "## Reel reminders",
            "- 6-10 beats in 30-45 s; a visible change every 1.5-3 s.",
            "- Move the strongest line to the top if it still makes sense.",
            "- Keep full captions; no end screen; end on a verdict.",
            "",
        ]
    else:
        head += [
            "## Film reminders",
            "- Hook 6-10 s, then the promise; chapters are promises.",
            "- Takeovers 15-30 % of runtime; face returns between them.",
            "- B-roll about one a minute, 2-5 s, motivated.",
            "",
        ]

    if check_rows:
        head += ["## Check these words", *check_rows, ""]

    head += [
        "## The judgement pass (do this before directing)",
        "- [ ] Which take is best? The last full take is the default, not the law.",
        "- [ ] Which filler is part of the joke?",
        "- [ ] Which pause is a beat?",
        "- [ ] Which \"like\"/\"you know\" is stalling, and which is their voice?",
        "- [ ] Which whole sentence repeats a point?",
        "- [ ] Which non-speech moment belongs?",
        "- [ ] Does the strongest line belong at the top?",
        "",
    ]

    (cuts_dir / "cut_sheet.md").write_text("\n".join(head + sheet_rows), encoding="utf-8")
    print(
        f"{len(edl)} pieces, {timecode(total_in)} -> {timecode(total_out)}, "
        f"{pace:.1f} w/s. See {cuts_dir / 'cut_sheet.md'}"
    )


if __name__ == "__main__":
    main()
