---
id: 0042-sw4-end-keyframe
type: note
purpose: "Does pinning a DIFFERENT drawn end frame (a second klein frame of the same people a moment later) hold SW4 faces through a keyframe shot without freezing it?"
scope: ["research", "decode", "keyframes", "character-continuity", "star-wars"]
non_goals: ["the full film", "publishing any footage"]
tags: ["research", "star-wars", "ltx-2.5", "keyframe", "end-frame", "go-no-go"]
related:
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
---

# SW4: a second keyframe as the end frame (1 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `0a2d9bfc`, 0038's experiment 3. 0035 pinned the SAME image at both ends and the face
held only because the shot froze (9 of 14). Here the end image is different, so LTX has to move
between two frames and gets the identity again at the end.

## Pre-registration (written and committed before anything was rendered or drawn on the pod)

### Arms (window shots 1284-1321, 0035's setup)

| Arm | Change |
|---|---|
| **B** base | 0035's saved base run, **not re-rendered** |
| **E** end100 | `--keyframe-end-frame 1.0` |
| **H** end50 | `--keyframe-end-frame 0.5`, with E's drawn end frames; only if the cap allows |

Each arm is a fork of B with only the 14 keyframe shots re-rendered (`fork_run.py`,
`window_end_frame.sh`): sheets, first frames, video prompts, seeds and the 24 text shots are B's
(`preflight.py`: 4 sheets and 14 first frames are cache hits; exactly 14 end frames get drawn).
One attempt: the end frames are used as klein draws them, with no redraw or hand pick.

**End frame:** FLUX.2 klein 4B on the pod, from the shot's first frame (image 1) plus its
characters' sheets, prompted with the shot's `action` and `camera_movement` text "a moment later"
(`keyframes.end_keyframe_prompt`; names stripped as for video), seed = shot + 100,000. Pinned at
frame -1 with `strategies_video.add_anchor_guides`.

**H runs only if** E's RunPod spend is <= $0.34, so that a second arm of the same size stays
under `capped_run`'s stop line ($1.00 cap - $0.30 reserve = $0.70).

### Measures

0034's `score_window.py` and its labelling rule, 0035's `summarise.py` and `anchor_eye_check.py`,
all unchanged. B is re-scored from the copied video with 0035's saved labels; the arms' faces are
labelled by eye by the same rule (one reader, who knows which arm it is).

- **K-mid:** mean middle-frame cosine to the sheet over the 9 single-person keyframe shots.
- **Drift:** mean keyframe-to-sheet minus last-frame-to-sheet over the same shots.
- **M** and **pooled** across-shot similarity.
- **Motion:** `anchor_eye_check.py`'s mean frame-to-frame change, per clip.
- **Damaged by eye**, all 14 keyframe shots, 12-frame strips against B. A shot counts if it
  shows something B's clip does not: **frozen** (static where B moves), a **snap or pop** at the
  end, a **doubled or merged** person, or a **morph** between the two frames (a person or the set
  dissolves or reshapes from one into the other instead of moving).

### Decision rule (0035 rule 1 unchanged, plus the motion line)

An arm **passes** only if, against B:

1. K-mid **>= B + 0.05** (B is 0.445);
2. drift **<= B - 0.10** (B is 0.153);
3. M and pooled each fall by **no more than 0.03**;
4. **<= 2 of 14** keyframe shots damaged by eye;
5. motion stays **>= half of B's in >= 7 of the 9** shots that move in B (1286, 1287, 1297,
   1305, 1307, 1315, 1318, 1319, 1320).

Otherwise **fail**. If both arms pass, the one with the higher K-mid; a tie goes to fewer damaged
shots. Reported but not part of the rule: how far each end frame differs from its first frame,
and the end frame's own face cosine to the sheet.

**Spend cap:** **$1.00 RunPod**, $0 fal, from the balance when the first arm starts, via
`tools/capped_run.py` with each arm's ownership journal; 0 pods and an empty journal at the end.
Spend is read off the account balance, so no arm starts while another capped run is billing.
Nothing is published.

## Verdict (1 Dec 2026)

