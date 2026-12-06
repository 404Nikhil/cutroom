# Craft: the decisions that make an edit feel intentional

## The three questions

Every few seconds, the viewer is silently asking:

1. **What is this?** — the promise.
2. **Why should I care?** — the stakes.
3. **What happens next?** — the open loop.

An edit fails when any answer is missing for too long. The format gate sets how long "too long" is.

## Hooks

A hook is not a sentence. It is a contract: *stay for this and you will get that.*

### Ten hook patterns

| Pattern | Shape | Best for |
|---|---|---|
| Stakes | "This cost me ₹4 lakh and three months." | story, case study |
| Contradiction | "Everyone says X. The data says the opposite." | opinion, explainer |
| Demonstration | show the result first, then rewind | tutorial, product |
| Question with a sharp edge | "Why does every editor do this wrong?" | education |
| Confession | "I was wrong about this for two years." | personal story |
| Number | "One change doubled the output." | proof-driven |
| Enemy | "This is the setting that ruins your audio." | practical |
| Before/after | the messy version, then the clean one | transformation |
| Open loop | "The last part is the part nobody expects." | narrative |
| Direct address | "If you edit on a laptop, this is for you." | niche audience |

### Scoring

Score each candidate 0–2 on:

- stakes by 3 s;
- a specific noun, number or result;
- an open loop;
- movement or a visible change by 0.5 s;
- the creator's face on frame 1;
- it sounds like the creator, not an ad.

Pick the highest. On a tie, pick the shorter. On a reel, prefer the one with movement. On a film, prefer the one with the clearest promise.

### Hooks to reject

- "In this video, I'm going to…"
- "Hey guys, welcome back."
- "Before we start, make sure to…"
- a logo, title card or animated intro;
- a slow fade from black;
- a question the viewer has no reason to care about yet.

## Rhythm

### The change map

List every visible change: cut, punch-in, context scene, takeover, type event, B-roll, transition. Then check the gaps.

| Format | Maximum gap | Target |
|---|---|---|
| Reel | 4 s | 1.5–3 s |
| Film | 8 s | 3–6 s |

A gap is not automatically bad. A held shot on a face can be the strongest beat in a film. The rule is: **if nothing changes, something must be happening in the performance or the sound.**

### Change types

- **Cut** — the thought continues. The default.
- **Jump cut / punch-in** — a new clause, a stressed word, a shift in energy. Use sparingly; constant alternating zooms feel like a template.
- **Context scene** — the line names a thing and the frame becomes it.
- **Takeover** — the creator is off screen and one idea owns the frame. Use for a process, a comparison, a number, a list or a chapter.
- **B-roll** — another clip carries the line. Short, motivated, never a hiding place.
- **Type** — a phrase lands on the word. Six words or fewer.
- **Transition** — a whip, push, zoom, reveal, dive, rise, flash, glitch, iris or fade. Use one only when it means something; never the same one twice in a row except cuts.

### The beat strip

Write it as a string before the timeline:

```
FACE · FACE(punch) · EDITOR(reveal) · FACE · PHONE · TAKEAWAY · FACE · TV · FACE(verdict)
```

Rules:

- no layout over 35 % of the runtime;
- never three context scenes in a row;
- at least four kinds of frame in a reel, six in a film;
- the last beat is a face or a verdict, not a graphic.

## Context scenes

The context rule: **when the creator names a thing, the frame can become that thing, with them inside it, on that line.**

### How to build one

1. Find the line that names the thing. Write it as the `why`.
2. Choose the smallest stage that shows it: a card, a phone, a browser, a TV, a call, an editor, a cinema, a polaroid, a post.
3. Put the creator inside the stage, not in front of a screenshot.
4. Show one real detail: the actual page, the real cut, the real number, the real message.
5. Make the detail readable on a phone.
6. Leave the stage before it overstays. 2–8 s on a reel, 4–12 s on a film.

`cutroom` draws these as generic cards with a transparent hole for the creator. That is the floor, not the ceiling: when the creator gives you the real page, logo or screenshot, put it in `assets/` and set `props.image` on the card, or add the real thing as a `broll` clip.

### What not to do

- a generic grey dashboard with no words;
- a fake notification that says nothing;
- a logo wall;
- a screenshot with no mark on the line that matters;
- a context scene that repeats the sentence instead of showing it;
- the creator shrunk into a corner for the whole video.

## Type

- One idea per frame. At most three things beside the creator.
- Six words or fewer per line. If it needs more, it is a subtitle, not a title.
- The active word can carry the accent; the rest stays quiet.
- Type lands on the word, not before it.
- 32 px minimum at 1080p; 48 px+ for reel captions; 64 px if the viewer is holding a phone at arm's length.
- Text never sits on the mouth, the eyes or the hands.
- No more than two fonts. One display, one text.
- No drop shadows so heavy they become the design.

## Sound

### Voice

- The voice is the mix. Everything else is under it.
- Master to about −14 LUFS integrated, true peak −1.5 dB.
- Cut breaths only when they are louder than the sentence; keep the ones that are part of the performance.
- Room tone is not a problem. A dead-silent room sounds fake.

### Music

- Reel: 12 dB under the voice. Film: 18 dB under.
- Duck on the voice, lift in pauses of 0.8 s or more.
- One bed is enough. Two if the story changes.
- No EDM, rock or drops under a sentence the viewer needs to hear.
- A stop can be stronger than a swell. Use silence as a edit.

### SFX

- Only on a change that means something.
- Reel: at most 12 a minute. Film: at most 8.
- A hit on a landing, a whoosh on a whip, a click on a UI, a pop on a word.
- Never a sound on every cut. That is a metronome, not a edit.

## Captions

### Reel

- On by default.
- 2–4 words per group.
- Active word in the accent colour.
- Bottom safe area: keep 220 px clear on a 1920-high frame.
- Do not cover the mouth.
- Break at punctuation, not mid-phrase.
- Fix names and numbers; do not "clean up" the creator's slang.

### Film

- Off by default.
- Add English subtitles for Hinglish lines and for punchlines that must land silently.
- If the platform requires captions, use the same word-group style but lower and smaller.

## The cheap tells

- a zoom on every cut;
- a whoosh on every transition;
- a stock "cinematic" colour grade that changes skin tone;
- captions in a font the creator would never use;
- a context scene with a fake UI;
- a music bed that never ducks;
- a title card before the face;
- a 10-second intro that says what the video is about;
- a "like and subscribe" before the payoff;
- an end screen that covers the verdict.

## Working with the creator

- Follow the footage. Do not pitch a story the take does not support.
- Keep their words. If a line is unclear, ask for a re-record rather than inventing a replacement.
- Show a short sample before a full film when the style is new.
- Finish end to end, then list what is open. Do not stop for small questions mid-render.
- When they give a reference, take the idea they name, not the whole edit.
- Write lasting notes down. Taste that is not written down is lost.
