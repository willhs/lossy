---
id: plan-0022
type: spec
purpose: "Implementation plan for SW4 speakers by local voice embeddings and the design-absorption fix."
tags: ["plan", "speakers", "stage4"]
related: ["./task.md"]
---

# 0022 Implementation Plan

Vision alignment: Have an online presence

## Overview

**Primary goal**: gate B on the 35 reliable lines (right >= 28, swaps <= 3), measured per step.

**Approach**: keep the pick in `speaker_voices.py` pure. Add (1) a design guard to the pick,
(2) a local embedding step `encode.py voice-embed` that writes `voice_embeddings.npz`, and (3) pure
functions that turn embeddings into turn links and neighbour votes that `pick_line` reads.

## Current State Analysis

- `speaker_voices.pick_line` (speaker_voices.py:189): same voice keeps prev; else text pick if it
  fits; else **first fitting candidate**, and `fits()` lets a design fit any voice (:174), so droids
  become the fallback for human lines (research 0050, last addendum).
- `run_voices` (:276) always asks Gemini for lines missing from `voice_traits.json`, and drops the
  cache when `config.ENCODE_MODEL` differs: an offline re-pick needs a `--no-ask` path.
- `voice_casting.silent_designs` (voice_casting.py:80) is the casting rule for "never speaks",
  computed from stage 4's attributions.

### Data shape

- `LineVoice` inputs per line i: `text_pick: str|None`, `cands: list[str]`, `voice: VoiceTraits|None`
  (sex/age; Gemini's `same_as_previous` used only when no embeddings), `link: bool|None` (same
  speaker as line i-1, from embeddings), `votes: dict[str, float]` (film-wide neighbours' text
  picks weighted by cosine).
- Embeddings: `voice_embeddings.npz` = `lines` (int array), `vecs` (n x d unit vectors), `halves`
  (m x 2 x d, the two halves of long lines: label-free same-speaker calibration), `model`.
- Invariant: a silent design is never picked; a design is picked only as the text pick.
- Thresholds are label-free: `same_cut` = 95th percentile of cosines between lines with opposite
  confident sex reads (different speakers by construction); `diff_cut` = 10th percentile of the
  two-halves cosines (same speaker by construction).

## Design options

| Option | Shape | Verdict |
|---|---|---|
| A. Cluster all lines (agglomerative), name clusters by majority text pick | one global cut, clusters fixed | rejected: one bad cut merges Han and Luke film-wide; harder to test |
| B. Turn links + neighbour votes, fed into the existing rule | two pure functions, the rule keeps its shape | **chosen**: smallest change to a tested rule, each piece measurable alone |

## What we're NOT doing

Vocal separation (demucs): the probe showed no clear gain (AUC 0.80 vs 0.79, 1-NN 24 vs 26 of 34).
No paid calls, no stronger model.

## Assumptions

- Model: SpeechBrain ECAPA-TDNN (`speechbrain/spkrec-ecapa-voxceleb`, Apache-2.0), CPU, on the
  film mix; beat WavLM-base-plus-sv on the probe (1-NN 26 vs 17 of 34).
- Lines under 0.5 s get no embedding (no link, no vote).
- Neighbour vote: neighbours with cosine >= `same_cut`, weights = cosine; the vote decides when
  its top candidate in the pool holds >= half the pool's vote mass from >= 2 neighbours. Fixed
  before measuring; any variant tried is reported as an ablation, not used to pass.
- Optional extra `speakers` (torch, torchaudio, speechbrain), as `fidelity` is for torch.

---

## Phase 1: Design guard (step 1)

- [x] `pick_line(..., silent=frozenset())`: silent designs leave the pool; designs only as the text pick; "same as previous" never carries to a silent design
- [x] `run_voices --no-ask`: re-pick from cached traits, no client; `silent` from `voice_casting.silent_designs` on the text picks
- [x] Tests in `tests/test_speaker_voices.py`
- [x] Run on sw4_v6 copy, `speaker_errors.py --pad 2` → step 1 numbers

## Phase 2: Embeddings (step 2)

- [x] `speaker_voices`: `calibrate`, `turn_links`, `neighbour_votes`; `pick_line` takes `link` and `votes`
- [x] `speaker_embed.py` + `encode.py voice-embed OUT --video FILM` → `voice_embeddings.npz`
- [x] `run_voices` reads the npz when present
- [x] Tests (pure, fake vectors)
- [x] Run, measure 2a (links only) and 2b (links + votes)

## Phase 3: Run and write up

- [x] rsync sw4_v6 to budgie (no audio.wav), v2-v5 mtimes unchanged (measured on the Mac; budgie copy proven identical by sha256 instead of re-running there)
- [x] Research 0050 addendum, AGENTS.md key-files line
- [x] Scoped tests: `uv run pytest tests/test_speaker_voices.py tests/test_voice_casting.py -q`

## Phase 4: Wrap

- [x] Commit (job branch; Manager lands it)
