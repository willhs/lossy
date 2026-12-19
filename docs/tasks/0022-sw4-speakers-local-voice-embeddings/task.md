---
id: task-0022
type: spec
purpose: "Use local voice embeddings for SW4 speaker attribution and prevent silent designs from absorbing lines."
status: done
created: 2026-12-19
---

# 0022: SW4 speakers by local voice embeddings, designs stop absorbing lines, gate B

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Speaker attribution for SW4 passes research 0050's gate B (right >= 28 of 35 reliable lines,
swaps <= 3) using only local compute, or the measured failure is written up as a no-go.

## Context

Task 0021 / research 0050's last addendum: the v5 audio pass failed gate B (right 19/35, swaps 12,
not_cand 3; v4 text-only 21/35). Gemini's per-line sex read was good (22/24), but its yes/no
"same voice as the previous line?" was near chance (19/32), and design characters absorbed lines
through the "first fitting candidate" fallback (R2-D2 5 -> 44 lines, Chewbacca 2 -> 36).

## Scope

### Must do

1. Design characters stop absorbing lines in the pick (`speaker_voices.pick_line`): a design the
   casting rule calls silent is never picked, and a design is never a fallback; measured alone on
   the saved v5 reads (no calls).
2. A local speaker-embedding pass (open speaker-verification model on the Mac, $0) per subtitle
   line; turn links ("same voice as the previous line") and film-wide neighbour votes from
   embedding distances, combined in code with stage 4's text candidates and the sex/age read.
   Pick logic stays pure and tested without model calls.
3. Run on a copy `sw4_v6` (from `budgie:~/lossy-runs/star_wars_iv_v5`), rsync to
   `budgie:~/lossy-runs/star_wars_iv_v6`, measure with `speaker_errors.py --pad 2` against v2.
4. Research 0050 addendum: right/swaps/not_cand per step vs v4 and v5, go/no-go for gate B.

### Won't do

- No paid API calls (Gemini, fal, RunPod): ledger cap 0. The v5 sex/age reads are reused from
  `voice_traits.json` (already paid for).
- No manual tweaks, no name stripping, no labels as inputs (ADR 0011).
- No footage, audio clips or LAN addresses in git. v2-v5 on budgie untouched. No full run.

## Success Criteria

- [x] Design absorption fixed and measured alone
- [x] Embedding pass + pick combination, with tests that make no model calls
- [x] sw4_v6 run, rsynced, gate B measured
- [x] Research 0050 addendum with numbers and go/no-go

## References

- `docs/research/0050-sw4-automated-name-free-encode/README.md` (last addendum)
- `docs/tasks/0021-stage4-per-line-audio-pass/`
- Steady task: 6462eaa0-de5d-458c-a617-992873738781

## Assumptions

- The v5 Gemini voice reads (`voice_traits.json`) are reused as the sex/age read: they are an
  automated step's output already paid for, so no new spend.
- "Stop and write up if embeddings can't separate voices on a quick probe": the probe (ECAPA on
  the 34 reliable non-narrator lines) gave pair AUC 0.79 and 1-NN 26/34, so it separates partly;
  the job proceeds.
