---
name: cutroom
description: Turn raw talking-head footage into a finished vertical Reel/Short or a long-form YouTube video. Use when the user says "edit my video", "make a reel", "make a short", "long-form edit", "rough cut", "cut the pauses", "remove the ums", "tighten this take", "YouTube edit", or hands over raw footage and asks for a finished cut. Starts with a reel-vs-long-form gate, then runs a transcript-first assembly, a director's pass, a render, and a proof pass.
---

# cutroom

**One take in. A reel or a film out. The cut is the story.**

`cutroom` is a complete editing room in one skill. It combines the two things most editing workflows keep apart:

1. **The assembly** — transcript-first cutting that removes dead air, fillers, restarts and bad takes, then snaps every edge to the real sound.
2. **The direction** — hook, rhythm, context, type and sound planned before a single frame is rendered.

The first decision is always the **format gate**: a **REEL** or a **FILM**. Everything after that — runtime, aspect, pace, captions, music, scene language, ending — follows from it.

> In this skill, "you" is the editor and "the creator" is the person on camera. The footage is theirs. The taste notes are yours to keep.

---

## Read before the first edit

- `reference/FORMATS.md` — the reel/film decision matrix and every budget.
- `reference/CRAFT.md` — hooks, rhythm, context scenes, type, sound and the mistakes that make an edit feel cheap.
- `reference/PIPELINE.md` — workspace, `plan.json` schema and every command.
- `reference/CHECKLISTS.md` — what to check before calling an edit finished.

---

## The format gate (ask this first)

Ask exactly one question if the format is not already clear:

> **Reel or film?**
> - **Reel** — vertical 9:16, 20–90 s, built to stop a thumb.
> - **Film** — 16:9 long-form, 3–20 min, built to hold a viewer who already clicked.

If the user says "make it good" or gives no preference, recommend from the footage:

| If the take is… | Recommend |
|---|---|
| One idea, 30–90 s of usable speech, a punchline or a strong opinion | **Reel** |
| Several ideas, a story, a tutorial, a case study, an interview | **Film** |
| A vertical take already framed for a phone | **Reel** |
| A screen recording, demo or multi-scene story | **Film** |
| Under 20 s of usable speech | **Reel** (a film needs more proof) |

Do not ask a second time. Lock the gate, write it in `plan.json`, and follow the matching budgets.

### What changes at the gate

| | **REEL** | **FILM** |
|---|---|---|
| Frame | 1080×1920, 9:16 | 1920×1080, 16:9 (or source) |
| Runtime | 20–90 s; 30–60 s is the sweet spot | 3–20 min |
| Hook | face on frame 1; stakes by 3 s; movement by 0.5 s | face on frame 1; stakes by 3 s; promise by 6–10 s |
| Visible change | every 1.5–3 s | every 3–6 s |
| Captions | full, 2–4 words, active word accented | off, except Hinglish lines and punchlines |
| Music | about 12 dB under the voice | about 18 dB under the voice |
| Context scenes | 1 every 10–20 s; 2–8 s each | 1 every 20–30 s; 4–12 s each, 15–30 % of runtime |
| B-roll | only if it replaces a weak visual | 2–5 s, motivated by the line, about 1 a minute |
| Ending | verdict line, then stop; no end screen | payoff, recap/callback, optional end screen |
| Upload copy | caption + cover frame | title, description, chapters, credits, tags |

---

## What to collect before touching the timeline

Ask only for what is missing, in one short message:

- the raw file(s), or a path;
- the format (above);
- a target length or platform, if they have one;
- the on-screen handle, if the edit shows one;
- music they own or want, if any;
- screenshots, logos or screen recordings for the things they name.

If they have no music, leave the bed out for the first pass. Do not block the edit on assets.

---

## The seven passes

Every edit runs these in order. Do not skip the proof pass.

`scripts/run.py` runs the whole baseline in one command when you want a first cut fast. It is not a substitute for the judgement pass: it transcribes, assembles, plans, renders, proves, makes stills and writes the upload copy, then tells you what to fix.

### Pass 0 — Set up the room

One workspace per video. Copy the raw files in; never move or modify the originals.

