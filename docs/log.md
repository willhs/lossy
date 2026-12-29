---
id: log
type: reference
purpose: "Append-only record of docs/ operations (ingests, large reorganisations, schema changes) — gives future agents a chronological breadcrumb trail."
scope: ["docs", "meta"]
tags: ["log", "ingest", "history"]
related: ["index.md"]
---

# Docs Log

Append-only. Newest entries at the bottom. Format:

```
## [YYYY-MM-DD] <op> | <title>
<one-paragraph note: what happened, paths touched, raw source if relevant>
```

Operations: `ingest`, `reorg`, `schema`, `prune`.

---

## [2026-04-18] ingest | AI Video Generation Speed Benchmarks 2025 (Apatero)
Ingested third-party benchmark blog post into `research/0017-video-gen-speed-benchmarks/research.md`. Raw source: `sources/ai-video-generation-speed-benchmarks-2025.md`. Covers LTX-2 vs Wan 2.2 vs Kling/Runway/Pika across local GPUs and cloud rental — relevant to `strategies_video.py` backend choices and the concurrent-runpod work.

## [2026-09-06] update | Full-run go/no-go decided: GO, gated on defects 5 and 6

The `[HUMAN] Decide whether the remaining ~2000 shots proceed` subtask had been open
since 2026-08-23 and was the project's actual critical path — the 2026-09-06 dream
report flagged it as the bottleneck for the second night running.

Decided: **go**. Defects 5 (identity bleed with >=3 stacked characters, 196/2069 shots)
and 6 (non-humanoid characters rendering as people in costume) land first — both are
small prompt/registry changes covering 9.5% of shots. Defect 7 (~1.5% speaker-attribution
error floor) and defects 11/12 (2.3% ambience failures, 98.8% FS mux peak) are accepted
as known v1 limits; 11/12 get revisited before mastering, not before generating.

Board reflects this: `0b8d08c0` moved idea → week and rescoped to just 5 + 6, with the
full run (`0725e309`) now declaring a dependency on it.

## [2026-09-12] update | Defects 5 + 6 landed, full run unblocked

`aac8ee2` fixed both defects gating the 2026-09-06 GO decision: `CharacterIdentityMixin`
now caps identity blocks to the two most prominent characters per shot (defect 5,
identity bleed on 196/2069 shots), and `IDENTITY_DESCRIPTION_SPEC` now describes
droids/robots as mechanical rather than "humanoid" (defect 6). Both spot-checked
against the real `star_wars_iv_v2` `characters.json`. `docs/work/roadmap.md` updated
to move this out of "Now" into "Done" — resuming the full run for the remaining
~2000 shots is the project's only remaining "Now" item.

## [2026-10-09] update | AGENTS.md is the single agent instructions file

`ab9775d` removed the `CLAUDE.md` and `docs/CLAUDE.md` stubs; `AGENTS.md` (a symlink to `.gent/rules.md`) is now the only agent instructions file. `docs/design/architecture.md` now points at it. References to `CLAUDE.md` in `docs/research/0024` and `docs/tasks/*/plan.md` are historical and left as written.
## [2026-10-15] reorg | CLAUDE.md retired in favour of AGENTS.md
Commit ab9775d (2026-10-09) removed `CLAUDE.md` and `docs/CLAUDE.md`; `AGENTS.md` (-> `.gent/rules.md`) is now the single agent instructions file. Updated the live reference in `design/architecture.md`. Historical references in `research/0024` and `tasks/0012`, `0014`, `0016` left as-is (point-in-time records).

