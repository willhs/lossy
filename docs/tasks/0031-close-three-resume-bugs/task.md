---
id: task-0031
type: spec
purpose: "Close the three proven bugs research 0064 left open (changed shots kept, another encode's clips adopted, one failed keyframe draw loses a face) and settle its leads 2, 3 and 6."
tags: ["decode", "resume", "keyframes", "full-run", "bugs"]
related: ["../../research/0064-decode-stitch-resume-bug-hunt/README.md"]
created: "2026-12-26"
updated: "2026-12-26"
---

# 0031: Close the three resume bugs left open before the full run

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction)

## Goal

A resumed decode never puts a clip in the film that was made from other inputs, never pays twice by default,
and does not lose a face to one failed draw.

## Context

Research 0064 fixed 11 bugs and left 12, 13 and 14 as strict xfail tests in `tests/test_bug_hunt_0029.py`,
each with a proposed fix. It also listed suspected leads from reading only; 2, 3 and 6 bear on faces, pod
time and the dry run's count.

## Scope

### Must Do

- Bug 12: a hash of each shot's prompt, settings and cast beside its clip record. A resume lists the shots
  that differ and stops for a flag. A record with no hash is unknown: said out loud, clip kept.
- Bug 13: each clip's encode fingerprint beside it; a clip is adopted only on a match. A clip finished just
  before a crash is still kept.
- Bug 14: a failed keyframe draw is tried once more at the end of the prepare step, inside the spend cap and
  the "3 pod failures in a row" stop.
- Leads 2, 3 and 6: prove or rule out with fakes; fix the ones that hold.

### Won't Do

- Change `manifest.encode_fingerprint`, `check_ready.py` or its constants, or any file in a run dir.
- Any pod, Gemini or fal call, or launch ($0). Any hand edit of a film's inputs (ADR 0011).

## Constraints

- New keys in progress files are allowed; old progress files must still load.
- Public repo: no footage, no new titles, no LAN addresses.

## References

- `docs/research/0064-decode-stitch-resume-bug-hunt/README.md`
- Steady task: e99ca29d-61aa-469f-b4b8-ff1efecbe432

## Success Criteria

- [ ] The three xfail marks are gone and their tests pass
- [ ] Leads 2, 3 and 6 each have a test or a stated reason they are ruled out
- [ ] `uv run python -m pytest` passes
- [ ] The 0064 note says what changed and what a resumed run now prints
