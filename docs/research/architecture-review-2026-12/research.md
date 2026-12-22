---
id: architecture-review-2026-12
type: research
purpose: "Architecture review of the encode and decode pipeline, 22 Dec 2026: five ranked places where one rule is spread over several files, with the bugs each has caused, a first slice, and whether it is safe before the Star Wars IV full run."
scope: ["research", "architecture", "encode", "decode", "cost-safety", "resume"]
non_goals: ["code changes", "judging model or prompt quality", "launching or changing the SW4 run"]
tags: ["research", "architecture", "encode", "decode", "ledger", "resume", "star-wars"]
related:
  - "design/architecture.md"
  - "design/adr/002-stateless-cli-pipeline.md"
  - "design/adr/0010-pod-ownership-journal.md"
  - "design/adr/0011-no-manual-tweaks.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0055-encode-changes-pre-reencode-review/README.md"
---

# Architecture review: encode and decode pipeline (22 Dec 2026)

Report only. $0: no paid call, pod or secret; no code changed; the `sw4_v10` encode and its files
were not opened. Line numbers are at `af14aed`.

## Answer

The decode side is in better shape than the encode side. Pod ownership, the RunPod cap and decode
resume each have one home already. The encode side grew by about 2,500 lines in four days
(17-20 Dec) and its steps do not record what they were made from, what must run first, or what
they spent.

