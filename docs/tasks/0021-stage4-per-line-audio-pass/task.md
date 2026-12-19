---
id: task-0021
type: spec
purpose: "Add stage 4 who-is-who candidate descriptions and per-line audio pass for SW4 speakers."
status: done
created: 2026-12-19
---

# 0021: stage 4 "who is who" and the per-line audio pass for SW4 speakers, gate B

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Speaker attribution (encode stage 4) tells two people in a two-hander apart, so the SW4 run's
`speakers.json` passes research 0050's gate B (right >= 28 of 35 reliable lines, swaps <= 3), or
the measured failure is reported as such.

## Context

Research 0050, section 4 (`docs/research/0050-sw4-automated-name-free-encode/README.md`). The v4
re-run (19 Dec, $0.60) got gate A to right 21 of 35 (target 22), not_cand 2. The remaining errors
are mostly Han/Luke swaps where both are candidates (window 797-824, lines 965-986). The text-only
prompt shows each candidate as `name (first 60 chars of the description)`, which for every person
reads "A real man, 20s ..." and cannot tell two people apart.

Will approved the audio pass on 19 Dec 2026 (about $0.25 of Gemini; hard cap $0.50 in the run
ledger). No other paid calls: no stronger model (plan step 4), no RunPod, no fal.

## Scope

### Must do

- Step 2, "say who is who" (free): replace the 60-char description slice in the stage-4 prompt
  with `display_name` plus one distinguishing clause (sex, age band, build, the scene's costume
  from `costumes.json`). Tests.
- Step 3, audio per line: send each line's audio (line +/- 1 s) and ask only for voice traits
  (sex, age band, accent, "same voice as the previous line?"). The turn-taking and the pick are
  made in code from those traits plus the candidate list (`--candidate-pad 2`). Source audio via
  `encode.extract_audio`. Unit tests for every part that runs without calls.
- Run on a copy `sw4_v5` with a fresh ledger, `--cap 0.5`: stage 4 with the new steps, then
  `voice_casting.py`. Rsync to `budgie:~/lossy-runs/star_wars_iv_v5`; run `speaker_errors.py
  --pad 2` against v2. v2, v3, v4 untouched.
- Report right / 35, swaps, not_cand, gate B pass or fail, actual spend; addendum to research 0050.

### Won't do

- Step 4 (a stronger model), RunPod, fal.
- Copy footage or audio into the repo (public repo).
- Tune anything by hand to the labels (ADR 0011); use the 21 doubtful lines to pass the gate.

## Success Criteria

- [x] Step 2 built with tests
- [x] Step 3 built with tests for the no-call parts
- [x] sw4_v5 run under a $0.50 ledger cap, rsynced to budgie star_wars_iv_v5
- [x] Gate B measured with `speaker_errors.py --pad 2`; research 0050 addendum with spend and results

## Assumptions

- The v4 encode dir named in the Steady notes lives in another job's workspace, which this job
  must not read. Its decoder-facing outputs (`shots.json`, `characters.json`, `speakers.json`,
  `costumes.json`, `voice_map.json`) were rsynced to `budgie:~/lossy-runs/star_wars_iv_v4`; stage 4
  and voice casting read only those, so sw4_v5 is built from the budgie copy, in this job's
  workspace (`encode/sw4_v5`, outside git).
- The source film is `media/star_wars_iv.mp4` of the main checkout (read only; duration 7484.1 s
  matches the encode's last line end 7484.03 s). `audio.wav` is extracted into the sw4_v5 dir.

## References

- Research 0050, section 4 and section 5
- ADR 0011 (no manual tweaks)
- Steady task: e306693c-a0d1-405e-8b49-79e66ecc861d
