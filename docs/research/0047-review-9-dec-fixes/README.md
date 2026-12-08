---
id: 0047-review-9-dec-fixes
type: note
purpose: "Sceptical review of the 9 Dec 2026 fixes for research 0046's F2-F5 and F8 against the Star Wars IV full run's real paths (budgie vs Mac, resume after a crash, the exit codes capped_run reads). Mocks and local read-only measurement, $0."
scope: ["research", "review", "full-run", "decode", "encode", "capped-run"]
tags: ["research", "review", "star-wars", "full-run", "cast", "retries", "exit-codes"]
related:
  - "research/0046-review-1-8-dec-landings/research.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0030-sw4-full-run-preflight/research.md"
---

# Do the 9 Dec fixes hold on the full run's paths? (9 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

## Answer

**Each fix does what its own finding asked. F2, F3 and F8 hold on every path the run takes. F4
and F5 each work alone, but they interact badly in one case, and the new exit 7 has two loose
ends.** Six gaps, all tested with strict-xfail tests in
[`tests/test_review_0047.py`](../../../tests/test_review_0047.py) and filed as three headless,
$0 tasks under goal `b33ea4e0`. Only G1 is worth fixing before the run starts. The rest are
cheap clean-ups or edge cases.

Premise check: the five commits are on main as the task says (`6d62029`, `3a7f11f`, `d4a955a`,
`7f93fa3`, `0902f19`), and the 0046 tests for F2-F5 now pass without their xfail markers. The
task's "2069 shots" is 2,070 (indices 0-2069, measured below). Nothing here was already fixed.

## Ranked findings

| # | Finding | Fix under review | Severity | Evidence | Task |
|---|---|---|---|---|---|
| G1 | 8 always-failing shots in a row wall off the rest of the film | F4 x F5 | **High** if it happens; trigger unmeasured | test; source | `79246faa` |
| G2 | A decode that crashes after 1-4 new shots looks like "no progress" to capped_run | F5 | Low | test; source | `08bbbbc3` (fixed: per-shot save) |
| G3 | Exit 7 with a pod still up is reported as 7, not 5 | F5 | Low-medium (billing) | test; source | `32e0212d` (fixed: 7 upgrades to 5) |
| G4 | capped_run's progress check can't see the keyframe phase | F5 | Low | test; source | `08bbbbc3` (fixed: keyframes count) |
| G5 | Audio and speech passes that stop early still exit 0 | F4 | Low (only if ambience runs) | test; source | `32e0212d` (fixed: DecodeOutcome exit code) |
| G6 | Exit 7 never gives a transient failure a second try | F5 | Low-medium | test; source | `79246faa` |

### G1. A cluster of exhausted shots stops every resume at the same place

`run_decode` stops after `MAX_CONSECUTIVE_FAILURES` (8) shots in a row fail both attempts
(`decode.py:313-316`) and exits 1 (`DecodeOutcome.exit_code`, `decode.py:181-187`). capped_run
relaunches. The loop walks shots in index order and skips only `completed`
(`decode.py:261`), and every shot before the cluster is done. So the relaunch retries the
same 8 shots first, fails them again, stops again, and never reaches the shots after them. No
new shot is completed, so capped_run's new stall counter (`tools/capped_run.py:505-510`) ends
the run with exit 4 after `--retries + 1` attempts. The rest of the film waits for a human.

What fails a shot both times is a shot-level problem: a clip that wedges two pods
(`CLIP_WEDGE_STRIKES = 2`, `strategies_video.py:454`, "the clip is the problem, not the host"),
or a graph that always errors. A dead pod does *not* cause this: `_reprovision_if_pod_gone`
swaps the pod in-process (`strategies_video.py:937-968`). How often 8 bad shots sit together
in SW4 is **not measured** (no full run has been done). Shots in one scene share length and
content, so clustering is plausible. **[inferred]**

Cost if it happens: each relaunch re-grinds the 8 shots. A shot that times out on every try
costs up to 2 decode attempts x 3 clip attempts x 300 s plus 20-40 s waits, about 32 min, so
up to about 4 h of pod time per relaunch and about 30 h over 7 attempts. Fast-failing shots
cost minutes. **[inferred, from the constants]**

Before F4/F5 the same cluster hit `errors > 20` after 21 shots and the old capped_run gave
up after 7 attempts anyway, so this is not new breakage. But F5's promise ("a healthy run that
keeps losing its process is never cut off") does not hold for it.

Test: `test_a_cluster_of_always_failing_shots_does_not_wall_off_the_rest_of_the_film`. A
relaunch leaves shots 11-19 untried. **[observed]**

