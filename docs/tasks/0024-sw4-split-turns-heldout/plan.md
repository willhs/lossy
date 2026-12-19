---
id: plan-0024
type: spec
purpose: "Plan for splitting two-speaker subtitles and a held-out check of the seeded speaker rule."
tags: ["plan", "speakers", "stage2", "stage4"]
related: ["./task.md", "../0023-sw4-seeded-voice-names/plan.md"]
---

# 0024 Implementation Plan

Vision alignment: Have an online presence

## Overview

Two things: (1) an honest number for v7's rule (leave-one-out over the rule family the 0023 probe
searched); (2) a subtitle holding two speakers ("- A - B") becomes two dialog lines at stage 2, so
stage 4, the voice embeddings and speech each see one speaker per line. An existing encode is split
by a migration subcommand; v8 is v7 split, re-embedded locally and re-picked with `--no-ask`.

## Current state

- `encode.parse_srt` -> `run_stage2` stores one dialog entry per SRT block (`shots.json` `dialog`).
  Everything after keys by dialog index: `speakers.json`, `speakers_text.json`, `voice_traits.json`,
  `voice_embeddings.npz`, speech files. `encode_fingerprint` hashes the dialog count, so a split
  encode is a different encode for speech resume (wanted).
- SW4: 115 of 1,298 subtitles start with "- " and hold a second " - " turn. In the 35 reliable
  lines: 959, 975, 977, 984. The hand labels give such a line "the speaker of most of its words"
  (`sw4_speaker_fixes.json` `_note`).
- `speaker_embed.line_spans` splits every line of >= 3 s into halves and `calibrate` treats the
  halves as one speaker: wrong for two-speaker lines, which the split also fixes.

## Data shape

- Dialog line: `{text, start_s, end_s}` plus, on a split subtitle's parts only,
  `"part": [k, n]` (k-th of n turns). Invariant: parts of one subtitle are adjacent, contiguous in
  time and cover the subtitle's span; an unsplit line has no `part`.
- `split_turns(entries) -> entries` (pure): a subtitle splits when its text starts with a dash and
  holds another " - " turn marker; each turn's time is its share of the letters (no audio). The
  dashes are dropped from each turn's text. Idempotent: a split part has no dash left.
- `manifest.subtitle_of(dialog) -> list[int]`: source subtitle index per dialog line (parts share
  one). Used to map index-keyed files and old labels onto a split encode.
- `speakers_text.json` entries for parts made by the migration: the subtitle's stage 4 pick with
  `"inherited": true`. Stage 4 never saw the part, so an inherited pick is used for picking but
  never to seed (`seed_lines` gets only non-inherited picks). A fresh encode runs stage 4 on the
  parts and has no inherited picks.
- Turn rule (`distinct_turns`): the parts of one subtitle are different speakers by the subtitle
  convention. If two parts of one subtitle get the same name from the voice, the part with the
  smaller margin (best minus runner-up score) takes its runner-up; a seed is never moved; parts not
  picked by the voice are left alone.

## Design options

| Option | Verdict |
|---|---|
| A. Keep one line, add `turns` inside it with per-turn speaker | every consumer (stage 4, speech, embed, eval) learns a second shape; rejected |
| B. Split into real dialog lines at stage 2, migration for old encodes | **chosen**: one speaker per line is the shape everything already assumes; renumbering is guarded by the fingerprint |
| C. Split only inside `voices` (embed halves, pick the longer) | fixes the score but not speech; a bolt-on |

Held-out method:

| Option | Verdict |
|---|---|
| LOO over the 35 lines, config chosen by in-sample right then swaps, ties averaged | **chosen**: the 0023 choice was a config pick on these labels; LOO repeats the pick without the held-out line |
| k-fold | with 35 lines and a grid this coarse, LOO is the finer version of the same thing |
| window 1 (21 lines) as a test set | reported too, labels doubtful (old stage 4, 7 of 28 fixed) |

## Assumptions

- Grid = what 0023 searched or ablated: seed candidate pad {0, 2} x seed pool {non-silent,
  people only} x voice-fit for seeds {on, off} x stage 4 agreement {on, off} x scoring {raw,
  mean-bias, z, 5-NN} x voice-fit in the pick {off, on} x fallback {v6, text}. 0023's seed votes
  (<= 24) are left out; they never win in-sample, so they cannot change the selection much.
- Ties in the LOO selection: average the held-out result over every tied config (no order bias).
- Score a split subtitle by its longest part (words, then letters), the labels' own convention.
- Part timing by letter share, no audio alignment (pre-set; parts under 0.5 s get no vector).
- Halves of an unsplit line still feed `calibrate`; parts are not paired as "same speaker".
- The v8 rule = v7's rule + split + `distinct_turns`, fixed before measuring. Ablation without
  `distinct_turns` reported, not used to pass.

## Phase 1: split + tests

- [x] `split_turns` in `encode.py`, applied in `run_stage2`; `manifest.subtitle_of`
- [x] `encode.py split-dialog OUT`: split `shots.json` dialog, remap `speakers_text.json`
      (parts inherit, `inherited: true`) and `voice_traits.json` (parts get no read), drop the stale
      `voice_embeddings.npz` / `speakers.json`; refuses a dir already split
- [x] `seed_lines` skips inherited picks (run_voices), `distinct_turns`, tests

## Phase 2: held-out check + v8 run

- [x] `heldout_check.py` (research 0050): grid, in-sample, LOO, window 1, on v7
- [x] `speaker_errors.py` maps labels through `subtitle_of`
- [x] `sw4_v8` = copy of v7 -> split-dialog -> voice-embed (local) -> voices --no-ask --seeded --candidate-pad 2
- [x] `speaker_errors.py --pad 2`, heldout_check on v8; rsync to budgie v8, re-measure; v7 mtimes unchanged

## Phase 3: write-up

- [x] Research 0050 addendum, go/no-go (held-out vs in-sample); AGENTS.md line; task status
