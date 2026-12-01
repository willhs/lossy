---
id: 0040-sw4-best-of-3-seeds
type: note
purpose: "Does rendering each keyframe shot three times and keeping the take whose face holds, picked by machine, reduce face drift on the 0035 window? No (FAIL), and one-seed comparisons on this window swing as much as the pass margins."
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

Steady task `0be05956`. **Verdict (1 Dec 2026): FAIL.** $0.69 RunPod of the $1.00 cap, $0 fal.

## Answer

- **The picked set fails 0035's rule.** K-mid rose 0.042 (needed 0.05) and drift keyframe -> last
  fell 0.014 (needed 0.10). M and pooled held, and no shot is damaged by eye.
- **A better picker would not change the verdict.** Choosing each shot's take with hindsight, on
  the by-eye numbers themselves, gives drift 0.121 at best (-0.033). **Do not add seed retakes to
  the full run**; the +$13 stays unspent. (Post hoc.)
- **The takes did not "drift alike" by the registered threshold** (spread under 0.10 on 5 of 9
  single-person shots; the trigger was 7). Seeds do vary, but not enough where it counts: of the
  four shots that drift most in base (1287, 1297, 1296, 1321), three drift 0.24 or more in every
  take; 1296 is the exception (0.28, 0.08, 0.13). (Last part post hoc.)
- **One seed is a noisy measurement.** The three takes differ only in seed, yet as whole arms
  their drift runs 0.153 to 0.257 and M 0.255 to 0.332. Both ranges are as large as or larger
  than the margins 0035's rule decides on. Read any one-seed result near those lines with that
  in mind. (Post hoc.)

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

## Checked before the render (free, on the Mac)

Fed base's clips as all three takes, the pick, stitch, candidate and scoring chain reproduced
0035's base numbers exactly (K-mid 0.445, drift 0.153, M 0.292, pooled 0.391), the carried labels
matched the by-eye ones on all 54 frames, and the motion numbers agreed with
`anchor_eye_check.py`. This ran after the rule above was written; the rule did not change.
**[Observed]**

## Results

### Pass lines (picked set, by-eye labels)

| Line | Needed | base | picked | |
|---|---|---|---|---|
| K-mid | >= 0.495 | 0.445 | 0.488 (+0.042) | **fail** |
| drift keyframe -> last | <= 0.053 | 0.153 | 0.139 (-0.014) | **fail** |
| M | >= 0.262 | 0.292 | 0.313 (+0.021) | pass |
| pooled across-shot | >= 0.361 | 0.391 | 0.385 (-0.006) | pass |
| damaged by eye | <= 2 of 14 | | 0 of 14 | pass |

**[Observed]** 43 faces labelled in each, the same frames as base. The damage count is one
reader's (an agent), on filmstrips. In 1305 the picked take has both people turn and run away
from the camera, which base does not do; it is a smooth move, not a freeze, snap or merge.

One sample is odd in base and here alike: `1321/first` lands on the tail of shot 1320, because
stitched cuts sit a few frames off. It is labelled as base labelled it. Dropping it from both
moves pooled to 0.394 and 0.386, which changes no line. **[Observed]**

### Spread between seeds (the picker's own scores; `pick_takes.py`)

Lowest-frame score / motion; `x` = dropped for lack of motion.

| Shot | Take 1 | Take 2 | Take 3 | Spread | Picked |
|---|---|---|---|---|---|
| 1285 Han | 0.53 / 0.47 | 0.49 / 1.10 | 0.47 / 1.09 | 0.06 | 1 |
| 1286 Leia | 0.38 / 4.81 | 0.44 / 3.82 | 0.40 / 4.71 | 0.06 | 2 |
| 1287 Han | 0.27 / 3.85 | 0.29 / 1.58 x | 0.42 / 2.73 | 0.15 | 3 |
| 1290 Obi-Wan | 0.61 / 1.30 | 0.52 / 1.79 | 0.23 / 1.53 | 0.38 | 1 |
| 1292 Obi-Wan | 0.53 / 1.28 | 0.50 / 1.79 | 0.25 / 1.46 | 0.28 | 1 |
| 1296 Obi-Wan | 0.29 / 0.95 | 0.35 / 1.32 | 0.35 / 1.73 | 0.05 | 3 |
| 1297 Leia | 0.03 / 5.05 | 0.15 / 5.64 | -0.06 / 4.11 | 0.21 | 2 |
| 1305 two | 0.08 / 7.44 | 0.05 / 6.08 | 0.12 / 9.27 | 0.07 | 3 |
| 1307 Han | 0.57 / 9.52 | 0.56 / 2.05 x | 0.55 / 10.15 | 0.02 | 1 |
| 1315 two | 0.13 / 12.48 | -0.04 / 16.78 | 0.18 / 17.49 | 0.22 | 3 |
| 1318 two | 0.17 / 3.49 | 0.26 / 4.51 | 0.19 / 3.91 | 0.09 | 2 |
| 1319 two | 0.19 / 9.29 | 0.17 / 2.75 x | 0.12 / 5.40 | 0.06 | 1 |
| 1320 two | 0.17 / 10.20 | 0.29 / 10.06 | 0.09 / 7.44 | 0.20 | 2 |
| 1321 Leia | 0.07 / 0.64 | 0.17 / 0.86 | 0.13 / 0.81 | 0.10 | 2 |

