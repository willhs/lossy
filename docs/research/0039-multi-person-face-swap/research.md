---
id: 0039-multi-person-face-swap
type: note
purpose: "Does extending the per-shot face swap to shots naming two or three people tighten faces across the 0035 window without swapping the wrong face? Pre-registered pass/fail ($0, Mac CPU)."
scope: ["research", "character-continuity", "star-wars"]
non_goals: ["paid runs", "publishing swapped footage"]
tags: ["research", "star-wars", "face-swap", "character-continuity"]
related:
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
---

# Face swap on shots naming two or three people (1 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `3312d396`, research 0038 experiment 2. Window: shots 1284-1321, 0035's base arm,
stitched. Spend cap **$0**: Mac CPU only, nothing published, no swapped footage in git.

## Pre-registration (committed before any swap was run or any video was scored)

### Premise check (shot map and code; nothing swapped yet)

- `tools/face_swap.py` `one_person_shots` considers 15 shots, 6 of them mixed (1291, 1294, 1295,
  1306, 1308, 1314). Nine shots name two or three people and are never considered: 1288, 1302,
  1304, 1305, 1313, 1315, 1318, 1319, 1320. As the task says. **[Observed]**
- The swap weights (SCRFD, ArcFace, HyperSwap, BiSeNet) are not part of the saved inputs. The
  engine downloads them from Hugging Face at pinned hashes on first use (free, no key). **[Observed]**

### The measure: a wider label set

[`labels.json`](labels.json), labelled by eye on the unswapped base from numbered face boxes
([`wide_set.py`](wide_set.py) `find`: 24 person-holding shots, first / middle / last frame, YuNet
faces at least 40 px tall).

- 0034's rule: the character's own human face; never a helmet, droid or Wookiee; not another
  named person; two that fit equally, the larger; under 60 px or turned away, nothing.
- "Named character" means one the shot map names for that shot. Unnamed bystanders (the man
  beside Leia in 1297 and 1321, the second dark-haired man in 1285 and 1287) are not counted.
- Judgement calls: in 1315 and 1320 the shot's text shows a man and a woman, so the second figure
  is labelled **Leia** (the woman drawn without her sheet), including 1315's, who looks androgynous
  with short dark hair. Armoured figures with a bare head count (1304 Luke, 1306/last Han; 0035
  left 1306/last out). The helmet-capped trooper in 1308/first does not.
- Four of 0034's "first" sampling times land one frame before the stitched cut (1308, 1313, 1315,
  1321), so they would show the previous shot. Those four are taken from the shot's first frame.
  This also differs from 0035, whose numbers are therefore not comparable with these.
- Scored with 0034's `score_window.py score`, unchanged. The headline is **pooled across-shot
  similarity** as 0035 defines it: each shot's labelled frames averaged into one face per
  character, mean pairwise cosine across shots, weighted over characters by number of shots.
- Base and swapped are scored on the same (shot, position, character) keys. A face not found
  again in the swapped video (box IoU >= 0.5) is dropped from both, and reported.

### The swap rule

Per shot, over the characters the shot map names (one to three; design characters not counted):

1. Follow each face through every frame (0035's `full_tracks`; a face missing from any frame is
   not followed).
2. Each followed face belongs to the character whose sheet it is most like (ArcFace, median over
   the shot).
3. A character takes at most one face: the one most like them. A face that loses gets nobody; it
   is not offered a second choice. Two followed faces that ever land on the same detection count
   as one, and only the stronger is kept.
4. It is swapped on every frame if it reaches **0.10** against that character's sheet on any
   frame (the existing line), else on none.

With one named character this is exactly the rule 0035 shipped.

### Pass (all lines; otherwise FAIL)

1. Pooled across-shot over the wider set rises **>= +0.08** against no swap.
2. **0 switches** inside any shot: `swap_flicker.py --window 38 --thresh 5` on all 24 person
   shots, and the same test inside each swapped face's own box (the whole-frame measure cannot see
   one of two faces switching off).
3. **0 swaps onto the wrong person, a helmet, a droid or Chewbacca.** Audit: every swapped face of
   every shot, cropped on its first frame, every 6th frame and its last, unswapped | swapped,
   labelled with the assigned character. Wrong: the face under the swap is not that character by
   the labelling rule above (an unnamed bystander counts as wrong; Han on the woman of 1315 or
   1320 counts as wrong).
4. **<= 2 of 8** picked crops look wrong (0035 rule 3: a skin-tone or lighting seam, a face too
   large or small or at the wrong angle for the head, or features that read as a mask). The 8 are
   faces swapped in the two- and three-person shots whose hair or head differs most from the
   sheet, picked from the unswapped column before the swapped one is looked at; if fewer than 8
   exist, the rest come from other shots.

