---
id: task-0027
type: spec
purpose: "Fold research 0052's identity-block defects into the `identity` encode step before the SW4 re-encode: trusted frames only, no fixed expression, no headgear or clothing, no talk about the frames, no caricature words in person blocks. $0 code."
tags: ["identity", "encode", "sw4", "no-manual-tweaks"]
related: ["../../research/0052-sw4-v7-pre-render-defects/README.md", "../0026-sw4-cast-fix-trial/task.md", "../../design/adr/0011-no-manual-tweaks.md"]
created: 2026-12-20
updated: 2026-12-20
---

# 0027: identity step: fold in research 0052's block fixes

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

The next film-wide re-encode (from stage 3, research 0052 addendum) writes identity blocks free of
the defects 0052 found, by general rules in the `identity` step, with no paid call now.

## Context

Research 0052's table, identity rows (v7, of 2,070 shots):

| Defect | Shots |
|---|---:|
| Neutral "expression" in 12 person blocks | 950 |
| Block describes the frames, not the person ("is seen", "is captured") | 182 |
| Motti and Red Two share a sentence | 142 |
| Banned words "sharp" (Chewbacca), "hunched" (Jawa) | 137 / 81 |
| Dodonna's block is Tarkin's look | 89 |
| Helmet or cap in a person block | 47 |

0052: "Fold into the re-encode if fix 2 is done." Fix 2 (task 0026) passed its trial; Will has not
yet approved the $4-9 re-encode, so the code is prepared now.

ADR 0011: no manual tweaks, nothing SW4-specific; fix the step, not its output.

## Scope

Must do:
- `encode_stages.py` identity step: general fixes for each defect above.
- `encode.py` `IDENTITY_DESCRIPTION_SPEC`: say what the blocks must not contain.
- Unit tests; offline check on v7's cached identity outputs (v3 encode's `identity_pass.json`,
  read from budgie, not written).
- 0052's `defect_report.py` able to measure each fix after the re-encode.

Won't do:
- No Gemini or other paid call, no re-encode, no writes to `budgie:lossy-runs`, no render. The full
  run 08db840b stays on hold.
- No edit to any run file (ADR 0011).

## Success Criteria

- [ ] Each 0052 identity defect is either prevented by code (with a test) or decided as not a defect, with the reason.
- [ ] Offline: the cleaner run over v7's blocks clears the expression, frames-talk and headgear counts in `defect_report.py`'s `identity_blocks`.
- [ ] Offline: Dodonna's, Motti's and Red Six's identity frames no longer come from shots stage 3 gave to another person.
- [ ] `uv run python -m pytest tests/test_encode_stages.py` passes, and the repo's suite has no new failures.
- [ ] Research 0052 gets an addendum listing each defect, what now prevents it, and how `defect_report.py` will measure it after the re-encode.

## Assumptions

- "Test offline on cached responses" = run the post-processing over the v3 encode's
  `identity_pass.json` / v7 `characters.json`; the prompt wording itself cannot be tested at $0
  and is backed by the deterministic cleaner.

## References

- Research: `docs/research/0052-sw4-v7-pre-render-defects/README.md`
- Steady task: afea812d-bbaf-4d94-a336-e984962937e6