```
<workspace>/
  raw/                 the source files, read-only
  audio/               wav files, words.json, transcript.txt
  cuts/                edl.json, cut_sheet.md, verify_vN.md
  plan.json            the edit plan
  plan.md              the human-readable director's brief
  renders/             drafts and previews
  out/                 the delivered file
  assets/              screenshots, logos, music
```

If the user has not made a workspace:

```
cutroom/scripts/new_workspace.sh ~/Movies/edits/2026-12-06-my-take /path/to/take.mov
```

The script copies, never moves. If the source is already inside `raw/`, it leaves it alone.

### Pass 1 — Listen

Transcribe every take with word-level timing.

```
.venv/bin/python scripts/transcribe.py <workspace> [--lang en] [--transcript captions.srt]
```

It writes:

- `audio/words.json` — `{clip: [[start, end, word, confidence], ...]}`
- `audio/transcript.txt` — one line per take, timecoded.

Accuracy rules:

- transcribe each utterance on its own, not the whole file in one window;
- keep "um", "uh" and false starts in the transcript so they can be cut;
- drop transcription loops (7+ words a second is not speech);
- if the creator already has captions, `--transcript` imports `.srt`, `.vtt` or `.json` and skips Whisper.

### Pass 2 — Assemble

This is the rough cut. Every usable line in order, nothing that does not earn its place.

```
.venv/bin/python scripts/assemble.py <workspace> --format reel
```

What it removes:

| Problem | Rule |
|---|---|
| Dead air | any pause longer than the format's gap (0.28 s reel, 0.38 s film) |
| Fillers | um, uh, erm, hmm, mm, ah |
| Repeats | a word or chunk said twice in a row; keep the second |
| Retakes | the same line again within 20 s; keep the last full take |
| False starts | an abandoned line followed by the full one |
| Same ending | a rephrase that ends on the same words; keep the later |
| Ghost words | a word with no voice under it (Whisper invents these in silence) |

Every edge is snapped to where the voice really starts and stops, measured from loudness in 10 ms frames. A cut may move later by at most 0.12 s; clipping a word is worse than keeping a breath.

Then read `cuts/cut_sheet.md` and make the calls a script cannot:

- which take has the best energy and a clean ending;
- which filler is part of the joke;
- which pause is a beat;
- which "like", "you know" or "basically" is pure stalling (never cut all of them);
- which two sentences say the same thing (cut the weaker whole sentence);
- where a visual moment belongs (non-speech is added by hand);
- whether the strongest line should move to the top.

**This is the real edit. Never skip it.**

### Pass 3 — Direct

Before any picture, write the plan. Run:

```
.venv/bin/python scripts/plan.py <workspace> --format reel --target 45 --handle @yourhandle
```

It writes `plan.json` and a readable `plan.md` with:

- **hook candidates** scored for stakes, specificity, movement and open loop;
- **a beat strip** — one beat per thought, with a suggested stage and the creator's words as the `why`;
- **context opportunities** — lines that name a thing the frame can become;
- **a rhythm string** — for example `FACE · EDITOR · FACE · PHONE · TAKEAWAY · FACE · PROOF`;
- **format budgets** — cadence, captions, music, SFX, takeover share;
- **a to-do list** — what only a human or the agent can decide.

Then improve it by hand. The plan is the edit.

#### The hook ladder

Write three openings. Score each 0–10:

- stakes are clear by 3 s;
- one specific noun or number, not a generic promise;
- an open loop the viewer wants closed;
- movement or a visible change by 0.5 s;
- the creator's face is on frame 1;
- it sounds like them, not like an ad.

Pick the highest score. If two tie, pick the shorter one.

#### The beat strip

A beat is one thought, not one sentence. Each beat gets:

- `at` — a word id or output time;
- `stage` — `face`, `beside`, `takeover`, `broll`, or a context stage;
- `why` — the creator's words that justify it;
- `props` — only what that stage needs.

For a reel, 6–10 beats in 30–45 s. For a film, one beat every 8–15 s. Never let the same layout run for more than 35 % of the runtime, and never three context beats in a row.

#### The context rule

When the creator names a thing, the frame can become that thing — with them inside it, on that line. This is the difference between "a talking head with captions" and "a video".

