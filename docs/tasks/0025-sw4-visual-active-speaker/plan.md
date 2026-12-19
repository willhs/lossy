---
id: plan-0025
type: spec
purpose: "Implementation plan for task 0025: visual active-speaker detection fused with seeded voice picks (SW4 v9), gate B."
tags: ["plan", "speakers", "active-speaker"]
related: ["./task.md", "../../research/0050-sw4-automated-name-free-encode/README.md"]
---

# 0025 Visual active-speaker fusion Implementation Plan

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Overview

**Primary Goal**: an honest gate B verdict for "voice + who moves their lips", rule chosen off the
35 test labels.

**Approach**: probe first (the task's stop rule), then a local `encode.py sight` step (Light-ASD
over YuNet face tracks per dialog line, SFace embeddings), face names seeded from per-shot cast
lists, a pure fusion function applied inside `voices --seeded --sight`, a small rule family chosen
on window 1, scored on the 35 (and LOO).

## Current State Analysis

- `speaker_voices.run_voices` (speaker_voices.py:512) builds picks: text -> v6 links/votes ->
  `pick_seeded` -> `distinct_turns`. `Pick(character, basis)` is the per-line result.
- Candidates per line: `encode._candidate_characters_for_line` (encode.py:1866), cast per shot from
  `characters.json` `shots` lists (`_build_shot_character_map`, encode.py:1857).
- `faces.FaceIdentity.find` (faces.py:88): YuNet boxes + unit SFace embeddings, cv2 only.
- Scoring: `speaker_errors.py --pad 2 --old v2 --encode RUN` (split-aware); `heldout_check.py` does
  LOO over a rule family.
- Baselines re-measured here from budgie copies: v7 27/4/3, v8 26/5/3.
- Source: 640x272, 23.976 fps; masks/helmets on C-3PO, Vader, stormtroopers.

## Data shape (principle-model-the-domain)

```python
@dataclass(frozen=True)
class FaceTrack:            # one face followed through one shot during one dialog line
    line: int               # dialog line index
    shot: int               # shots.json index of the shot it sits in
    frames: int             # 25 fps frames tracked
    height: float           # median face box height, px
    score: float            # mean Light-ASD score over its frames (> 0: speaking)
    emb: np.ndarray         # unit SFace embedding (median of frames, renormalised)
```

Stored as `visual_tracks.npz` (parallel arrays + `emb [N,128]`, `model`, `fps`). Naming is derived,
never stored: `face_seeds(tracks, cast, designs) -> {track_id: name}`, `face_centroids` (min 2
seeds), `name_tracks(...) -> {track_id: name}` (nearest centroid among the line's candidates, cosine
>= SFace's 0.363 same-person line, else unnamed). Per line the fusion reads
`LineSight = dict[name, best_score]`.

Fusion: `FusionRule(speak_at: float | None, protect_seeds: bool, silent_at: float | None)`;
`pick_sighted(pick, sight, cands, voice_rank, rule) -> Pick`:
- a named candidate seen with score > `speak_at` (the highest such) replaces the pick, unless the
  pick is a seed and `protect_seeds`;
- else if the pick is seen with score < `-silent_at` and is not a seed, the pick moves to the best
  voice-ranked candidate not seen silent (none: unchanged).
Invariant: the result is always the input pick or one of the line's candidates; designs are never
named by face.

## Desired End State

`encode.py sight OUT --video FILM` writes `visual_tracks.npz`; `encode.py voices OUT --no-ask
--seeded --sight` applies the chosen rule; `sw4_v9` scored and on budgie; research 0050 addendum.

## What We're NOT Doing

- No paid calls; no new labels; no change to v2-v8; no commit of weights, frames or audio.
- No ASD for masked characters (nothing to read).

## Assumptions

- Base v8 (split) rather than v7: per-turn spans are what ASD scores.
- Selection split = window 1 (21 lines); tie-break: the rule that changes fewest lines film-wide
  (closest to v8). LOO over the 35 reported beside it.
- Light-ASD `pretrain_AVA_CVPR.model` (AVA is film/TV, closer than TalkSet). Its preprocessing is
  followed: 25 fps, crop scale 0.40, 112 px grayscale centre, MFCC 13 at 100 Hz, scores averaged
  over durations {1..6} s chunks as in its Columbia demo (simplified to {1,2,3} s since lines are short).
- Tracks: IoU >= 0.3 frame to frame, gaps up to 3 frames, cut at shot boundaries; tracks shorter
  than 10 frames or faces under 24 px tall are dropped (too small for ASD at 640x272).
- Probe "ASD picks the speaker" on a single-face line = its verdict (mean score > 0) equals
  "this face is the labelled speaker"; face identity for the probe read by eye from crops
  (evaluation labels only, ADR 0011).

---

## Phase 1: Light-ASD scoring and the probe

- [x] Create `speaker_sight.py`: Light-ASD model (vendored architecture, MIT notice), loader from
  `LOSSY_ASD_MODEL`, span reader (ffmpeg 25 fps frames + 16 kHz audio), IoU tracker, per-track ASD
  score and SFace embedding, `run_sight` writing `visual_tracks.npz` (with `--lines a-b` for a range)
- [x] Wire `encode.py sight` subcommand
- [x] Run `sight` on the labelled windows of a scratch copy of v8; write `asd_probe.py` (research
  0050 dir) listing single-face labelled lines, a crop montage for eye labels (kept in workspace
  evidence, not git), and the probe score
- [x] Gate: if ASD is wrong on > 60% of single-face lines -> write the research addendum, stop. Result: wrong on 5 of 10 (50%), continue (evidence_0025/asd_probe.txt)

## Phase 2: Face names and fusion (pure, tested)

- [x] `face_seeds`, `face_centroids`, `name_tracks`, `line_sight`, `FusionRule`, `pick_sighted` in
  `speaker_sight.py`
- [x] `tests/test_speaker_sight.py`: tracker linking/cut, seeds (one person + one face only;
  designs never), naming threshold, fusion cases (override, seed protected, silent move, design
  ignored, non-candidate ignored) with literal expected names
- [x] `voices --sight` applies `pick_sighted` after `distinct_turns`, records `sight` info in speakers.json
- [ ] Run: `uv run --extra speakers pytest tests/test_speaker_sight.py tests/test_speaker_voices.py -q` — pass

## Phase 3: Run sw4_v9 and score

- [ ] `sw4_v9` = copy of v8 inputs; `encode.py sight` film-wide (local, $0)
- [ ] `sight_check.py`: rule family on window 1 (choose), score on the 35; LOO over the 35;
  write evidence_0025/
- [ ] `voices --no-ask --seeded --sight` with the chosen rule; `speaker_errors.py --pad 2` vs v2
- [ ] rsync to `budgie:~/lossy-runs/star_wars_iv_v9`; re-measure there; v2-v8 mtimes unchanged

## Phase 4: Write-up

- [ ] Research 0050 addendum (in-sample and held-out vs v7/v8, go/no-go), AGENTS.md key-file line
- [ ] decisions.tsv rows for each choice

## Phase 5: Wrap (commit & finalize)

- [ ] Run: `uv run --extra speakers pytest tests/test_speaker_sight.py tests/test_speaker_voices.py -q` — pass
- [ ] Commit (job branch, no merge)

## Final Checklist

- [ ] All phases complete or stopped at the Phase 1 gate with a write-up
- [ ] Research 0050 updated
- [ ] All work committed
