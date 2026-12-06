# Pipeline: workspace, plan, commands

## Workspace

```
<workspace>/
  raw/                  source files, never modified
  audio/
    <clip>.wav          16 kHz mono, extracted by the transcriber
    words.json          word timings
    transcript.txt      readable transcript
  cuts/
    edl.json            the assembly (pieces to keep)
    cut_sheet.md        every cut and why
    verify_<name>.md    proof report
  plan.json             the edit plan the renderer reads
  plan.md               the director's brief
  assets/               screenshots, logos, music
  renders/              working files
  out/                  delivered videos
```

Create it with:

```
sh scripts/new_workspace.sh ~/Movies/edits/2026-12-06-my-take /path/to/take.mov
```

The raw file is **copied**, never moved. Existing files are left alone.

---

## 1. Transcribe

```
.venv/bin/python scripts/transcribe.py <workspace> [--lang en] [--model <name>] [--transcript subs.srt]
```

| Flag | Meaning |
|---|---|
| `--lang en` | force English; leave it off for mixed Hindi/English |
| `--model` | Whisper model name; defaults to `mlx-community/whisper-large-v3-turbo` on Apple Silicon, `medium` elsewhere |
| `--transcript` | import an existing `.srt`, `.vtt` or word `.json` instead of running Whisper |
| `--file` / `--out` / `--windows` | internal mode used by `verify.py` |

Output:

```json
{
  "take.mov": [
    [0.42, 0.71, "So", 0.98],
    [0.74, 1.02, "here's", 0.93]
  ]
}
```

Each word: `[start, end, text, confidence]` in source seconds.

Accuracy choices:

- each utterance is transcribed on its own, split at pauses of 0.5 s or more;
- fillers are prompted back in so they can be cut;
- transcription loops (7+ words a second) are dropped;
- no VAD trim, so soft word edges survive.

---

## 2. Assemble

```
.venv/bin/python scripts/assemble.py <workspace> --format reel|film [--gap 0.28] [--keep-fillers] [--speed 1.0]
```

Reads `audio/words.json` and the wavs. Writes:

- `cuts/edl.json`
- `cuts/cut_sheet.md`

`edl.json`:

```json
{
  "format": "reel",
  "gap": 0.28,
  "speed": 1.0,
  "keep": [
    {
      "clip": "take.mov",
      "in": 1.24,
      "out": 4.86,
      "text": "The words in this piece"
    }
  ]
}
```

`in` and `out` are source seconds, snapped to the voice. Keep them between words.

### The judgement pass

The script is the mechanical pass. Read `cuts/cut_sheet.md` and `audio/transcript.txt` side by side, then fix `cuts/edl.json` by hand:

- **Which take is best.** The last take is the default, but the best one has energy, a clean ending and no laugh breaking it. Sometimes the first half of one take plus the end of another is best.
- **A filler that is part of the joke.** Keep it.
- **"like", "you know", "I mean", "basically".** Cut only pure stalling. Cutting all of them makes the creator sound like someone else.
- **A pause that is a beat.** Keep the pause before a punchline, a reaction or a look to camera.
- **The same point in different words.** Cut the weaker whole sentence.
- **Non-speech moments.** A song, a visual gag, a reaction shot. Add them by hand; the script only keeps speech.
- **Order.** Move the strongest line to the top for a cold open if the story allows it.
- **Low-confidence words.** Look for a cleaner take or ask for a re-record. Do not guess a name.

---

## 3. Direct

```
.venv/bin/python scripts/plan.py <workspace> --format reel|film [--target 45] [--handle @you] [--title "My title"]
```

Writes `plan.json` and `plan.md`.

`plan.json` top level:

| Key | Default | Meaning |
|---|---|---|
| `name` | workspace folder name | output file stem |
| `format` | `reel` | `reel` or `film` |
| `width` / `height` | 1080×1920 or 1920×1080 | output frame |
| `fps` | source fps | never lower it on a final |
| `speed` | `edl.speed` | 1.04–1.08 for a chatty take; pitch is kept |
| `grade` | `clean` | `none`, `clean`, `warm`, `punchy` |
| `keep` | `edl.keep` | pieces to render |
| `captions` | format default | see below |
| `music` | `null` | see below |
| `sfx` | `[]` | `[{"at": 3.2, "file": "assets/hit.wav", "db": -10}]` |
| `beats` | generated | the director's beat strip |
| `hook_candidates` | generated | scored openings |
| `context` | generated | lines that can become a scene |
| `rhythm` | generated | one-line beat strip |
| `todo` | generated | what is still open |

A piece:

```json
{
  "clip": "take.mov",
  "in": 1.24,
  "out": 4.86,
  "text": "The words in this piece",
  "zoom": 1.0,
  "focus": 0.5
}
```

