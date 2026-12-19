---
id: plan-0023
type: spec
purpose: "Plan for naming SW4 voice clusters from certain lines and propagating by embedding."
tags: ["plan", "speakers", "stage4"]
related: ["./task.md", "../0022-sw4-speakers-local-voice-embeddings/plan.md"]
---

# 0023 Implementation Plan

Vision alignment: Have an online presence

## Overview

Names come from lines whose speaker is near certain; every other line takes the nearest of those
named voices among its own candidates. Pure functions in `speaker_voices.py`, one flag on
`encode.py voices`, run with `--no-ask` (no model call).

## Current state

- `run_voices` (speaker_voices.py) builds `pick_speakers` from text picks, the cached sex/age reads,
  `turn_links` and `neighbour_votes`. The votes count stage 4's picks of close lines: noisy names.
- `voice_embeddings.npz` holds one ECAPA vector per line (v6).

## Data shape

- `seeds: dict[int, str]` line -> name. A line is a seed when it has a vector, its *pool*
  (candidates, minus silent designs, minus names whose sex/age does not fit the line's voice read)
  is exactly one name, and stage 4's text pick is that same name (two independent sources agree).
- `VoiceCentroid(name, vec, bias, seeds)`: unit mean of the name's seed vectors (>= 2 seeds), and
  `bias` = its mean cosine to every line vector in the film. A role name that is many people
  ("stormtrooper") averages to a vector close to everyone; subtracting the bias stops it winning
  by being average (score normalisation, as speaker verification does).
- Pick per line: a seed keeps its name ("seed: certain line"). Otherwise, with a vector, if the
  text pick is a candidate with a centroid and >= 1 other candidate has one, the line goes to the
  candidate with the highest `cos - bias` ("voice: nearest seeded voice"). Otherwise the v6 pick.
- Conflicts: seed vs text pick disagree -> not a seed. A name with no centroid cannot be scored,
  so a line whose text pick has none (or is not a candidate, e.g. narrator) keeps the v6 pick
  rather than being forced onto a scored name. Silent designs never get a centroid.
  The voice-fit filter is used for seeds only, not for the propagated pick (the embedding carries
  sex already; the probe saw the read's errors flip right picks).

## Design options

| Option | Verdict |
|---|---|
| A. Seed votes through the existing `neighbour_votes` threshold (seeds instead of all text picks) | probe 21-23/35: the `same` cut admits too many other voices |
| B. k nearest seeds | probe 21-26/35 depending on seeds |
| C. Per-name centroid, bias-normalised, argmax over candidates | **chosen**: probe 27/35; one vector per name, easy to test |

## Assumptions

- The rule (seeds pad 2 + voice fit + text agreement; centroid with mean-bias) was chosen on a
  probe that saw the 35 labels (`decisions.tsv`), so its score is an upper estimate. Ablations
  (raw / z-norm scores, other seed rules) are reported beside it, not used to pass.
- Min 2 seeds per centroid. Candidate pad 2 as in v5/v6.
- `--seeded` on `encode.py voices` (off by default, as `neighbour_votes` is on only with embeddings).

## Phase 1: pure functions + tests

- [ ] `seed_lines`, `voice_centroids`, `pick_seeded` in `speaker_voices.py`
- [ ] Tests: seed rule (one-name pool, text must agree, silent/misfit excluded), centroid bias, conflicts

## Phase 2: wire and run

- [ ] `run_voices` applies seeding with `--seeded`; `speakers.json` records seeds count, basis
- [ ] Run on `sw4_v7` (`--no-ask --seeded --candidate-pad 2`), `speaker_errors.py --pad 2`
- [ ] rsync to `budgie:~/lossy-runs/star_wars_iv_v7`, re-measure there; v2-v6 mtimes unchanged

## Phase 3: write-up

- [ ] Research 0050 addendum, go/no-go; AGENTS.md line; task status