**Fixed (task `79246faa`, with G6):** a decode pass now tries shots never failed before
ahead of shots already in `progress["failed"]`, so a relaunch reaches 11-19 first. Once every
shot has been tried, a stop on 8 in a row is exit 7, not exit 1, so capped_run does not
relaunch to re-grind the cluster. The test passes without its marker.

### G2. A crashed attempt's shots are not in the progress file

`run_decode` saves progress only when `generated % 5 == 0` (`decode.py:310-311`) and at the
normal end (`decode.py:322`). There is no `try/finally`. An exception from the loop (out of
funds propagates on purpose, `strategies_video.py:950-952`; setup retries exhausted;
`UnsafeToAllocateError`) loses up to 4 completed shots from the file. The clips are on disk and
the next attempt adopts them, so nothing is redone. But capped_run reads the file
(`done_shots`, `tools/capped_run.py:325-330`) to decide whether the attempt made progress, and
counts it as stalled. It only bites when attempts keep crashing within 4 shots. **[observed in
test, source]**

Test: `test_a_decode_that_raises_still_records_the_shots_it_finished`. 3 shots done, the file
says 0.

**Fixed:** `run_decode` now saves the progress file after every shot, so a raise loses none.

### G3. Exit 7 hides a pod that is still billing

capped_run's `finally` changes rc to 5 ("pod not confirmed terminated") only when rc is 0
(`tools/capped_run.py:528-529`). F5 added rc 7 (`RC_EXHAUSTED`, `tools/capped_run.py:499-504`),
which reads as "finished with gaps". If the sweep can't confirm a pod gone, the run still ends
on 7. A forgotten pod has cost $3.40 before. Rare, since decode's normal end runs
`mark_clean_exit()` first. **[observed in test]**

Test: `test_exit_7_with_a_pod_left_up_reports_the_pod` returns 7.

### G4. The keyframe phase is invisible to the progress check

With `--strategy runpod-ltx25-keyframe`, `prepare()` draws about 800 klein frames (~2.2 GPU-h,
0030/0046 F6) before the first shot. Three failed images in a row raise `KeyframePodLost`
(`keyframes.py:619-624`), which ends decode with exit 1 "so a restart redraws them on a new pod".
The frames drawn so far are cached in `<run>/keyframes/kf_NNNN.png`, but `--progress` counts
completed shots only. So 7 pod losses during that phase give exit 4. That is the same as before
F5, but F5 means to stop exactly this. Unlikely in ~2 h. **[observed in test]**

Test: `test_attempts_that_add_keyframes_count_as_progress`. 8 attempts each add 100 frames;
rc 4.

**Fixed:** capped_run's progress check is `work_done` = completed shots + `kf_*.png` in the
`keyframes/` dir beside `--progress`.

### G5. Audio and speech stop early but exit 0

F4 gave `run_audio` and `run_speech` the same 8-in-a-row stop (`decode.py:601`, `:740`),
but neither returns an outcome. `main()` ignores them (`decode.py:890`, `:899`), so the process
exits 0. Under capped_run (0030's step 2, ambience) a pass that stopped at shot 300 reads as
finished and is never resumed. This was already true of the old `errors > 20` stop. Low,
because the run may use LTX native audio instead of the ambience pass. **[observed in test]**

Test: `test_an_audio_pass_that_stops_early_exits_nonzero`. `main()` returns normally.

### G6. Exit 7 ends supervision after a single pass

A shot is "exhausted" after two attempts 10 s apart (`decode.py:288-301`). Anything that lasts
longer than that is counted as permanent. Examples are a short outage, or a pod lost during the
last fewer-than-8 shots of a range. If fewer than 8 fail in a row, the pass ends with exit 7
and capped_run stops (`tools/capped_run.py:499-504`). Before F5 those shots were retried on
relaunch. Now they wait for someone to re-run decode by hand. The cost is one boot. It doesn't
lose work, and the docs say "re-run to try them again". But the run is meant to finish
overnight unattended. **[observed in test]**

Test: `test_transient_failures_get_one_more_try_before_exit_7`. Shots 17-19 recover on their
third try, but the pass ends `[17, 18, 19]` incomplete with exit 7.

**Fixed (task `79246faa`, with G1):** after the rest of the pass, every failed shot gets one
more try before the pass reports exit 7, so a shot can now take three `generate` calls per pass
(up to about 48 min of pod time for one that times out every time). The test passes without
its marker.

## Per fix: what holds

### F2 (`6d62029`): holds

- **budgie:** the run dir has no `keyframes/` (0046, observed there). `run_cast` exits 1 before
  any Gemini call (`encode.py:1701-1707`). 0046's test for this now passes. **[observed in
  test]** After a keyframe-strategy decode, `<run>/keyframes/` exists but holds only
  `kf_NNNN.png`. `shot_keyframes`' fallback matches `{i+1:04d}-` only (`encode.py:1591-1592`),
  so every shot still has no frames and the >50% rule still refuses. **[source]** Side note:
  the encoder's frames and the decoder's keyframe cache share one dir name
  (`manifest.keyframes_dir`). The file names keep them apart.
