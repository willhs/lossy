---
id: plan-0029
type: spec
purpose: "Implementation plan for task 0029: reproduce, then fix, the decode, stitch, resume and cap bugs."
tags: ["plan", "decode", "stitch", "resume"]
related: ["./task.md", "./decisions.tsv"]
---

# 0029 bug hunt: plan

## Overview

**Primary goal**: a red test per bug, then the smallest fix for the ones that could hurt the full run.

**Approach**: one rule per kind of file on disk. A finished unit is reusable only if its file is whole,
is still there, and was made from the inputs of today. The stitch refuses what it cannot place
instead of making a film with a hole in it.

## Data shape

- **Speech line**: done only with a recorded `voice` and `text` equal to what this run would send.
  States: missing, done, refused, failed. A done line whose voice or text differs goes back to missing.
  A line recorded before voices were (no `voice` key) is kept and counted out loud.
- **Clip**: at its final name only once whole (written beside it, then renamed).
- **Finished shot**: listed as completed AND its recorded files are on disk.
- **A run dir's pass**: one process at a time (a lock beside the progress file, freed by the kernel).
- **A supervised decode**: lives no longer than its supervisor.

## Phase 1: reproduce (tests first)

- [x] `tests/test_bug_hunt_0029.py`: one test per finding, run on main's code, output kept
- [x] Red tests' output kept as job evidence and summarised in the note

## Phase 2: fixes

- [x] Speech: re-make a finished line when its voice or words changed (`decode.py`, `pass_progress.py`)
- [x] Clips land whole (`strategies_video.py`); so do the stitch's cached files (`stitch.py`)
- [x] A finished shot whose clip is gone is rendered again (`decode.py`)
- [x] The stitch refuses missing shots or parts (`--allow-missing` to override) and clips or speech of another encode
- [x] The stitch mixes speech in batches, under the open-file limit (raising the limit worked but one mix of 1,413 lines was too slow); a failed sound mux is an error
- [x] A decode stops when its supervisor dies; a second decode of the same pass is refused

## Phase 3: note and wrap

- [x] `docs/research/0064-decode-stitch-resume-bug-hunt/README.md`
- [x] `docs/design/key-files.md`, `docs/ops/running-the-pipeline.md`, `docs/log.md`
- [x] Full suite, front matter lint, `manager test`

## Assumptions

- "Pinned" means `encode_fingerprint`, `check_ready.py` with its constants, and every file in the run
  dir. The launch page pulls main at launch, so tested fixes to `decode.py` and `stitch.py` do reach the run.
- Extra keys in a progress file are safe: no reader rejects them, and the fingerprint does not cover them.
- A speech file on disk with no record is made again, not adopted: nothing says whose voice it is, and it
  costs a fraction of a cent.
- The stitch refuses up front, because finding a hole after a 3-hour encode is too late.