**Take 1 won 5 of 14** (take 2: 5, take 3: 4). The spread is under 0.10 on 5 of the 9
single-person shots, below the 7 that would have closed the lever on spread alone. **[Observed]**

### Post hoc: each seed on its own, by eye (`per_take.py`)

Not pre-registered. Takes 2 and 3 were stitched and labelled the same way as base.

| Arm | K-mid | drift keyframe -> last | M | pooled |
|---|---|---|---|---|
| take 1 (base) | 0.445 | 0.153 | 0.292 | 0.391 |
| take 2 | 0.475 | 0.157 | 0.332 | 0.397 |
| take 3 | 0.429 | 0.257 | 0.255 | 0.340 |

| Shot | middle: t1 / t2 / t3 | drift: t1 / t2 / t3 |
|---|---|---|
| 1285 | 0.57 / 0.54 / 0.54 | 0.06 / 0.09 / 0.17 |
| 1286 | 0.50 / 0.54 / 0.55 | 0.15 / 0.11 / 0.16 |
| 1287 | 0.58 / 0.58 / 0.60 | 0.42 / 0.39 / 0.53 |
| 1290 | 0.62 / 0.62 / 0.54 | -0.16 / -0.10 / 0.17 |
| 1292 | 0.57 / 0.54 / 0.43 | 0.04 / 0.19 / 0.42 |
| 1296 | 0.32 / 0.41 / 0.34 | 0.28 / 0.08 / 0.13 |
| 1297 | -0.04 / 0.24 / 0.00 | 0.31 / 0.31 / 0.36 |
| 1307 | 0.63 / 0.53 / 0.58 | 0.00 / 0.09 / 0.08 |
| 1321 | 0.26 / 0.28 / 0.27 | 0.27 / 0.24 / 0.29 |

**Oracle upper bounds** (choose per shot with the very number being reported, so no picker over
these three clips can do better): K-mid **0.496** (+0.051, a bare pass), drift **0.121**
(-0.033, a third of what is needed). **[Observed; arithmetic]**

**What one seed is worth.** Take 3 alone, with nothing changed but the seed, would have broken
both guard rails against base (M -0.037, pooled -0.051, limit -0.03) and raised drift by 0.104.
0035's end-anchor arms moved drift by 0.12-0.13 and its E2 arm missed K-mid by 0.01; margins that
size are within what seeds did here. Three seeds are too few to put an error bar on it, and this
does not overturn 0035, whose arms were rejected on damage by eye. The three-seed means for this
window are K-mid 0.450, drift 0.189, M 0.293, pooled 0.376. **[Observed; the reading of 0035
Inferred]**

### Two holes in the picker (post hoc)

- **The tallest face is not always the character.** In the last frame of 1287's take 3, Han turns
  to profile and the man behind him is taller, so the picker scored the other man (0.43; Han's own
  face was 0.12). It then chose take 3, the take with that shot's worst by-eye drift (0.53).
- **A hidden face costs nothing.** Frames with no face have no score, so a take where people turn
  away (1305, take 3) is not penalised for it.

Neither changes the verdict: the oracle bound has neither hole.

### Cost and hygiene

**$0.69 RunPod** ($26.63 -> $25.93 over this run; the two pods' own session estimates, $0.31 and
$0.38, add to the same), about $0.17 over the $0.52 estimate and $0.007 under the $0.70 stop
line. $0 fal. All 38 shots completed in both takes with no keyframe fallback; each new clip's
first frame matches its keyframe. At the end: 0 pods, both ownership journals empty. A pod seen
on the account minutes later was another job's and was left alone. **[Observed]**

Film-wide, two extra takes on 793 keyframe shots would be about **+$13** at 0030's per-clip rate,
or about half that retaking only shots whose first take drifts. Neither buys a pass here.
**[Inferred]**

## Reproduce

Needs `RUNPOD_API_KEY` (this job ran it as `op run --env-file .env.tpl -- bash ...` with the job's
secrets injection) and `$WS` holding copies of `runs/base`, `face_models` and `scores_0035/base`
from `~/projects/lossy/output/sw4-consistency-20261125/`. From the repo root:

```bash
WS=<job workspace> bash docs/research/0040-sw4-best-of-3-seeds/window_seeds.sh
```

Then, free:

1. `hand_labels.py $WS/scores_0035/base $WS/scores_0040/picked` (after `carry_labels.py`, which
   the script runs). The labels are for these clips; a new render needs its frames re-read.
2. `score_window.py score`, then `summarise.py $WS/scores_0035/base $WS/scores_0040/picked`.
3. `anchor_eye_check.py` for the damage count.
4. For the per-seed table: stitch take2 and take3, run `score_window.py candidates`,
   `carry_labels.py`, `hand_labels.py` and `score`, then `per_take.py`.

**Gotcha:** a saved `candidates.json` records the video's path in the job that made it, which can
be another job's workspace. Do not read frames through that field; use your own copy of the run.
(This job's labelling script did so once, read only, before that was noticed.)