| They talk about | The frame becomes |
|---|---|
| editing, a timeline, cutting | a dark editor: program monitor, inspector, real cuts, real waveform |
| Reels, Instagram, DMs, scrolling | a phone: notification, like, post, comments |
| news, a launch, TV, "breaking" | a TV: live badge, ticker, channel static |
| code, a laptop, a meeting | a laptop: player, call grid, page |
| a website, repo, blog, search | a browser: the real page, scrolled, the line marked |
| an interview, a call, a recruiter | a call grid with real-feeling participants |
| a movie, a trailer, "cinematic" | a cinema: the creator on the big screen |
| a memory, a photo, "years ago" | a polaroid with a handwritten caption |
| going viral, views, likes, a post | a social post with a count-up |

Only build a context scene when the line earns it. Each one needs a `why` that quotes the creator. Generic mock-ups are fine; real products need their real page or screenshot. Never invent a fact, number or UI.

#### Type

- One idea per frame. At most three things beside the creator.
- Six words or fewer per on-screen line.
- Type lands on the word it repeats.
- Captions on reels; on films only for Hinglish, hard names and punchlines.
- Text never sits on the mouth.
- 32 px minimum at 1080p; 48 px+ for a reel's captions.

#### Sound

- Voice first, mastered to about −14 LUFS.
- Music bed: about 12 dB under on a reel, 18 dB under on a film.
- Duck the bed on the voice; lift it in pauses of 0.8 s or more.
- SFX only on changes that mean something: at most 12 a minute on a reel, 8 on a film.
- No canned applause, cheers or laugh tracks.

### Pass 4 — Picture

Render the base cut first. It has the real cuts, the speed change, the captions and the music. Then add context scenes and takeovers on top.

```
# fast preview, always first
.venv/bin/python scripts/render.py <workspace> --draft

# final
.venv/bin/python scripts/render.py <workspace>
```

The renderer:

- keeps the source frame rate and aspect on a film;
- crops to 9:16 on a reel, face-centred by default;
- alternates framing only where the plan asks (`zoom` and `focus` per piece);
- draws **scene cards** for takeovers, side panels and context devices — phone, TV, editor, browser, laptop, call, cinema, polaroid and post — with a transparent hole so the creator stays inside the frame;
- overlays **B-roll** clips when a beat has `stage: "broll"` and a `props.clip`;
- burns **type** events (slam, pop, kicker, marker) and word-group captions with the active word accented;
- mixes **SFX** on the cues in `plan.json` (the small library is synthesised on demand);
- ducks the music under the voice;
- normalises the mix to −14 LUFS;
- writes `out/<name>_draft.mp4` or `out/<name>.mp4`.

The cards are generic by design: no fake brand marks, no invented claims. If you have a real screenshot or logo, put it in `assets/` and set `props.image` on the card. If a scene needs custom motion graphics, build it in your editor and add it as a `broll` clip. Do not let a missing graphic stop the cut.

### Pass 5 — Proof

Always run this before showing the creator the final.

```
.venv/bin/python scripts/verify.py <workspace> --v 1
```

It listens to the render again and checks:

- **sound test** — does any cut land while the voice is still going? (the real clipped-word detector)
- **missing words** — expected but not heard;
- **unexpected words** — a filler or a retake leaking through;
- **mishearings** — the two transcripts disagree, usually mumbling, not a cut problem;
- **technical** — duration, resolution, frame rate, audio loudness, black or frozen stretches.

On clean audio the target is: **100 % of kept words present, 0 cuts inside sound, 0 unexpected words.** A noisy take can produce missing/unexpected pairs that are really mishearings; trust the sound test over them.

Then look at the frames:

```
.venv/bin/python scripts/stills.py <workspace> --file out/<name>.mp4
```

Open `out/stills.jpg` and check:

- text over the face, eyes or hands;
- empty plates and cramped layouts;
- a card that does not match the line;
- a hole that shows the wrong part of the frame;
- type stacked on top of a caption;
- the first 3 s without sound;
- the last 2 s for a dead tail.

### Pass 6 — Deliver

Give the creator:

- the file path;
- the runtime before and after;
- the number of cuts and the verify result;
- the beat strip and the hook that was chosen;
- what is still open (a screenshot, a name to confirm, a line to re-record);
- the music file and its credit requirement;
- for a film: title, description with the first two lines as the hook, chapters checked against the cut, tags and a thumbnail prompt;
- for a reel: caption text, cover frame and the handle used.

