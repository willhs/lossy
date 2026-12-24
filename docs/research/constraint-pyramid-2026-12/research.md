---
id: constraint-pyramid-2026-12
type: research
purpose: "Which of lossy's agent rules have a real guard: the constraint-pyramid audit (report only), with the rules that stop paid spend and stray pods first, what the 22 Dec AGENTS.md trim weakened, and the next conversions."
scope: ["research", "agents", "testing", "runpod", "cost-safety"]
tags: ["research", "audit", "constraint-pyramid", "guards", "runpod", "spend"]
related:
  - "design/adr/0010-pod-ownership-journal.md"
  - "design/adr/0011-no-manual-tweaks.md"
  - "research/0047-review-9-dec-fixes/research.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
---

# Constraint pyramid audit, 22 Dec 2026

## Summary

**Nothing runs a check by itself.** No CI, no `.manager.toml`, no git hook. Manager therefore
runs no tests for lossy; a job's "tests pass" is the agent's own report. By the skill's rule
(a guard counts only if it runs unasked), **no test or lint guard counts**.

- **The tests are good.** 1466 pass offline in about 2 minutes. Breaking a guarded rule on
  purpose makes them fail (see "Proof"). They just have to be turned on.
- **Spend, while the code runs:** `capped_run` and the pod journal do refuse at run time.
- **Spend, the holes:** `decode.py` alone has no cap; relaunching `capped_run` restarts the cap;
  fal and Replicate video have no cap; tests load real keys from the env file and nothing blocks
  their network.
- **Pod bugs, reproduced:** `pipeline.py --dry-run` terminates a live pod; without the key in its
  environment the same code forgets a live pod; an API hiccup in `reconnect` throws away a healthy
  kept pod and rents another (no double bill).
- **Public repo:** three committed contact sheets contain source film frames.
- **AGENTS.md trim:** no text lost, but some spend warnings are no longer loaded every session.

**Top 5 conversions** (ready to file, details at the end):

| # | Size | Conversion |
|---|---|---|
| 1 | XS | Declare the test gate in `.manager.toml` |
| 2 | XS | Tests get no keys and no network |
| 3 | XS | `capped_run` remembers its baseline across relaunches |
| 4 | S | **Done 24 Dec.** Every pod question goes through `runpod_account` (fixes the pod bugs) |
| 5 | S | **Done 24 Dec.** `decode.py` refuses a long RunPod render with no supervisor |

## Since the audit (23 Dec)

The tables below are as audited; these have changed:

| Rule | Now |
|---|---|
| R3 (relaunch keeps its cap) | Guarded: `capped_run` saves the baseline under `--output-dir` |
| R22, R23 (no footage, no LAN addresses) | Guarded: `tools/public_repo_check.py`, run by Manager (`check` in `.manager.toml`). The three contact sheets with source frames are still committed |
| Stage 4 after costumes (not in the tables) | Guarded: `stage4` refuses without `costumes.json` |
| Gemini spend (part of R10) | Already covered by one spending gate (commit `b8d05cd`); fal and Replicate video still have no cap |

### 24 Dec: conversions #4 and #5 are done

| Rule | Now |
|---|---|
| R5 (a dry run has no side effects) | Guarded: `pipeline.py`'s safety net does nothing on a dry run, terminates through `runpod_account`, and keeps the state file unless the pod is confirmed gone. `decode.py` refuses `--dry-run` with `--audio` or `--speech`, which used to start a real run |
| R6 (unknown is never gone) | Guarded: `reconnect` and the create path ask through `runpod_account`; an error or half answer keeps the pod. Two more cases found and fixed: a listing answer with no list read as an empty account, and `capped_run`'s sweep read "not found" for a just-created pod as gone |
| R7, R8 (one door, one creator) | Guarded: `tools/runpod_door_check.py`, run by Manager (`check` in `.manager.toml`) |
| R9 (no long render unsupervised) | Guarded: `decode.py` refuses a RunPod render over 20 clips unless `capped_run` started it or `--unsupervised` is given; dry runs are exempt. The SW4 launch block passes: it runs `decode.py` under `capped_run`. Other tools that rent pods (`tools/gen_segments.py`, `tools/model_pilot/`) are not gated |

