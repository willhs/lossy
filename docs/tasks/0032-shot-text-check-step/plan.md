---
id: plan-0032
type: spec
purpose: "Implementation plan for task 0032: the check-text encode step, its test with known wrong texts, sw4_v12 and the review page."
tags: ["plan", "encode", "prompts", "qa"]
related: ["./task.md", "./decisions.tsv"]
---

# 0032 shot text check: plan

## Current state

- Stage 2 (`encode.py generate_prompts`) writes `description` and, for some long shots, `temporal_segments`
  into `shots.json`. Nothing checks them.
- `prompt_format.format_prompt` puts shot type, camera, action, lighting, colours, mood and setting in every
  clip's prompt. A shot split into clips uses the segments instead of the main text.
- `tools/claude_encode.py` answers any encode step's Gemini call with `claude -p`, keeps each reply by a
  hash of its request, and stops on an API key or paid overage (`cast_check.refuse_paid`).
- The encode fingerprint covers shot times, not words, so it stays the same.

## Data shape

- **Text**: `{"description": {...}, "temporal_segments": [...]?}`, the part of a shot entry the step may change.
- **Fault**: `{"part": action|people|place|objects|camera, "where": "main"|"segment N", "says", "shows"}`.
- **Record** (one per shot, in `text_pass.json`): `key` (hash of the original text, the frames, both prompts
  and the model), `was` (original text), `rounds` (each: text tried and faults found) and
  `state`, exactly one of:
  - `ok`: the original has no fault; text untouched
  - `fixed`: the last rewrite has no fault; it is the text
  - `unresolved`: two rewrites and still a fault; the last rewrite is the text
  - `unread`: no usable answer; text untouched
- **Invariants**: every shot ends in one state. `shots.json` changes only at the end, only in
  `fixed` and `unresolved` shots, and only in their Text. `music` is never changed (it was heard, not seen).
  A second run changes nothing and asks nothing.

## Options

| Option | For | Against |
|---|---|---|
| A. An encode step on the Gemini client, run through `claude_encode.py` | same on any film and either model; replies, resume and the paid-use stop exist already | adds a log file |
| B. A flag tool like `cast_check.py`, then stage 2 on the flagged shots | reuses stage 2's prompt | two tools and a list passed by hand; stage 2 cannot take a reason |

A, because ADR 0011 wants the fix to be one step that anyone can re-run.

## Order

Blocking first: rules commit. Then the step and tests, then the known-wrong test, then the full run. The page
and the sample cards need only v12. Shared state: none; each run has its own encode dir.

## Phase 1: the step

- [x] `text_check.py`, `encode.py check-text`, `tests/test_text_check.py`, `rules_check.KEYED`

## Phase 2: what it misses

- [x] `measure.py plant`: development and held-out sets as encode dirs outside the repo
- [x] Tune on development only, freeze the prompt, run held-out once

## Phase 3: sw4_v12

- [x] Copy v11, run the step, compare the two dirs, checksums of v11

## Phase 4: measure

- [x] 200 blind cards, changed pairs, results against the four bars

## Phase 5: page and wrap

- [x] v12 review page, screenshot
- [x] Research note, key-files, running-the-pipeline, AGENTS.md, `tools/check.py`

## Assumptions

- The cast, identity, costumes, speakers, voices and style files are v11's, byte for byte, so the only thing
  Will judges anew is the shot text.
- The rewrite also writes `sound` (stage 2 guessed it from the frames and audio labels too).
- `check_ready.py` keeps v11's pins: changing the launch run is Will's yes, not this job's.
