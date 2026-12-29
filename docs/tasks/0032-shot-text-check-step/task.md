---
id: task-0032
type: spec
purpose: "An encode step that checks every shot description against its frames and describes the wrong ones again, run on sw4_v11 to make sw4_v12."
tags: ["encode", "prompts", "qa", "no-manual-tweaks"]
related: ["../../research/0069-sw4-v12-shot-text-check/README.md", "../../design/adr/0011-no-manual-tweaks.md"]
created: "2026-12-29"
updated: "2026-12-29"
---

# 0032: Check every shot description against its frames

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction)

## Goal

Shot texts that a viewer would call plainly wrong are found and described again by one general step, so
Will can say yes to a full run on texts that match the film.

## Context

Of 60 v11 texts read for the review page, 3 were plainly wrong (407, 1427, 1937). The texts date from
August (Gemini, stage 2) and no check has covered them. Will chose on 29 Dec 2026 to fix them first.

## Scope

### Must Do

- Rules and bars first (research 0069), then the check on all 2,070 shots with known wrong texts mixed in.
- `encode.py check-text`: flag, describe again with the reason, check again. The same on any film.
- `sw4_v12` as a new encode; v11 unchanged (same checksums).
- A fresh sample, wrong before and after with ranges, shots made worse.
- Review page at `~/lossy-encode/v12-review/index.html`, changed shots side by side.

### Won't Do

- Edit any single shot by hand. Change the cast, speakers, costumes or style line.
- Start or change the full run (0725e309, job 08db840b), or its pins in `check_ready.py`.

## Constraints

- $0: Claude on the subscription only. No Gemini, fal, RunPod or render.
- Public repo: no frames, footage or library details.
- Resumable. Watch the 5-hour window.

## References

- Steady task: 1a251cf9-981a-4501-ac35-cda6e71aee32
- `docs/research/0065-sw4-v11-claude-cast/README.md`, `docs/research/0061-sw4-v10-full-cast-check/README.md`

## Success Criteria

- [ ] The four "done" bars in research 0069 measured and reported, met or not
- [ ] `sw4_v12` exists and differs from v11 only in flagged shots' texts
- [ ] v11's files have the same sha256 before and after
- [ ] The review page opens offline and shows changed shots side by side
- [ ] `uv run python tools/check.py` passes