The three `R` reproductions in `plant_violations.py` now fail. Tests:
`tests/test_pod_door.py`, `tests/test_supervisor_gate.py`.

Tests still do not run by themselves (conversion #1): only the public-repo and door checks do.

### 25 Dec: the repeated mistakes are now checks

| Cause | Times it happened | Sites found today | Check (`tools/rules_check.py`) | Proof: fires on the old code |
|---|---|---|---|---|
| A saved result reused after its inputs changed | 9: `d0a7102`, `bd629e5` (2), `17aebfc` (2), 0064 #5 and #8; open: 0064 #12, #13 | 17 kept (14 open, 3 intended); 11 more compare their inputs and must keep doing so | `reuse` | `d0a7102`, `17aebfc` (2), `bd629e5` (cast log), 0064 #5 |
| A cut-off file taken as finished | 3: 0030 progress file, 0064 #6 and #10 | 51 fixed, 7 kept (temp frame and report tools) | `cut-off`; write with `manifest.writing`, `write_json_atomic` or `ffmpeg_to` | all 3 |
| Exit 0 after a failure | 5: `d506278`, 0047 G5, 0064 #4, #7, #11 | 6 fixed (5 passes in two tools, 1 ffmpeg in `eval.py`); 1 kept open | `lost-output`, `dropped-outcome`, `unchecked-run` | `d506278`, 0064 #11, G5's fix undone, and two tools that were still doing it |
| Spending outside the one gate | 3: own Gemini clients (`b8d05cd`), 0064 #2 and #3 | 8 paid fal/Replicate calls listed with their bound; 5 have none | `own-client`, `paid-call` | `b8d05cd`; `paid-call` on a planted call only |

`prove_past_mistakes.py` (this folder) re-runs the proof on the real commits. Manager runs the check
before landing (`check` in `.manager.toml`). Everything the check finds today is either fixed or
listed with a reason in its `KEPT` table, which may only shrink. `python3 tools/check.py` runs
every lint and test.

**Not caught.** 0064 #4, #7 (a missing unit that raises nothing), #8 and #12 (compared in memory),
the stale `characters.pre_cast.json` of `bd629e5` (same shape as its fix), and #2 and #3 (run-time
rules, held by tests). A reuse listed in `KEYED` only has to keep calling its comparison, not
compare the right things. 0047 G5 as first written (a pass that returned nothing) would not be
seen either: `dropped-outcome` only holds once a pass says it returns a `DecodeOutcome`.

**Dropped for false alarms.** A rule on any `except` that prints and goes on fired on deliberate
best-effort cleanup, so it now applies only to steps that make a file or buy something
(`lost-output`). The reuse rule also no longer fires on "did the write work?" tests. It still
cannot judge a reason: 3 intended reuses are listed in `KEPT`.

**Open, to fix after the Star Wars IV run** (each would change what a resume re-renders, the pinned
fingerprint or `check_ready.py`):

- 0064 #12 and #13: keep a hash of each clip's prompt and encode beside it, and adopt only a match.
- `check_ready.py` sees neither leftover clips nor a decode running without `capped_run`.
- Fal and Replicate video, ambience and music calls have no spend cap (R10).

**Open, not pinned, found by reading** (the check cannot see these): encode stage 2 stops after more
than 50 errors and exits 0; stage 3 and stage 4 skip an unreadable batch and exit 0.

**What the run picks up.** The launch page pulls main, so the run gets the new writers: each clip,
speech line and stitch file is written beside its name and renamed. `check_ready.py` and
`decode.py --dry-run` give the same output before and after on a real encode. No paid path was run.

**Prose that could now go** (nothing deleted):

| Where | Text | Now held by |
|---|---|---|
| `.gent/rules.md`, `config.py` entry | "Build Gemini clients only with `config.gemini_client` (the spend cap wraps it)" | `own-client` |
| `.gent/rules.md`, `runpod_pod.py` entry | "(only place that asks; `tools/runpod_door_check.py` enforces it...)", the "only place that asks" half | the door check |
| `.gent/rules.md`, "Running Tests" | `uv run python -m pytest -v` | `tools/check.py` |

**Layer gaps left:** the tests still do not run by themselves (no CI, and only the three
standard-library checks are in `.manager.toml`); ruff runs only through `tools/check.py`.

## How to read the tables

