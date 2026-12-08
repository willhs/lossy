---
id: 0046-review-1-8-dec-landings
type: note
purpose: "Sceptical review of the 1-8 Dec 2026 landings on lossy main against the pending Star Wars IV full run (task 0725e309, job 08db840b): what the tests miss, where changes contradict each other, what would break the run or waste money on it. Mocks and dry runs only, $0."
scope: ["research", "review", "full-run", "decode", "encode", "face-swap", "capped-run"]
tags: ["research", "review", "star-wars", "full-run", "cast", "face-swap", "retries", "spend"]
related:
  - "research/0030-sw4-full-run-preflight/research.md"
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0039-multi-person-face-swap/research.md"
  - "research/0041-costume-lock-on-the-0035-window/research.md"
  - "research/0043-combined-window-costume-and-swap/research.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0025-video-model-refresh-nov-2026/research.md"
---

# Review of the 1-8 Dec landings against the Star Wars IV full run (9 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `97b9f600`. Read-only review, **$0**: no pod, no Gemini, no fal, no Vertex. Job
`08db840b` was not touched (it is `pending`, rescheduled far out, on hold by Will since 28 Nov).

Confidence: **observed** = run here (tests on faked edges, or a dry run on a copy of the real
run dir); **source** = read in code or docs; **inferred** = arithmetic from those.

## Premise check

- **The window is 21 commits, not ~25.** `git log --since=2026-12-01` prints only 7, because a
  date with no time means "that date at the current time of day". `--since='2026-12-01 00:00'`
  gives 21 (`92dd9e3` .. `0804311`), plus the two 30 Nov commits of the face-swap margin guard
  (`1950fba`, `a90a337`) that sit inside it; all 23 were reviewed. **[observed]**
- **Code changed in 5 files:** `decode.py` (`--seed-offset`, `--costume-file`,
  `--keyframe-end-frame`), `keyframes.py` (costumes, end frames), `strategies_video.py` (the same,
  in the keyframe strategy), `encode.py` (the `cast` pass, research 0045) and `tools/face_swap.py`
  (two or three people per shot, the 0.05 margin). The rest is research notes and their scripts.
  All new flags are off by default. **[source]**
- **The run machine is the one this job ran on.** This job runs on `budgie`, where the run dir
  `~/lossy-runs/star_wars_iv_v2` and `~/lossy-runs/face_models` exist. Both were copied (`rsync -a`)
  into the job workspace and every dry run used the copy; the run dir was only read. **[observed]**
- **The run as Will decided it (task `0725e309`, 22-23 Nov):** `runpod-ltx25-keyframe
  --keyframe-generator pod --ltx-one-stage --style-prefix "..."` under `capped_run --cap 60`, then
  `--stitch --audio-strategy native --scale 1280x704`. 0038 adds a gate: costume lock + per-shot
  face swap watched in one window (0043) before the run. **[source]**

## Verdict

**Nine findings worth filing, six of them in code and each proved by an expected-fail test.** None
needs money to fix. Four bear directly on an unattended 2,070-shot run: two would stop it early or
spend pod boots on nothing (F4, F5), and two touch the cast map the keyframes and swap depend on
(F7, F8). The December research flags themselves (seed offset, end frame, ingredients, costume)
are off by default and fail closed on bad input. I found no way for them to change a default run.

Every code finding has a test in [`tests/test_review_2026_12_09.py`](../../../tests/test_review_2026_12_09.py),
marked `xfail(strict=True)` with a reason starting "review 2026-12-09 Fn". Each fails today for
the stated reason (`pytest --runxfail`, output below). When a fix lands, strict xfail turns its
pass into a failure, so the fix has to remove the marker.

| # | Finding | Area | Proof | Task |
|---|---|---|---|---|
| F1 | A one-name shot can put the name on a bystander: only the 0.10 line guards it | face swap (0039 guard) | test; 0043's shot 1321 on real footage | `56e4d09b` |
| F2 | The cast pass wipes the cast of a shot it has no keyframes for, and the run dir has none | encode cast (0045) | test | `78ce3e4e` |
| F3 | The cast pass throws away every answered batch when one call fails | encode cast (0045) | test | `aab046bb` |
| F4 | Decode stops after 21 shots whose retry *succeeded* | decode loop (pre-Dec) | test | `91b43f8a` |
| F5 | capped_run's retry budget ignores progress: cuts off a healthy run; reboots 6x for nothing | capped_run (pre-Dec) | 2 tests | `05c7b5b1` |
| F6 | The keyframe dry run builds no clip graphs, ignores `--ltx-one-stage` and progress | decode dry run | test; real dry run | `6b401d5f` |
| F7 | 0045 measured the Mac's registry; the run uses budgie's, which differs (27/38, not 24/38) | data / docs | scored here | `ff74644b` |
| F8 | 0025 says SW4 keyframes are misnumbered from ~#405; 0045's cast pass assumes index+1 | data / docs | doc contradiction | `8fc2ed79` |
| F9 | The run gate has a costume lock, but `--costume-file` covers one scene and there is no scene list | plan vs code | dry run | `1fb1b209` |