**FAIL. A different end frame at strength 1.0 does not clear the bar: it fails four of the five
lines. Do not use `--keyframe-end-frame` for the run.** The face gain is under the line and comes
from one broken shot, 8 of 14 keyframe shots are damaged (limit 2), and only 3 of the 9 moving
shots still move. The main cause is the end frame itself: klein often draws a broken one, or
nearly the same picture again.

Spend: **$0.49 RunPod** ($25.9328 -> **$25.4476**), $0 fal; one L40 pod at $0.69/h; **0 pods and
no claims in the ownership journal** at the end. H (strength 0.5) was **not run**: E spent more
than the pre-registered $0.34.

Confidence: **observed** = measured here; **inferred** = arithmetic or reasoning from those;
**by eye** = read off the filmstrips named by one reader, which was this job's agent (a model),
not a person; the face labels behind K-mid and drift were chosen the same way. Nobody has yet
watched the clips in motion.

### The rule, line by line

| Line | Base | E: end frame 1.0 | Needed | Result |
|---|---|---|---|---|
| K-mid | 0.445 | **0.484** (+0.038) | >= +0.05 | fail |
| Drift keyframe -> last | 0.153 | **0.116** (-0.037) | <= -0.10 | fail |
| M | 0.292 | 0.305 (+0.013) | >= -0.03 | pass |
| Pooled across-shot | 0.391 | 0.386 (-0.005) | >= -0.03 | pass |
| Damaged shots by eye | - | **8 of 14** | <= 2 | fail |
| Moving shots still moving | 9 of 9 | **3 of 9** | >= 7 | fail |

All nine single-person shots had a face at every position in both runs (n = 9). Base re-scored
from the copied video gives 0035's face boxes and numbers exactly. **[Observed]**

Per shot, keyframe / middle / last cosine to the sheet:

| Shot | Who | Base | E |
|---|---|---|---|
| 1285 | Han | 0.59 / 0.57 / 0.52 | 0.59 / 0.54 / 0.57 |
| 1287 | Han | 0.68 / 0.58 / 0.26 | 0.68 / 0.61 / **0.57** |
| 1307 | Han | 0.66 / 0.63 / 0.65 | 0.66 / 0.62 / 0.52 |
| 1290 | Obi-Wan | 0.47 / 0.62 / 0.63 | 0.47 / 0.40 / 0.54 |
| 1292 | Obi-Wan | 0.61 / 0.57 / 0.57 | 0.61 / 0.58 / 0.48 |
| 1296 | Obi-Wan | 0.53 / 0.32 / 0.24 | 0.53 / 0.40 / 0.19 |
| 1286 | Leia | 0.53 / 0.50 / 0.38 | 0.53 / 0.55 / 0.54 |
| 1297 | Leia | 0.52 / -0.04 / 0.21 | 0.52 / 0.46 / 0.30 |
| 1321 | Leia | 0.43 / 0.26 / 0.17 | 0.43 / 0.18 / 0.26 |

### Findings

1. **The K-mid gain is one broken shot.** 1297's middle goes from -0.04 to 0.46 because the clip
   cuts to a close-up of Leia there and cuts back. Without 1297, K-mid is 0.507 -> 0.486
   (**-0.020**) and drift 0.134 -> 0.103 (-0.030). **[Observed; inferred arithmetic]**
2. **Damage, 8 of 14** (`evidence/strips/`, `evidence/dense/`). **[By eye]**

   | Shot | What goes wrong | Drawn end frame |
   |---|---|---|
   | 1286 | splits into two panels with two Leias | **already a two-panel picture** |
   | 1305 | her buns become a ponytail and back; a gun grows in his hand | **has the extra gun and ponytail** |
   | 1307 | a second Han grows in behind him | **has the second Han** |
   | 1315 | the dark-haired runner turns blond | **has two blond runners** |
   | 1318 | stands still where base runs | nearly the first frame's pose |
   | 1319 | the man hangs mid-jump | nearly the first frame's pose |
   | 1320 | stays crouched where base springs up | nearly the first frame's pose |
   | 1297 | cuts to a close-up and back | same two-shot |

   1285, 1287, 1290, 1292, 1296 and 1321 were not counted. Of these only 1296 was also checked on
   the dense sheet (he turns to profile and walks off, as drawn, with no dissolve), so 8 is a
   floor.
