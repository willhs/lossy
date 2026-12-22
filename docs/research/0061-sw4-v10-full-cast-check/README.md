---
id: 0061-sw4-v10-full-cast-check
type: note
purpose: "Every shot of the sw4_v10 encode checked with the blind Opus cast checker (0056): wrong and missing names film-wide, per character and by stretch, flags confirmed against the frames, causes in the encode step, and a render or fix-first recommendation. $0."
scope: ["research", "encode", "cast", "star-wars", "qa"]
tags: ["research", "cast", "characters", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0056-opus-visual-cast-check/README.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0058-opus-cast-backend-trial/README.md"
  - "research/0060-sceptical-check-cast-and-speakers/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Every shot of sw4_v10, checked

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `27823a78`. Spend **$0**: `claude -p` on the subscription. The encode dir is only read.

## Rules (committed before any flag was read)

- **Input:** all 2,070 shots of `sw4_v10`, `tools/cast_check.py --sample 2070 --seed 0`, unchanged
  (a sample as large as the film already returns every shot).
- **Flags** as in 0056: wrong = cast entry neither seen nor unsure; missing = seen but not cast.
- **Groups:** *main* = Luke, Leia, Han, Obi-Wan, C-3PO, R2-D2, Chewbacca, Vader; *pilots* = every
  `red_*` and `gold_*` entry, never counted in a headline rate; *others* = the rest.
- **Frame check:** every main flag, plus 40 flags drawn at random (seed 61) from all flags. Each is
  marked real, false or can't tell from the same keyframes. Can't tell never counts as real.
- **Rates:** every shot is asked, so a flag rate has no sampling error. The interval on a *real*
  rate comes from the frame check (Wilson, 95%), and one on the spread between stretches from a
  bootstrap over 40-shot stretches, the cast step's batch.
- **Weakness known in advance:** I am the same model as the checker, and I see the flag when I look.
