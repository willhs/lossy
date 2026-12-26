---
id: 0067-where-is-the-step-change
type: note
purpose: "Escalator review: the one shift most likely to make a rebuilt film far more recognisable (send a tiny picture with each shot), what two attackers found, a $1-capped first test for Will to approve, and whether the sw4_v11 render should wait (no). $0."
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

Steady task `c531ce3c`, 26 Dec 2026. **$0.** Every claim is marked measured, sourced or guessed. Details,
sources and both attacks: [`evidence.md`](evidence.md).

**Should this change the v11 render? No. Render v11 as it is, and do not wait for this.** The idea below is for
the version after it. It may make a film look far more like itself. It does not make one cheaper, and I
found nothing that cuts the cost 10x.

## 1. The escalator: send a tiny picture with each shot, not only words

Today a shot travels as a page of words and the decoder invents the picture. Instead, send one real frame per
shot squeezed to about **340 bytes**, plus who is there, what happens and what is said. The image model already
on the pod (FLUX.2 klein) repaints it sharp, and LTX-2.5 moves it.

- **Why it could be big.** From words, a rebuilt shot is picked out from its neighbours 35% of the time on
  Seinfeld and 34-40% on 38 SW4 shots; another real frame of the shot manages about 78%; chance is 10% (measured: 0033,
  and here). That gap is
  where, how big, what light and what colour, which a picture holds and words hold badly (guessed).
- **It fits.** All 2,070 frames pack into 704 KB as one tiny AV1 video. With the words still needed, the film is
  **949 KB** (measured).
- **Nobody here has tried it.** 0029 ruled out full-quality film stills, in one table row. A tiny one was
  never considered.

## 2. What it makes unnecessary

The lighting, colour, mood, setting and camera text, the style step, and the split between shots that get a
first frame (616) and shots drawn from words alone (1,454). **Not** the cast, speaker, voice, identity or costume
steps: at 340 bytes you cannot see who it is. Undo: a flag; the words-only path stays.

## 3. What must be true, and the case against

**klein must turn a 340-byte smear into the right picture, not a confident wrong one.** A fresh attacker
called the idea wounded, not dead:

- **The smear alone is no better than today's render**: 29% against 34-40% on the same 38 shots, too few to
  separate them (measured). At 125-176 bytes it is near chance. The gain has to come from picture and words together.
- **It costs about $2-3 more per film**, not less: 1,454 extra stills, and the video still has to be made.
- **A right first frame can still drift.** 7 of 13 shots lost much of their face likeness inside the clip (0034).
- **It is not "a film in under 1 MB of text".** README and the public post say text. It would need its own name,
  such as "words plus 340 bytes a shot". The frames show real actors, though barely. **Will's call.**

## 4. The first test, for Will to approve

**Expected $0.39-0.56 on RunPod, hard cap $1.00, about 50 minutes of pod time, 10 minutes of Will's.** Stills only, no video.
A small $0 job writes the script first.

1. Take 60 shots by rule (every 34th), so droids, space and crowds are in. Use the first clean frame after each cut.
2. Draw each one three ways with the same seed and the same character sheets: **A** v11's words; **B** short words
   plus the 340-byte picture; **C** as B with a generous 5 KB picture, to test the ceiling. 180 stills, up to 22 sheets.
3. Score against a *different* frame of the shot, so copying is not rewarded. Will picks the one more like the film,
   blind, for each pair. Sixty shots catch a big effect only.

| Result | Meaning |
|---|---|
| C beats A by under 20 points, or Will picks C under 65% of the time | **Dead** with this image model. It says nothing about a better one |
| C passes; B beats A by under 15 points, or under 65% | 340 bytes is too few. Try fewer, bigger pictures |
| B draws the wrong or a merged person in over 6 of 60 | Dead as designed |
| B passes all three | Next: 0035's 38-shot window as video, about $1, against the renders we have |

## 5. What to pause

Nothing in the v11 run. Until the test is read, hold new work on look, colour and style wording for the *next*
encode, and 0032's unrun words-only chart, which would want this as an extra arm.

## 6. Runners-up

- **A faster card: the one thing worth trying before v11.** A tester reports 28.7 s for a longer clip on an RTX 5090
  than the one that takes us 91.8 s (sourced; 0030). That is **about $30 and 21 hours of video, against $37-45 and
  62-72 hours in all** (guessed). Risk: it nearly fills the card's 32 GB. Running
  [0066's 12-clip test](../0066-sw4-prompt-length/README.md#the-smallest-paid-test-not-run) on a 5090 answers both
  questions for about $0.50, cap $1.50. Lost because it saves a third, not 10x.
- **The whole film as stills with voices, about $5.50-7.50.** Lost because it is silent between lines and half of it
  is shots held over 5 s. It is the fallback if Will says no to a ~$45 render.
- **Several shots per generation** (LTX-2.5 multi-shot). Could save about a third and steady the faces. Untested.
- **A picture with no words at all** (128 bytes, Microsoft's CoD codec). Square images only, its paper does
  not discuss faces, and a plain AV1 picture that small scored near chance here.
- **Hosted video models.** $180 to $5,000 a film.

## 7. Assumptions to reopen

- **"No picture from the film may be sent"**: assumed, and only judged for full-quality stills.
- **"A 48 GB A6000 or A40 is the cheapest card"**: expired. The $0.33 community price is no longer listed; the A6000 is now $0.69.
- **"One shot per generation"**: assumed since the first model, which could do nothing else.
- **"Fewer wrong labels means a better film"**: assumed. I found no record of anyone watching a whole
  reconstruction. The finished 23-minute Seinfeld episode is the free way to find out.
