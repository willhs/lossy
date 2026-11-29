---
id: 0038-cheap-continuity-experiments-and-bet-date
type: note
purpose: "Ranked memo: the cheapest experiments most likely to move SW4 character continuity, each with a dollar cap and a pass/fail rule on the 0035 window, what would justify the full run, and whether to re-date or park the bet."
scope: ["research", "character-continuity", "star-wars", "planning"]
non_goals: ["paid runs", "code changes"]
tags: ["research", "star-wars", "ltx-2.5", "keyframe", "face-swap", "wardrobe", "go-no-go"]
related:
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "research/0037-faces-flags-refactor-review/research.md"
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
  - "research/0029-character-reference-continuity/research.md"
  - "research/0030-sw4-full-run-preflight/research.md"
---

# Which cheap continuity experiments next, and re-date or park the bet? (29 Nov 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `30442640`. Desk study: **$0 spent, no RunPod, fal or Gemini calls, no code changed.**
Read: research 0011, 0025, 0029, 0030, 0031, 0034, 0035 (with both addenda), 0037, `.gent/rules.md`,
the commits since 21 Nov, screenquote's head-swap note (0028), and the saved 0035 base window
(filmstrips, crops, keyframes, `characters.json`, `shots.json`). Trail: [`decisions.tsv`](decisions.tsv).

Tags: **[Observed]** read off a file or picture named beside it; **[Inferred]** arithmetic or
reasoning from those; **[Speculative]** a guess.

## Answer

- **Four experiments are plausible, and every one is capped at $1.00 or free** (total caps
  **$3.00**, estimates about $1.05). The stop rule does not fire.
- **Rank 1 is not a face experiment.** In the saved window the same person changes clothes from
  shot to shot, and nothing measured so far can see that. Fix that first.
- **Recommendation: re-date the bet to Mon 14 Dec 2026, with a park-or-go checkpoint on Sun 6 Dec.**
  Do not park now: the remaining tests cost about $1 and a week.

## Premise check

| Task says | Found |
|---|---|
| "face swap flickers in 4/12 shots" | True of 25 Nov; **fixed** in `abdfad4` (0 of 12 switch, pooled across-shot 0.569, +0.178 over no swap). Nobody has watched the fixed swap in motion (0035, "By eye"). **[Observed]** |
| "RunPod module 46432f5f", "review 020c1079" | Those are Manager job ids. The commits are `6cce785` (+ `dd94e8e`) and `8de4450`. **[Observed: git log]** |
| Ingredients verdict NO, $0.53 | Confirmed (`7048032`, `2a5492d`). **[Observed]** |
| "pass/fail metric measurable on the 0035 window" | Possible: the base run is saved outside any job workspace, at `~/projects/lossy/output/sw4-consistency-20261125/` (`base/` with clips, keyframes, sheets; `evidence/scores/` with the by-eye labels; `face_models/`). The Ingredients run and the flicker-fix clips were **not** copied out; the swap can be remade free in about 4 minutes. **[Observed: ls]** |
| RunPod balance | $26.626 after the Ingredients test (0035 addendum). Not re-read: this job has no keys. **[Observed in 0035]** |

## What the evidence says is still broken

