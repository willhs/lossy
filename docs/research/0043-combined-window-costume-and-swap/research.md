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

## Result (3 Dec 2026): faces back to base, clothes kept; one wrong-person swap (1321). Will's eye decides

No pass line was set. Spend **$0.173** of the $0.80 RunPod cap (balance $24.583 -> $24.410, 0 pods,
ownership journal empty, `hygiene.txt`); $0 fal, $0 Gemini. Only 1319, 1320 and 1321 were
rendered; 1318 was in the copied run but missing from its progress
file and was added rather than re-rendered. The swap took 544 s on the Mac. Nothing was posted,
uploaded or committed as footage.

### The two videos for Will (not in git)

Open these on the Mac, in the job worktree
`/Users/will/workspaces/lossy-combined-2-minute-window-costume-475402/lossy/output/0043-combined-window/`:

| File | What |
|---|---|
| `base_window.mp4` | 0035's base window, shots 1284-1321, 121.8 s, with its own LTX sound |
| `costume_swap_window.mp4` | costume lock + face swap, same cuts and audio, 121.8 s. **Shot 1321 is wrongly swapped (see below)** |
| `side_by_side_base_vs_costume_swap.mp4` | the two above, labelled, base on the left |
| `costume_swap_window_1321_unswapped.mp4` | not registered: the same, with the 1321 swap undone (frames 2981-3045 from the unswapped costume window). It is 2 frames short (3044 against 3046), so its end drifts by 0.08 s |
| `costume_swap_window.mp4.json` | the swap's report (per shot, per face) |

The worktree is cleaned up after the job lands, so copy the folder out first if you want to keep it.

### Numbers (0034's `score_window.py` and 0035's `summarise.py`, unchanged; `summary_registered.txt`)

Base reproduces 0035's and 0041's 0.445 / 0.292 / 0.391 exactly. "Registered" is each arm on its own
labelled faces; "same frames" keeps only the frames with a labelled face in all three arms
(`same_keys.py`, `summary_same_keys.txt`), which is the fair read since 0041 found the costume arm has
faces in mixed shots where base had helmets.

| Arm | K-mid | M | Pooled | Same frames: K-mid / M / pooled |
|---|---|---|---|---|
| base | 0.445 | 0.292 | 0.391 | 0.445 / 0.356 / 0.377 |
| costume only | 0.411 (-0.034) | 0.288 (-0.003) | 0.360 (-0.031) | 0.411 / 0.338 / **0.308 (-0.069)** |
| costume + swap | 0.592 (+0.147) | 0.379 (+0.087) | 0.416 (+0.025) | 0.592 / 0.466 / **0.381 (+0.004)** |

With 1321 now rendered the costume-only loss is -0.031 pooled on its own faces (0041 projected
about -0.036) and -0.069 on shared frames. **[Observed]** Costume-only's loss is mostly Han (1287,
1307, as 0041 found).

**Read with care:** the swap pastes the character's own sheet face, and the scorer compares to
that same sheet, so a swapped face scores high by construction. The numbers show the swap puts the
sheet's face back where the render lost it; they do not show the faces look good. That is for the
video.

### Did the swap win back the face loss?

By the rule written above, **yes**: costume + swap is within 0.03 of base on K-mid, M and pooled
(above base on all three) and above costume-only on all three. Two things temper it: the score is
circular as just said, and shot 1321 is a wrong swap that the score does not see (below).

### Clothes

- **Costume count: 13 of 14** keyframe shots in costume (base 7). That is 0041's 10 of 11 plus 1319
  (Luke white top, Leia white gown), 1320 (Luke white henley; Han in a black vest with white
  sleeves, a judgement call) and 1321 (Leia white gown). 1315 is still the one failure. The swap
  changes faces, not clothes, so the swapped window has the same count. One reader, and the three
  new shots were counted unblinded.
- **Shots damaged by eye: 0 of 14** in the costume window by 0035's rule (`eye_check.txt`, filmstrips
  in the job workspace): none frozen, none popping at the end, none with a doubled or merged person.
  1321's end-of-clip motion ratio is 3.5 (base 1.5) but the film strip shows Leia turning, not a pop.
  Still wrong in the picture, not counted by that rule (0041, shot map): in 1320 the woman is a second
  man, and in 1315 the second runner reads as Han.

### The swap on this window (`swap_report.txt`, `switches.txt`)

- **15 of 24 person shots swapped** (19 faces), 0 toggles inside any shot. The other 9: 8 had no face
  on every frame (including 1296, where Obi-Wan now turns away) and 1 never reaches the line. In swapped
  shots, 1313 Han, 1315 Leia and 1320 Han and Leia were left alone. The report does not say whether
  the 0.05 margin, or another face taking the name, caused each, so the margin's cost on real footage
  is **still unmeasured** (this window's 1320 Han reached 0.147 and was left alone).
- **One wrong-person swap in 19: 1321.** The shot map names only Leia, but the shot holds Leia and a
  man in a tan tunic. Leia's face was swapped onto the **man** on every one of its 65 frames, and the
  real Leia, who is turned away, was left alone (median 0.081, max 0.136: a one-name shot has no
  runner-up to beat, only the 0.10 line, which the man's face crossed in some frame). 0039's
  "0 wrong people" line would fail here. The scorer does not see it, because its labelled face is the
  real Leia. **[Observed: crops in `crops/1321_princess_leia_organa.jpg`, in the job workspace]**
- Good swaps worth a look: 1297 Leia (base -0.04 to +0.56 at the middle), 1319 Leia (a smeared
  face redrawn) and 1307 Han (0.38 to 0.76).

### Where this leaves the full-run decision (Will's call)

What I can say: costume lock plus swap gives clothes in costume (13 of 14) and faces at base level or
better, at **$0.17** for this window. What is not clean: 1321's wrong swap shows the one-name rule
can claim a bystander (a guard needs more than "reaches 0.10 once" for a one-name shot with a second
face in it), the shot map still wrongly names people in 1315 and 1320, and the swap's score is
circular. I did not change `tools/face_swap.py`: the task said not to change library files, and a fix
is its own change.

### Files

[`same_keys.py`](same_keys.py), [`summary_registered.txt`](summary_registered.txt),
[`summary_same_keys.txt`](summary_same_keys.txt), [`eye_check.txt`](eye_check.txt),
[`swap_report.txt`](swap_report.txt), [`switches.txt`](switches.txt), [`hygiene.txt`](hygiene.txt),
labels ([`face_labels_costume.json`](face_labels_costume.json),
[`face_labels_swapped.json`](face_labels_swapped.json); 1321 middle hand-labelled: the woman, other frames
none). Re-run: `WS=<workspace holding runs/base and runs/costume> CAP=0.80 bash ../0041-costume-lock-on-the-0035-window/window_costume.sh`,
then the swap command in [0039](../0039-multi-person-face-swap/research.md), "how to re-run", on the
costume window.