All nine tasks are under goal `b33ea4e0`. F1-F8 are headless, $0 jobs in backlog. F9 is in idea
and needs Will's call. F4 and F5 should land before the full run.

## Findings

### F1. One-name face swap claims a bystander (task `56e4d09b`)

`decide_shot` applies `MIN_MARGIN` between *named characters*. A one-name shot has no runner-up
(`default=-1.0`), so any followed face that crosses 0.10 on one frame gets the name. 0039 wrote
this down ("one-name shots have no runner-up and keep the 0.10 line only"). 0043 then saw it
happen on real footage: in shot 1321, which names only Leia, her face went onto a man in a tan
tunic on all 65 frames. Film-wide, 706 shots name one person (0039). The run's cast map still puts
wrong names on 4 of 38 window shots (F7), and every wrong name in a one-name shot gives a
stranger a chance to be swapped.

Test: a shot naming one person, two faces followed through it, bystander median 0.08 / max
0.136, real person median 0.07. Today the bystander is swapped on all 5 frames. **[observed]**
Fix idea: in a one-name shot the claiming face must also beat the other followed faces by
`MIN_MARGIN`.

### F2. The cast pass fails open with no frames (task `78ce3e4e`)

`run_cast` sends "Shot N (0 frames):" when `shot_keyframes` finds nothing, and `apply_cast` takes
the answer as the shot's whole cast. With no images, the only honest answer to "who is visibly on
screen" is nobody. **The run dir on budgie has no `keyframes/` and no `manifest.json`**
(observed), and `--out` defaults to the source dir. So `encode.py cast ~/lossy-runs/star_wars_iv_v2`
would rewrite the run's `characters.json` in place, with every shot it decides emptied.

Test: two shots, no keyframes, and a model that answers "nobody" for both. Today both lose their
cast in place. **[observed]**

### F3. The cast pass loses its paid answers on one failure (task `aab046bb`)

Batches are held in memory and written after the last one. A 429, or a reply that is not JSON
(`json.loads` raises), ends the run with nothing written and nothing to resume from. A film-wide
pass is ~52-55 calls; the 22 Nov regen job found the AI Studio key returning 429 on every model.

Test: batch 1 answers, batch 2 raises 429. Today no `cast_pass.json` is written. **[observed]**

### F4. "Too many errors" counts recovered shots (task `91b43f8a`)

`run_decode` does `errors += 1` on a shot's first failed attempt, *before* its decode-level retry,
and never resets the count; `errors > 20` ends the process. A "first failure" here means all
`CLIP_ATTEMPTS` clip tries failed, so it is rare per shot, but over 2,070 shots 21 recovered
blips end the decode. Exit 1 makes capped_run relaunch it. Each relaunch is a fresh pod boot,
LTX weights and a 12.5 GB klein download, and it uses up one of capped_run's 6 retries (F5). The
same counter shape stopped the Seinfeld ambience pass at shot 199 (0026). That pass was fixed;
the video loop and the speech loop (`decode.py:701`, lifetime count of failed lines) were not.

Test: 25 shots that each fail once and then succeed. Today 21 are done and 4 are left
(`INCOMPLETE`). **[observed]**

### F5. The retry budget is blind to progress (task `05c7b5b1`)

`capped_run` relaunches after any non-zero exit, `for attempt in range(1, retries + 2)`, and never
reads `--progress` when deciding. Two consequences for a 35-60 GPU-hour run:

- **(a) A run that is working gets cut off.** If the process dies 7 times while making progress
  every time (pod loss, 3 klein failures in a row, F4), it ends at exit 4 partway through the film,
  overnight, with Will asleep. Test: each attempt finishes 250 more shots; today rc 4 after 7
  attempts. **[observed]**
- **(b) It wastes money at the end.** Decode exits 1 whenever *any* shot is left failed. A handful
  of shots that fail on every attempt make capped_run relaunch 6 more times, each a pod boot plus
  downloads, for no new shot, and then exit 4 anyway. Test: zero progress, 7 launches. **[observed]**
  Cost per useless relaunch is about a boot and two downloads, roughly $0.10-0.20 at
  $0.59-0.69/h. That is small against the cap, but it is billed for nothing and it delays the
  stitch. **[inferred]**

### F6. The keyframe dry run checks keyframes only (task `6b401d5f`)

0030's step 0 ("free plan check") is meant to show that every graph builds. With the strategy the
run will use, `decode.py --dry-run` goes to `dry_run_keyframes`, which prints routing and the
klein estimate only. It builds no clip graph, where a bad frame count or a one-stage anchor guide
would fail. It never says "one-stage", and it re-plans shots the progress file already holds.
`dry_run_shot_plan` does all three for every other LTX strategy.

Real dry run on the copy of the run dir (`--ltx-one-stage --keyframe-generator pod --style-prefix
...`): 2,070 shots, **793 keyframe** and 1,277 text, 12 sheets, ≤ 829 klein images (~138 min of
pod time), and no clip count. Same routing as 0030 measured. **[observed]**

