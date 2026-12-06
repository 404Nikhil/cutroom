# cutroom

**One take in. A reel or a film out. The cut is the story.**

`cutroom` is a self-contained editing skill for turning raw talking-head footage into either a vertical **Reel/Short** or a long-form **YouTube film**. It starts with one decision — *reel or film?* — then runs a transcript-first assembly, a director's pass, a render and a proof pass.

It is built for the way editing actually goes wrong:

- the cut is mechanical, so pauses, fillers, restarts and bad takes survive;
- the direction is an afterthought, so the video looks like a talking head with captions;
- the render is never checked, so a clipped word ships;
- the format is decided at the end, so a film is really a stretched reel.

`cutroom` makes those four decisions explicit.

## What is inside

| File | What it does |
|---|---|
| `SKILL.md` | the format gate, the seven passes and the rules that never change |
| `reference/FORMATS.md` | reel vs film budgets, structures and failure modes |
| `reference/CRAFT.md` | hooks, rhythm, context scenes, type, sound and the cheap tells |
| `reference/PIPELINE.md` | workspace, `plan.json` schema and every command |
| `reference/CHECKLISTS.md` | the pre-flight and delivery checks for both formats |
| `scripts/run.py` | the whole baseline in one command: transcribe → assemble → plan → render → prove → stills → upload copy |
| `scripts/doctor.py` | check ffmpeg, libass, Pillow, numpy and Whisper |
| `scripts/transcribe.py` | verbatim, word-timed transcription with take splitting |
| `scripts/assemble.py` | dead air, fillers, repeats, retakes and ghost words removed; edges snapped to the voice |
| `scripts/plan.py` | hook candidates, scene strip, context opportunities, type, SFX and format budgets |
| `scripts/render.py` | 9:16 or 16:9, speed, punch-ins, scene cards, B-roll, type, captions, ducked music, −14 LUFS |
| `scripts/scenes.py` | takeover plates, side panels and phone/TV/editor/browser/laptop/call/cinema/polaroid/post cards |
| `scripts/sfx.py` | a tiny synthesised hit/whoosh/pop/click/static library |
| `scripts/verify.py` | sound test, missing/extra words, loudness, black and frozen stretches |
| `scripts/stills.py` | a labelled contact sheet of every beat and type event |
| `scripts/chapters.py` | YouTube chapters, description, tags and caption/cover notes |

## Install

Clone the repo, then link or copy the folder where your agent looks for skills.

**OpenCode project:**

```bash
git clone https://github.com/404Nikhil/cutroom.git
ln -s "$PWD/cutroom" .opencode/skills/cutroom
```

**OpenCode global (macOS/Linux):**

```bash
mkdir -p ~/.config/opencode/skills
ln -s "$PWD/cutroom" ~/.config/opencode/skills/cutroom
```

**Claude Code:**

```bash
mkdir -p ~/.claude/skills
ln -s "$PWD/cutroom" ~/.claude/skills/cutroom
```

Then ask for an edit. The skill triggers on "make a reel", "rough cut", "remove the ums", "long-form edit", "YouTube edit" and similar.

## Setup

```bash
cd cutroom
sh setup.sh
.venv/bin/python scripts/doctor.py
```

This creates `.venv` with Whisper, numpy and Pillow, using `mlx-whisper` on Apple Silicon and `faster-whisper` elsewhere. It needs `ffmpeg` on `PATH` or `FFMPEG=/path/to/ffmpeg`.

Burned captions need an ffmpeg built with **libass**. On macOS the regular Homebrew `ffmpeg` may not include it; install `ffmpeg-full` (`brew install ffmpeg-full`) and `cutroom` will find it automatically, or set `FFMPEG` to a build with the `ass` filter.

## Quick start

```bash
# 1. workspace (copies the raw file, never moves it)
sh scripts/new_workspace.sh ~/Movies/edits/my-video /path/to/take.mov
cd ~/Movies/edits/my-video

# 2. optional: the whole baseline in one command
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/run.py . --format reel --target 45

# or one pass at a time:
# transcribe
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/transcribe.py . --lang en

# 3. assemble
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/assemble.py . --format reel

# 4. read the cut sheet, fix the judgement calls by hand
# 5. direct
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/plan.py . --format reel --target 45

# 6. picture
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/render.py . --draft
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/render.py .

# 7. proof and delivery
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/verify.py .
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/stills.py .
/path/to/cutroom/.venv/bin/python /path/to/cutroom/scripts/chapters.py .
```

The result is `out/<name>.mp4`, the direction is in `plan.md`, the proof is in `cuts/verify_<name>.md`, the contact sheet is `out/stills.jpg`, and the upload copy is `out/upload.md`.

## The format gate

| | **Reel** | **Film** |
|---|---|---|
| Frame | 1080×1920 | 1920×1080 |
| Runtime | 20–90 s | 3–20 min |
| Hook | stakes by 3 s | stakes by 3 s, promise by 10 s |
| Change | every 1.5–3 s | every 3–6 s |
| Captions | full | off except Hinglish and punchlines |
| Music | 12 dB under | 18 dB under |
| Ending | verdict, no end screen | payoff, callback, optional end screen |

If the footage doesn't fit the chosen format, the skill says so instead of padding.

## Design principles

- **Edit the words, not the waveform.** Transcript first; cuts follow from the words and snap to the real sound.
- **Direction before render.** Hook, beats, rhythm and context are planned while they are still cheap to change.
- **One idea per frame.** At most three things beside the creator; six words or fewer per line.
- **Show the thing.** When the creator names a device, a site or a memory, the frame can become it.
- **Prove the cut.** A render is not finished until the words survive the proof pass.
- **Two formats, one method.** The gate changes the budgets, not the standards.

## Notes

- The scripts are original and dependency-light: Python, numpy, Pillow, ffmpeg and Whisper.
- `render.py` draws generic scene cards with a transparent hole for the creator: takeovers, side panels and phone/TV/editor/browser/laptop/call/cinema/polaroid/post contexts. It is not a full motion-graphics engine; for custom graphics, add a `broll` clip or a real screenshot with `props.image`.
- The SFX library is synthesised locally, so there is no sample pack to license.
- Transcription is CPU-only with `faster-whisper`; `mlx-whisper` may use the GPU on Apple Silicon. Run one heavy job at a time.
- No footage, music or personal media is included in this repo.

## Credits

`cutroom` was written from scratch as an original synthesis of two editing ideas: **transcript-first assembly** and **creator-style direction**. It owes a debt to every editor who says "cut on the sound, not the timestamp" and every director who says "show it, don't say it". No source code or prose from another skill was copied.

## License

MIT © 2026 Nikhil Dhariwal
