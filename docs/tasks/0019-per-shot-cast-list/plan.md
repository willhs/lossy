---
id: plan-0019
type: spec
purpose: "Plan for an encode-time cast pass that fixes the per-shot cast list, measured on the 0035 window."
tags: ["plan", "encode", "characters"]
related: ["./task.md", "../../research/0045-per-shot-cast-list/research.md"]
---

# 0019 per-shot cast list: implementation plan

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Overview

Bug playbook, size L: the first phase reproduces and measures (labels + scoring the current map),
the fix phase is planned from that evidence.

## Core data shape

- `Cast = dict[int, frozenset[str]]`: shot index -> registry names visibly on screen.
- Labels (`labels.json`): `{"shots": {"<index>": {"cast": [...], "unsure": [...], "note": "..."}}}`.
- `characters.json` stays the decoder's contract: `{"characters": [{name, display_name,
  description, shots: [int], keep_name?}]}`. Invariant after the cast pass: for every shot in the
  pass's range, the set of characters listing it equals the pass's cast for it; shots outside the
  range are untouched; no character is added or removed.
- Model-facing ids: `P1..Pn` in registry order, mapped back in code; an unknown id is dropped.

## Phase 1: reproduce and measure

- [x] Pre-registration committed (research.md).
- [x] Contact sheets made; `labels.json` hand-labelled and committed.
- [x] `score_cast.py`: per-shot exact/missing/extra for any characters.json against labels.
- [x] Current map scored; reasons per miss recorded in research.md.

## Phase 2: the cast pass

- [x] `encode.py`: pure helpers `apply_cast(characters_data, cast, shot_indices)`,
      `parse_cast_response(text, ids, shot_indices)`, prompt builder; `run_cast(args)` and a `cast`
      subcommand (`--start-index`, `--limit`, `--out DIR`, `--frames-per-shot`, `--batch`).
- [x] Tests in `tests/` (mocked client): apply invariant, parse drops unknown ids/shots, ids never
      carry names, out dir written while source untouched.
- [x] Run on the window (Gemini, cents), score, record.

## Phase 3: close

- [x] Costume file: Luke's trousers tan.
- [x] research.md result: before/after table, misses, spend; AGENTS.md line for `encode.py cast`.
- [x] `uv run python -m pytest -q` green.

## Assumptions

- Shot numbers are `index` (what characters.json and `--start-index` use); keyframes = index + 1.
- "Who is on screen" counts registry characters only; stormtroopers once; unidentifiable extras left out.
- Anonymous ids rather than names, to follow 0021 strictly; if this fails the pass line the
  result is reported as is (a NO-GO is a valid result), not rescued with names.
- "Shot text" is not rewritten: the decoder strips names and the subjects text describes
  appearance; changing describe output would be a second change. characters.json only.
- The new folder is `output/0045-cast/` in this worktree (gitignored), holding only the copy of
  characters.json and the pass's raw responses.