**Layer now:** `runtime` = the code itself refuses (counts); `test` = a test catches a break, but
nothing runs it unasked (does not count yet); `prose` = written only; `none` = not even written.

**Proof / confidence:** `M#` = mutation caught by tests (high); `P` = planted violation nothing caught (high);
`R` = reproduced bug (high); `count` = scoped search (high); `read` = read in code without a
repro (medium). Scope for counts, unless said: tracked files, excluding `docs/` and `tests/`.

## Paid spend and stray pods

| ID | Rule (source) | Layer now | Guard | Violations | Proposed mechanism | Size |
|---|---|---|---|---|---|---|
| R1 | Tests make no real API calls (AGENTS) | prose | none; `tests/conftest.py` stubs ssh only | 0 network attempts in a full run. But `tools/capped_run.py:71` loads the env file at import, so its keys reach the test process (canary, proven) | conftest: delete key vars, block non-loopback sockets; move `load_env()` into `main()` | XS |
| R2 | `load_env()` only from `main()` (`config.py` docstring) | prose | none | 1: `tools/capped_run.py:71` | with R1 | XS |
| R3 | A relaunched run keeps its original cap (research 0048, "If it stops early") | prose | none; `capped_run` takes today's balance unless `--baseline` is passed | read | save the baseline under `--output-dir`, reuse it; `--baseline` overrides after a top-up | XS |
| R4 | `--output-dir` is the decode's output dir (key-files) | prose | a warning only, `tools/capped_run.py` `main()` | read; a wrong dir means its pods are never swept | error when the command is `decode.py` and the dirs differ | XS |
| R5 | A dry run has no side effects (`pipeline.py` `--dry-run` help) | prose | none | 2 (R): the safety net at `pipeline.py:135-150` has no dry-run check, so it terminates a live pod; without the key in its environment it deletes the state file and leaves the pod up | skip on dry run; terminate via `runpod_account`; drop the state file only on GONE | XS |
| R6 | A timeout is UNKNOWN, never GONE (ADR 0010) | runtime + test (M9) in `runpod_account` only | `runpod_account.lookup` | 1: `RunPodSession.reconnect` (`runpod_pod.py:885-894`) reads any error as "gone". `create_pod` then terminates the healthy kept pod and rents another (R): boot and model download paid twice, no double bill | use `lookup`; on UNKNOWN keep the pod and retry | S |
| R7 | `runpod_account` is the only asker (AGENTS) | prose | none (P) | 6: `runpod_pod.py` `get_pod` x3, `pipeline.py` `terminate_pod`, `tools/model_pilot/pod.py` pod list and balance | source-scan test banning SDK account calls elsewhere, allow-list for `create_pod` | S |
| R8 | Only `RunPodSession` creates pods (AGENTS) | prose | none (P) | 0 | same source-scan test as R7 | XS |
| R9 | Use `capped_run` for any long `decode.py` run (AGENTS, runbook) | prose | none; `decode.py` cannot tell | 1 script: `docs/research/0029-character-reference-continuity/trial/run_arm_i.sh`; `pipeline.py` always runs decode unsupervised (scope: tracked `*.sh`, `pipeline.py`) | `decode.py` refuses a RunPod render over N clips unless `capped_run` marked the environment, or `--unsupervised` | S |
| R10 | Paid work outside RunPod is bounded (`Cost first`, philosophy) | runtime for keyframe fal only (M15) | `--keyframe-fal-cap` | fal and Replicate video, `--speech`: no cap; `capped_run` reads the RunPod balance only | print the estimate and require `--max-usd` for per-call video strategies | S |
| R11 | A hard cap, under-shooting by a reserve; blind supervisor stops (`capped_run`) | runtime + test (M1, M3, M4) | `--cap required=True`, `SpendGuard` | 0 | keep; #1 makes the tests count | - |
| R12 | Sweep only this run's pods; the scope is always named (ADR 0010) | runtime + test (M2, M5) | `JournalScope`, argparse error | 0; `--sweep-account` is an explicit opt-out used by no script | keep | - |
| R13 | No rent while an abandoned pod is unconfirmed; claim before create; dead runs' pods settled first (ADR 0010) | runtime + test (M6, M7, M8) | `RunPodSession.create_pod` | 0 found | keep; see "Formal" | - |
| R14 | Every path that abandons a pod terminates it; owned ids are append-only (AGENTS) | runtime + test (M10, M11, M14) | `forget_pod`, exit handlers | 0 found | keep | - |
| R15 | A timed-out ComfyUI job is cancelled (AGENTS) | runtime + test (M12) | `submit_workflow` | 0 | keep | - |
| R16 | A kept pod has a deadline, else it is terminated (runbook) | runtime + test (M13) | `_cleanup_steps` | `--keep-pod` accepts any number of minutes (read) | cap the value | XS |
| R17 | `LOSSY_RUNPOD_SWEEP=1` only with no other run (runbook) | prose; off by default | none; the exit message suggests it | 0 scripts set it | stays prose; reword the printed hint to say "kills other runs' pods" | XS |
| R18 | One paid RunPod job on the account at a time (research 0048) | prose | `check_ready.py` "no other capped_run", inside the SW4 launch block only | not countable | stays; fails safe (runs stop early) | - |
| R19 | Machine checks pass before SW4 money (research 0048) | runtime inside the launch block | `check_ready.py` under `set -eu` | SW4 only; fingerprint and shot count are hard-coded to v7 | stays with that run | - |
| R20 | Confirm the cost before a paid scene (local, untracked `generate-scene` skill) | prose | none | cannot check | stays prose (judgment) | - |
| R21 | State full-film cost before adding a paid backend (philosophy) | prose | none | cannot check | stays prose | - |

