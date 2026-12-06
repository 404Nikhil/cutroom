# Checklists

Use these before calling an edit finished. Tick the format's list; skip the other.

## Before the first cut

- [ ] Format chosen: **REEL** or **FILM**.
- [ ] Raw files copied into `raw/`, originals untouched.
- [ ] Target platform and length known (or a sensible default chosen).
- [ ] Handle known, if the edit shows one.
- [ ] Music and screenshots requested once, not blocking the first pass.
- [ ] One workspace per video.

## Assembly (both formats)

- [ ] Every kept line is a whole sentence.
- [ ] Restarts removed; the best take kept (not always the last).
- [ ] Fillers cut, except the deliberate ones.
- [ ] No "like", "you know" or "basically" removed if it is part of their voice.
- [ ] Pauses that are beats kept.
- [ ] Same point in different words cut to one.
- [ ] No clipped word at any edge.
- [ ] `cuts/cut_sheet.md` read end to end.
- [ ] Pace checked against the format target.
- [ ] Speed change chosen (if any) and approved.

## Direction (both formats)

- [ ] Three hook candidates scored; the best chosen.
- [ ] Hook works with sound off.
- [ ] Face on frame 1.
- [ ] Stakes visible or said by 3 s.
- [ ] Beat strip written before the timeline.
- [ ] Every context scene has a `why` that quotes the creator.
- [ ] No invented facts, numbers, logos or UIs.
- [ ] One idea per frame.
- [ ] No layout over 35 % of the runtime.
- [ ] Last beat is a verdict or a face, not a graphic.

## Reel checklist

- [ ] 9:16, 1080×1920.
- [ ] 20–90 s.
- [ ] Change every 1.5–3 s.
- [ ] A re-hook near 25 %, 50 % and 75 %.
- [ ] Peak at 60–80 %.
- [ ] Full captions, 2–4 words, active word accented.
- [ ] Captions inside the safe area, never on the mouth.
- [ ] Music about 12 dB under.
- [ ] At most 12 SFX a minute.
- [ ] No end screen.
- [ ] No dead tail.
- [ ] Cover frame chosen.
- [ ] Caption written.

## Film checklist

- [ ] 16:9 (or source), source fps.
- [ ] 3–20 min.
- [ ] Hook 6–10 s with a promise.
- [ ] Chapters are promises, not labels.
- [ ] Change every 3–6 s.
- [ ] Takeovers 15–30 % of runtime, 4–12 s each.
- [ ] Face returns between takeovers.
- [ ] B-roll about one a minute, 2–5 s, motivated.
- [ ] Captions off except Hinglish and punchlines.
- [ ] Music about 18 dB under, ducked.
- [ ] At most 8 SFX a minute.
- [ ] Callback to the opening near the close.
- [ ] Title, description, chapters, credits, tags.
- [ ] Thumbnail prompt written.
- [ ] End screen only after the verdict.

## Picture

- [ ] Every transition is motivated.
- [ ] No transition type twice in a row (cuts may repeat).
- [ ] Punches on stressed words only, spaced.
- [ ] Text 32 px+ at 1080p; 48 px+ for reel captions.
- [ ] No text over the mouth, eyes or hands.
- [ ] No empty plates.
- [ ] No cramped layout.
- [ ] Every card matches the line that triggered it.
- [ ] The transparent hole shows the creator, not the ceiling or a hand.
- [ ] No captions stacked under a card's own text.
- [ ] Type does not cover a caption.
- [ ] Every B-roll is motivated and stays 2–5 s.
- [ ] Stills checked at every beat, card and type event.
- [ ] First 3 s checked without sound.
- [ ] Last 2 s checked for a dead tail.

## Sound

- [ ] Voice first, about −14 LUFS.
- [ ] No clipped peaks.
- [ ] Music ducks under speech.
- [ ] Music lifts in pauses.
- [ ] No music swell under a critical sentence.
- [ ] SFX sparse and on meaning.
- [ ] No SFX on every cut.
- [ ] No canned applause or laugh track.
- [ ] Room tone is not dead silent.
- [ ] Credits or licence checked for the music.

## Proof

- [ ] `verify.py` run.
- [ ] 100 % of kept words present (or the misses explained).
- [ ] 0 cuts inside sound.
- [ ] 0 unexpected words.
- [ ] Loudness within ±2 LUFS of −14.
- [ ] No black or frozen stretch over 0.5 s.
- [ ] Duration matches the format.
- [ ] File plays on a phone.

## Delivery

- [ ] File path given.
- [ ] Runtime before/after given.
- [ ] Number of cuts and proof result given.
- [ ] Hook and beat strip given.
- [ ] Open items listed (screenshot, name, re-record).
- [ ] Music credit given.
- [ ] Upload copy given (film) or caption/cover given (reel).
- [ ] `out/stills.jpg` and `out/upload.md` checked.
- [ ] Lasting notes added to `reference/NOTES.md`.