`scripts/chapters.py` writes `out/upload.md` with the chapters, description skeleton, tags and thumbnail prompt for a film, or the caption and cover note for a reel.

Ask them to watch it once at full size and once on a phone.

---

## Editing the plan by hand

Times are word ids where possible: `"w123"`, `"w123.end"`, `"w123+0.2"`. They survive a re-cut. The plan can also use output seconds.

After a hand edit:

1. change the cut with `assemble.py` (or edit `cuts/edl.json`);
2. run `plan.py` only if the cut changed enough to move the beats;
3. render a draft;
4. run `verify.py`;
5. render the final.

Never rewrite `plan.json` from scratch after the director's pass unless the story changed. Re-run `plan.py` and it will overwrite the plan.

---

## Feedback map

| They say | Change |
|---|---|
| "too slow" | speed 1.04–1.08; tighten the gap; cut a whole aside |
| "too fast" | lower the speed; keep one beat where they breathe |
| "text on my face" | move that caption to the lower third or the free side |
| "put me in the editor/phone/TV here" | add a context beat; quote their line as `why` |
| "music too loud" | lower the bed by 3 dB; check the duck |
| "remove this line" | drop the whole sentence in the cut sheet, re-assemble |
| "zoom on this word" | add that word to the piece's `zoom` at 1.06–1.12 |
| "wrong word on screen" | fix the caption text or the transcript spelling |
| "captions off" | `captions.mode = "off"` in `plan.json` |
| "make it feel connected" | add a callback to the hook, a recurring chapter look or a plant/payoff |

If the note is a lasting preference ("always…", "never…"), add it to `reference/NOTES.md` with the date. The next edit inherits it.

---

## Resource ceiling

Keep one edit running at a time. Transcription is CPU-only by default; on Apple Silicon `mlx-whisper` may use the GPU, which is fine for a single job but not alongside a render. Use drafts before finals, and do not promise a render time without measuring the machine.

```
sh setup.sh        # one-time: .venv with Whisper + numpy + Pillow
.venv/bin/python scripts/doctor.py
```

Needs `ffmpeg` on PATH or `FFMPEG=/path/to/ffmpeg`, plus Pillow for scene cards. Burned captions need an ffmpeg with libass: `brew install ffmpeg-full` provides one, and the renderer finds it automatically. Python 3.9+.

---

## The one-screen command sheet

```
# set up once
sh setup.sh

# new workspace (copies the raw file)
sh scripts/new_workspace.sh ~/Movies/edits/my-video /path/to/take.mov

# optional: the whole baseline in one command
.venv/bin/python scripts/run.py <workspace> --format reel|film --target 45

# or run the passes one at a time:
# 1. listen
.venv/bin/python scripts/transcribe.py <workspace> [--lang en]

# 2. assemble
.venv/bin/python scripts/assemble.py <workspace> --format reel|film

# 3. direct
.venv/bin/python scripts/plan.py <workspace> --format reel|film --target 45

# 4. picture
.venv/bin/python scripts/render.py <workspace> --draft
.venv/bin/python scripts/render.py <workspace>

# 5. proof and delivery
.venv/bin/python scripts/verify.py <workspace>
.venv/bin/python scripts/stills.py <workspace>
.venv/bin/python scripts/chapters.py <workspace>
```

---

## The rules that never change

1. **Whole sentences only.** Never cut mid-sentence. Trim pauses, restarts and asides freely.
2. **The creator is shown as shot**, full frame or inside a closed shape/device. Never blur, replace or whiten their room.
3. **The video opens on their face.** No logo, title card or slow fade first.
4. **On-screen words are their words.** Numbers only if they said them. No invented facts.
5. **The edit is the product.** An untrimmed static intro reads as raw footage, not a video.
6. **One idea per frame.** At most three things beside them; six words or fewer per line.
7. **Fast but readable.** A change every 1.5–3 s on a reel, 3–6 s on a film. Never still for 10 s.
8. **Sound serves the voice.** Voice first; music under; SFX sparse.
9. **Reels stand alone.** No end screen, no "watch the full video" unless a film actually exists.
10. **Prove the cut.** A render is not finished until the proof pass says the words survived.