## Secrets, public repo, data rules

| ID | Rule (source) | Layer now | Guard | Violations | Proposed mechanism | Size |
|---|---|---|---|---|---|---|
| R22 | No footage in committed files (AGENTS) | prose | none (P); `.gitignore` covers `media/`, `output/`, scene media | **3 files:** `contact_sheet_1.jpg`, `contact_sheet_2.jpg` in `docs/research/0025-video-model-refresh-nov-2026/`, `docs/research/0033-fidelity-yardstick-seinfeld/contact_sheet.jpg` (all 15 tracked images viewed; no tracked video or audio) | Will decides on removal (history keeps them); test that fails on any new tracked image or media file outside an allow-list | XS |
| R23 | No LAN addresses (AGENTS) | prose | none (P) | 0 private IPv4 (all tracked files but `uv.lock`) | source-scan test | XS |
| R24 | No new library titles (AGENTS) | prose | none | not checkable without a list of titles, which would publish them | stays prose | - |
| R25 | Never write or print a resolved key (AGENTS) | test (M17) for `--check` only | `tests/test_with_keys.py` | 0 key-shaped strings (all tracked files) | keep | - |
| R26 | `.env*.tpl` hold `op://` references only (AGENTS) | prose for `.env.tpl`; test for `.env.sw4.tpl` | `tests/test_sw4_env_template.py` | 0; a literal value in `.env.tpl` passes (P) | extend that test to `.env.tpl` | XS |
| R27 | In a job, no direct `op run` or `op-scope`; no `op inject` of a secret `.env` (AGENTS) | prose; `with_keys.py` is the helper | none | the local `generate` skill still says keys live in `.env` | stays; Will updates the skill | - |
| R28 | No manual tweaks (ADR 0011) | prose; a launch-time check for SW4 only, itself untested (M18 survived) | `check_ready.py` `HAND_MADE` | the read paths still exist: `manifest.load_speech_overrides`, `stitch.py` `scenes.json` | delete both reads, or require a flag naming the run as non-ADR | S |
| R29 | Outputs used as written; no post-hoc name strip (ADR 0011) | prose | none | cannot check | stays prose | - |
| R30 | A resume refuses a changed encode (runbook) | runtime + test (M16) | `PassProgress` + `encode_fingerprint` | 0 | keep | - |

## Code, tooling, docs