- `zoom` — 1.0 is the full frame; 1.06–1.12 is a punch-in. Apply it to a stressed thought, not every cut.
- `focus` — 0.0–1.0 horizontal crop centre. 0.5 is centre; 0.35 keeps a face that sits left of centre.

Captions:

```json
{
  "mode": "full",
  "font": "Arial",
  "size": 64,
  "accent": "#F0412B",
  "max_words": 3,
  "margin": 220,
  "include": []
}
```

| Mode | Behaviour |
|---|---|
| `full` | every word group; default on a reel |
| `key` | only groups containing a number, contrast word or an item in `include`; default on a film |
| `off` | none |

Music:

```json
{
  "file": "assets/bed.mp3",
  "db": -12,
  "duck": true
}
```

`db` is relative to the voice. The renderer lowers the bed further under speech when `duck` is true, and lifts it in the gaps.

### The director's brief

`plan.md` contains:

1. the format and the target runtime;
2. the top three hook candidates with scores;
3. the beat strip;
4. context opportunities with the creator's line as `why`;
5. the rhythm string and layout share;
6. the to-do list.

Edit `plan.json` before rendering. Re-running `plan.py` overwrites it.

---

## 4. Render

```
# fast preview
.venv/bin/python scripts/render.py <workspace> --draft

# final
.venv/bin/python scripts/render.py <workspace>
```

| Flag | Meaning |
|---|---|
| `--draft` | 640 px wide, CRF 23, fast preset |
| `--width 854` | override the output width |
| `--v 2` | write `out/<name>_v2.mp4` for a review round |
| `--no-captions` | skip the caption burn |
| `--no-music` | skip the music bed |
| `--crf 18` | override the final quality |

Burned captions need an ffmpeg with libass. The renderer prefers `ffmpeg-full` if it is installed; if no `ass` filter is available it prints a warning and renders without captions. Set `FFMPEG` to a build with libass to fix it.

The renderer:

- renders each piece with an exact frame count and uncompressed audio;
- joins by decoding, not stream copy, so frames and audio stay in sync;
- applies `zoom` / `focus` per piece;
- fits a wide source to 9:16 by cropping around the focus; fits a tall source to 16:9 on a blurred copy instead of black bars;
- burns word-group captions from `audio/words.json`;
- mixes the music with a sidechain duck;
- normalises to about −14 LUFS;
- writes `out/<name>_draft.mp4` or `out/<name>.mp4`.

If the edit has many pieces, the join is done in batches to keep the filter graph small.

---

## 5. Verify

```
.venv/bin/python scripts/verify.py <workspace> [--v 2] [--file out/custom.mp4] [--skip-words]
```

The report has five sections:

1. **Sound test** — a cut that lands while the voice is still going.
2. **Missing words** — expected but not heard.
3. **Unexpected words** — a filler or retake leaking through.
4. **Mishearings** — the two transcripts disagree; usually mumbling.
5. **Technical** — duration, frame, fps, loudness, black/frozen stretches.

Clean target:

- 100 % of kept words present;
- 0 cuts inside sound;
- 0 unexpected words;
- loudness within ±2 LUFS of −14;
- no black or frozen stretch longer than 0.5 s.

If the word check cannot run (no Whisper installed), the report still gives the sound test and technical checks. Say so instead of claiming a clean proof.

---

## 6. Deliver

- final: `out/<name>.mp4`
- draft: `out/<name>_draft.mp4`
- proof: `cuts/verify_<name>.md`
- brief: `plan.md`

For a film, also write the upload copy:

- title with the search term;
- description whose first two lines are the hook;
- chapters checked against the cut;
- credits for music and pages shown;
- tags;
- a thumbnail prompt with the creator's real face, one big expression, 2–4 words and one object.

For a reel, also write:

- the caption;
- the cover frame time;
- the handle used.

---

## Hand-edit cheat sheet

| Want | Do |
|---|---|
| remove a line | drop the sentence in `cuts/edl.json` or re-run `assemble.py --drop` |
| change the order | reorder `keep` |
| tighten a pause | move `out` earlier in `edl.json` |
| speed up the whole video | `"speed": 1.06` |
| punch in on one thought | set `"zoom": 1.08` on that piece |
| change the crop | set `"focus": 0.35` |
| move a caption | change `captions.margin` or `size` |
| captions off | `"mode": "off"` |
| music quieter | `"db": -15` |
| no music | `"music": null` |
| 4K final | `"width": 3840, "height": 2160` and a source that supports it |

Word ids in `plan.json` are resolved against `audio/words.json` by `plan.py`; the renderer only needs seconds. If you re-cut, re-run `plan.py` so the seconds move with the cut.
