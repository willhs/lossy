---
id: task-0025
type: spec
purpose: "Add visual active-speaker detection (who on screen moves their lips during a dialog line), fuse it with v8's seeded voice picks for SW4, and say go/no-go for gate B with in-sample and held-out numbers."
tags: ["speakers", "stage4", "active-speaker", "sw4"]
related: ["../../research/0050-sw4-automated-name-free-encode/README.md", "../0024-sw4-split-turns-heldout/task.md"]
created: 2026-12-20
updated: 2026-12-20
---

# 0025: SW4 speakers: visual active-speaker detection fused with voice clusters, gate B

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Say whether a local visual active-speaker signal (ASD), fused in code with the seeded voice picks,
gets SW4 speaker attribution through research 0050's gate B (right >= 28 of the 35 reliable lines,
swaps <= 3), with the fusion rule chosen on a split that is not the 35 test labels.

## Context

Research 0050's addenda (tasks 0021-0024): the best honest score is 26/35 held-out (v7's rule);
v8 (split two-speaker subtitles) scores 26/5 pre-set. Voice embeddings track speaker *changes*
well but do not say *who*; text candidates and audio traits plateau. A new, independent signal:
whose lips move during the line. Light-ASD (MIT, 1 M params, AVA-trained) scores each face track
against the line's audio, on CPU, at $0.

## Scope

### Must Do

1. Quick probe first: ASD on the labelled lines; **stop with a write-up if ASD cannot pick the
   speaker on more than 60% of single-face lines**.
2. A local encode step that writes, per dialog line, each face track's ASD score and face
   embedding (`encode.py sight`), and names face tracks from the per-shot cast lists (no hand labels).
3. Fusion of ASD with v8's seeded voice picks in code (`voices --seeded --sight`), the rule chosen
   on a held-out split (window 1's 21 lines, never the 35), plus leave-one-out over the 35 for
   comparison with v7/v8. Tests for the fusion without model calls.
4. Run as `sw4_v9` (copy of v8's inputs), rsync to `budgie:~/lossy-runs/star_wars_iv_v9`,
   `speaker_errors.py --pad 2` vs v2 labels; in-sample and held-out right/swaps/not_cand vs v7/v8.
5. Research 0050 addendum with go/no-go.

### Won't Do

- No paid API calls (no Gemini, fal, RunPod, `voice_casting.py`). No manual tweaks or
  name-stripping. No footage, frames or audio in git; no LAN addresses. v2-v8 untouched.
  Job 08db840b not launched. Light-ASD weights are not committed (`LOSSY_ASD_MODEL` points at them).

## Constraints

- Source is 640x272 at 23.976 fps: faces are small; ASD wants 25 fps and 16 kHz MFCC.
- Several SW4 speakers wear masks or helmets (C-3PO, Vader, stormtroopers): no lips to read.

## References

- docs/research/0050-sw4-automated-name-free-encode/README.md (addenda for tasks 0021-0024)
- docs/tasks/0024-sw4-split-turns-heldout/
- Light-ASD: github.com/Junhua-Liao/Light-ASD (MIT, CVPR 2023)
- Steady task: 244dddf1-efc8-4638-a753-f7afdb161a85

## Success Criteria

- [ ] Probe result recorded (single-face lines where ASD's verdict matches the label)
- [ ] Fusion tests in `tests/` with no model calls
- [ ] `sw4_v9` on budgie; in-sample and held-out numbers vs v7/v8 in research 0050 with go/no-go

## Assumptions

- Base is v8 (split dialog), not v7: one speaker per line is what ASD scores (a turn has its own
  time span) and what stage 2 now writes for new encodes. v7 is still reported for comparison.
- "Held-out split" = window 1 (lines 797-824 outside the fixes, 21 lines, labels doubtful but never
  used to choose before); the 35 are only scored. LOO over the 35 is reported as well.
- Face names come from the per-shot cast lists: a face track alone in a shot whose cast holds one
  person (not a design) seeds that name; ASD says nothing about masks, so designs are never named
  by face.