Also reported, not part of pass: shots swapped out of 38; Mac time for the window and scaled to
the film; the same score against the shipped one-person swap; a check that every one-person shot
comes out byte-identical to the shipped tool's.

## Verdict (1 Dec 2026)

**PASS on all four lines. 16 of the 38 shots are now swapped (was 10), and pooled across-shot
similarity over the wider label set is 0.477, +0.107 over no swap.** Spend **$0**. Nothing
published. One warning before the full film: in 1320 the woman escaped a wrong-person swap only
because Luke's own face claimed Luke first (finding 4).

| Pass line | Needed | Got |
|---|---|---|
| 1. Pooled across-shot over the wider set, against no swap | >= +0.08 | **+0.107** (0.370 -> 0.477) |
| 2. Switches inside a shot | 0 | **0** (whole frame, 24 person shots; and per face, 19 swapped faces) |
| 3. Swaps onto the wrong person, a helmet, a droid or Chewbacca | 0 | **0** of 19 swapped faces |
| 4. Picked crops that look wrong | <= 2 of 8 | **0 of 8** |

**[Observed]** = measured here; **[By eye]** = one reader (the agent that ran this), off the crops
named; **[Inferred]** = arithmetic from measured figures.

### Similarity

| Character (shots with a labelled face) | No swap | Shipped one-person swap | **New swap** |
|---|---|---|---|
| **All** (28, weighted) | 0.370 | 0.381 (+0.011) | **0.477 (+0.107)** |
| Luke (7) | 0.402 | 0.402 (+0.000) | **0.587 (+0.186)** |
| Leia (9) | 0.319 | 0.321 (+0.002) | **0.439 (+0.120)** |
| Han (8) | 0.371 | 0.420 (+0.050) | **0.462 (+0.091)** |
| Obi-Wan (4) | 0.427 | 0.400 (-0.028) | 0.400 (-0.028) |

All 76 labelled faces were found again in the swapped video. **[Observed]**

The label judgement calls do not change the result: without the woman in 1315 and 1320, +0.146;
without 1306/last (as 0035), +0.108; with the helmeted man in 1308/first as Han, +0.101.
**[Observed]**

### Findings

1. **The extension is what carries the wider measure.** The shipped one-person swap moves it only
   +0.011: 0035's +0.178 was over one-person shots alone. Luke has no one-person shot in this
   window, so all of his gain is new. **[Observed]**
2. **Six more shots, nine faces:** 1305, 1318, 1319 (Luke and Leia each), 1313 (Han), 1315 and
   1320 (Luke only). **[Observed]**
3. **The remaining limit is the every-frame rule, not the number of names.** 8 of the 24 person
   shots stay unswapped (1288, 1291, 1294, 1295, 1302, 1304, 1306, 1308), all for the same reason:
   no face can be followed through the whole shot. All eight are mixed shots. **[Observed]**
