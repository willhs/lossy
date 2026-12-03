---
id: 0043-combined-window-costume-and-swap
type: note
purpose: "With the face swap applied after the costume lock, do faces hold as well as base while the clothes stay right, on the 0035 window (SW4 1284-1321)? Pre-registration; Will's eye decides."
scope: ["research", "character-continuity", "star-wars", "keyframe", "wardrobe", "face-swap"]
tags: ["research", "star-wars", "ltx-2.5", "face-swap", "wardrobe"]
related:
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0041-costume-lock-on-the-0035-window/research.md"
  - "research/0039-multi-person-face-swap/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
---

# Combined window: costume lock + face swap (research 0038, step 2 of "What would justify the full run")

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task 3a450c6f. RunPod cap **$0.80**, $0 fal, $0 Gemini. Nothing is posted or uploaded.

## Pre-registration (committed before anything is rendered or swapped)

### Question

With the face swap run over the costume-lock clips, do faces hold as well as base while the clothes
stay right? [0041](../0041-costume-lock-on-the-0035-window/research.md) fixed clothes (10 of 11
rendered keyframe shots in costume, base 7 of 14) but pooled face likeness fell 0.033, and three
shots (1319-1321) were never rendered, so it closed as inconclusive. [0039](../0039-multi-person-face-swap/research.md)
passed the swap on its own.

### Premise check (done before this note; read-only)

- `--costume-file` is already on main (commit 07061e4), so no branch merge was needed.
- 0041's rendered costume run exists only in its job workspace. On the operator's instruction (steer
  7892bde3) it was copied read-only into this job's workspace (`runs/costume`, `runs/base`,
  `face_models`, `evidence/scores*`); that workspace was not edited.
- The copied costume run has clips for 1284-1318 and the 14 costume keyframes (incl. 1319-1321).
  Its progress file lacks 1318 although `1318.mp4` is on disk (1.32 s, plays); it is added to the
  progress file rather than re-rendered. **Missing: 1319, 1320, 1321.** Nothing else is missing:
  every other clip is base's, byte for byte (0041's fork).

### What is rendered and made

| Arm | What | Cost |
|---|---|---|
| **base** | 0035's saved window, shots 1284-1321, unchanged (not re-rendered) | $0 |
| **costume** | 0041's fork: 24 prompts changed by `--costume-file`, plus 1319-1321 rendered now with the same flags and style prefix (`window_costume.sh`, cap-guarded) | RunPod, about $0.15 |
| **costume+swap** | the costume window stitched as the pipeline does (each clip's own LTX audio, Lanczos to 1280x704), then `tools/face_swap.py` (near-noise guard 0.10, runner-up margin 0.05) over every shot naming one to three people | $0 (Mac CPU) |

Two videos are made for Will: the **base window** and the **costume+swap window**, plus a side by
side. They live under `output/` in the job worktree (not in git: public repo). Costume-only is also
stitched and scored but is a measuring arm, not a deliverable.

### Numbers reported (0034's `score_window.py` and 0035's `summarise.py`, unchanged)

Labelling rule 0034's/0041's: every YuNet face labelled by eye from the crop sheet; a labelled face
is the character's own human face, never a helmet, droid, Wookiee or the other named person.
Existing labels (0041's `face_labels.json`) are reused; new frames (1321, and the swapped video's
faces) are labelled by eye, swapped labels carried by box overlap (`carry_labels.py`).

1. **K-mid, M, pooled** for base, costume, costume+swap, with deltas to base (base 0.445 / 0.292 / 0.391
   in 0041; recomputed here).
2. The same three measures **on identical (shot, position, character) keys in all three arms**. 0041
   found the unequal key sets flatter the costume arm, so this is the like-for-like read.
3. **Costume count out of 14** keyframe shots, 0041's rule, counted on the costume+swap window and on
   the costume window (a swap changes faces, not clothes; the count says so).
4. **Shots damaged by eye** (0035's rule, `anchor_eye_check.py` unchanged), and for the swap:
   `0039/audit.py switches` (0 switches inside a shot) and a crop audit of every swapped face
   (wrong person, helmet, droid, Chewbacca).
5. Shots swapped out of 38, and any shot that lost its swap to the new 0.05 margin (reason in
   `OUT.mp4.json`). This is the first measurement of the margin on real footage.
6. Spend (balance drop, pods left 0, journal empty).

### Reading the result (no automatic pass)

**There is no pass or fail line in this note.** Will watches the two videos and decides: run the
full film (with a new date) or park. The numbers are context for that look, not a verdict.

To answer "did the swap win back the face loss" I will say plainly, from the numbers: *yes* if
costume+swap is within 0.03 of base on K-mid, M and pooled (0041's own tolerance) and also above
costume-only on all three; *partly* if above costume-only but outside 0.03 on any; *no* otherwise.
I will say separately whether the clothes survived (count) and whether I saw damage by eye. One
reader (an agent); Will's eye on the videos overrides all of it.

### Out of scope

0040 (best of 3 seeds) and 0042 (end frame) failed and are left out. The shot-map fix for 1315 and
1320 (0041, "Before using the costume line again") is **not** made here: it would be a second change.
The full SW4 run (job 08db840b) is untouched.
