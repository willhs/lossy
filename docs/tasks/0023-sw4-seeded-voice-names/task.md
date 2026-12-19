---
id: task-0023
type: spec
purpose: "Seed voice names from certain lines and propagate by embedding for SW4 speaker attribution."
status: done
created: 2026-12-19
steady_task: 6f733716-83ae-4e07-8d2b-206e1ee61d4f
---

# 0023: SW4 speakers: seed voice names from certain lines, propagate by embedding, gate B

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Speaker attribution for SW4 passes research 0050's gate B (right >= 28 of 35 reliable lines,
swaps <= 3), or the measured failure is written up as a no-go.

## Context

Task 0022 (v6): 22/35, swaps 9. Local ECAPA embeddings answer "same voice?" well (27/31 turns)
but not "who": the name still came from stage 4's text picks, half wrong on the hard lines.

## Scope

### Must do

1. Seed names from certain lines only (one candidate left for the line, stage 4 agrees), give each
   seeded name a voice from its seeds, and name other lines by the nearest seeded voice among their
   candidates. Conflicts settled in code, pure and tested without a model.
2. Run as `sw4_v7` (a copy of v6), rsync to `budgie:~/lossy-runs/star_wars_iv_v7`, measure
   `speaker_errors.py --pad 2` against v2; report right/swaps/not_cand vs v4/v5/v6.
3. Research 0050 addendum with go/no-go for gate B.

### Won't do

- No paid calls (no Gemini, no `voice_casting.py`). No manual tweaks, no name stripping.
- No footage or audio in git; v2-v6 untouched; job 08db840b not launched.

## Acceptance

- [x] Tests for seeding, voices, conflicts, the pick (`tests/test_speaker_voices.py`)
- [x] `sw4_v7` on budgie, numbers in research 0050 with a go/no-go