4. **The woman in 1315 and 1320 was spared narrowly.** Followed-face similarity (median / max):

   | Face | to Luke | to Han | to Leia | Why not swapped |
   |---|---|---|---|---|
   | 1315 woman | -0.08 / -0.04 | +0.04 / **+0.09** | -0.05 / +0.01 | claims Han, 0.015 under the line |
   | 1320 woman | +0.08 / **+0.15** | +0.07 / **+0.15** | -0.01 / +0.04 | claims Luke, who has a better face; no second choice |

   The 1320 woman is over the 0.10 line for both men. With a second choice she would have got
   Han's face; in a shot where Luke's own face is lost or absent she would get Luke's. **0.10 is
   not far above noise** (1315's Luke, correctly swapped, reaches only 0.125), and a character
   named but not on screen can still pass it to a stranger. Film-wide, check the per-shot log for
   low-median swaps. **[Observed; the film-wide risk Inferred]**
5. **Crop audit:** every swapped face on its first frame, every 6th and its last; each sat on its
   assigned character throughout. **[By eye]**, job `evidence/audit/crops/`.
6. **Look test:** no seam, scale, angle or mask fault in the 8. Where the render's own face is
   smeared (1319 Leia, 1305's motion-blurred end) the swap draws a cleaner face than the picture
   around it; whether that reads right in motion is unchecked. **[By eye]**,
   `evidence/audit/look_test_8.jpg`.
7. **One-person behaviour is unchanged:** all 15 one-person shots (1,410 frames, 10 swapped) are
   byte-identical to the shipped tool's, frames and report entries. **[Observed]**
   [`one_person_identity.py`](one_person_identity.py).

### Mac time

- **Measured:** 4,195 s wall and 3,375 CPU-seconds for the window, **on a Mac with load average
  28-45** from other work (a swap call took a median 2.0 CPU-seconds). 4.2 GB peak. **[Observed]**
  Scaled to the film by seconds of footage in person shots, that is about **36 CPU-hours** (45
  hours wall) at that load. **[Inferred]**
- **Estimate on an idle Mac: about 7 minutes per window, about 4.5 hours for the film** (about 3
  for one-person shots alone). From 0035's 255 s for 650 swaps on 1,410 frames, against 1,026
  swaps on 2,394 frames here, scaled by seconds of footage naming one person (2,442 s film, 56 s
  window) and two or three (1,256 s, 40 s). Not re-measured idle. **[Inferred]**
- Film-wide, 706 shots name one person, 302 two or three, and 51 four or more; the last are left
  alone. **[Observed]**, `characters.json`.

### Deviations from the pre-registration

- **The look-test picks were not blind.** The crop audit had already shown both columns. Instead
  the 8 are the middle frame of each newly swapped face, dropping the one whose hair is closest to
  its sheet (1318 Leia).
- The shipped one-person figures were not rendered separately: they are the new run's one-person
  faces (byte-identical, finding 7) plus base's faces elsewhere (`summarise.py compose`).
- The window was swapped through a scratch engine wrapper that caches each swap call, because the
  loaded Mac could not finish inside one background run. On 1285 and 1318 the final code makes no
  call the run did not, and the uncached engine gives identical frames.

### Limits

One window; one reader for labels, audit and look; **no person has watched it in motion**; the
audit samples every 6th frame; Obi-Wan's swap still changes little.

### What this means for the bet

0038's experiment 2 passes. Its gate now waits on experiment 1 (costume lock) and the combined
window Will watches.

### Guard against near-noise swaps (30 Nov 2026, Steady task 229c3949)

Finding 4's risk is now guarded in `tools/face_swap.py`: a followed face claims a character only if
its shot-median similarity to that character beats every other named character's by `MIN_MARGIN`
= 0.05 (`decide_shot`; one-name shots have no runner-up and keep the 0.10 line only). A face
that fails claims nobody, so it does not depend on the right face being present. The floor stays
at 0.10: raising it to 0.15 would drop 1315's correctly swapped Luke (max 0.125).

- **Replayed on finding 4's recorded figures [Inferred]:** the 1320 woman (Luke median +0.08, Han
  +0.07, margin 0.01) is now rejected whether or not Luke's face is present; the 1315 woman was
  already under the line. Unit tests cover both shapes (`tests/test_face_swap.py`).
- **Not re-run [Not verified]:** the $0 window re-run (16 of 38 swapped, 0 wrong faces) needs the
  stitched base window, its run dir (`characters.json`, sheets) and the labelled-frame outputs,
  which exist only on the Mac that ran 0039; none is on this host. So how many of the 16
  swapped shots the 0.05 margin costs is **unmeasured**. To measure it, re-run the commands
  below and compare `OUT.mp4.json`: any shot whose reason becomes "no face tells its characters
  apart" was lost; if more than ~2 true swaps are lost, lower `MIN_MARGIN` (the per-face medians
  are in the report's `people` entries).

### Clip, and how to re-run

Swapped footage is not in git (public repo). Side by side, base | new swap, 2 min, with audio, in
the job workspace; to keep it:

```
cp /Users/will/workspaces/lossy-continuity-exp-2-face-swap-on-9dbae8/evidence/side_by_side_base_vs_new_swap.mp4 ~/projects/lossy/output/sw4-consistency-20261125/
```

From the repo root (`BASE` is the stitched base window, `RUN` its run dir; `PY` is screenquote's
venv with `LOSSY_FACE_SWAP_ENGINE` set; `M` holds `yunet.onnx` and `sface.onnx`):

```
D=docs/research/0039-multi-person-face-swap
$PY tools/face_swap.py BASE RUN 1284 38 SWAP_MODELS NEW.mp4
uv run python $D/audit.py switches BASE NEW.mp4
uv run python $D/audit.py crops BASE NEW.mp4 -o CROPS
uv run python $D/wide_set.py find --video BASE --run RUN --models M -o W/base
uv run python $D/wide_set.py find --video NEW.mp4 --run RUN --models M -o W/swapped
uv run python $D/wide_set.py write W/swapped --labels $D/labels.json --like W/base
uv run python $D/wide_set.py write W/base --labels $D/labels.json --keys W/swapped/score/labels.json
uv run python $D/summarise.py compose W
for a in base shipped swapped; do
    uv run python docs/research/0034-sw4-mixed-shot-keyframes/score_window.py score W/$a/score \
        --sheets RUN/characters --models M
done
uv run python $D/summarise.py table W base shipped swapped
```
