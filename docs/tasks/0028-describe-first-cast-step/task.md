---
id: task-0028
type: spec
purpose: "A describe-first (two-call) cast step with a bare-face rule, behind an off flag, and a $0 Claude trial of the idea against today's one-call prompt."
tags: ["encode", "cast", "sw4", "no-manual-tweaks"]
related: ["../../research/0061-sw4-v10-full-cast-check/README.md", "../../research/0058-opus-cast-backend-trial/README.md", "../../research/0063-describe-first-cast-trial/README.md", "../../design/adr/0011-no-manual-tweaks.md"]
created: 2026-12-24
updated: 2026-12-24
---

# 0028: describe people first, match them second

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

The code and tests are on main with the flag off, and a research note says whether the two-call
shape helps when Claude does both calls, so the paid Gemini trial (`1492a5fc`) only has to confirm it.

## Context

Research 0061: 369 of 2,070 shots have a confirmed main-character error. Where Owen's id was given to
Han, every word of the step's own "looks" was in Owen's registry text, so the step seems to pick an id
and copy its entry. It cannot catch its own mistake. 69 more shots cast a bare-faced lead as the armour.

## Scope

Must do:
- Two calls per batch: describe with no registry shown, then match the descriptions to the registry.
  A match whose age, hair or beard disagrees is rejected.
- A visible face in shared armour is matched as a face; the armour entry is only for a closed helmet.
- Behind a flag, default off. The one spending gate and cap covers both calls. Fake-model tests.
- A $0 trial: Claude one-call against Claude two-call on about 100 of 0061's worst shots and 50 clean
  ones, rules committed first, scored with `tools/cast_check.py`.

Won't do:
- No Gemini or other paid call, no render, no key read. The full run `08db840b` is not touched.
- No film-specific rule, no edited cast list (ADR 0011). No frame, library title or LAN address committed.
- No Claude backend for the encode step (0060 advises against it).

## Success Criteria

- [x] `encode.py cast --describe-first` makes the two calls; without it the step behaves as before.
- [x] Tests with a fake model cover: registry absent from call 1, rejection, the bare-face rule, refusal, retry, resume, and the cap stopping the second call.
- [x] The trial's rules are committed before any answer.
- [x] The note gives both arms' scores with intervals, and new errors on the clean shots.
- [x] The note ends with the exact command and expected cost of the paid trial.

## References

- Steady task: dd70b4e4-58de-464b-88cf-7ccf1704eb26
- Paid follow-up: Steady `1492a5fc`
