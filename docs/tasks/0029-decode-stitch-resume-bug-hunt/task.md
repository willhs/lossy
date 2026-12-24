---
id: task-0029
type: spec
purpose: "Bug hunt in decode, speech, stitching, resume and the spend cap before the Star Wars IV full run: a failing test for every bug claimed, the worst ones fixed."
tags: ["decode", "stitch", "speech", "resume", "cost-safety", "sw4"]
related: ["../../research/0064-decode-stitch-resume-bug-hunt/README.md", "../../research/architecture-review-2026-12/research.md", "../../research/0048-sw4-dress-rehearsal/README.md"]
created: 2026-12-25
updated: 2026-12-25
---

# 0029: bug hunt in decode, stitching and resume

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Know what could waste the full run's money or put wrong content in the film, and fix what is safe to fix first.

## Scope

Must do:
- Read decode, speech, stitching, resume, the spend cap and the launch checks end to end, starting with
  P10 of the December architecture review (finished lines keep the old voice).
- A test that fails on main for every bug claimed. A bug left open keeps its test as `xfail(strict=True)`.
- Fix the worst bugs that are safe before the full run.

Won't do:
- No paid call, pod, launch, or change to the launch dir or its schedule.
- No change to `encode_fingerprint`, or to `check_ready.py` and the values it pins. List such a fix instead.
- No footage, film text, library title or LAN address: made-up media and fakes only.

## Success Criteria

- [x] A ranked findings note: fixed, proven and open, suspected, and "before the full run, do these".
- [x] Every "fixed" and "proven" finding names its test, and each was seen to fail on main.
- [x] The full test suite passes.

## References

- Steady task: 7e00581c-0ddc-42f1-be13-0869bc018c95
- The run this protects: Steady `0725e309`
