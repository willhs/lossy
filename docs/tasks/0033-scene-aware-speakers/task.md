---
id: task-0033
type: spec
purpose: "Get more SW4 lines spoken by the right person: find why lines are wrong, try one or two general fixes at $0, and write sw4_v13 only if a bar set first is met."
status: done
tags: ["encode", "speakers", "no-manual-tweaks"]
related: ["../../research/0070-sw4-v13-speakers/README.md", "../../design/adr/0011-no-manual-tweaks.md"]
created: "2026-12-29"
updated: "2026-12-29"
---

# 0033: Stage 4 reads the scene when it names speakers

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction)

## Goal

More than 79.1% of SW4's labelled lines have the right speaker, by a step that works on any film, or a
measured no.

## Scope

### Must Do

- The 255 wrong lines by cause, with the most each could gain.
- Rules, bar and held-out half committed before a fix is run (research 0070).
- One or two general changes to the speaker step. Transcripts only score.
- How much of the gain could be the model knowing the script.
- `sw4_v13` from v12 if the bar is met, with the lines it made worse.

### Won't Do

- Add registry entries, or change shots, cast, costumes or style.
- Start or change the full run (0725e309, job 08db840b) or its pins in `check_ready.py`.

## Constraints

- $0: Claude on the subscription only. No Gemini, ElevenLabs, fal, RunPod or render.
- Public repo: no footage, frames, dialogue or script text.
- Resumable.

## References

- Steady task: e6115425-5800-440e-b09b-049ddb42d644
- Research 0051, 0059, 0060, 0065; tasks 0021 to 0025

## Success Criteria

- [x] Causes counted and saved by a script
- [x] The six bars of research 0070 measured on the held-out half and reported, met or not
- [x] Both memory tests reported
- [x] v11 and v12 unchanged (sha256)
- [x] If the bar is met, `sw4_v13` differs from v12 only in speaker files
- [x] `uv run python tools/check.py`'s steps pass, but for one unused import in `tests/test_mutation_guards.py` that main has too
