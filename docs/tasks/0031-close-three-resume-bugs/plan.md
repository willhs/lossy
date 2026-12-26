---
id: plan-0031
type: spec
purpose: "Implementation plan for task 0031: clip records that say what made them, one more try for a failed draw, and leads 2, 3 and 6."
tags: ["plan", "decode", "resume", "keyframes"]
related: ["./task.md", "./decisions.tsv"]
---

# 0031 resume bugs: plan

## Overview

**Primary goal**: a resume knows what every clip on disk was made from, and spends nothing on a guess.

**Approach**: one pure function sorts every shot in scope into a state before anything is rented. The real
run, the dry run and the supervisor gate all read that one answer (this is also lead 6's fix).

## Current state

- `decode.run_decode` skips every index in `completed`, and adopts any whole set of clips on disk by name.
- Progress `clips[idx]` holds only `path` and `duration_s`. Fingerprint covers shot times, not words.
- `keyframes.make_keyframes` draws each job once. `PodKleinGenerator` raises `KeyframePodLost` on the third
  failure in a row; `FalKleinGenerator` checks `--keyframe-fal-cap` before each call.
- `make_sheets` compares a new sheet only with sheets accepted earlier in the same call (lead 2).
- `_generate_one_clip` replaces a dead pod and retries with the old pod's image names (lead 3).
- `_finished_shots` (dry run, gate) reads the progress file without checking its encode (lead 6).

## Data shape

- **`made_from`**: `{"prompt": hash, "settings": hash, "cast": hash}`. Three hashes, so the list can say which
  changed. In progress under a new top-level key `made_from: {idx: ...}`.
- **Stamp**: `clips/<strategy>/NNNN.made_from.json`, `{"encode_fingerprint", "made_from"}`, written BEFORE
  the shot is rendered. Invariant: every clip file of an unfinished shot was written after the stamp beside
  it. So a crash at any point leaves either no clip or one whose stamp is true.
- **State of a shot on resume** (exactly one):
  - done: recorded, clip there, same `made_from`
  - unknown: recorded, clip there, no `made_from`: kept, counted out loud
  - changed: recorded or stamped for this encode, whole, other `made_from`: stop for `--changed-shots`
  - adopt: not recorded, whole, stamp equal: finished just before a crash
  - todo: the rest. Files left at its names by something else are moved to `set_aside/`, not deleted

## Phase 1: reproduce

- [ ] Tests for leads 2, 3 and 6 and for the new resume behaviour, run red on this commit's code; output kept

## Phase 2: clip records (bugs 12, 13, lead 6)

- [ ] `clip_records.py`: `made_from` hashing, stamp, set aside, `plan_resume`
- [ ] `GenerationStrategy.made_from(entry, seed)`, with cast and settings from the subclasses that have them
- [ ] `PassProgress.read` (shared refusal of another encode) and the `made_from` key
- [ ] `run_decode`, both dry runs and the supervisor gate use `plan_resume`; `--changed-shots render|keep`
- [ ] `run_audio` adopts only stamped clips (same bug, listed OPEN in `tools/rules_check.py`)

## Phase 3: faces (bug 14, leads 2 and 3)

- [ ] `make_keyframes`: failed draws once more at the end
- [ ] `make_sheets`: compare with every valid sheet on disk, in this launch's shots or not
- [ ] `_generate_one_clip`: put the graph's images on a replacement pod; a keyframe that failed to upload
  because the pod is gone goes to the new one

## Phase 4: wrap

- [ ] Note 0064, `docs/design/key-files.md`, `docs/ops/running-the-pipeline.md`, `docs/log.md`
- [ ] Full suite, front matter lint, `manager test`, commit

## Assumptions

- The bug 12 xfail test asks for a changed shot to be rendered with no flag. The task asks for a stop. The
  task wins: the test now checks the stop, then the render with the flag.
- One flag with two answers, `--changed-shots render|keep`. A stop with only "render" would leave no way to
  carry on with the clips already paid for.
- The hash covers what a user or an encode can change. A different model file under the same strategy name is
  a code change and is not covered.
- Clips not vouched for are moved, not deleted: they may have been paid for.
- Spec phase omitted: the xfail tests are the spec.
