---
id: 0067-where-is-the-step-change
type: note
purpose: "Escalator review: the one shift most likely to make a rebuilt film far more recognisable (send a tiny picture with each shot), what two attackers found, a $1-capped first test which failed on 26 Dec 2026, and whether the sw4_v11 render should wait (no)."
scope: ["research", "strategy", "encode", "decode", "cost", "star-wars"]
tags: ["research", "strategy", "escalator", "keyframes", "compression", "ltx-2.5", "flux-klein", "cost"]
related:
  - "research/0067-where-is-the-step-change/evidence.md"
  - "research/0029-character-reference-continuity/research.md"
  - "research/0033-fidelity-yardstick-seinfeld/research.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0054-sw4-money-sheet/research.md"
---

# Where is the step change?

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `c531ce3c`, 26 Dec 2026. **$0, then a $0.38 test.** Sources, measurements and both attacks: [`evidence.md`](evidence.md).

**Tested the same day and dead by its own rule: [the result](#result-26-dec-2026-dead-by-the-rule).**

**Should this change the v11 render? No. Render v11 as it is and do not wait.** The idea below is for the version
after it. It may make a film look far more like itself. It does not make one cheaper, and I found no 10x cost cut.

## 1. The escalator: send a tiny picture with each shot

Send one real frame per shot at about **340 bytes**, plus who, what happens and what is said. FLUX.2 klein (already on
the pod) repaints it sharp and LTX-2.5 moves it.

- **Why it could be big:** from words, a rebuilt shot is picked from its neighbours 35% of the time (Seinfeld; 34-40%
  on 38 SW4 shots). Another real frame manages about 78%; chance is 10% (measured). Pictures hold place, size, light
  and colour, which words hold badly (guessed).
- **It fits:** words still needed plus all 2,070 frames is **949 KB** (measured).
- **Never tried:** 0029 ruled out only full-quality stills.

## 2. What it makes unnecessary

Lighting, colour, mood, setting and camera text, the style step, and the split between drawn-first-frame (616) and
words-only (1,454) shots. **Not** cast, speaker, voice, identity or costume. Undo: a flag.

## 3. What must be true, and the case against

**klein must turn a 340-byte smear into the right picture.** An attacker called it wounded, not dead:

- The smear alone is no better than today: 29% against 34-40%, too few shots to separate (measured).
- It costs about $2-3 more per film (guessed).
- A right first frame can still drift (0034).
- It is no longer "under 1 MB of text", as the README and public post say, and the frames show real actors. **Will's call.**

## 4. First test, for Will to approve

**Expected $0.39-0.56 on RunPod, hard cap $1.00, about 50 pod minutes and 10 of Will's.** Stills only. The script is
written ([how to run it](#how-to-run-it)) and **has been run: it failed** ([result](#result-26-dec-2026-dead-by-the-rule)). Take 60 shots (every 34th), first clean frame after each cut. Draw each three ways, same seed and
sheets: **A** v11's words; **B** short words plus the 340-byte picture; **C** B with a 5 KB picture (the ceiling).
Score against a different frame of the shot; Will picks blind. Sixty shots catch a big effect only.

| Result | Meaning |
|---|---|
| C beats A by under 20 points, or Will picks C under 65% | **Dead** with this image model |
| C passes; B beats A by under 15 points or is picked under 65% | 340 bytes is too few; try fewer, bigger pictures |
| B draws a wrong or merged person in over 6 of 60 | Dead as designed |
| B passes all | 0035's 38-shot window as video, about $1 |

### Result (26 Dec 2026): dead by the rule

180 stills drawn in 33 pod minutes, **$0.38**, no pod left.

| Drawn from | Scorer picks the right shot | Against A |
|---|---|---|
| A: v11's words | 26/60, 43% | |
| B: words and 340 bytes | 32/60, 53% | +10 points, needed 15 |
| C: words and 5 KB | 37/60, 62% | +18.3 points, needed 20 |
| *A real frame (ceiling)* | *47/60, 78%* | |

- **C missed by one shot** (11 more hits; 12 needed). A near miss, but the rule was set first, so it stands. Will's blind
  pick was not run: it could not change the outcome.
- **B fails a second rule.** By the Director agent's eye, about 11 of 60 have a doubled or wrong person (limit 6): shots
  917, 951, 985, 1189, 1291, 1359, 1461, 1529, 1971, 2039, 883. The words name a person and the smear shows a blob,
  so klein draws both. One viewer, not blind, and A was not counted the same way.
- **What it did do:** framing and placing are plainly nearer the film in B and C (33, 135, 1257, 1393).
- **What no arm did:** the film's dark shots come out bright, with or without a picture (237, 407, 1223).

**So:** no picture in the format, "under 1 MB of text" stays true, and v11 is unchanged. Reopen with a different image
model, not with bigger pictures or new wording.

### How to run it

[`stills.py`](stills.py), rules in [`evidence.md`](evidence.md#the-first-tests-rules). Will approved up to $1
(26 Dec). On the Mac, from a checkout of `main`, with no other paid RunPod job running:

```bash
S=docs/research/0067-where-is-the-step-change/stills.py
T=$HOME/lossy-test/0067
uv run --extra fidelity python $S --dry-run      # $0, about 3 min, fake stills, writes ~/lossy-test/0067-dry
uv run python $S prepare --out $T                # $0, about 2 min: frames, pictures, prompts

# PAID. The only line that spends money.
uv run python tools/with_keys.py uv run python tools/capped_run.py --cap 1.0 --margin 0.25 --no-project \
  --retries 2 --output-dir $T --progress $T/draw_progress.json -- uv run python $S draw --out $T

uv run --extra fidelity python $S score --out $T    # $0
uv run python $S pick --out $T                      # $0, Will: open the address it prints, about 10 min
uv run --extra fidelity python $S verdict --out $T  # $0: the table above
```

`capped_run` stops at $0.70 spent (the $1.00 cap less its reserve) and terminates the pod. Run the same line again to
carry on: finished stills are not redrawn and the cap still counts from the first start.

**Dry run (26 Dec, $0):** pictures are 344 bytes a shot for B and 4,991 for C; 8 people need a sheet; **$0.37-0.56**,
38-49 pod minutes. The scorer picks a real frame 78% of the time and B's picture as sent 25%, as measured above
(78%, 24-29%). The stills were fake, so it says nothing about klein.

## 5. What to pause

Nothing in the v11 run. The test has been read (it failed), so nothing is on hold for it. It had held new look, colour and style wording work and 0032's unrun chart.

## 6. Runners-up

- **Faster card, worth trying before v11:** a tester's RTX 5090 does a longer clip in 28.7 s against our 91.8 s. About
  **$30 and 21 hours, against $37-45 and 62-72** (guessed); 32 GB may not be enough. Run
  [0066's test](../0066-sw4-prompt-length/README.md#the-smallest-paid-test-not-run) on one: about $0.50, cap $1.50.
  Saves a third, not 10x.
- **Stills with voices, about $5.50-7.50:** silent between lines; the fallback if ~$45 is refused.
- **Several shots per generation** (LTX-2.5): maybe a third cheaper; untested.
- **A 128-byte picture and no words** (CoD): too little survives.
- **Hosted video models:** $180 to $5,000 a film.

## 7. Assumptions to reopen

- "No picture from the film": only judged for full-quality stills.
- "A6000/A40 is cheapest": expired; the $0.33 A6000 price is gone, now $0.69.
- "One shot per generation": from the first model, which could do no more.
- "Fewer wrong labels means a better film": no record of anyone watching a whole reconstruction. Seinfeld is free to watch.
