---
id: 0054-sw4-money-sheet
type: note
purpose: "Reconcile recorded Lossy spend and set the budget, funding and first-50-shot stop line for the native Star Wars IV run."
scope: ["research", "sw4", "run-budget"]
non_goals: ["paid measurements", "launching or rescheduling the run"]
tags: ["research", "cost", "wall-time", "go-no-go"]
related: ["research/0048-sw4-dress-rehearsal/README.md", "research/0050-sw4-automated-name-free-encode/README.md"]
---

# SW4 money sheet before the full run

## Question

Can SW4 finish at native 1280x704 within the goal's $50-60 total ceiling, and what should the run job check before continuing past its first 50 shots?

## Context

b6ed7d7 updates the [launch page](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched) to v7. Its dry run records 2,070 shots, 2,687 clips (126.3 min), 703 keyframe shots and up to 745 klein images. Speech is all 1,298 lines (~$2.69 on fal), and the stitch uses native ambience. b71d18a fixes the preflight for a partial resume. The full-film native timing is still a forecast. Research 0030 measured a native SW4 window.

## Scope

USD throughout. Desk study for Steady task `54472917-1135-4192-824b-4506e9e084ea`. Vision alignment: Have an online presence. No paid calls or changes to job `08db840b`. The estimate covers the current render and speech plan. Any further paid encode work needs its own allowance.

## Findings

### Spend so far

These are recorded charges and estimates from the repository. The two bookkeeping totals below differ by how the same blocked Gemini requests are booked.

