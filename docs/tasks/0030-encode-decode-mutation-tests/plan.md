---
id: plan-0030
type: spec
purpose: "Implementation plan for mutation-testing decode.py, encode.py, encode_stages.py, and strategies_video.py and writing missing tests for the worst survivors."
tags: ["plan", "testing", "mutation-testing"]
related: ["./task.md"]
created: "2026-12-27"
updated: "2026-12-27"
---

# 0030: Mutation-test encode and decode Implementation Plan

## Overview

Systematically inject >=150 deliberate, realistic, single-change faults across `decode.py`, `encode.py`, `encode_stages.py`, and `strategies_video.py`, execute only the reaching tests for each fault using a deterministic Python mutation runner, rank all surviving faults by long-run blast radius, and write behavioural tests for the highest-risk survivors (each proven red on its fault and green on clean `HEAD`).

**Primary Goal**: Close the highest-risk test blind spots in the four most-churned encode/decode modules before the 2,069-shot film run, without altering production code.

**Approach**:
1. Build a deterministic mutation runner lever (`evidence/mutate_runner.py`) operating on a typed `MutationCase` catalog (id, file, line, function, kind, original, mutated, risk_category, rationale) that applies one mutation at a time, restores the file in a `finally` block, and runs only the reaching test files via `uv run python -m pytest -x -q`.
2. Curate >=160 high-signal mutations across all four files (~40+ per file) targeting money-wasting paths, silent bad-shot retention, resume/checkpoint bugs, and lost-shot / encode-corruption paths.
3. Run the catalog, collect `killed` vs `survived`, inspect top survivors for real bugs vs missing tests, and rank survivors by risk tier.
4. Write clean, behavioural tests (`tests/test_mutation_guards.py`) for the top survivors (and `@pytest.mark.xfail(strict=True)` for any real bugs), then re-run the mutation runner on those exact survivors to prove every new test kills its target fault.

## Current State Analysis

- Target modules (7,184 LOC total, 68 commits in the last 60 days):
  - `decode.py` (1,394 LOC): `run_decode`, `run_audio`, `run_speech`, `run_ab_manifest`, `require_supervisor`, `follow_supervisor`, `generate_portraits`, `_load_scoped_shots`, `_load_characters`, `_record_success`, `_lost_clips`, strategy factories, `main`.
  - `encode.py` (2,457 LOC): `detect_shots`, `extract_keyframes`, `build_manifest`, `parse_srt`, `align_subtitles_to_shots`, `classify_motion`, `aggregate_shot_audio`, `generate_temporal_segments`, `_retry_without_poisoned_frame`, `_describe_shot`, `generate_prompts`, character dedupe/merge, `_run_supervised_stage3`, `run_stage3`, `parse_cast_response`, `cast_strangers`, `apply_cast`, `_cast_batch_with_retry`, `_resume_cast_log`, `run_cast`, `run_stage4`.
  - `encode_stages.py` (879 LOC): `_ask`, `input_key`, `outdated`, `spread`, `identity_shots`, `_clean_sentence`, `clean_person_block`, `twin_blocks`, `ask_surviving`, `run_identity`, `scene_ranges`, `scene_cuts`, `per_shot_lines`, `run_costumes`, `run_style`.
  - `strategies_video.py` (2,454 LOC): `CharacterIdentityMixin`, `ReplicateWanStrategy`, `FalSeedanceStrategy`, `RunPodWanStrategy` (pod setup, audio thread, `_trim_seam_frames`, `_generate_one_clip`, `_reprovision_if_pod_gone`, `_attempt_one_clip`, `generate`), `RunPodWan22Strategy`, `RunPodLtx2Strategy`, `RunPodLtx25Strategy`, `RunPodLtx25KeyframeStrategy`, `RunPodVaceStrategy`.

## Desired End State

- `evidence/mutation_results.json` and `docs/tasks/0030-encode-decode-mutation-tests/findings.md` contain >=150 tried mutations with every survivor listed and ranked by risk.
- `tests/test_mutation_guards.py` contains behavioural tests killing the worst survivors across all 4 files, verified both red (on each exact mutation) and green (on unmodified `HEAD`).
- Any real bugs found are recorded in `findings.md` (with suggested fix) and covered by `@pytest.mark.xfail(strict=True)` tests.
- `git diff -- decode.py encode.py encode_stages.py strategies_video.py` is empty.
- Full `pytest`, `manager test`, and `docs_lint.py` pass.

## What We're NOT Doing

- Modifying any production pipeline code.
- Running live APIs, RunPod pods, or video/audio renders.
- Generating noisy equivalent/cosmetic mutations (e.g. changing log strings or docstrings) — every mutation must alter real control flow, state, error handling, retry, boundary, or output semantics.

## Assumptions

