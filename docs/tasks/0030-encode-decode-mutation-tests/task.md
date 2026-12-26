---
id: task-0030
type: spec
purpose: "Mutation-test decode.py, encode.py, encode_stages.py, and strategies_video.py (>=150 deliberate breaks), rank surviving mutations by long-run blast radius, and add targeted tests that fail on the worst survivors."
tags: ["testing", "mutation-testing", "decode", "encode", "reliability"]
created: "2026-12-27"
updated: "2026-12-27"
---

# 0030: Mutation-test encode and decode and write missing tests

## Goal

Find the code paths in `decode.py`, `encode.py`, `encode_stages.py`, and `strategies_video.py` that the existing test suite does not protect, by injecting at least 150 deliberate single-change breaks, ranking the surviving breaks by long-run impact (wasted money, wrong shot kept as good, resume redoing/skipping work, lost shot), and adding behavioural tests proven to fail on the worst survivors.

## Context

The full 2069-shot film run will cost real money and run for many hours. `decode.py` (1,394 lines), `encode.py` (2,457 lines), `encode_stages.py` (879 lines), and `strategies_video.py` (2,454 lines) total 7,184 lines and were modified in 68 commits over the past 60 days. A silent bug in retry logic, resume state, spend/supervisor gating, prompt/identity/costume/cast handling, or video generation workflows could waste the run or silently corrupt outputs.

## Scope

### Must Do
- Run at least 150 deliberate single-change breaks (flip condition, drop retry, swap argument, ignore error, shift boundary, drop guard) across `decode.py`, `encode.py`, `encode_stages.py`, and `strategies_video.py`, running only the tests that reach each change.
- Record all attempted breaks and list + rank every surviving break by long-run risk: wasted money, wrong shot kept as good, resume redoing/skipping work, lost shot.
- Write behavioural tests for the worst survivors, proving each new test FAILS when its target break is applied and PASSES on the unmodified codebase.
- If any real bug is found, do NOT change pipeline code: add an `@pytest.mark.xfail(strict=True, reason=...)` test proving the bug, and document the bug and suggested fix in task notes.

### Won't Do
- No changes to pipeline production code (`decode.py`, `encode.py`, `encode_stages.py`, `strategies_video.py`, or any other non-test module).
- No paid API calls, no RunPod pods, no renders, no network access.
- No edits to `AGENTS.md`, `CLAUDE.md`, `.claude`, or `.github/workflows`.
- No film titles beyond those already in the repo, no footage, no private notes.

## Constraints

- Tests run via `uv run python -m pytest`.
- Repo is public (`tools/public_repo_check.py`, `tools/runpod_door_check.py`, `tools/rules_check.py` must pass).
- Production source files must be byte-identical to `HEAD` after mutation runs and at commit time.

## Assumptions

- The mutation runner script and raw JSON/Markdown mutation report live in the workspace `evidence/` directory outside git (so the repo diff stays test-only plus this spec/plan/trail directory), while a concise ranked summary of survivors and findings is recorded in `docs/tasks/0030-encode-decode-mutation-tests/findings.md` (and any real bugs also noted in Steady/task notes).
- Targeted test mapping per module is determined from module imports in `tests/` so each mutation runs only reaching tests in seconds.

## References

- Steady task: 375e4929-2d12-4bb4-a31b-ac30d214df4f
- `docs/tasks/0029-decode-stitch-resume-bug-hunt/task.md`

## Success Criteria

- [ ] At least 150 deliberate breaks tried across `decode.py`, `encode.py`, `encode_stages.py`, and `strategies_video.py`, with survivors listed and ranked
- [ ] The worst survivors now have a test proven to fail on their exact break and pass on unmodified main
- [ ] Any real bugs found are documented with a suggested fix and an `xfail(strict=True)` test
- [ ] All checks pass (`uv run python -m pytest`, `manager test`, `docs_lint.py`) with zero changes to production pipeline code
