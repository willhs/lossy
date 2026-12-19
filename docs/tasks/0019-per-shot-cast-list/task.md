---
id: task-0019
type: spec
purpose: "Fix the per-shot cast list at encode time using keyframes, measured on the 0035 window."
status: done
steady_task: 1aa7876f-4794-4435-aef8-b30439f1b59d
created: 2026-12-06
---

# 0019: fix the per-shot cast list at encode time, measured on the 0035 window

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Why

The decoder learns who is in a shot only from `characters.json` (`decode.build_character_shot_map`).
Stage 3 builds those lists from the shots' `subjects` **text** alone (a text match, a batched
Gemini guess, then a refine pass told to "be generous"), never from the film. On the 0035 window
(index 1284-1321) Will found three of eight Luke shots put the wrong person on screen (1313, 1315,
1320); research 0041 flagged it first. Verified 6 Dec against `output/star_wars_iv_v2`: the map
gives 1313 Luke+Han+Chewbacca (film: Han running with Chewbacca), 1315 and 1320 Luke+Han+Leia
(film: Luke and Leia), and Uncle Owen and Aunt Beru on 1284, 1306 and 1313.

## What

1. Pre-register labels, metric and pass line (research 0045).
2. Hand-label who is on screen in all 38 window shots from the film's keyframes; commit as JSON.
3. Score the current map; record why each miss happened.
4. Add an encode-time cast pass that looks at the keyframes and rewrites the window's cast in a
   copy of `characters.json` (new output folder; the full film's encode is never written).
   0021's rule holds: registry ids are anonymous, cast comes from what is visible.
5. Pass line: >= 35/38 exact-match shots, with 1313, 1315 and 1320 right.
6. Luke's trousers tan in 0041's costume file.
7. Report before/after and remaining misses. No render (needs Will's yes on spend).

## Limits

$0 RunPod, Gemini < $0.25, no posts/uploads, the full SW4 run stays on hold.

## Acceptance

- `labels.json`, scoring script and before/after table committed under `docs/research/0045-*`.
- `encode.py cast` exists with unit tests (no real API calls) and runs on a window.
- `uv run python -m pytest -q` passes.