**Check this on `sw4_v10` now.** Stage 4 puts each person's scene costume in its prompt, read from
`costumes.json`. The documented order, and the v10 runbook, run `costumes` *after* stage 4. The
file is then missing, and stage 4 carries on without costumes and without a warning. The measured
runs (`sw4_v5` on) started from a copy that already had the file, so v10 is not running what was
measured. The effect on speaker accuracy is unknown. See [candidate 1](#1-encode-steps-do-not-know-their-inputs).

| # | Candidate | Strength | First slice | When |
|---|---|---|---|---|
| 1 | Encode steps do not know their inputs | Strong | S | After v10's encode ends; safe before the render |
| 2 | Model calls and their spend have no single gate | Strong | XS | After v10's encode ends; safe before the render |
| 3 | One film's settings live in a runbook, a checker and shell flags | Worth exploring | S | Wait until after the full run |
| 4 | The dry run rebuilds the strategy by hand | Worth exploring | S | Wait until after the full run |
| 5 | Reading an encode dir is copied, with an old filename | Worth exploring | XS | After v10's encode ends; safe before the render |

"After v10's encode ends" matters because each step is a new process that loads the checkout's
code (`run_encode.py:172-173`). A change landing mid-chain changes the later steps. "Safe before
the render" means that `decode.py`, `stitch.py`, `strategies_video.py` and `capped_run.py` do not
import the files the slice touches.

**Do first: candidate 1.** It is the only one that can silently put wrong content in the film.

## How this was checked

- The task's list of most-changed files is right: commits in 14 days are `encode.py` 16,
  `decode.py` 12, `encode_stages.py` 11, `speaker_voices.py` 8, `strategies_video.py` 5.
- **[observed]** = run here, with fake model clients in temp dirs (probes P1-P11, [below](#probes)).
  **[source]** = read in code or git. **[inferred]** = reasoned from those.
- Sizes: XS under 30 changed lines, S under 150, M under 500, tests not counted. **[inferred]**

## 1. Encode steps do not know their inputs

**Problem.** Each encode step reads files that earlier steps wrote. No step records which version it
read, and the needed order exists only in prose. Every step has its own answer to "can I reuse
this?", and most answers are incomplete.

| Saved file | Reused when | Misses |
|---|---|---|
| `cast_pass.json` | model, prompt, frame count and registry match (`encode.py:1920-1945`) | nothing found |
| `identity_pass.json` | the character's **name** is in it (`encode_stages.py:383`, `:431`) | cast, frames, prompt, model |
| `costume_pass.json` | the scene-cutting **method** is the same (`encode_stages.py:578-585`, `:713`) | cast, registry, design flags, prompt, model |
| `voice_traits.json` | model and padding match (`speaker_voices.py:542`) | the dialog lines it is numbered by |
| decode and speech progress | shot times and the dialog **count** match (`manifest.py:343-361`) | prompts, dialog text, cast, voice map |

What goes wrong:

- Re-run `cast`, then `identity`: 0 calls, and the old face block, read from the old shots, is
  written over the new registry. **[observed, P1]**
- Re-run `costumes` after a recast: 0 calls, the new cast gets no costume lines, and an empty
  `costumes.json` is saved **before** the check that rejects it (`encode_stages.py:727-729`).
  **[observed, P2]**
- Cast a new voice map and re-run speech: finished lines keep the old voice, exit 0
  (`decode.py:711`). **[observed, P10]** The launch page handles this with a manual checklist line.
- Stage 4 before `costumes`: the costume clause is dropped silently (`encode.py:2054`,
  `speaker_voices.py:142-145`). **[observed, P11]** The order was written on 17 Dec (`7ccf3dd`), the
  dependency was added on 19 Dec (`02d1f58`), and the order was never changed (ADR 0011 line 46,
  `architecture.md:74`, 0052 `README.md:280-282`). `costumes` does not need stage 4's output.
  **[source]**

**Bugs and repeated edits.** The same fault was fixed one file at a time, four times in four days:

- `1dffb7a` (17 Dec): costume log started over when its scene method changed.
- `d0a7102` (19 Dec): `voices` kept stage 4's old picks after a stage 4 re-run.
- `53aeef4` (19 Dec): `split-dialog` has to know, delete or renumber four other steps' files.
- `bd629e5` (20 Dec): stale `cast` log and stale `characters.pre_cast.json`.

Research 0055 then said re-running stage 3 "is now safe". That holds up to `cast`. It does not hold
if `identity` or `costumes` has already run in that dir.

**Deeper shape.** One small module owns "this result was made from these inputs". A step gives its
inputs; the module says reuse, redo or missing input. `keyframes.DiskCache` (`keyframes.py:336-363`)
already works this way for keyframes, and has needed no such fix.

**First slice (S).** Save a per-entry key in `identity_pass.json` and `costume_pass.json`, and redo
only entries whose key differs. Two traps:

- Do not key `identity` on the description. It rewrites that field itself, so every re-run would
  look stale. Key on the frames chosen by `identity_shots`, the prompt and the model.
- A finished log with no key (v7, v10) must be kept and reported, not thrown away. Starting over
  would pay for it again.

Separately, moving `costumes` ahead of `stage4` in the docs is a one-line fix in each place, but it
changes output. Treat it as a behaviour change and re-score the speakers.

**Proof of no change.** On a copy of a finished encode dir, with a client that raises if called, run
`identity` and `costumes`. They must make 0 calls and leave `characters.json` and `costumes.json`
byte-identical. Then turn P1 and P2 into tests that fail today.

**Before the full run?** Yes, once v10's encode has ended. The decoder does not import
`encode_stages.py`. Changing `encode_fingerprint` is a later slice and must wait until **after** the
run: it would make the launch dir's pinned value (`check_ready.py`, `FINGERPRINT`) and any
progress file fail their checks.

## 2. Model calls and their spend have no single gate

**Problem.** Every Gemini caller must know how to build a client, retry, handle a refusal and count
cost. The spend cap is not in the product. It is a script in a research folder that swaps a function
at run time.

- **Two ways to get a client.** `encode.py:629-640` builds its own on the AI Studio backend;
  everything else uses `config.gemini_client`. The cap patches only the second
  (`run_encode.py:170`). With `LOSSY_GEMINI_BACKEND=aistudio` set, stages 2-4 and `cast` are
  **not capped**, while `identity`, `costumes`, `style` and `voices` are. **[observed, P4]** SW4 is not
  exposed: the script defaults to Vertex, where both paths are capped.
- **The cap can be passed by parallel calls.** `reserve` checks the total but books nothing
  (`run_encode.py:62-65`), so N workers can all pass on the same dollars. Six $0.04 calls pass at
  $0.95 of $1.00. **[observed, P5]** The overshoot is at most one estimate per extra worker.
- **Three failure policies.** `cast` retries and splits refusals (`encode.py:1875-1910`);
  `encode_stages._ask` retries and raises `Refused` (`:50-76`); stages 3 and 4 do neither
  (`encode.py:1269`, `:1462`, `:1566`, `:2077`). Stage 4 saves only at the end (`:2114`), so one
  error loses every paid batch. **[source]**
- **Cost records are partial.** `encode_costs.json` covers stage 2 only, leaves out the temporal
  segment calls (`encode.py:762`), and is overwritten on resume: 3 shots, then 1. **[observed, P7]**
  Its prices are fixed at $0.075 / $0.30 per M tokens (`encode.py:31-32`), while the ledger uses
  $0.25 / $1.50 for the model SW4 runs (`run_encode.py:32`). **[source]**

**Bugs and repeated edits.** The ledger class was written three times in five days, for research 0045
(`ea53549`), 0049 (`3a22813`) and 0050 (`7ccf3dd`). The first two price at the flex rate, the third
at standard. Audio pricing (`02d1f58`) reached only the third. Before retry and refusal handling was
added, `cast` threw away paid batches (`3a7f11f`), and research 0045 met 97 refusals film-wide.

**Deeper shape.** One "ask the model" module: request in, parsed answer or `Refused` out, with
retry, booking and the cap inside. Callers keep their prompts and parsing.

**First slice (XS).** Make `encode._gemini_client` always return
`config.gemini_client(GEMINI_TIMEOUT_MS)`. This deletes the second path, so the cap reaches every
encode call. Callers that pass a key by hand (`tools/regen_identity.py:111`, `tools/rd_curve.py:368`)
must still find it in the environment. Next slices, each on its own: book on reserve; move the ledger
out of `docs/research/`; give stage 4 a saved log.

**Proof of no change.** Capture the arguments given to `genai.Client` before and after, on both
backends: they must match, including the 180 s timeout. `tests/test_gemini_backend.py` covers the
backends. Turn P4 into a test that every encode subcommand's client is the capped one.

**Before the full run?** The slice, yes, after v10's encode ends: rendering makes no Gemini call. Do
not move or rework the ledger while v10 is booking to it.

## 3. One film's settings live in a runbook, a checker and shell flags

**Problem.** Nothing in a run dir says how that film is encoded or launched. A person or an agent
keeps these in step by hand:

- the encode chain and its per-film flags, such as `--candidate-pad 2`, which must be typed on two
  commands (0052 `README.md:265-284`);
- the launch block: run dir, strategy, costume file, total shots, progress filename
  (0048 `README.md:101-117`);
- the checker's own copy of the film: `FINGERPRINT`, `SHOTS, CLIPS`, and a second copy of the decode
  command (`check_ready.py`);
- `decode.py`, which loads `speakers.json`, `voice_map.json` and the style line by itself but
  ignores the encode's `costumes.json` unless a flag names it (`decode.py:834`, `:1162`).

`pipeline.py` should be the one place that knows the order, and AGENTS.md calls it the full
pipeline. It stops at stage 3, skips even that unless the strategy is VACE (`pipeline.py:14`,
`:95-96`), and has not changed in 14 days. It also looks for decode progress under a name decode
never writes (`:177` turns `-` into `_`), so decode cost is always missing from `costs.json`.
**[observed, P6]** Its pod clean-up calls RunPod directly (`:145`), outside the account module that
ADR 0010 made the single place for it. **[source]**

**Bugs and repeated edits.** `check_ready.py` changed in 8 commits and the launch page in 12, all
within 14 days. The page pointed at v3 when v7 was current (0052 `README.md:42`), and will need the
same edit for v10 (0055). v7 was ready to launch with no voice map, which would have given all 1,298
lines one voice, and the checker only warned (0052 `README.md:44`, `:145`; fixed in `b6ed7d7`).

**Deeper shape.** One settings file per run dir, holding only choices ADR 0011 allows (TMDB id,
strategy, flags, expected counts). The checker, the launcher and the encode chain read it. Stages
stay separate commands, so ADR 002 holds. Values such as the fingerprint are written by a command,
not typed.

**First slice (S).** Move `FINGERPRINT`, `SHOTS`, `CLIPS` and the decode arguments out of
`check_ready.py` into a JSON file beside it, and have the script print the matching launch command.
Nothing in `decode.py` changes. Full version: M. Also decide whether `pipeline.py` is still used. If
not, delete it instead of teaching it the new order.

**Proof of no change.** The checker's output on one run dir is identical before and after, and the
printed command equals the launch page's, argument by argument. `tests/test_sw4_check_ready.py` stays
green.

**Before the full run?** Wait. The launch path has been rehearsed as it is, and rewriting it now
buys risk and no quality. For v10, edit the page and the pinned values by hand once more.

## 4. The dry run rebuilds the strategy by hand

**Problem.** A real run builds the keyframe strategy through its constructor. The dry run skips the
constructor with `object.__new__` and sets private fields itself (`decode.py:983`, `:1087-1093`),
helped by a second set of defaults that exist only for that (`strategies_video.py:1952-1963`). So
each keyframe option is written in about five places: the CLI flag, `_create_keyframe_strategy`
(`decode.py:1148-1157`), the dry run, the constructor and the class defaults.

The constructor's checks never run in a dry run. `--keyframe-end-frame 0.5 --keyframe-anchor-end 0.5`
gives "Dry run OK", exit 0, while the real strategy refuses the pair (`strategies_video.py:1985-1986`).
**[observed, P8]** The refusal comes before any pod starts, so the cost is a failed launch, not money.

**Bugs and repeated edits.** Six commits from 15 Nov to 9 Dec each added or changed an option across
these places: `bfe6181`, `cd82411`, `ea14e48`, `7936c8f`, `863dead`, `5e62842`. The copy had drifted
by 9 Dec: the dry run built no clip graphs and ignored `--ltx-one-stage`, in the free check meant to
protect the paid run (research 0046 F6, fixed in `808aee4`).

**Deeper shape.** The options are one checked value, made once from the CLI. The real run and the dry
run both take it.

**First slice (S).** A frozen `KeyframeOptions` dataclass that holds the seven settings and the
existing checks. The constructor, `_create_keyframe_strategy` and `dry_run_keyframes` use it, and the
matching class defaults go. Leave the other strategies alone.

**Proof of no change.** For the launch flags and for each option alone, dump every clip graph the dry
run builds, before and after: identical JSON. Add one test for the conflicting pair, which is the
only intended change.

**Before the full run?** Wait. It edits the constructor the 60-hour render uses. The launch command
sets only `--keyframe-generator pod`, so this drift cannot affect it.

## 5. Reading an encode dir is copied, with an old filename

**Problem.** `manifest.py` calls itself the single source of truth for files on disk, but the encode
steps added since 6 Dec name their own files and write their own readers.

- Stage 1 has written `shot_index.json` since `28cfa24` (11 Jun). Three readers still open
  `manifest.json`: `encode.py:1796`, `encode_stages.py:95`, `tools/cast_check.py:261`. On a fresh
  encode the first two find nothing and guess keyframe names from the shot number, and `cast_check`
  crashes. **[observed, P9]** SW4 hides this because its dir still has the old file, and the v10
  runbook copies it in by hand (0052 `README.md:262`).
- "Which characters are in this shot" is written three times: `decode.py:141`, `encode.py:1973`,
  `encode_stages.py:107`. **[source]**
- `speaker_voices.py` uses private functions of `encode.py` and `encode_stages.py` (`:516-517`, `:552`,
  `:580-581`), and `encode_stages.py` imports back from `encode.py` (`:132`, `:370`, `:642`, `:748`).
  **[source]**

**Bugs and repeated edits.** The old filename came in with `cast` (`0804311`, 6 Dec), was copied into
the encode stages (`7ccf3dd`, 17 Dec), and again into `cast_check` (`9d46d9d`, 22 Dec). The tests use
the old name too (`tests/test_cast_pass.py:63`, `tests/test_cast_check.py:27`), so they pass. No wrong
output is known: for a normal encode the guessed names equal the real ones.

**Deeper shape.** `manifest.py` gains the readers the steps share: shot keyframes, shot cast and
paths for the encode step files.

**First slice (XS).** One `manifest.load_shot_index(dir)` that reads `shot_index.json`, else the old
name. The three readers call it.

**Proof of no change.** On an SW4-shaped dir (old name only), the keyframe list for every shot is
identical before and after. On a fresh dir, P9 returns the shots and `cast_check` starts.

**Before the full run?** Yes, after v10's encode ends. If `manifest.py` is edited, only add the
function: the decoder does import that file.

## Looked at, nothing worth doing now

- **RunPod cap, pod journal, account queries.** `capped_run.py`, `pod_journal.py` and
  `runpod_account.py` already have clear owners (ADR 0010, 28 Nov addendum). They are long because
  the failures are real.
- **Decode resume.** `pass_progress.py` (`99863c6`, 13 Dec) gave it one home. The A/B runner and the
  pipelined audio still write their own files (`decode.py:356`, `:451`). SW4 uses neither.
- **One cap for all providers.** RunPod is measured from a balance, fal and Gemini from estimates.
  One abstraction would hide that difference. Speech has no cap, but the line count bounds it at
  about $2.66 for SW4.
- **`strategies_video.py` size.** 2,428 lines, but the last 14 days removed more than they added.
  Splitting it by backend would move code without hiding anything.
- **`speaker_sight.py`.** 549 lines, off by default, failed its gate. Deleting it after SW4 ships is a
  product choice, not a design problem.

## Probes

One throwaway script, run from the repo root. It is not committed, because this task allows no code.
It is in the job's `evidence/probe.py`, with its output in `probe.txt`.

| | Set-up | Result |
|---|---|---|
| P1 | `identity`; move the character from shots 0-3 to 4-7; `identity` again | Calls 2, then 0. Block still from shots 0-3, over the new description |
| P2 | `costumes`; give every shot to another person; `costumes` again | Calls 1, then 0. `ValueError`, with an empty `costumes.json` already saved |
| P3 | Change a prompt, a dialog line and the cast | `encode_fingerprint` unchanged |
| P4 | Patch the client as `run_encode.py` does, on each backend | AI Studio: `encode.py` gets a plain `Client`. Vertex: capped |
| P5 | Ledger at $0.95 of $1.00; six `reserve(0.04)` before any booking | All pass |
| P6 | Decode progress of $12.50 for `runpod-wan`; `pipeline.aggregate_costs` | Total $0.00, no decode stage |
| P7 | Stage 2 describes 3 shots, then resumes for 1 | `encode_costs.json` lists 3, then 1 |
| P8 | Dry run with an end frame and an end anchor | Exit 0, "Dry run OK". The constructor raises `ValueError` |
| P9 | A dir with `shot_index.json` only | `_scenes_by_index` returns `{}`; `cast_check` raises `FileNotFoundError` |
| P10 | Speech with voice map "Old", then "New" | Only "Old" is ever used, exit 0 |
| P11 | Stage 4's candidate text without, then with, `costumes.json` | "wears a red coat" appears only in the second |

## Limits

- Whether v10 has already passed stage 4 was not checked, since its files were off limits.
- No past run is known to hold P1 or P2 damage. Only the code path is proven.
- The size of the stage 4 costume effect was not measured. That needs a paid re-run of stage 4,
  scored with `tools/speaker_score.py`.