- **Goal baseline and re-encode, about $16.98 [inferred].** The checkpoint's ~$16.60 carries forward the ~$16.20 cumulative dress rehearsal and adds ~$0.36 for the checkpoint and pod validation. It supersedes the goal's ~$2.49 snapshot. The same note separately records a ~$0.006 aborted encode and a $0.3777 completed encode. [0023 spend](../0023-ltx2-dress-rehearsal/research.md#spend), [0024 checkpoint spend](../0024-full-run-checkpoint/research.md#spend), [0024 re-encode](../0024-full-run-checkpoint/research.md#re-encode-result-2026-08-06).
- **SW4 continuity, about $11.45 [inferred].** In 0029, the first SW4 RunPod balance window booked ~$2.26. Deduct the $0.4276 Ingredients SSH loss already in the Seinfeld bake-off ledger, then add $0.43 fal, the follow-up $0.86 RunPod and $0.31 fal, and the self-hosted trial's $0.123 RunPod and $0.286 fal. Add 0030's $1.63 RunPod, ~$0.05 window speech and ~$1.59 later fal speech. Add 0034 ($0.57 RunPod + ~$0.05 fal), 0035 ($1.02 + $0.53 RunPod), 0040 ($0.69), 0042 ($0.4852), 0041 ($0.8165) and 0043 ($0.173). [0029](../0029-character-reference-continuity/research.md), [0029 bake-off ledger](../0029-character-reference-continuity/trial/cost_bakeoff.jsonl), [0030](../0030-sw4-full-run-preflight/research.md), [0034](../0034-sw4-mixed-shot-keyframes/research.md), [0035](../0035-sw4-first-pass-face-consistency/research.md), [0040](../0040-sw4-best-of-3-seeds/research.md), [0042](../0042-sw4-end-keyframe/research.md), [0041](../0041-costume-lock-on-the-0035-window/research.md), [0043](../0043-combined-window-costume-and-swap/research.md).
- **SW4 encode, about $8.05-12.86 [inferred].** 0045's ~$0.13 window pass plus its $3.80 film-wide ledger estimate (already includes ~$2.04 in earlier attempts), 0049's $0.30 ledger upper bound, and 0050's $3.50 at returned token counts or $8.31 including estimates for blocked requests. Add $0.3187 for the separate v5 voice pass in either case. [0045](../0045-per-shot-cast-list/research.md), [0049](../0049-film-wide-costume-lines/research.md), [0050 spend](../0050-sw4-automated-name-free-encode/README.md#spend), [v5 ledger](../0050-sw4-automated-name-free-encode/evidence_0021/ledger_v5.jsonl).
- **Model tests and other Lossy work, about $18.97 [inferred].** Model pilot and fresh SW4 smoke test $2.29 + $0.68 RunPod, authored-manifest probe $0.22 fal, Seinfeld $9.2101 RunPod + $0.75 fal + ~$0.17 Gemini, style drift ~$0.485 ($0.305 RunPod + ~$0.18 Gemini), and Seinfeld continuity initial trial ~$1.0348 ($0.60 RunPod + $0.3748 fal ledger + ~$0.06 Gemini) and bake-off $4.1333 (ledger, including the failed Ingredients attempt). [0025 pilot](../0025-video-model-refresh-nov-2026/research.md), [0025 smoke](../0025-video-model-refresh-nov-2026/smoke-test.md), [0024 authored probe](../0024-authored-manifest-verification/research.md), [0026](../0026-seinfeld-s01e03-first-end-to-end-run/research.md), [0028](../0028-style-drift/research.md), [0029](../0029-character-reference-continuity/research.md), [0029 reference ledger](../0029-character-reference-continuity/trial/refs_cost.jsonl), [0029 bake-off ledger](../0029-character-reference-continuity/trial/cost_bakeoff.jsonl).

**Subtotal [inferred]** is **$37.16-41.97** for the carried goal baseline plus later SW4 work (including the SW4 smoke test), and **$55.45-60.26** for all the entries above. The older [0009 tally](../0009-cost-breakdown/research.md) independently lists $15.34 tracked across titles ($7.48 for SW4) plus $8-10 estimated untracked RunPod time on the shorts. If its tracked charges are fully distinct from the goal baseline, the combined Lossy figure is $70.79-75.60 before those estimated shorts. The [early Seedance trial](../experiments/0002-seedance-duration-test.md) records $2.39 fal, and the [early VACE trial](../experiments/0004-vace-continuity-test.md) estimates ~$0.30 RunPod for its treatment group. The historical notes lack enough detail to reconcile the early records with the carried baseline, so they stay outside the subtotal.

### Native render forecast

**Video alone is 60-69 pod-hours [inferred].** The low end is corroborated two ways. The SW4 window's 47.0 s/clip at one stage times the 0025 ratio of 20.5/11.8 (GPU seconds per second of output) gives 60.94 h across 2,687 clips. The 0026 Seinfeld native timing fit (46 s/shot + 16 s per second of output) gives 60.13 h at the v7 counts. The high end scales 0030's directly measured native SW4 time of 91.8 s/clip to 68.52 h. The window's average clip duration was close to the film plan. [0025 pilot metrics](../0025-video-model-refresh-nov-2026/research.md), [0026 timing fit](../0026-seinfeld-s01e03-first-end-to-end-run/research.md#what-it-took-and-what-got-built), [0030 native window](../0030-sw4-full-run-preflight/research.md#measured-planned-arm-unless-noted).

Add **1.51-2.07 h [inferred]** for at most 745 klein images at 7.3-10 s each, and **0.25-1 h [inferred]** for the planning assumption of 1-4 boots at ~15 min each. Total **~62-72 billed hours** at either cloud tier if timing carries over. Queue waits, repeat failures and extra boots can extend wall time. Speech, local stitching and the local swap are outside billed pod time. [0030 klein timing](../0030-sw4-full-run-preflight/research.md#measured-planned-arm-unless-noted), [0029 pod klein](../0029-character-reference-continuity/research.md), [0048 cost and time](../0048-sw4-dress-rehearsal/README.md).

## Conclusions

**NO-GO against the existing total ceiling.** Even the later Lossy subtotal's low booking plus the cheapest forecast and fal speech gives about **$79**. On the narrower SW4 goal tally, community gives **~$60.3-70** before unpriced spend and leaves no room at the $60 ceiling. The ordinary secure case gives **~$76-90** on that same narrower tally. The run alone could fit a new budget. Community capacity was unavailable in the 0030 window, so budget on secure.

## Recommendations

| Decision | Amount or rule [inferred unless recorded] |
|---|---|
| Community A6000/A40 | Recorded $0.33-0.35/h planning rates. ~62-72 h, **$20-25 RunPod**, **~$23-28 with speech**. [0025 rates](../0025-video-model-refresh-nov-2026/survey.md#gpu-pricing-runpod-on-demand-2026-11-07), [0030 window](../0030-sw4-full-run-preflight/research.md#measured-planned-arm-unless-noted) |
| Secure A6000/A40 | Measured rates $0.59-0.63/h. ~62-72 h, **$37-45 RunPod**, **~$39-48 with speech** from the unrounded model. At recorded L40/Ada rates of $0.69-0.74/h the same hours cost **$43-53 RunPod**. The modeled secure L40S fallback at ~$1.42/h would cost **$88-102** at the same pace. GPU-specific timing may differ. [0026](../0026-seinfeld-s01e03-first-end-to-end-run/research.md), [0030](../0030-sw4-full-run-preflight/research.md), [0025 smoke](../0025-video-model-refresh-nov-2026/smoke-test.md), [0048 G2](../0048-sw4-dress-rehearsal/README.md) |
| Existing total ceiling | **Top up $0 on both services.** Keep the run on hold. |
| If Will approves a fresh render budget and preflight passes | **`--cap 50 --margin 0.50 --no-project`**. RunPod target balance **$52**, fal target **$3**, with auto-reload off. Top up each by target minus its live balance, floored at zero. Example from the last dated RunPod balance of $24.41: **$27.59** if still current. With an empty fal wallet: **$3**. The $52 target leaves the launch runbook's $2 wallet buffer. The RunPod stop line is **$49.50** with default settings. The reserve is the larger of $0.50 and $3/h times (90 s polling + 240 s child grace + 25 s sweep), about $0.30. The balance can lag and fal bills separately. [0046 balance](../0046-review-1-8-dec-landings/research.md), [0048 launch rules](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched), [capped_run reserve and defaults](../../../tools/capped_run.py#L133) |
| First ~50 completed video shots | Stop if the measured rate exceeds **$0.023/shot** or **2.3 min/shot**, or if the remaining-budget calculation below requires a lower $/shot. For exactly 50, those fixed lines are **$1.15** and **115 min** after initial prep. These are policy thresholds: ~$45/2,070 is ~$0.022 per shot, and 72 h/2,070 is ~2.09 min per shot before additional delay. |

### How the run job checks the first 50

1. Use the normal full scope so klein prepares the intended film-wide sheets and frames. Set `PYTHONUNBUFFERED=1` for the decoder log. Before the job switches to the launch page's regular 4 h wakes, follow the supervisor's existing 90 s balance polls. At the first video `Shot ... remaining` line, record the latest fresh spend/time/count row before that line (after prep where the poll permits). At the first fresh row with at least 50 new completed shots, record those fields again. Use the actual count delta, excluding adopted/pre-existing clips from the new-shot cohort. A failed balance poll or a missing prep boundary leaves the check unresolved. [Decoder prepare and progress](../../../decode.py#L263), [sheet scope](../../../strategies_video.py#L2057), [supervisor log](../../../tools/capped_run.py#L441), [launch monitoring](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched).
2. Divide the two row deltas by new completed shots for warm $/shot and elapsed min/shot. Keep later retries and stalls in these deltas. From the latest row, divide the remaining RunPod allowance (`cap - reserve - total spend so far`) by remaining shots. Compare the observed $/shot with the smaller of that result and $0.023; stop if either rate crosses its line, or if the check cannot be resolved at the checkpoint. This leaves the initial prep in the total exactly once. Record the opening cohort's clip mix when diagnosing a stop.
3. On a stop, send TERM to the **capped_run supervisor** so it stops the decoder and sweeps the pods. Confirm the owned pods are gone and the journal is clear. Resolve the cause before resuming with the original `BASELINE` adjusted for any top-up, using the same run directory. Leave the projection disabled as in 0048; its automatic projection uses a later checkpoint and a different denominator. [Signal and cleanup](../../../tools/capped_run.py#L476), [0048 resume](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched).

## Verification

Run these checks from the repository root after committing the changes. The range from the merge base with `main` includes the new research note and the launch-page edits. `git diff --check` exits zero when the added lines pass its whitespace checks.

```sh
uv run --locked python tools/docs_lint.py
git diff --check main...HEAD -- docs/research/0054-sw4-money-sheet/research.md docs/research/0048-sw4-dress-rehearsal/README.md
```

## What we don't know

The tracked research notes, cost files and ledgers lack a provider invoice reconciliation or a current wallet balance. Open amounts include early failed Seedance and pod time, 0030's Vertex cents and fal stage-4 calls (estimated under $0.50), 0035's speech cents, 0049's trial calls, and 0050's v4 paid rerun (a ~$0.75 estimate with a $2 cap, with no final charge in the note). Provider charges for blocked requests and live GPU availability are also unknown. The ~62-72 h projection has no full-film validation. Further encode fixes, if approved, can add costs before launch. [0009 untracked costs](../0009-cost-breakdown/research.md#untracked-costs), [0030](../0030-sw4-full-run-preflight/research.md), [0035](../0035-sw4-first-pass-face-consistency/research.md), [0049](../0049-film-wide-costume-lines/research.md), [0050](../0050-sw4-automated-name-free-encode/README.md), [0052 fix-first list](../0052-sw4-v7-pre-render-defects/README.md#fix-first--ship-as-is).