- **Mac:** measured with [`measure_paths.py`](measure_paths.py) on `output/star_wars_iv_v2`.
  **0 of 2,070 shots have no frames.** 1,876 get 4 frames and 194 get 2. 58 shots are missing
  from `manifest.json` (2,012 entries) and are read through the on-disk fallback, e.g. 112 and
  290. **[observed]**
- What F2 does not cover is F7: copying a Mac-built `characters.json` to budgie. That task is
  still open (`ff74644b`) and isn't re-raised here.

### F3 (`3a7f11f`): holds

- Saved after every batch with `write_json_atomic` (`encode.py:1731`). A crash mid-write
  can't corrupt it. **[source]**
- A rerun after a crash resumes only a log marked `complete: false` with the same model and
  frame count (`encode.py:1761-1777`). With `--out` = the source dir (budgie's default),
  `characters.json` is only written at the end (`encode.py:1736`), so a crash leaves the
  source untouched and the resume reads the same registry. **[source]**
- Looked for, not a finding: shots the model skipped (`unanswered`) count as done and are not
  re-asked on resume (`encode.py:1714`). They keep their stage-3 cast, the same as a single
  run does. 0045's recorded run had none (`cast_run1.json`: `unanswered: []`). The resume does
  not check that `characters.json` is unchanged since the first attempt. Answers are stored as
  names, not P-ids, so a swapped registry gets names it may not list, and `apply_cast` skips
  those. Low; not filed.

### F4 (`d4a955a`): holds for video, with G1 and G5

The counter counts only shots that fail both attempts, and only in a row (`decode.py:307`). A
dead pod is replaced in-process before the counter matters. Interactions: G1 (with F5) and G5.

### F5 (`7f93fa3`): holds for the paths it names, with G1-G4 and G6

- Exit 7 is used only by `DecodeOutcome` (grep: no other `exit(7)` in the repo). Uncaught
  exceptions and `sys.exit("...")` give 1, which is still relaunched. `uv run` passes the child's
  code through. 0030's command calls `decode.py` directly, not `pipeline.py`. **[source]**
- The strategy name doesn't change with `--ltx-one-stage`, so 0030's `--progress
  $RUN/decode_progress_runpod-ltx25-keyframe.json` points at the file decode writes
  (`manifest.py:72-73`, `strategies_video.py:1945`). **[source]**
- `done_shots` never raises, so `progress_now`'s `-1` branch (`tools/capped_run.py:468-473`) is
  dead code. A wrong `--progress` path reads as 0 forever, and capped_run quietly goes back to
  the old "7 attempts" budget. Not filed; check the path by hand. **[source]**
- 0030's runbook lists exit codes 0/3/4/5 and not 7. This is folded into task `32e0212d`.

### F8 (`0902f19`): holds

- Measured on the Mac encode: every shot 0-2069 resolves to frames named `{i+1:04d}-`. **[observed]**
- 0045's note that the `shots` list is out of order is true of the raw file: 1,924 of 2,070
  positions hold a different index. It does not matter, because `manifest.load_shots` sorts by
  index (`manifest.py:270`). So both `run_cast`'s 52 batches of 40 and every
  `--start-index/--limit` window tried (1284/38, 97/10, 330/10, 440/20) are runs of consecutive
  indices. **[observed]**
- Not re-done: 0045's pixel check of 33 shots. This review trusts its method. The metadata
  check above agrees with it.

## Looked for and not found

- A path where F2's refusal fires on the Mac copy: none (0 shots without frames).
- A second producer of exit code 7: none.
- A progress-file name mismatch between capped_run's `--progress` and decode for the keyframe
  strategy: none.
- Shot-order bugs from the unordered `shots.json`: none (`load_shots` sorts).

## Tests run

    uv run python -m pytest tests/test_review_0047.py -q --runxfail   6 failed (each on its own assertion)
    uv run python -m pytest tests/test_review_0047.py -q              6 xfailed

The full-suite result is in the job envelope. The measurement output is in the job workspace's
`evidence/measure_paths.txt` (counts and indices only).

## Not done

- budgie's run dir wasn't read: this job ran on the Mac and the task is read-only. F2's budgie
  behaviour comes from 0046's observation that the dir has no `keyframes/`, plus the test.
- No real decode or pod. G1's likelihood (do exhausted shots cluster in SW4?) can only be
  measured by a run.

## Decision trail

[`decisions.tsv`](decisions.tsv).
