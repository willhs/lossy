---
id: plan-0033
type: spec
purpose: "Implementation plan for task 0033: stage 4 with the scene and the whole registry, the held-out test, the memory tests and sw4_v13."
tags: ["plan", "encode", "speakers"]
related: ["./task.md", "./decisions.tsv"]
---

# 0033 scene-aware speakers: plan

## Current state

- `encode.py run_stage4` sends 50 bare lines at a time, each with the names cast in the shots around it, and accepts
  only registry names or `narrator`. It saves replies in `speakers_pass.json` and writes `speakers.json` whole.
- `encode.py voices --seeded` then keeps those picks in `speakers_text.json` and writes its own `speakers.json`.
- `decode.py` and `voice_casting.py` read only each line's `character`; `voice_map.json` has a voice for every
  registry entry, cast in a shot or not.
- `tools/claude_encode.py` answers any stage 4 call on the subscription, keeps each reply, and stops on an API key or
  paid use.

## Data shape

- **Batch**: `(asked line ids, system prompt, request text)`. Both forms of stage 4 make a list of these; one loop
  asks, checks and saves them.
- **Invariants**: every line is asked exactly once; an answer for a line that was not asked in that batch is dropped
  (context lines are shown, never answered); a name outside the registry becomes `narrator`.

## Options

| Option | For | Against |
|---|---|---|
| 1. A flag on stage 4 that changes how batches are made | one loop, one resume log, one output file; `claude_encode.py` works as is | stage 4 has two prompts |
| 2. A new encode step after stage 4 that corrects its picks | stage 4 untouched | a third layer of picks over text and voice; the voice layer shows how that goes wrong |
| 3. Replace the old form outright | least code | no evidence for Gemini flash-lite, the default model |

Option 1.

## Order

Rules commit first. Then the flag and tests, a tuning run, freeze, the held-out score, the memory tests. v13 needs the
bar. Shared state: none; every run has its own encode dir copy.

## Phase 1: causes and rules

- [ ] `analyse.py`, `causes.json`, rules and bar in research 0070

## Phase 2: the step

- [ ] `speaker_scene.py`, `encode.py stage4 --scene`, tests

## Phase 3: measure

- [ ] Tune on the tuning half, freeze, open the held-out half once
- [ ] Line alone and disguise tests

## Phase 4: sw4_v13 (only if the bar is met)

- [ ] Copy of v12 with the speaker files changed; voices, dry run, checksums, lines made worse

## Phase 5: wrap

- [ ] Research note, key-files, running-the-pipeline, log, `tools/check.py`

## Assumptions

- Leaving `voices` out is a choice of steps, not a code change: it is not in the documented step order.
- `voice_map.json` counts as a speaker file. It is not remade unless a speaker lacks a voice.
- The held-out half is opened for A and B at once, after the choice between them.
- `check_ready.py` keeps its pins on v11: changing the launch run is Will's yes.