## [2026-11-07] ingest | Video model refresh: LTX-2.5 recommended, Seinfeld S01E03 first
`research/0025-video-model-refresh-nov-2026/` surveys models since Sep 2026 and pilots LTX-2.3 vs LTX-2.5 vs Kandinsky 6 on a fixed 20-shot hard benchmark (spend $2.29 of a $10 cap, 0 pods left). Blind scores: LTX-2.3 2.1, LTX-2.5 2.7-2.8, K6 2.9 (but ~3x cost, 480p). Recommends a `runpod-ltx25` strategy (two-stage distilled, conv VAE: ~$15/film, ~$2.70/episode community) and Seinfeld S01E03 as the first end-to-end run (~$4.50-7). Harness in `tools/model_pilot/`. Also found: 690 shots (690-1379) already rendered on LTX-2.3 in Aug, pre defect-5/6; the encode's `keyframes/` dir is misnumbered from ~#405.

## [2026-11-07] code | `runpod-ltx25` strategy
`RunPodLtx25Strategy` (`strategies_video.py`): LTX-2.5 distilled int8, two-stage + conv VAE, per research 0025; registered in `config.py` and `decode.py`. Pod setup upgrades ComfyUI to >= v0.32 (tag v0.39.2) and downloads weights from the `comfyicu/LTX-2.5` mirror pinned by revision and sha256 (`RunPodSession.download_pinned_models`, `.part` then verify then move). Frame counts are 8k+1. Fixed a shared bug found by the live smoke test: `_attempt_one_clip` deleted any clip the pod returned as `.mp4` (raw path equalled clip path). New `tools/seam_ratio.py` for the 0023 chaining measurement. Smoke-test results: `research/0025-video-model-refresh-nov-2026/smoke-test.md`.

## [2026-11-07] cleanup | Docs tidy after the weekend burn
Folded research 0025, `runpod-ltx25` and the SECURE-rate fix into `design/architecture.md` (strategy table; `runpod-ltx2` marked superseded), `ops/runbook.md`, `work/roadmap.md` (new Now item, Done entry) and `README.md`/`docs/index.md` (Wan/LTX-2 defaults flagged as superseded). Note: no Seinfeld S01E03 run results exist yet — research 0025 only recommends it as the first run; roadmap tracks it as pending. Historical research notes 0012/0017/0022/0023 left as point-in-time records.

## [2026-11-07] lint | Docs audit
0 broken inline links; 16 pre-existing frontmatter findings across 93 files (13 non-schema `type`/`id` values in research/experiments/design, 3 files without frontmatter) left for a human decision.

## [2026-11-08] research | 0028 style drift
`research/0028-style-drift/` classifies all 427 clips of the Seinfeld S01E03 runpod-ltx25 run (Gemini 3.1 flash-lite, ~$0.18, no GPU) and finds the photoreal/cartoon drift is driven by Kramer's identity block (55/62 shots cartoon vs 25/237 without; 3/15 when the 2-character cap drops it), plus stacked Elaine+George blocks. No prompt carries a live-action anchor; the negative prompt is inert at LTX-2.5's cfg 1.0; seed, length, pod and chaining are not drivers (chained parts never flip). Proposes a per-film style prefix and photographic identity-block spec, and a 21-clip ~$0.44 A/B (`ab_manifest.json`) awaiting Will's approval.

## [2026-12-09] research | 0046 review of the 1-8 Dec landings
`research/0046-review-1-8-dec-landings/` reviews the 23 commits of 30 Nov-6 Dec against the pending SW4 full run (task `0725e309`, job `08db840b`, untouched), $0: mocks and dry runs on a copy of budgie's run dir. Nine findings, each a Steady task under goal `b33ea4e0`; the six code findings have expected-fail tests in `tests/test_review_2026_12_09.py` ("review 2026-12-09 Fn"). Most important for an unattended run: decode's "Too many errors" counts recovered shots (F4), and capped_run's retry budget ignores progress (F5). Also: 0045 measured the Mac's registry, while the run's own registry scores 27/38, not 24/38 (F7).

## [2026-12-13] research | 0049 film-wide costume lines
`research/0049-film-wide-costume-lines/` makes the SW4 full run's costume file: one line per person per scene, read from the film's keyframes (Gemini $0.30), covering 1,095 of 2,070 shots. `--costume-file` now reads a list of scenes and is on in 0048's launch command. No render. budgie's checkout must be pulled before the launch.