- Putting the mutation runner script in workspace `evidence/mutate_runner.py` (outside git) honors the "add tests only" limit while keeping the lever reproducible for review.
- Putting the ranked survivor report in `docs/tasks/0030-encode-decode-mutation-tests/findings.md` keeps the deliverable committed and auditable alongside `task.md`, `plan.md`, and `decisions.tsv`.
- Existing test files already cover substantial ground (`test_decode.py`, `test_encode.py`, `test_encode_stages.py`, etc.), so Phase 0 (TDD spec-driven-tests) is omitted in favor of mutation-driven test discovery.

---

## Phase 1: Build Mutation Runner Lever & Catalog (>=150 breaks)

### Overview
Build the deterministic mutation runner and inspect the four target modules to curate >=160 high-value single-change mutations (at least 35-45 per file) across money-safety, wrong-shot, resume, and lost-shot/encode paths.

### Tasks

- [ ] Build `evidence/mutate_runner.py` with `MutationCase` schema, safe apply/restore (`try/finally` + hash check), per-module reaching-test mapping, parallel or fast sequential pytest execution, and JSON/Markdown output.
- [ ] Curate >=40 targeted mutations for `decode.py`
- [ ] Curate >=40 targeted mutations for `encode.py`
- [ ] Curate >=35 targeted mutations for `encode_stages.py`
- [ ] Curate >=45 targeted mutations for `strategies_video.py`
- [ ] Validate all >=160 mutations parse cleanly as valid Python and match exact unique target snippets in the four files.

### Success Criteria
- [ ] `python3 ../evidence/mutate_runner.py --validate` reports >=150 valid, unique, syntax-clean mutations with 0 errors and clean `git diff`.

---

## Phase 2: Execute Mutation Sweep & Rank Survivors

### Overview
Run all >=160 mutations against their reaching tests, record every `killed` / `survived` outcome, inspect top survivors for real bugs, and write the ranked survivor report.

### Tasks

- [ ] Run `python3 ../evidence/mutate_runner.py --run` and save full results to `evidence/mutation_results.json`.
- [ ] Confirm `git diff -- decode.py encode.py encode_stages.py strategies_video.py` is empty.
- [ ] Audit the highest-risk survivors to separate missing tests from real bugs in production code.
- [ ] Write `docs/tasks/0030-encode-decode-mutation-tests/findings.md` with summary stats, ranked survivor table (grouped by risk tier: Wasted Money, Wrong Shot Kept, Resume Bug, Lost Shot / Encode Corruption), and any real bugs with suggested fixes.

### Success Criteria
- [ ] `evidence/mutation_results.json` has >=150 completed mutations with `error == 0`.
- [ ] `findings.md` lists and ranks all survivors cleanly.

---

## Phase 3: Write Missing Behavioural Tests & Prove Each Kills Its Break

### Overview
Write focused behavioural tests in `tests/test_mutation_guards.py` for the worst survivors across all four modules (and `@pytest.mark.xfail(strict=True)` tests for any real bugs), then prove every new test fails on its exact mutation and passes on clean `HEAD`.

### Tasks

- [ ] Write behavioural tests in `tests/test_mutation_guards.py` covering the top ranked survivors across `decode.py`, `encode.py`, `encode_stages.py`, and `strategies_video.py`.
- [ ] Add `@pytest.mark.xfail(strict=True)` tests for any real bugs found (if any).
- [ ] Re-run `python3 ../evidence/mutate_runner.py --verify-fixed` on the targeted survivor IDs to prove each new test fails on its exact break and passes on unmodified `HEAD`.
- [ ] Update `docs/tasks/0030-encode-decode-mutation-tests/findings.md` with the before/after kill status and test name for each addressed survivor.

### Success Criteria
- [ ] `uv run python -m pytest tests/test_mutation_guards.py -v` passes 100% on clean `HEAD`.
- [ ] `python3 ../evidence/mutate_runner.py --verify-fixed` proves 100% of targeted survivors are now `killed` by the new tests.

---

## Phase 4: Wrap (verify, commit & finalize)

### Tasks

- [ ] Run `uv run python tools/docs_lint.py` — passes.
- [ ] Run full `uv run python -m pytest -q` — passes (note any pre-existing failures vs main if present).
- [ ] Run `manager test` (backgrounded to log outside worktree) — all 3 checks pass.
- [ ] Verify `git diff -- decode.py encode.py encode_stages.py strategies_video.py` is empty.
- [ ] Tick completed subtasks in workspace `task.md`, update `decisions.tsv`, commit all changes in a single clean commit (or finalize commit), and write the workflow done envelope.

### Success Criteria
- [ ] `git status` is clean after final commit.
- [ ] Done envelope written with `status: "done"`, `task_complete: true`, `playbook`, `principles`, `plan`, `trail`, `completed_subtasks`, `command_checks`, and `verification`.

## References

- Task: `docs/tasks/0030-encode-decode-mutation-tests/task.md`
