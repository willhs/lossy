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
