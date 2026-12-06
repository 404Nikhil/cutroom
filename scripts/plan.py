#!/usr/bin/env python3
"""Turn an assembly into a format-aware director's plan.

Usage:
    python scripts/plan.py <workspace> --format reel|film [--target 45] [--handle @you] [--title "Title"]

Reads cuts/edl.json and audio/words.json. Writes plan.json and plan.md.

The script does the first draft of the direction: it scores hook candidates, groups the cut into
beats, suggests context scenes from the words and lays out the format budgets. The editor then
makes the real decisions by hand.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import clips, json_dump, json_load, probe, timecode

CONTEXT = {
    "editor": ["edit", "editing", "editor", "timeline", "cut", "premiere", "resolve", "capcut", "razor"],
    "phone": ["reel", "reels", "instagram", "insta", "dm", "dms", "notification", "scroll", "phone", "app"],
    "tv": ["news", "launch", "breaking", "tv", "television", "channel", "youtube", "live"],
    "laptop": ["code", "coding", "laptop", "desktop", "meeting", "zoom", "call", "terminal"],
    "browser": ["website", "site", "repo", "github", "blog", "search", "google", "doc", "page", "link"],
    "call": ["interview", "interviewer", "recruiter", "hiring", "call", "meeting"],
    "cinema": ["movie", "film", "trailer", "cinema", "cinematic", "netflix", "theatre", "theater"],
    "polaroid": ["memory", "remember", "photo", "years ago", "college", "childhood", "back then"],
    "post": ["viral", "views", "likes", "followers", "post", "comment", "comments", "shared"],
}

STAGE_LABEL = {
    "face": "FACE",
    "beside": "BESIDE",
    "takeover": "TAKEAWAY",
    "broll": "B-ROLL",
    "editor": "EDITOR",
    "phone": "PHONE",
    "tv": "TV",
    "laptop": "LAPTOP",
    "browser": "BROWSER",
    "call": "CALL",
    "cinema": "CINEMA",
    "polaroid": "POLAROID",
    "post": "POST",
}

STAKES = {
    "cost",
    "lost",
    "made",
    "money",
    "ruined",
    "wrong",
    "mistake",
    "secret",
    "truth",
    "never",
    "always",
    "stop",
    "nobody",
    "everyone",
    "most",
    "best",
    "worst",
    "first",
    "last",
    "percent",
    "lakh",
    "crore",
    "million",
    "billion",
    "rupees",
    "dollars",
}

CONTRAST = {"but", "actually", "instead", "however", "except", "until", "yet", "though", "because"}

GENERIC_OPENERS = (
    "hey guys",
    "welcome back",
    "in this video",
    "today we",
    "today i",
    "let's talk about",
    "i want to talk about",
    "so in this",
)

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


def normalize(text: str) -> str:
    return re.sub(r"[^\w\s']", " ", text.lower()).strip()


def tokens_of(text: str) -> list[str]:
    return [word for word in normalize(text).split() if word]


def context_for(text: str) -> tuple[str, list[str]] | None:
    words = set(tokens_of(text))
    best = None
    for stage, keywords in CONTEXT.items():
        hits = sorted(words.intersection(keywords))
        if hits and (best is None or len(hits) > len(best[1])):
            best = (stage, hits)
    return best


def has_number(text: str) -> bool:
    words = set(tokens_of(text))
    return bool(re.search(r"\d", text)) or bool(words.intersection(NUMBER_WORDS))


def score_hook(text: str, position: int, total: int) -> tuple[float, list[str]]:
    lower = " " + normalize(text) + " "
    words = tokens_of(text)
    score = 0.0
    reasons: list[str] = []
    if position == 0:
        score += 1.0
        reasons.append("opens the take")
    if text.strip().endswith("?"):
        score += 1.5
        reasons.append("asks a question")
    if has_number(text):
        score += 1.5
        reasons.append("has a number")
    if set(words).intersection(STAKES):
        score += 1.5
        reasons.append("has stakes")
    if set(words).intersection(CONTRAST):
        score += 1.0
        reasons.append("has a turn")
    if any(word in lower for word in (" you ", " your ", " you're ")):
        score += 0.5
        reasons.append("speaks to the viewer")
    if 4 <= len(words) <= 14:
        score += 1.0
        reasons.append("short enough to land")
    if context_for(text):
        score += 1.0
        reasons.append("has a visual")
    if any(lower.strip().startswith(opener) for opener in GENERIC_OPENERS):
        score -= 3.0
        reasons.append("generic opener")
    if len(words) > 24:
        score -= 1.0
        reasons.append("long")
    # Prefer an opening from the first quarter of the assembled cut.
    if total and position > max(2, total // 4):
        score -= 2.0
    return round(max(0.0, score), 1), reasons


def split_units(piece: dict, words: list[list], speed: float, piece_start: float) -> list[dict]:
    start, end = piece["in"], piece["out"]
    unit_words = [
        word
        for word in words
        if start <= (word[0] + word[1]) / 2 <= end
    ]
    if not unit_words:
        return [
            {
                "text": piece.get("text", ""),
                "in": start,
                "out": end,
                "at": piece_start,
                "duration": (end - start) / speed,
            }
        ]

    groups: list[list[list]] = []
    current: list[list] = []
    for index, word in enumerate(unit_words):
        if current:
            gap = word[0] - current[-1][1]
            if gap >= 0.60 or re.search(r"[.?!]$", current[-1][2]):
                groups.append(current)
                current = []
        current.append(word)
    if current:
        groups.append(current)

    units = []
    for group in groups:
        begin = max(start, group[0][0])
        finish = min(end, group[-1][1])
        units.append(
            {
                "text": " ".join(word[2] for word in group).strip(),
                "in": begin,
                "out": finish,
                "at": piece_start + (begin - start) / speed,
                "duration": max(0.0, (finish - begin) / speed),
            }
        )
    return units


def main() -> None:
    parser = argparse.ArgumentParser(description="Write a reel or film edit plan.")
    parser.add_argument("workspace")
    parser.add_argument("--format", choices=["reel", "film"], default="reel")
    parser.add_argument("--target", type=float, default=None, help="target runtime in seconds")
    parser.add_argument("--handle", default="@yourhandle")
    parser.add_argument("--title", default=None)
    args = parser.parse_args()

    workspace = Path(args.workspace).expanduser().resolve()
    edl_path = workspace / "cuts" / "edl.json"
    words_path = workspace / "audio" / "words.json"
    if not edl_path.exists():
        raise SystemExit(f"missing {edl_path}; run assemble.py first")
    if not words_path.exists():
        raise SystemExit(f"missing {words_path}; run transcribe.py first")

    edl = json_load(edl_path)
    words_by_clip = json_load(words_path)
    keep = [dict(piece) for piece in edl.get("keep", [])]
    if not keep:
        raise SystemExit("the cut is empty")

    speed = float(edl.get("speed", 1.0))
    timeline = []
    cursor = 0.0
    for piece in keep:
        duration = max(0.0, (piece["out"] - piece["in"]) / speed)
        timeline.append((piece, cursor, duration))
        piece["zoom"] = float(piece.get("zoom", 1.0))
        piece["focus"] = float(piece.get("focus", 0.5))
        cursor += duration

    units: list[dict] = []
    for piece, piece_start, _duration in timeline:
        units.extend(split_units(piece, words_by_clip.get(piece["clip"], []), speed, piece_start))

    # Suggest a stage for each unit. Keep the first two beats on the face.
    beats: list[dict] = []
    for index, unit in enumerate(units):
        text = unit["text"]
        context = context_for(text)
        stage = "face"
        why = text
        props: dict = {}
        if index >= 2:
            if context:
                stage = context[0]
                props = {"keyword": context[1][0]}
            elif has_number(text) or re.search(r"\b(step|first|second|third|finally)\b", text.lower()):
                stage = "takeover"
                props = {"kind": "number" if has_number(text) else "list"}
            elif set(tokens_of(text)).intersection(CONTRAST) and index % 3 == 0:
                stage = "beside"
                props = {"kind": "text"}
        # Avoid the same stage three times in a row.
        if len(beats) >= 2 and beats[-1]["stage"] == beats[-2]["stage"] == stage and stage != "face":
            stage = "face"
            props = {}
        # Give each stage the props the renderer needs. The card text is always the creator's
        # line, never an invented summary.
        if stage in CONTEXT:
            props = {
                "device": stage,
                "text": text,
                "handle": args.handle,
                "label": STAGE_LABEL.get(stage, stage.upper()),
            }
            if stage == "phone":
                props.update({"app": "MESSAGES", "notif": text, "likes": "12.4K", "comments": "312"})
            elif stage == "tv":
                props.update({"ticker": text})
            elif stage == "browser":
                props.update({"url": "your-site.com/the-line"})
            elif stage == "post":
                props.update({"name": args.handle, "likes": "12,408"})
            elif stage == "polaroid":
                props.update({"caption": text})
        elif stage == "takeover":
            if has_number(text):
                number = re.search(r"\d[\d.,]*%?", text)
                props = {
                    "kind": "number",
                    "value": number.group(0) if number else text,
                    "label": text,
                    "kicker": "BY THE NUMBERS",
                }
            elif re.search(r"\b(step|first|second|third|finally)\b", text.lower()):
                items = [part.strip() for part in re.split(r"[,;]", text) if part.strip()][:5]
                props = {"kind": "list", "title": text, "items": items or [text], "kicker": "THE STEPS"}
            else:
                props = {"kind": "statement", "text": text, "kicker": "THE POINT"}
        elif stage == "beside":
            props = {
                "side": "left" if index % 2 == 0 else "right",
                "kicker": "ONE IDEA",
                "text": text,
            }
        beats.append(
            {
                "at": round(unit["at"], 2),
                "in": round(unit["in"], 3),
                "out": round(unit["out"], 3),
                "stage": stage,
                "why": why,
                "text": text,
                "duration": round(unit["duration"], 2),
                "props": props,
            }
        )

    # If the rhythm is too monotonous, mark some face beats that can become beside/takeover.
    kinds = [beat["stage"] for beat in beats]
    if args.format == "reel" and len(set(kinds)) < 4:
        for index in range(3, len(beats), 3):
            if beats[index]["stage"] == "face":
                beats[index]["stage"] = "beside"
                beats[index]["props"] = {"kind": "text"}
    if args.format == "film" and len(set(kinds)) < 5:
        for index in range(4, len(beats), 5):
            if beats[index]["stage"] == "face":
                beats[index]["stage"] = "takeover"
                beats[index]["props"] = {"kind": "statement"}

    for index, beat in enumerate(beats):
        beat["until"] = round(beats[index + 1]["at"], 2) if index + 1 < len(beats) else round(cursor, 2)

    def short_phrase(text: str, count: int = 3, key: bool = False) -> str:
        words = [word for word in re.split(r"\s+", text.strip()) if word]
        if key:
            stop = {
                "this", "that", "these", "those", "is", "are", "was", "were", "the", "a", "an",
                "of", "and", "or", "to", "in", "on", "for", "with", "it", "my", "your", "our",
                "here", "there", "i", "we", "you", "he", "she", "they", "so", "but", "just",
            }
            content = [word for word in words if re.sub(r"[^\w']", "", word.lower()) not in stop]
            chosen = content[:count] if content else words[-count:]
            return " ".join(chosen).strip(".,!?;:")
        return " ".join(words[:count]).strip(".,!?;:")

    # A small, deliberate type layer. The cards carry the rest.
    type_events = []
    if beats:
        first = beats[0]
        phrase = short_phrase(first["text"], 2, key=True)
        if phrase:
            type_events.append(
                {
                    "at": round(first["at"] + 0.10, 2),
                    "until": round(min(first["at"] + 1.60, first["until"]), 2),
                    "style": "slam",
                    "text": phrase.upper(),
                    "pos": "upper",
                }
            )
        for beat in beats:
            if has_number(beat["text"]):
                number = re.search(r"\d[\d.,]*%?", beat["text"])
                type_events.append(
                    {
                        "at": round(beat["at"] + 0.10, 2),
                        "until": round(min(beat["at"] + 1.80, beat["until"]), 2),
                        "style": "pop",
                        "text": number.group(0) if number else beat["text"],
                        "pos": "upper",
                    }
                )
                break
        last = beats[-1]
        phrase = short_phrase(last["text"], 2, key=True)
        if phrase and (not type_events or phrase.upper() != type_events[0]["text"]):
            type_events.append(
                {
                    "at": round(max(last["at"] + 0.20, last["at"]), 2),
                    "until": round(min(last["at"] + 2.00, last["until"]), 2),
                    "style": "marker",
                    "text": phrase,
                    "pos": "upper",
                }
            )
    type_events = [event for event in type_events if event["until"] > event["at"] + 0.2]

    # Sparse sound cues. The renderer synthesises the files if they are missing.
    sfx = []
    if cursor > 0.5:
        sfx.append({"at": 0.0, "name": "hit", "db": -14})
    for index, beat in enumerate(beats[1:], 1):
        if beat["stage"] != "face" and beats[index - 1]["stage"] == "face":
            sfx.append({"at": beat["at"], "name": "whoosh", "db": -16})
    if beats and beats[-1]["at"] > 1.0:
        sfx.append({"at": beats[-1]["at"], "name": "hit", "db": -15})
    sfx = sfx[: 6 if args.format == "reel" else 8]

    context_opportunities = []
    for beat in beats:
        context = context_for(beat["text"])
        if context and beat["stage"] == context[0]:
            context_opportunities.append(
                {
                    "at": beat["at"],
                    "stage": context[0],
                    "why": beat["text"],
                    "keyword": context[1][0],
                }
            )

    hook_pool = units[: min(len(units), max(6, len(units) // 3))]
    scored = []
    for index, unit in enumerate(hook_pool):
        score, reasons = score_hook(unit["text"], index, len(hook_pool))
        scored.append({"text": unit["text"], "at": round(unit["at"], 2), "score": score, "reasons": reasons})
    hook_candidates = sorted(scored, key=lambda item: item["score"], reverse=True)[:3]

    rhythm = " · ".join(STAGE_LABEL.get(beat["stage"], beat["stage"].upper()) for beat in beats[:14])
    if len(beats) > 14:
        rhythm += " · …"

    runtime = cursor
    if args.format == "reel":
        target = args.target or 45.0
        width, height = 1080, 1920
        captions = {
            "mode": "full",
            "font": "Arial",
            "size": 64,
            "accent": "#F0412B",
            "max_words": 3,
            "margin": 220,
            "include": [],
        }
        targets = {
            "runtime": [20, 90],
            "target": target,
            "change_every": [1.5, 3.0],
            "hook_seconds": 3,
            "music_db": -12,
            "sfx_per_minute": 12,
            "takeover_seconds": [2, 8],
            "captions": "full",
        }
    else:
        target = args.target or 480.0
        width, height = 1920, 1080
        captions = {
            "mode": "key",
            "font": "Arial",
            "size": 44,
            "accent": "#F0412B",
            "max_words": 4,
            "margin": 90,
            "include": [],
        }
        targets = {
            "runtime": [180, 1200],
            "target": target,
            "change_every": [3.0, 6.0],
            "hook_seconds": 10,
            "music_db": -18,
            "sfx_per_minute": 8,
            "takeover_seconds": [4, 12],
            "captions": "key",
        }

    sources = clips(workspace / "raw")
    first_source = sources[0] if sources else None
    fps = round(probe(first_source)["fps"]) if first_source else 30
    name = re.sub(r"[^a-z0-9]+", "-", workspace.name.lower()).strip("-") or "cutroom-edit"
    title = args.title or workspace.name.replace("-", " ").title()

    todo = [
        "Pick one hook candidate and make it the first beat.",
        "Read every beat's why and change the ones that do not match the line.",
        "Set zoom on 2-4 stressed thoughts; leave the rest alone.",
    ]
    if context_opportunities:
        todo.append(
            "Build the context scenes whose line earns it: "
            + ", ".join(sorted({item['stage'] for item in context_opportunities}))
            + "."
        )
    if args.format == "reel":
        todo += [
            "Check full captions at phone size; move any that sit on the mouth.",
            "Choose the cover frame and write the caption.",
        ]
    else:
        todo += [
            "Write chapter titles as promises, then check them against the cut.",
            "Add English subtitles for Hinglish and punchlines only.",
            "Write title, description, chapters, credits and tags.",
        ]
    todo += [
        f"Set the handle if the edit shows one (currently {args.handle}).",
        "Add music (or decide to keep it out) and set the bed level.",
        "Fix low-confidence names before the final render.",
    ]

    plan = {
        "name": name,
        "title": title,
        "format": args.format,
        "width": width,
        "height": height,
        "fps": fps,
        "speed": speed,
        "grade": "clean",
        "accent": "#F0412B",
        "handle": args.handle,
        "targets": targets,
        "keep": keep,
        "captions": captions,
        "music": None,
        "type": type_events,
        "sfx": sfx,
        "clean_audio": False,
        "hook_candidates": hook_candidates,
        "beats": beats,
        "context": context_opportunities,
        "rhythm": rhythm,
        "todo": todo,
    }
    json_dump(workspace / "plan.json", plan)

    lines = [
        f"# {title} — {args.format.upper()}",
        "",
        f"**Runtime:** {timecode(runtime)} (target {timecode(target)}) · "
        f"**Pieces:** {len(keep)} · **Beats:** {len(beats)} · **Speed:** {speed:.2f}×",
        "",
        "## Hook candidates",
        "",
        "| # | Score | Line | Why |",
        "|---|---|---|---|",
    ]
    for index, candidate in enumerate(hook_candidates, 1):
        line = candidate["text"].replace("|", "\\|")
        lines.append(f"| {index} | {candidate['score']} | {line} | {', '.join(candidate['reasons']) or '—'} |")
    lines += [
        "",
        "Pick one. The highest score is a suggestion, not a verdict.",
        "",
        "## Rhythm",
        "",
        f"`{rhythm}`",
        "",
        "No layout over 35 % of the runtime, never three context beats in a row.",
        "",
        "## Beats",
        "",
        "| Time | Stage | Line | Why |",
        "|---|---|---|---|",
    ]
    for beat in beats:
        line = beat["text"].replace("|", "\\|")
        lines.append(
            f"| {timecode(beat['at'])} | {STAGE_LABEL.get(beat['stage'], beat['stage'])} | {line} | {beat['why'].replace('|', '\\|')} |"
        )
    lines += ["", "## Context opportunities", ""]
    if context_opportunities:
        lines += ["| Time | Stage | Line |", "|---|---|---|"]
        for item in context_opportunities:
            lines.append(f"| {timecode(item['at'])} | {STAGE_LABEL.get(item['stage'], item['stage'])} | {item['why'].replace('|', '\\|')} |")
    else:
        lines.append("None found. That is fine; do not invent one.")
    lines += ["", "## Type and sound", ""]
    if type_events:
        lines += ["| Time | Style | Text |", "|---|---|---|"]
        for event in type_events:
            lines.append(f"| {timecode(event['at'])} | {event['style']} | {event['text'].replace('|', '\\|')} |")
    else:
        lines.append("No type events. Add them by hand where a line needs to land.")
    if sfx:
        lines.append("")
        lines.append("SFX: " + ", ".join(f"{event['name']} at {timecode(event['at'])}" for event in sfx) + ".")
    lines += ["", "## To do", ""]
    lines += [f"- [ ] {item}" for item in todo]
    lines += [
        "",
        "## Budgets",
        "",
        f"- Change every {targets['change_every'][0]}-{targets['change_every'][1]} s.",
        f"- Hook window: {targets['hook_seconds']} s.",
        f"- Music: {targets['music_db']} dB under the voice.",
        f"- SFX: at most {targets['sfx_per_minute']} a minute.",
        f"- Captions: {targets['captions']}.",
        "",
    ]
    (workspace / "plan.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {workspace / 'plan.json'} and {workspace / 'plan.md'}")
    print(f"{args.format}: {timecode(runtime)}, {len(beats)} beats, hook top score {hook_candidates[0]['score'] if hook_candidates else 0}")


if __name__ == "__main__":
    main()