| ID | Rule (source) | Layer now | Guard | Violations | Proposed mechanism | Size |
|---|---|---|---|---|---|---|
| R31 | `pipeline.py` never imports encode/decode (AGENTS) | prose | none (P) | 0 | source-scan test | XS |
| R32 | Stages share files only (ADR-002, philosophy 3) | prose | none | 0 found; the lazy `import encode` calls are within the encode step | stays prose | - |
| R33 | `manifest.py` owns file names and schema (philosophy 4) | prose | none (P) | 13 lines with a hand-written `:04d` name and 4 hand-joined run-file paths (outside `tools/` and `manifest.py`); 27 more `:04d` lines in `tools/` | add the missing helpers (keyframes, chain frames), then a ratchet | S |
| R34 | Research scripts import `faces.py`, never each other (key-files) | prose | none | 17 imports between research scripts, in 7 notes | drop the "never each other" half, or leave: research code is throwaway | - |
| R35 | `AGENTS.md` under 8192 bytes (AGENTS) | prose | none (P) | 0 (6929 bytes) | one-line test | XS |
| R36 | Edit `.gent/rules.md`, `AGENTS.md` follows (AGENTS) | codebase | symlink | 0 | keep | - |
| R37 | Run tests with `uv run`, and linters, before handing back (AGENTS) | prose | none | 11 ruff findings (6 E402, 3 E501, 2 E731; ruff 0.0.280, whole repo). ruff is configured but not a dependency | #1 for tests; add ruff to the dev group and the gate | S |
| R38 | No new dependency without discussion; use `uv add` (AGENTS) | prose | none | `uv lock --check` passes | add it to the gate | XS |
| R39 | Generated content is ASCII (AGENTS) | prose | none (P) | 67 non-ASCII lines in 17 `.py` files (outside `docs/`) | say what "generated" means, or delete (ablate) | - |
| R40 | Docs front matter is valid (AGENTS, docs) | test | `tests/test_docs_lint.py` (proven: a bad `id` fails it) | 0 (160 files) | #1 | - |
| R41 | Agents need approval to edit design, ADR, ops, meta, philosophy (`docs/AGENTS.md`) | prose | none (P) | 9 commits since 1 Dec touch those folders, the trim included; unattended jobs cannot get approval. `docs/philosophy/` itself unchanged since June | Will: keep approval for `philosophy/` only | XS |
| R42 | Use the doc templates, `vision.md` included (`docs/AGENTS.md`) | prose | none | `docs/meta/templates/vision.md` does not exist | fix the line | XS |

Also inventoried and left as judgment or preference (prose, stays): prefer worktrees; cheapest
defaults; single-shot project, no backward compatibility; outputs are allowed to look bad.

## What the AGENTS.md trim weakened

**Lost: nothing.** Every old line is in `.gent/rules.md`, `design/key-files.md` or
`ops/running-the-pipeline.md`, apart from re-wraps and one removed source filename (compared
line by line against `6b53983^`).

**Weakened:** these moved out of the file every session loads. A session now sees them only if it
follows "read the entry before changing a module", which does not cover an agent that *runs* a
tool without changing it.

| Rule | Why it matters |
|---|---|
| `--keyframe-fal-cap` spend is invisible to `capped_run` | spend |
| `--sweep-account` kills every new pod; only if the account is not shared | pods |
| `capped_run` sweeps only journal-claimed pods, fails closed, exit and `--retries` meaning | spend, pods |
| Claim before create; no rent while a pod is unconfirmed | code still enforces it |
| Pod ssh key must have no passphrase | a failed launch, not spend |
| `speaker_score.py`, not the 35 lines; `score_window.py`, not `window_faces.py`; `cast_check.py` never an encode input; fidelity source must be the encoded file; PGS OCR before stage 2 | wrong results |

Smallest fix: one line under `tools/capped_run.py` naming the two spend traps (fal spend unseen;
`--sweep-account`). R9 and R3 are the real fix.

## Layer gaps

- **Static analysis.** No CI, no Manager check, no hooks, no type checker. Two gates are declared
  and nothing runs them: `[tool.ruff]` and `[tool.spec-check.check-coverage]` in `pyproject.toml`
  (coverage passes today when run by hand).
- **Verification.** No `verify-*` skill. Jobs bring back test output only. The `--dry-run` paths
  (LTX graphs and clip counts with no pod) are the obvious base for one. `docs/ops/quality.md` is
  an empty template.
- **Formal.** One candidate: the pod ownership lifecycle (claims, late-create windows, kept
  pods, relaunch, reconnect). It has concurrency and crash recovery, and has shipped bugs
  (research 0026, 0047). Cheapest form: a bounded check over the existing fake fleet that fails
  each API call in turn and asserts "one live pod per run, none after exit, no healthy pod
  dropped".
