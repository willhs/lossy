---
id: task-0020
type: spec
purpose: "Rebuild the SW4 run inputs using an automated encode pipeline with no manual tweaks (ADR 0011)."
status: done
steady_task: ec53191d-f142-4bb1-b89d-6ed4a73f91b5
created: 2026-12-17
---

# 0020: no manual tweaks: an automated SW4 encode

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Every file the decoder reads is made by an automated encode step run on the source (plus generic,
film-independent model, voice and config choices). No edits by a person, or by an agent who looked
at the film, its frames or its audio. The SW4 run's inputs are rebuilt that way into a
new budgie run dir that passes `check_ready.py`.

## Context

Will, 15 Dec 2026: "no manual tweaks allowed". It is the project's premise: the film is regenerated
from its sub-1 MB compressed form. The 15 Dec audit found hand/agent-made inputs in
`budgie:~/lossy-runs/star_wars_iv_v2`:

1. `characters.json` roster hand-merged into 26 characters, plus 0030's Owen/Beru/Tarkin shot fixes.
2. `characters.json` identity blocks: regenerated text-only, then 23 hand fixes
   (`data/sw4_hand_fixes.py`) and the Leia/Chewbacca rewrites (18e2855).
3. `speakers.json`: stage 4 plus 23 hand-checked lines.
4. `costumes.json` (0049): agent-drawn scene ranges and agent-written outfit sentences.
5. `scenes.json`: two hand-picked cuts.
6. `--style-prefix` typed by Will.

17 Dec (Will, later dropped by his steer the same evening): SW4 stays, with a **name-free** encode: proper-noun stripping is an automated encode
step, so the decoder sees generic descriptions only. The launch command targets native 1280x704.
The Better Call Saul control run is a separate task.

## Scope

### Must do

- Write the rule into `AGENTS.md` (Guardrails) and an ADR (`docs/design/adr/0011-no-manual-tweaks.md`).
- Automate or drop each hand-made input; decide voice casting.
- ~~Automated name stripping; named vs name-free on 0045's window~~ dropped by Will's steer (17 Dec); names re-counted and recorded only.
- Rebuild SW4 inputs into a new budgie run dir (old dir untouched); update check_ready and the 0048
  launch command (new dir, native 1280x704).
- Measure bundle size (xz -9e) and automated-vs-hand quality in research 0050.

### Won't do

- No RunPod, fal or pods; no full run (job 08db840b stays on hold). Gemini only, cap US$10.
- No edits to `docs/philosophy/` or Will's article.
- No Better Call Saul run.

## Success criteria

- [ ] Rule in AGENTS.md + ADR 0011.
- [ ] Every decoder input listed with the command that produced it; none hand-made.
- [ ] Name-free stage; grep counts before/after; window comparison.
- [ ] New run dir on budgie; `check_ready.py` 0 FAIL except speech; keyframe dry-run passes.
- [ ] Research 0050 with bundle size and automated-vs-hand measures, regressions stated plainly.

## References

- Steady task: ec53191d-f142-4bb1-b89d-6ed4a73f91b5
- research 0021 (contamination), 0030 (preflight, hand fixes), 0045 (cast pass), 0048 (dress
  rehearsal, check_ready, launch command), 0049 (costume lines)

## Assumptions

- The existing `shots.json` (stage 1 + stage 2, Aug 2026) is automated encode output and is kept;
  stage 2 is not re-run. (Its names stay: Will's steer, 17 Dec.)
- TMDB's cast list (stage 3 `--tmdb-id 11`) is allowed: it is looked up by the film's id, like
  choosing the source file.
- Encode stages run on the Mac (Gemini via Vertex and the keyframes are only here); budgie has no
  Gemini credentials and no keyframes. Outputs are copied to budgie.
