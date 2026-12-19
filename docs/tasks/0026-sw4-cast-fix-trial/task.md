---
id: task-0026
type: spec
purpose: "Fix the SW4 v7 per-shot cast in general: stage 3 adds credited characters named only in subtitles, and the cast step can say 'none of these'. Trial on shots 269-425, scored against research 0052's labels, under $1 of Gemini."
tags: ["cast", "stage3", "sw4", "no-manual-tweaks"]
related: ["../../research/0052-sw4-v7-pre-render-defects/README.md", "../../research/0045-per-shot-cast-list/research.md", "../../design/adr/0011-no-manual-tweaks.md"]
created: 2026-12-20
updated: 2026-12-20
---

# 0026: SW4 v7 cast fix trial: general roster + 'none of these'

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Say whether two general fixes to the encoder stop the per-shot cast putting the wrong people in
Uncle Owen's stretch of SW4 (shots 269-425), measured against research 0052's eye labels, and
recommend a re-encode from stage 3 or not.

## Context

Research 0052 ("Wrong people in the cast"): the frame-based `cast` pass matches strangers to generic
minor blocks (Dodonna 58 of 71 entries wrong, Willard 41/46, Tarkin 41/83), and Obi-Wan stands in
for Uncle Owen in all his scenes. Owen is 11th in TMDB's credits but stage 3 matches names against
shot text only; six subtitle lines name him. Will approved this trial on 20 Dec 2026 (fix 2 of
0052's "Fix first" table).

ADR 0011: no manual tweaks, nothing film-specific; `cast_labels.json` is evaluation only.

## Scope

### Must Do

- Stage 3 (TMDB-seeded): a credited character the roster lacks whose credited name is spoken in the
  subtitles gets a roster entry (general rule, tested).
- `cast`: the model can answer "a person who is none of these" instead of forcing the closest
  registry entry (general, tested).
- Trial: stage 3 then `cast --start-index 269 --limit 157` into a scratch dir, Gemini spend capped
  at $1.00 in total.
- Score before (v3's cast pass) and after against `cast_labels.json`; re-run 0052's
  `defect_report.py` on the trial; recommend re-encode or not with the exact command.

### Won't Do

- Write to `budgie:lossy-runs/star_wars_iv_v7`, re-encode the whole film, or launch any render.
- Hand-add Owen or any film-specific rule.
- The other 0052 fixes (name strip, voice casting, identity block wording).

## Success Criteria

- [ ] Stage 3 roster picks up credited characters named only in subtitles (general, tested)
- [ ] Cast step can answer 'none of these' (general, tested)
- [ ] Trial on shots 269-425 to a scratch dir, spend under $1
- [ ] Score trial vs cast_labels.json and report before/after; recommend re-encode or not

## Assumptions

- The trial runs the real stage 3 (about $0.03) rather than grafting new entries onto v3's
  registry: a re-encode would re-run stage 3, so this predicts its outcome best. The cost is that
  stage 3's other descriptions also change (temperature 0.3); the report says so.
- Inputs: v7's `shots.json` (identical to the v3 encode's), the v2 `manifest.json` and keyframes
  from the main checkout's `output/star_wars_iv_v2` (read-only, symlinked), as research 0050 did.
- The report is an addendum to research 0052 (same labels, same script), not a new research note.

## References

- docs/research/0052-sw4-v7-pre-render-defects/README.md
- docs/research/0050-sw4-automated-name-free-encode/run_encode.py (spend cap and ledger)
- Steady task: 62bebe9d-b5a3-4f7d-b59e-1831cd5cd006
