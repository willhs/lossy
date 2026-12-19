---
id: plan-0026
type: spec
purpose: "Implementation plan for task 0026: dialogue-named roster entries in stage 3, a 'none of these' answer in the cast pass, and a capped trial on SW4 shots 269-425."
tags: ["plan", "cast", "stage3", "sw4"]
related: ["./task.md"]
---

# 0026 SW4 cast fix trial: implementation plan

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Overview

**Primary goal**: fewer wrong cast entries on shots 269-425 (0052 labels: 38 wrong, 11 possible, 36
Owen stand-in shots) with no film-specific rule.

**Approach**: two general encoder changes, unit-tested with mocks, then one capped real run.

## Current State Analysis

- `encode.py` `_run_supervised_stage3`: text-matches TMDB display names against shot `subjects` only,
  sends unmatched shots to Gemini with the cast list, keeps characters in >= 2 shots, writes stub
  descriptions from subjects text. Shots' `dialogue` is never read. Owen is credited ("Uncle Owen")
  and spoken in shots 302, 303, 309, 616, 617, but no subject text names him and the model assigned
  his shots to Obi-Wan.
- `encode.py` `CAST_SYSTEM_PROMPT`: one rule line says a non-matching person "gets no id", but the
  answer schema only has registry ids, so every person seen is pushed to some P id. `parse_cast_response`
  already drops unknown ids.
- v3 cast ledger: $6.92 for 2,070 shots, so 157 shots is about $0.53; stage 3 was $0.027.

### Data shapes

- **Roster entry** `{name, display_name, description, shots}`. New: a *dialogue-named* entry, built
  only for a credited character (TMDB) whose full display name is spoken in a shot's dialogue and
  who is not already in the roster after the supervised pass. Its shots are the shots where the name
  is spoken; its description comes from the existing stub step, with those lines as context.
  Invariant: existing entries are never changed by this rule.
- **Cast answer**: each person the model sees in a stretch is either a registry id (`P3`) or a
  stranger (`N1`, `N2`, ...: "none of these"). Shots list ids of both kinds. Invariant: a stranger
  never becomes a cast entry (the parser maps only registry ids); the count of strangers is logged.

## Desired End State

Tests show both rules; the trial dir holds a stage-3 registry with Uncle Owen and a cast pass for
269-425; research 0052's addendum gives before/after counts and a re-encode recommendation.

## What We're NOT Doing

See task.md Won't Do. No change to the decoder, identity, costumes or stage 4.

## Assumptions

- Full display-name match, word-boundary, case-insensitive (same rule as subject text match). A
  first name alone ("Owen") is not matched: single tokens of display names collide with ordinary
  words ("Red", "Two"; research 0052's name strip defect).
- Dialogue-named entries are only added for characters missing from the roster: a name spoken in a
  shot does not mean the person is on screen, so it must not grow existing shot lists.
- Gold Leader and Gold Five will also be added on SW4 by the same rule; they are credited and on
  screen in the battle, so that is correct, not a side effect to suppress.
- Stranger ids use the prefix `N` and a people entry asks for `looks` (and `fits` for registry
  matches) so the model commits to a description before an id.
- Cast log gains `"prompt": CAST_PROMPT_VERSION`; a log with another version is not resumed.
- `defect_report.py` gains `--fixed-ok`: labelled wrong entries the run no longer has are counted
  as fixed instead of stopping the script (default behaviour unchanged).
- One cast run only (budget). No decomposition of which fix did what; the report says so.

---

## Phase 1: Stage 3 dialogue-named roster entries

- [x] Add `_dialogue_named_cast(cast_entries, prompts)` -> `{name_key: (entry, [shots], [lines])}` in `encode.py`
- [x] Call it in `_run_supervised_stage3` after step 3; add stubs for missing characters; stub description prompt includes the spoken lines
- [x] Tests in `tests/test_encode.py`: missing credited character named in dialogue gets an entry; present one unchanged; a name only in one shot is filtered; first-name-only does not match
- [x] Run: `uv run python -m pytest tests/test_encode.py -q` — pass

## Phase 2: Cast 'none of these'

- [x] Rewrite `CAST_SYSTEM_PROMPT` with N ids; add `CAST_PROMPT_VERSION`; log stranger count per batch; resume only same version
- [x] Tests in `tests/test_cast_pass.py`: N ids never become cast; prompt offers 'none of these'; old-version log not resumed
- [x] Run: `uv run python -m pytest tests/test_cast_pass.py -q` — pass

## Phase 3: Trial (paid, capped at $1.00)

- [x] Build scratch encode dir in the workspace (`scratch/trial`): v7 shots.json, v2 manifest, symlinked keyframes, `tmdb` from op
- [x] Run stage 3 under `run_encode.py --cap 1.0` (ledger `scratch/trial/ledger.jsonl`)
- [x] Run `encode.py cast scratch/trial --start-index 269 --limit 157 --out scratch/trial_cast --workers 4` under the same ledger
- [x] Score with `docs/research/0052-sw4-v7-pre-render-defects/score_cast_trial.py` (before = v7 characters.json, i.e. v3's cast pass; after = trial)
- [x] Re-run `defect_report.py --fixed-ok` on v7 with the trial's window cast spliced in

## Phase 4: Report

- [x] Addendum in research 0052 README: before/after table, spend, recommendation and exact re-encode command
- [x] AGENTS.md key-files line for `cast`/stage 3 updated

## Phase 5: Wrap

- [x] Run the AGENTS.md test rung; commit