3. **Motion** (`anchor_eye_check.py`, `evidence/eye_check.txt`). Of base's 9 moving shots, E
   keeps at least half the motion in 1287, 1307 and 1315 only: 1286 4.81 -> 1.16, 1297 5.05 ->
   1.59, 1305 7.44 -> 3.45, 1318 3.49 -> 0.75, 1319 9.29 -> 0.81, 1320 10.19 -> 0.82. Two of the
   three that pass are damaged shots (1307, 1315). **[Observed]**
4. **LTX does reach the end frame.** Each clip's last frame is close to its drawn end frame (mean
   pixel difference 2.7-7.5 of 255, against 7.5-58 between first and end frames). So the seam
   works; what it is given is the problem. **[Observed]** (`evidence/end_frames_diag.txt`)
5. **klein's end frames are further from the sheet than its first frames.** Over the nine
   single-person shots the end frame's most sheet-like face averages 0.50 against the first
   frame's 0.56 (the end figure picks by similarity, so it flatters). The end frame does not
   hand the identity back at full strength. **[Observed]**
6. **Where it helps:** 1287, which drifts in base (last frame 0.26), holds at 0.57 and still
   moves. One shot of nine. **[Observed]**
7. **Why the damage** **[inferred]**: the editor is asked to keep image 1 and also show change,
   from a one-line action. It either copies the pose (a freeze, as 0035's anchor did) or invents
   something (a second panel, person or object), and at strength 1.0 LTX has to arrive there.
   The two-person shot 1315 also shows 0038's shot-map defect: the sheets given are Luke's and
   Han's, and the end frame put Luke's hair on both runners.

### What this does not show

One seed, one editor prompt, strength 1.0, end frames used as drawn. Not tried: strength 0.5
(cap), a redraw or hand check of bad end frames, or end frames from a better source. A lower
strength would not fix a broken end frame, only follow it less closely. **[Speculative]**

### Film-wide cost

End frames took **11.5 s** each on this L40 (14 images, 6.8-22.6 s). For all 793 keyframe shots
that is about 2.5 GPU-hours, **+$1.75** at $0.69/h (0038's estimate was +$1.40). As built, only
single-clip shots get one: 666 of them (793 less the 127 split shots, 0035), about **+$1.47**.
**[Inferred]** Not worth paying either way.

### What it changes

Nothing in the plan for the run: 0038 already says experiment 3 failing does not block it. The
anchor idea has now failed with the same image (0035) and with a different one, so drift inside a
shot stays with the face swap on finished clips.

### Where things are (job workspace, outside git)

`evidence/keyframe_shots_base_vs_end_frame.mp4` (the 14 re-rendered shots, base left, silent),
`evidence/window_base_vs_end_frame.mp4` (the full 2 minutes, base left, end-frame arm's audio),
`evidence/strips/`, `evidence/dense/`, `evidence/eye.jpg`, `evidence/summary.txt`,
`evidence/scores/{base,end100}/`, `evidence/end100/{video,stitch}.log`,
`evidence/end100/hygiene.txt`, `evidence/final_account.txt`; the run, with `keyframes/kfend_*.png`,
is `runs/end100/`. To keep them past the workspace:

```
D=~/projects/lossy/output/sw4-end-keyframe-20261201; mkdir -p $D && cp -R /Users/will/workspaces/lossy-continuity-exp-3-a-second-e86c4e/{evidence,runs/end100} $D/
```

### Code and tools

- `decode.py --keyframe-end-frame S` (with `runpod-ltx25-keyframe`): off by default and **not
  recommended**; kept because it is small and tested (`tests/test_keyframe_end_frame.py`).
- With the flag off nothing changes: first-frame cache keys and seeds are as before
  (`preflight.py` got cache hits on all 4 sheets and 14 first frames drawn by the 25 Nov code),
  and end frames are `kfend_*`, which the `kf_*` globs in earlier research scripts skip.
- Here: `window_end_frame.sh` (the arms; refuses to start while another capped run is billing),
  `fork_run.py`, `preflight.py` (what a fork would draw, free), `strips.py`, `reel.py`.