- **Human review.** Sceptical reviews keep finding pod and spend gaps (0026 and its follow-ups;
  0047 G1-G6). R3 and R6 are the same kind: a restart forgets a limit, and an unknown answer is
  treated as a known one.
- **Local skills.** `.gent/skills/` is gitignored, so job worktrees and tests never see it. The
  `generate` skill there predates current rules (system venv, plaintext keys, old default
  models) and does not mention `capped_run` or any cap. Worth updating by hand.
- **Copied patterns.** `sys.path.insert` with `# noqa: E402` recurs across `tools/` and research
  scripts: hand to `/copied-patterns-audit`.

## For Will (philosophy is yours; nothing changed)

- Principle 1 says no upscaling or post-hoc smoothing. `--stitch --scale` (Lanczos) and the
  face-swap post-pass in the SW4 launch do that.
- The vision says about 480p; the SW4 run renders at 1280x704.

## Order of work

1. #1 first: it turns every `test` row into a counted guard at once.
2. #2 next: the gate then runs with no keys and no network by construction.
3. #3 and #4 before the next paid run (R3, R5, R6 can cost money on it).
4. #5, then R10.
5. The source-scan tests (R23, R26, R31, R35), one small commit.
6. R33, R28, and the formal check, when next working in those files.

Do not change code a running encode or render imports until it ends.

## Top 5, ready to become tasks

**1. XS: Declare lossy's test gate** (R37, R40, every `test` row). Add `.manager.toml` with a
`check` of `uv run python -m pytest -q` (ruff and `uv lock --check` can follow). Done when a
job's review shows a daemon-run `check:` result and a planted M6 break blocks the land.

**2. XS: Tests get no keys and no network** (R1, R2). Autouse fixture in `tests/conftest.py`
that deletes the `.env.tpl` names and refuses non-loopback sockets; move `config.load_env()` in
`tools/capped_run.py` into `main()`. Done when a planted env-file key never reaches a test.

**3. XS: `capped_run` keeps its baseline across relaunches** (R3). Write it beside the journal in
`--output-dir` on first start, reuse it, print which it used; `--baseline` overrides (needed
after a top-up). Done when a relaunch test shows the cap still counting from the first start.

**4. S: One door to the RunPod account** (R5, R6, R7, R8). **Done 24 Dec.** `pipeline.py` safety net: nothing on
dry run, terminate through `runpod_account`, keep the state file unless GONE. `reconnect`: use
`lookup`, keep the pod on UNKNOWN. Add the source-scan test. The dry-run fix alone is XS. Done
when the three `R` tests in `plant_violations.py` fail and the planted `get_pods` call is
caught.

**5. S: `decode.py` needs a supervisor for long RunPod renders** (R9). **Done 24 Dec.** Refuse over N clips unless
`capped_run` set its marker or `--unsupervised` is given; dry runs exempt. Done when
`pipeline.py` on a long film stops before renting.

## Proof

`plant_violations.py` (this folder) rebuilds it on a `git archive` copy with the network
blocked; its header has the commands. Run of 22 Dec 2026:

| Run | Result |
|---|---|
| Full suite, offline, probe for outbound calls | 1466 passed, 1 skipped, 5 xfailed; 0 attempts; env-file canary reached `os.environ` |
| `M1`-`M18`: one break per claimed guard | 17 caught. `M3` (stop line at 100x the cap) is caught only as a hang, so a gate needs a time limit. `M18` survived: nothing tests `check_ready.py`'s hand-made file list |
| `R`: three reproductions | all three bugs present |
| `P`: ten rules broken at once, full suite | green, 1466 passed: none of R7, R8, R22, R23, R26, R31, R33, R35, R39, R41 has a guard |

## Not checked

- Looked for and not found: `.manager.toml`, `.github/` workflows, `.githooks/`, tracked video or
  audio files, key-shaped strings, private IPv4 addresses, `docs/meta/templates/vision.md`.
- Nothing was run against real RunPod or any paid API.
- `M#` proves that some test fails for that one break, not that every way of breaking the rule
  is covered.
- ADRs 001-009 were searched for must/never lines, not read in full; they added no rule beyond
  R32.
- Past agent transcripts were not mined for corrections; the review class above comes from the
  research notes.
- Prose rules were not ablated (that needs paid model runs).
