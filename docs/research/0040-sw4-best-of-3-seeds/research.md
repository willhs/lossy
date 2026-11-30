---
id: 0040-sw4-best-of-3-seeds
type: note
purpose: "Does rendering each keyframe shot three times and keeping the take whose face holds, picked by machine, reduce face drift on the 0035 window? Pre-registration; not yet rendered."
scope: ["research", "decode", "character-continuity", "star-wars"]
tags: ["research", "star-wars", "ltx-2.5", "keyframe", "seeds", "go-no-go"]
related:
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
  - "research/0037-faces-flags-refactor-review/research.md"
---

# SW4: best of 3 seeds per keyframe shot, picked by machine (experiment 4 of 0038)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `0be05956`. **Status (1 Dec 2026): pre-registered, not rendered. No result and no
verdict yet.** Nothing has been rented or spent.

## Pre-registration (written and committed before any new take was rendered)

### Question

Every drift number so far is one seed per shot (0031 lists "more than one seed per shot" as
untried). If drift varies by seed, rendering a shot again and keeping the take whose face holds
is a fix with no new conditioning, so no freeze (0035).

### Takes

Window: shots 1284-1321, 0035's base run. **Take 1** is base's clip. **Takes 2 and 3** re-render
only the 14 keyframe shots with `--seed-offset 1000` and `2000` (base's seed is the shot index).
Same keyframes, same prompts, same setup (one-stage 640x352, klein cache, native audio). The
other 24 shots are base's clips byte for byte.

Checked before registering, free:

- `check_same_inputs.py` serves all 14 keyframes and 4 sheets from base's cache. A frame's cache
  key covers its prompt, which wraps the shot's video prompt, so image and words are unchanged.
  With a different style prefix the same check fails on a cache miss. **[Observed]**
- In the LTX-2.5 graph, changing the seed changes one node only, stage 1's `noise_seed`.
  **[Observed]**

### Picking rule (no human; `pick_takes.py`, tests in `tests/test_pick_takes.py`)

From the task, with the gaps filled in (marked *chosen here*):

1. Sample 5 frames per clip, evenly spaced from first to last *(chosen here)*, scaled to 1280x704.
2. A frame's score is the SFace cosine of its tallest face (`faces.pick`) to the character's
   sheet (the sheet's first face, as 0037 fixed). With two characters in the keyframe (1305,
   1315, 1318, 1319, 1320), the better of the two *(chosen here)*. A frame with no face of at
   least 40 px has no score *(chosen here)*.
3. A take's score is its **lowest** frame score. A take with no scored frame ranks last.
4. Drop any take whose mean frame-to-frame change (0035's motion number) is under half of
   base's for that shot.
5. Keep the highest score; ties go to the lower take number *(chosen here)*.

Also recorded: how often take 1 wins.

### Pass rule (0035 rule 1, unchanged, on the picked set)

All of:

- **K-mid** at least +0.05 over base's 0.445;
- **drift** keyframe -> last down by at least 0.10 from 0.153;
- **M** (0.292) and **pooled** across-shot (0.391) fall by no more than 0.03;
- **at most 2 of 14** keyframe shots damaged by eye against base (frozen where base moves, snaps
  or pops back near the end, or doubles or merges a person).

FAIL otherwise. Scored with 0034's `score_window.py`, 0035's `summarise.py` and
`anchor_eye_check.py`, labels by eye under 0034's rule.

### Spread between seeds *(threshold chosen here)*

Per shot, the highest minus the lowest take score. **The takes drift alike, and the seed lever is
closed, if that spread is under 0.10 on at least 7 of the 9 single-person keyframe shots**,
whatever the pass lines say.

### Caveat fixed in advance

Picking and scoring use the same measure (sheet cosine), on different frames (the lowest of five
to pick, the middle frame for K-mid). A pass shows the picker moves the number; it does not show
a viewer sees the difference. The side-by-side clip is for that.

### Cost

**$1.00 RunPod hard cap** for both takes together (`tools/capped_run.py`, one baseline, margin
$0.30, so it stops at $0.70 spent), $0 fal. Estimate about $0.52: 0035's two 14-clip arms cost
$0.51 together. Film-wide, two extra takes on 793 keyframe shots at 47 s and $0.63/h is about
**+$13**; retaking only shots whose first take drifts would be about half. **[Inferred]**

## How to run

Needs `RUNPOD_API_KEY` (a Manager job with `secrets=true`) and `$WS` holding copies of
`runs/base`, `face_models` and `scores_0035/base` from
`~/projects/lossy/output/sw4-consistency-20261125/`. From the repo root:

```bash
WS=<job workspace> bash docs/research/0040-sw4-best-of-3-seeds/window_seeds.sh
```

It checks the inputs, forks base twice, renders under the cap, reports pods and journals, picks,
stitches the picked set and writes its face candidates. Evidence goes to `$WS/evidence/seeds/`.

## After the render

1. Label by eye. `carry_labels.py` has copied base's labels by box position; a new seed moves
   faces, so **check every frame of every re-picked shot** in `$WS/scores_0040/picked/crops.jpg`
   and correct `labels.json`.
2. `score_window.py score $WS/scores_0040/picked --sheets $WS/runs/picked/characters --models
   $WS/face_models`, then `summarise.py $WS/scores_0035/base $WS/scores_0040/picked`.
3. `anchor_eye_check.py` on base, take2, take3 and picked for the 14 shots; count damage.
4. Side-by-side clip of base and picked, and one `cp` command for Will.
5. Replace the status line with the verdict, the spread and take 1's win count.

## Checked so far (free, on the Mac)

Fed base's clips as all three takes, the pick, stitch, candidate and scoring chain reproduces
0035's base numbers exactly (K-mid 0.445, drift 0.153, M 0.292, pooled 0.391), the carried labels
match the by-eye ones on all 54 frames, and the motion numbers agree with `anchor_eye_check.py`.
This run happened after the rule above was written, and nothing in the rule changed afterwards.
**[Observed]**

Not exercised: anything that needs a pod.
