---
id: plan-0028
type: spec
purpose: "Implementation plan for task 0028: describe-first cast step and its $0 trial."
tags: ["plan", "encode", "cast"]
related: ["./task.md", "./decisions.tsv"]
---

# 0028 describe-first cast step: plan

## Overview

**Primary goal**: a two-call cast step behind `--describe-first`, and an honest $0 answer on whether it helps.

**Approach**: a pure module (`cast_match.py`) holds the two prompts and the join. `encode.py` makes the
calls. The join writes its result in the *one-call reply shape*, so the parser, the stranger log,
`cast_pass.json` readers and `apply_cast` need no second path.

## Current state

- `encode.py` `_cast_batch`: one call, registry and frames together; the reply holds `people` and `shots`.
- `_cast_batch_with_retry` halves a refused batch; `_cast_batch_retrying` retries other errors.
- `_resume_cast_log` keys an unfinished log on model, prompt version, frame count and registry.
- The client comes from `config.gemini_client`; `run_encode.py` replaces that with the capped one.
- `sw4_v10`'s cast ran on `characters.pre_cast.json` (registry key `5201a8f4dd27`). `characters.json`
  has descriptions the later `identity` step rewrote, so the trial must use the former.

## Data shape

- **Described person**: `{id: "N1", face: visible|covered|not seen, age, hair, beard, build, looks, costume}`.
- **Sighting**: shot -> described ids.
- **Match**: described id -> registry id or none, with `checks` = age, hair, beard, face, each
  `agree | disagree | unknown`.
- **Invariant**: a described id becomes a registry id only if the match names a real entry and no check
  is `disagree`. Anything else keeps its `N` id, which can never become cast. The code enforces it,
  so a model that flags a mismatch but still picks the entry is overruled.

## Designs weighed

| Design | For | Against |
|---|---|---|
| A. Join into the one-call reply shape (**chosen**) | nothing downstream changes | the log holds the joined answer, with each match beside it |
| B. New log format with both raw replies | raw replies kept | every reader of `raw` needs a second path |
| C. One call, "describe before you pick" in the prompt | cheapest | the registry is still in view, which is the suspected cause |

The match call gets text only. Frames would let it look again with the registry in view, and cost as much as call 1.

## Assumptions

- Flag name `--describe-first`, on the `cast` subcommand only.
- The bare-face rule is the fourth check (`face`), not a special case: an entry that hides the face
  disagrees with a visible face.
- Each call retries on its own, so a failed match does not pay for the description again.
- A reply with no usable people or match list is an error and is retried; a person the matcher skips stays unnamed.
- Trial prompts are frozen before the trial. Format checks use batches outside the trial.

---

## Phase 1: the step

- [x] Create `cast_match.py`: `DESCRIBE_PROMPT`, `MATCH_PROMPT`, `VERSION`, `parse_described`, `match_request`, `join`
- [x] `encode.py`: shared `_cast_call`, `_cast_shot_parts`, `_cast_retrying`; new `_cast_batch_describe_first`; `--describe-first`; resume key uses `cast_match.VERSION`
- [x] Create `tests/test_cast_describe_first.py` (fake model) and add the cap test to `tests/test_spending_gate.py`
- [x] Run: `uv run python -m pytest -q tests/test_cast_describe_first.py tests/test_cast_pass.py tests/test_encode_stages.py tests/test_spending_gate.py` passes
- [x] Commit

## Phase 2: the trial's rules

- [x] Create `docs/research/0063-describe-first-cast-trial/trial.py` (`plan`, `ask`, `score`)
- [x] Smoke-test the format on a batch outside the trial
- [x] Write the rules in the note and commit, before any trial answer

## Phase 3: ask and score

- [x] `trial.py ask` for both arms, then the repeat of each
- [x] `trial.py score` writes `scores.json`
- [x] Check a sample of the disagreements against the frames

## Phase 4: note and wrap

- [x] Research note: answer, tables, limits, paid command and cost
- [x] Docs: `key-files.md`, `running-the-pipeline.md`, `docs/log.md`, AGENTS.md line
- [x] Full test suite, `tools/docs_lint.py`, `manager test`; commit
