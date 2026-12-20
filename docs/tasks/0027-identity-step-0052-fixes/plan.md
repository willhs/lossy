---
id: plan-0027
type: spec
purpose: "Implementation plan for task 0027: identity step fixes for research 0052's block defects."
tags: ["plan", "identity", "encode"]
related: ["./task.md"]
---

# 0027 identity step fixes: implementation plan

## Overview

**Primary goal**: the re-encode's identity blocks carry none of 0052's identity defects, by
general rules, tested at $0.

**Approach**: two root-cause fixes and one backstop.

1. **Frames**: `identity_shots` stops showing the model shots that stage 3's text read gives to a
   *different person* (contested shots), and always uses every shot both reads agree on.
2. **Prompt**: `IDENTITY_DESCRIPTION_SPEC` names what a person block must not hold (fixed
   expression, headgear, talk about the frames) and scopes the intensifier ban to humans.
3. **Cleaner** (`clean_person_block`): a deterministic pass over each person block before it is
   written, dropping the clauses the prompt forbids. The raw answer stays in `identity_pass.json`.
4. **Twin check**: two person blocks that share a sentence or >= 8 four-word runs are logged and
   warned (no re-ask: the cause, wrong frames, is fixed in 1).

## Current State Analysis (diagnosis, done before planning, $0)

Data: budgie `star_wars_iv_v3_encode/{identity_pass,characters.pre_cast,characters.cast}.json`
and `star_wars_iv_v7/*.json`, read only, copied to the job's `evidence/`.

- `encode_stages.py:163` `identity_shots` picks the first pool with >= `limit` shots from
  `[agree&solo, agree, own&solo, own]`. Dodonna has 5 agreed shots, so the pool fell to "own":
  all 8 shots it showed (373, 377, 384, 390, 602, 656, 658, 1736) are shots stage 3 read as
  Obi-Wan, Tarkin or Luke. Two of them (602, 1736) are stage 3's Tarkin shots: hence Dodonna's
  block is Tarkin's look (shared sentence "His hair is thin, grey, and slicked back ...").
  Motti: 6 of 7 shown shots contested (Leia, Luke, Obi-Wan). Red Six: 5 of 8 are stage 3's Motti
  shots. Red Two, Tarkin: 0 contested.
- Motti/Red Two shared sentence "A real man, 20s, with a slim build and fair skin." follows from
  Motti's frames being of a young rebel (Luke's shots), so fix 1 covers it too.
- Expression: 12 person blocks; frames-talk: Willard, Red Three, Red Two; headgear: Red Three
  (helmet), Red Four (cap). The spec already bans clothing for humans but not headgear or
  expressions by name, and never mentions frames-talk.
- Banned words: only on two design blocks ("sharp teeth" Chewbacca, "hunched posture" Jawa).
  The ban exists because a person block with them renders as a cartoon (research 0028); on a
  creature they are literal anatomy. Decision: not a defect on designs; enforce on persons.

## What we're NOT doing

- No paid call, re-encode, budgie write or render.
- No re-ask loop for twins or rule breaks (costs calls; the cleaner is deterministic).
- No change to the cast step (task 0026 did that).

## Assumptions

- Contested = the cast pass lists the character but stage 3's text cast lists another
  character there (any, design or not: nothing marks designs before this step runs) and not
  this character. Contested shots are used only if the
  character has no other shot (better few right frames than many wrong; zero would mean a
  text-only block).
- Agreed shots are always all taken (up to `limit`) before filling from uncontested shots.
- The cleaner works on clause boundaries (" and ", " with ", ", " before a new phrase); a
  sentence whose main clause breaks a rule is dropped whole, except "He has <bad NP> and/with
  <NP>..." keeps the remaining NPs.
- "expression lines" (wrinkles) are geometry and kept.

---

## Phase 1: Frame choice (root cause of the Dodonna/Tarkin and Motti/Red Two blocks)

- [x] Test: `identity_shots` never shows a contested shot when an uncontested one exists, and takes every agreed shot even when fewer than `limit`.
- [x] Change `identity_shots(name, cast, shots_by_index, limit, text_cast=None, people=None)` to tiered filling: agree -> uncontested -> contested (only if nothing else); solo and close framings first inside a tier.
- [x] `run_identity` passes `people` (non-design names from stage 3's registry).
- [x] Run offline on v3 data: Dodonna/Motti/Red Six pick no contested shot.

## Phase 2: Prompt and cleaner

- [x] Spec text: no fixed expression or gaze, no headgear for humans, write about the person not the frames; intensifier ban for humans (keep the `Do NOT use caricature intensifiers -- ... because` shape `defect_report.banned_words` parses).
- [x] Tests for `clean_person_block` on the 0052 sentences (as general fixtures).
- [x] Implement `clean_person_block(text) -> str` in `encode_stages.py`; apply it to person blocks in `run_identity`.
- [x] Twin check `twin_blocks(chars)` -> logged under `identity_pass.json` `twins`, warned.
- [x] Run: `uv run python -m pytest tests/test_encode_stages.py -q` — passes.

## Phase 3: Measure offline and document

- [x] Script `docs/research/0052-sw4-v7-pre-render-defects/identity_fix_offline.py`: v7 blocks -> cleaned blocks; frame choice before/after; writes `identity_fix_offline.json`.
- [x] `defect_report.py`: add person-only banned-word count.
- [x] 0052 addendum: each defect, what prevents it, before/after offline numbers, how measured after the re-encode.
- [x] Run the test ladder rung; commit.

## Phase N: Wrap

- [x] `git status` clean after commit.

## References

- Research 0052, task 0026, ADR 0011.