### F7. Two SW4 registries; 0045 measured the other one (task `ff74644b`)

0045 scored "the current `characters.json`" (the Mac's `output/star_wars_iv_v2`) at 24/38 exact
with 11 wrong names. Scored with 0045's own labels and scorer, the **run's** registry (budgie, 22
Nov) gets **27/38 exact, 4 wrong names, 10 missing**
([`score_run_map.txt`](score_run_map.txt)). Uncle Owen and Aunt Beru (1285, 1307, 1314) and
Tarkin (1291) are not on those shots in budgie's copy ([`map_0045_vs_run.txt`](map_0045_vs_run.txt)).
Applying 0045's recorded answers (`cast_run1.json`, no Gemini) to the run's registry gives
34/38 and 0 wrong names ([`score_run_map_with_0045_cast.txt`](score_run_map_with_0045_cast.txt)).

So against the registry the run will use, the cast pass gains **27 -> 34 exact, 4 -> 0 wrong
names**, not 24 -> 34 and 11 -> 0. It still fixes 1313, 1315 and 1320. **[observed]**

The risk: 0045's command writes a `characters.json` built from the Mac copy. `apply_cast` keeps
every other field of its source, so copying that file to budgie would quietly replace budgie's
shot lists outside the decided range. It could also replace the descriptions, since the
photographic identity blocks and 18e2855's rewrites were placed on budgie. Whether the
descriptions differ too is not visible from here. **[source; descriptions unverified]**

### F8. Are the SW4 keyframes the right shots past #405? (task `8fc2ed79`)

0025 ("Gotchas") and 0031: the encode's `keyframes/` "is misnumbered from about shot 405 on. It
shows the wrong shot." 0045 states that keyframe files are named index + 1 and builds both its
hand labels and the cast pass on them, at shots 1284-1321. Nothing reconciles the two. If 0025 is
right, a film-wide cast pass would cast about 80% of the film from the wrong shot's frames, and
0045's labels would agree with it because they came from the same frames. Related: 0045 says a
film-wide pass needs batches cut at scene boundaries, but `CAST_BATCH` cuts every 40 shots, and
`scenes.json` has 2 scenes (crawl, hologram). **[source]** Not settled here: the keyframes are on
the Mac only. The task is a $0 frame check there.

### F9. The costume lock has no film-wide form (task `1fb1b209`, Will's call)

0038's gate for the run is "costume lock + per-shot swap" in one window, and 0043 rendered it.
`--costume-file` takes one scene. A two-scene file is refused before any pod (dry run: `needs
first_shot, last_shot and a costumes object`, rc 1). There is no scene list for the film's 2,070
shots, and Will's run decisions do not mention costumes. If Will approves the 0043 window, the
full run cannot reproduce it as the code stands. **[observed]**

## Not filed

- **Balance.** 0043 read the RunPod balance at $24.41 (3 Dec), and 0044/0045 spent $0. The run's
  own rule says to stop if the balance does not cover the ~$23 projection plus 20% ($27.60). The
  `[HUMAN]` top-up task `d3f1ef86` already covers this. **[source]**
- **Shot 48 still draws Luke's face on a rebel trooper.** The dry run's first keyframe prompt
  (helmet, vest, rifle) is the misattribution 0024 and 0030 flagged. It is one case of F7/F8 (the
  run's cast map is uncorrected), not a separate finding. **[observed]**
- **`--seed-offset` is not recorded in the progress file**, so a resume with another offset mixes
  takes. The help text says to use a separate output dir. Not a full-run risk.

## Looked for and not found

- A December flag that changes a default run: none. Seed offset defaults to 0 (the retry keeps the
  same seed, tested). End frame, ingredients and anchors refuse to combine. `--costume-file`
  refuses a non-LTX strategy, an A/B manifest, an unknown name, a design character and an empty
  range, all before a pod.
- A pod booted for nothing in `prepare()` when keyframes are cached: klein boots lazily
  (`PodKleinGenerator.used_pod`); missing face models stop the run before any pod.
- Face-swap memory film-wide: the longest person shot (793, 66 s) holds about 4.3 GB of
  1280x704 frames. That is heavy but fits the Mac; not a finding.
- Multi-person swap regressions: 0039 checked the one-person path byte-identical, and the new unit
  tests cover two-person claims, merged tracks and ambiguous faces.

## Tests run

    uv run python -m pytest tests/test_review_2026_12_09.py --runxfail -q
      7 failed: F1 swapped the bystander on 5/5 frames; F2 shot 10's cast None; F3 no cast_pass.json;
      F4 incomplete [21, 22, 23, 24]; F5a rc 4 after 7 attempts with progress; F5b 7 launches;
      F6 no clip count or one-stage line
    uv run python -m pytest tests/test_review_2026_12_09.py -q      7 xfailed

The full suite result is in the job envelope.

## Decision trail

[`decisions.tsv`](decisions.tsv).