1. **Clothes change between shots, and no number sees it.** In base's filmstrips
   (`evidence/eye_b.jpg`, all keyframe shots) Luke wears a white robe (1315), a dark grey jumper
   (1318), a white shirt with dark trousers (1319) and a grey shirt (1320); Han wears a grey shirt
   (1305) and a beige jacket (1307). Leia stays in white. **[Observed, by eye,
   one reader]** The cause is in the data: the identity blocks hold face, hair and build only
   (`characters.json`, Luke's block has no clothes), and each shot's own text names the clothes
   differently ("a light-colored robe" 1305, "a white robe" 1318, "a white tunic and pants" 1319).
   The keyframe prompt says "Clothing ... come only from this scene" (`keyframes.py`
   `keyframe_prompt`). In 1318 klein drew a grey jumper where the text says white robe.
   **[Observed]** Every score since 0029 is a face cosine, so this never showed up. That it is
   what Will saw is **[Inferred]**: 0030 already noted Leia "in a different outfit in most shots".
2. **The swap fixes inner faces, but only in a quarter of the window.** It touches one-person
   shots: 10 of 38 shots swapped. The 5 two-person keyframe shots and the 10 mixed shots (a person
   beside troopers, droids or Chewbacca) are left alone. Film-wide, 266 shots are mixed (0034).
   **[Observed: 0035 flicker table, `--dry-run` counts]**
3. **Hair on text-drawn people is a stranger's.** 1306 and 1314 (mixed, so text) give Han long
   shaggy hair and big curls (`evidence/look_test_8.jpg`). The swap cannot change hair (0034
   finding 3). **[Observed, by eye]**
4. **Faces drift inside moving shots.** 7 of 13 shots lose 0.15 or more by the middle or last
   frame; the two levers tried either freeze the shot (anchors, 9 of 14) or damage it (Ingredients,
   4+ of 14). **[Observed: 0034, 0035]** Untested: an end frame that differs from the first, and
   more than one seed.

## Ranked experiments

All run on the 0035 window (shots 1284-1321), fork the saved base, and re-render only the shots
they change. Cost basis: 47 s of A40 per one-stage clip at $0.63/h (0030), about 10 s per klein
frame, about $0.10 per pod boot; 0035's 14-clip arms cost $0.26 each. **[Inferred]**

| # | Experiment | Cap | Estimate | Pass (all lines) | Steady task |
|---|---|---|---|---|---|
| 1 | **Costume lock.** One costume line per character per scene, taken from the shots' own text, added to the keyframe and video prompts. Redraw 14 keyframes, re-render 14 keyframe + 10 mixed shots. | **$1.00** | ~$0.35 | Scene costume worn in >= 12 of 14 keyframe shots for every named person, and >= +4 shots over base's count (counted free, first); K-mid, M and pooled each fall <= 0.03; <= 2 of 14 damaged by eye | `dc6227e5` |
| 2 | **Swap on two-person and mixed shots.** Follow each face through the shot, give it to the most similar sheet once per shot. Mac CPU. | **$0** | $0 | Pooled across-shot over **all** labelled person faces in the window >= +0.08 against no swap; 0 switches inside a shot; 0 swaps onto the wrong person, a helmet, a droid or Chewbacca; <= 2 of 8 crops look wrong | `3312d396` |
| 3 | **A different end keyframe.** Draw a second klein frame of the same people at the end of the shot's action and pin it as the last frame (the existing `LTXVAddGuide` seam). | **$1.00** | ~$0.35 | 0035 rule 1 unchanged: K-mid >= +0.05, drift keyframe -> last down >= 0.10, M and pooled fall <= 0.03, <= 2 of 14 damaged. Added: motion >= half of base's in >= 7 of the 9 moving shots | `0a2d9bfc` |
| 4 | **Best of 3 seeds, picked by machine.** Two more seeds per keyframe shot; keep the take whose worst frame is closest to the sheet and that still moves. | **$1.00** | ~$0.35 | 0035 rule 1 unchanged, on the picked set | `0be05956` |

### Why this order

- **1 first:** it is the only item aimed at the defect that is visible in every multi-shot scene,
  it needs no new model, and the payload stays text. Risk: klein already ignored the scene's
  clothes once (1318), so a line in the prompt may not be enough; the free count in step 1 says how
  bad base is before any money is spent. **[Inferred]**
- **2 second:** free, and the swap is the only thing that has measurably tightened faces (+0.178).
  Its risk is a wrong assignment in a two-person shot, which the crop audit catches.
- **3 third:** 0035 found drift and motion trade off when the *same* image is pinned at both
  ends. A different end image removes the reason to freeze. It can fail by morphing between two
  poses; the damage rule counts that. **[Speculative]** on the odds: about one in three.
- **4 last:** cheapest to build, but drift tracks motion (0035 finding 4), so seeds may all drift
  alike. A flat result is still useful: it closes the lever. Film-wide it is the dearest, about
  +$13 for two extra takes on 793 shots. **[Inferred]**

Only 2 and 4 can run without waiting on each other; 1 and 3 both edit the keyframe path, so run 1
before 3. Paid tasks need Will's go and a job with secrets.

### Ruled out (and why)

- **Lower anchor strength, or Ingredients at lower strength / two-stage:** both families failed on
  damage, not on a near miss (9 of 14 and 4+ of 14 against a limit of 2). **[Observed: 0035]**
- **Full resolution to cut drift:** two-stage drifts the same amount (Luke 0.67 -> 0.53 in 0029's
  SW4 check, against base's 0.153 here). **[Observed: 0029]**
- **Whole-head swap (klein + BFS LoRA):** 1.5-2.5 min per still on a GPU, loses strong expressions;
  a window is about 3,000 frames. **Wan Animate replace:** $0.04/s, about $1.60 for this window
  but hundreds of dollars for the film. Neither can justify a full run. **[Observed: screenquote
  0028; Inferred cost]**
- **Mixed-shot keyframes again:** failed its bar and merged a person into a trooper (0034).
- **Character LoRA, hosted reference-to-video, Wan R2V:** $15-600 a film (0029 2b, 2e).
- **Shorter clips:** nothing to shorten; keyframe shots are already one clip (0035 finding 5).

## What would justify the full run

Numbers do not decide this; Will's eye did on 23 Nov and should again. The gate, in order:

1. **Experiment 1 passes and experiment 2 passes.** These cover clothes and faces across shots,
   which is what a viewer follows.
2. **One combined 2-minute window** (costume lock + per-shot swap on every person shot, plus 3 or
   4 only if they passed) is rendered once, about **$0.60**, and **Will watches it and says yes**.
3. Then the held run (task `0725e309`) goes ahead on 0030's low-res setup, about $23 plus at most
   $1.40 (experiment 3) or $13 (experiment 4) if those are in. The balance of about $26.6, less up
   to $3.60 of tests, leaves about **$23**: the run's "projection + 20%" rule needs a top-up of
   about **$5-20** first. **[Inferred]**

If 1 fails and 2 passes, the honest release is curated scenes, not the full film. If both fail,
park (below). 3 and 4 failing does not block the run: drift inside a shot is covered by the swap
on the shots it reaches.

## Recommendation: re-date, do not park

**Re-date the bet from 30 Nov to Monday 14 Dec 2026, with a checkpoint on Sunday 6 Dec.** The bet
is not ready on 30 Nov: Will held the run on 28 Nov and nothing has changed in the render since.
But parking now would stop one step short. The face swap already clears its bar and has not been
watched, the largest visible defect (clothes) has never been tested and has a $0.35 test, and all
four experiments together are capped at $3.00, about a week of headless jobs. Checkpoint, 6 Dec:
experiments 1 and 2 are scored. Both pass: render the combined window, Will watches it, and the
full run starts by 9 Dec so stitching, the swap pass (about 4 CPU-hours, more with two-person
shots) and QC fit before 14 Dec. One passes: Will chooses between curated scenes and another week.
Neither passes: **park the bet on 6 Dec** and reopen it when an open model with reference identity
appears (0031's own revisit rule); the Seinfeld episode stays the finished artefact. The date is
Will's to set: this job did not change the goal's due date or the held run.

## What we don't know

- **Whether clothes are what Will saw.** One reader, one window, filmstrips only. Asking him costs
  nothing and would re-rank this list.
- **How often klein obeys a costume line.** Not measured anywhere.
- **Whether the per-shot swap looks right in motion.** No person has watched it.
- **Costume across the film.** Luke changes clothes four times in the film, so the line must be
  per scene, and nobody has checked that scene boundaries in `scenes.json` are good enough.
- **The live RunPod balance.**