## [2026-12-13] code | Unified pass progress (`pass_progress.py`)
`pass_progress.py` (`99863c6`, PR #1) consolidates resume state, `encode_fingerprint` checking, per-unit atomic saves, and the consecutive-failure stop (`FailureStop`) across video, audio, and speech passes in `decode.py`.

## [2026-12-17] decision | No manual tweaks (ADR 0011) and automated encode steps (`0050`)
`design/adr/0011-no-manual-tweaks.md` (`7ccf3dd`, `bff27b6`) requires every decoder, stitcher, and post-pass input to come from automated encode steps run on the source plus film-independent choices (`stage1 -> stage2 -> stage3 --tmdb-id -> cast -> identity -> stage4 -> costumes -> style -> voice_casting.py`). Added `encode_stages.py` (`identity`, `costumes`, `style`), replaced hand-set `keep_name` with frame-derived `design` (`manifest.is_design`), made `voice_casting.py` an encode step, and rebuilt SW4 inputs into `star_wars_iv_v3` (`research/0050-sw4-automated-name-free-encode/README.md`, task `0020`).

## [2026-12-19] research | 0050 addenda: encode-step fixes and speaker runs v5-v8 (tasks 0021-0024)
Fixed four defects found in 0050 (`1dffb7a`: `ask_surviving` split-on-refusal so `identity` never writes a frameless block, TextTiling `scene_cuts` in `costumes`, `silent_designs` 10% threshold in `voice_casting.py`, `stage4 --candidate-pad N`), then ran four speaker-attribution passes against 0050's 35 reliable lines (gate B >= 28, swaps <= 3): `speaker_voices.py` `who_is_who` + Gemini audio reads (`sw4_v5`, 19/35, task `0021`), design guard + local SpeechBrain ECAPA embeddings in `speaker_embed.py` (`sw4_v6`, 22/35, task `0022`), seeded voice centroids (`sw4_v7`, 27/35 in-sample, task `0023`), and two-speaker subtitle splitting in `dialog_turns.py` + LOO held-out check (`sw4_v8`, 26/35; v7 LOO 26.0, task `0024`). None passed gate B.

## [2026-12-20] research | 0051 speaker gate memo and 0050 task 0025 Light-ASD addendum
`research/0051-speaker-gate-strategy-memo/README.md` (`e36c7d3`) shows 35 lines cannot judge gate B, notes speaker swaps rank below face/costume/cast/shot errors, and recommends freezing SW4 speakers at v7 (`voice_casting.py` next), retiring gate B, and measuring film-wide accuracy on screenplay-aligned evaluation labels. `speaker_sight.py` (`encode.py sight`, Light-ASD + SFace, task `0025`) fused with seeded voices (`sw4_v9`, 21/35, LOO 25.5) also failed gate B and is off by default / not recommended.

## [2026-12-20] prune | one current SW4 launch page (research 0048)
`research/0048-sw4-dress-rehearsal/README.md`, "The run as it will be launched", is now the only live launch command: one block (check, speech, `capped_run`, stitch, face swap) for `star_wars_iv_v7` at native 1280x704. The face-swap runbook points at it and no longer copies from v2; `check_ready.py` FAILs on a missing or empty `voice_map.json` and gains `--before-speech`. The rest of 0048 is a dated record.

## [2026-12-20] update | SW4 v7 speech inputs: split dialog, voices by sex, voice map (task `a769c595`)
`voice_casting.py` now offers each character only voices of its sex (`VOICE_BANK`, `speaker_sex`). `budgie:~/lossy-runs/star_wars_iv_v7` was split (`encode.py split-dialog`, 1,298 -> 1,413 lines, fingerprint `fa5351e7cfe9`), re-voiced at $0 (identical to `sw4_v8`) and cast (`voice_map.json`, $0.002); the pre-split dir is `star_wars_iv_v7_presplit_20261220`. `check_ready.py` pins the new fingerprint.

## [2026-12-22] research | 0059 film-wide SW4 speaker accuracy (task `7d9c888b`)
`tools/speaker_score.py` aligns a public transcript and screenplay to the dialog lines as evaluation-only labels (1,220 of 1,413). The launch speakers (v8) are right on 65.7% (95% 56.7 to 73.9), v7 63.4%, v9 56.1%, text-only v4 64.2%. The largest cause is a speaker missing from the per-shot cast (197 of 419 errors). `research/0059-sw4-filmwide-speaker-accuracy/README.md`.

## [2026-12-22] research | 0060 sceptical check of 0058 and 0059 (task `a94b7d0b`)
All headline numbers reproduce. 0058's Opus lead (93 of 98 against 84) rests on labels Opus made itself, and Opus drops Dodonna and the pilots, so Gemini stays the cast model and the opt-in backend is not built yet. 0059 holds; its accuracy for this film is bounded at 60.0% to 68.6%, and v8 speakers stay. `research/0060-sceptical-check-cast-and-speakers/README.md`.

## [2026-12-22] reorg | AGENTS.md slimmed to its 8 KB budget
Moved the long Key Files list to `design/key-files.md` and the command reference to `ops/running-the-pipeline.md` (text kept, one source-library filename dropped); AGENTS.md keeps one line per module. Nothing links to the removed sections.

## [2026-12-22] research | Architecture review of the encode and decode pipeline
Report only, $0. Five ranked candidates: encode steps do not record their inputs, model calls have no single spend gate, per-film settings are kept by hand, the dry run rebuilds the strategy, and encode-dir readers are copied. Also found: the documented order runs `costumes` after stage 4, which reads `costumes.json`. `research/architecture-review-2026-12/research.md`.

## [2026-12-23] research | 0061 every shot of sw4_v10 checked for cast errors (task `27823a78`)
All 2,070 shots through `tools/cast_check.py` ($0). 369 shots have a confirmed main-character error; Han is missing from 153 of the 285 shots he is seen in, 47 of them cast as Uncle Owen. Recommendation: fix the cast step before the render (about $4 to $7 to re-run). `research/0061-sw4-v10-full-cast-check/README.md`.

## [2026-12-23] code | README followed from a fresh clone at $0, first-run breakage fixed
`pipeline.py` now lists missing keys, FFmpeg and the RunPod SSH key with a rough cost before the first stage, counts video and speech cost, and names the file stitch wrote. The compare page reads `shot_index.json` and `shots.json` (broken since the June rename), its server no longer serves dotfiles, and the README gained the clone, key, SSH key and face model steps.

## [2026-12-23] research | 0062 how few words can a scene lose (task `ed1133b3`)
22 scenes from four finished encodes, squeezed three ways and read by fresh Claude sessions ($0, 289 calls). Without names or dialogue, scene recognition falls from 77% at 1,300 words to 50% at 127, 36% at 66 and 23% on one line. Telling the reader the title lifts 66 words to 86%, so the film is lost before the scene. Rewriting across shots keeps 77% of visible events at 5%, cutting by rule keeps 8%. `research/0062-how-few-words/README.md`.

## [2026-12-24] research | 0063 describe-first cast step, tried free on Claude (task `dd70b4e4`)
`encode.py cast --describe-first` (off by default) describes people without the registry, then matches them. On v10's 101 worst shots Claude made 0 main-character errors with today's one call and 2 to 3 with two, so the trial had no room to show a benefit. Gemini copied the registry's words for 74 of the 76 people it named there, Claude for 9 of 62. The paid trial (`1492a5fc`, about $0.90) needs both arms on Gemini. `research/0063-describe-first-cast-trial/README.md`.

## [2026-12-25] code | 0064 bug hunt in decode, stitching and resume (task `7e00581c`)
Eleven bugs fixed before the full run, each with a test that failed on main. The worst: the stitch could not mix the film's 1,413 speech lines at Linux's usual open-file limit, a decode outlived a killed `capped_run` with no cap, and missing shots were stitched over with exit 0. A recast voice now replaces finished lines (P10). Three proven bugs stay open as strict xfails. Includes a "before the full run, do these" list. `research/0064-decode-stitch-resume-bug-hunt/README.md`.

## [2026-12-25] code | Repeated mistakes turned into checks (task `ca8f3608`)
`tools/rules_check.py` fails a result reused by name, a file written under its final name, a swallowed failure or an unlisted paid call; Manager runs it. It found 57 live sites, now fixed. `manifest.writing` is the shared writer; `python3 tools/check.py` runs every lint and test. Proof on the real past commits and the open list: `research/constraint-pyramid-2026-12/research.md`.

## [2026-12-25] decision needed | SW4 launch page: no encode is cleared to render (task `e3534b11`)
The one launch block still runs v7, which 0052 says not to render; v10 is encoded but 0061 says fix the cast step first; nothing newer exists. The choice for Will (recommended: the $2-cap cast trial `1492a5fc`) is at the top of `research/0048-sw4-dress-rehearsal/README.md`. `check_ready.py` cannot tell v7 from v10, and FAILs v10 on `gold_five`. The block, its counts and `check_ready.py` are unchanged.

## [2026-12-26] research | 0063 paid cast trial on Gemini: 3.8 Flash in one call (task `1492a5fc`)
On v10's 101 worst shots `gemini-3.8-flash` with today's one call made a main-character error on 3, `gemini-3.5-flash-lite` on 68. The two-call cast helped neither and stays off. By 0061's bars nothing strictly passes (3.8 Flash: Vader wrong on 3 of 20, arguable on the frames). $1.63 of $2. Re-casting the film is about $4.60 to $13 up to 31 Dec, double after; it needs Will's OK. The spend gate (`0050/run_encode.py`) now prices each model and refuses one with no price. `research/0063-describe-first-cast-trial/README.md`.

## [2026-12-26] code | 0064's three open bugs fixed, leads 2, 3 and 6 proven and fixed (task `e99ca29d`)
A resumed decode now lists finished shots whose prompt, settings or cast changed and stops for `--changed-shots render|keep`; adopts a clip only if its stamp says this encode made it; and tries a failed keyframe draw once more. A look-alike sheet no longer passes on a relaunch, a replacement pod gets the clip's images, and the dry run shares the real run's resume check. $0. `research/0064-decode-stitch-resume-bug-hunt/README.md`.

## [2026-12-26] research | 0068 full run rehearsed at full length with fakes and stops: go once landed (task `9e623634`)
Every launch block run word for word for 2,070 shots and 1,413 lines, stopped a dozen ways and relaunched by the page. Spend matched the fakes' own bill ($42.0415). Fixed: a full disk switched the spend cap off, a reboot left part A stuck and the pod billing (`pod_journal end`), shots made from older code or flags could not pass part A (`LOSSY_CHANGED_SHOTS`, exit 8). A changed encode file still fails `check_ready`'s pins: a stop for Will. $0. `research/0068-full-run-rehearsal-with-stops/README.md`.

## [2026-12-29] research | 0070 sw4_v13: right speaker on 92.9% of held-out labelled lines, was 78.3% (task `e6115425`)
Of v12's 255 wrong lines, 94 were right candidates passed over (on the tuning half, all of them the voice step's doing), 94 were people the cast step had not seen nearby, and 67 have no registry entry. `encode.py stage4 --scene` (`speaker_scene.py`) with `voices` left out: 474 to 562 of 605 on the held-out half, 1 line lost, $0. Claude names 83% of lone lines from memory, so the size of the gain is this film's; on four invented films it is 157 to 299 of 308. The launch pins still name v11. `research/0070-sw4-v13-speakers/README.md`.
