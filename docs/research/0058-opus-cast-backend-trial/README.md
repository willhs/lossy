---
id: 0058-opus-cast-backend-trial
type: note
purpose: "Could the encode's cast step run on Claude Opus 5.6 through the subscription instead of Gemini? Same prompt, registry text, keyframes and batching as the step, compared with stored Gemini answers on labelled shots. Pre-registered, $0."
scope: ["research", "encode", "cast", "star-wars"]
tags: ["research", "cast", "characters", "opus", "gemini", "backend", "no-manual-tweaks", "star-wars"]
related:
  - "research/0056-opus-visual-cast-check/README.md"
  - "research/0055-encode-changes-pre-reencode-review/README.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Opus 5.6 as the cast step's model

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `47431ac4`. Limits: **$0**, no Gemini, RunPod or fal call, no pipeline code changed, no
frame committed. Opus runs through `claude -p` on the Claude subscription.

## Pre-registration (committed before any model call on a labelled shot)

### Question

If the `cast` step sent the same request to Claude Opus 5.6 instead of `gemini-3.1-flash-lite`,
would the cast lists be better, as good, or worse? And does the step's batch of 40 shots suit it?

### What is held the same

`trial.py` builds the request from `encode.py`'s own parts: `CAST_SYSTEM_PROMPT`, the registry as
anonymous ids and descriptions, `shot_keyframes` (up to 4 per shot), the "Shot N" lines, the
step's parser. The registry is the Mac's `output/star_wars_iv_v2/characters.json`, unedited. No
character name is ever shown. Effort is medium (0056's setting); `claude -p` has no temperature,
Gemini ran at 0. Only Claude's replies need the text around the JSON cut off.

### Stored Gemini answers

| run | shots | prompt | batch | registry text | like for like with |
|---|---|---|---|---|---|
| 13 Dec film-wide pass (0045) | all 2,070 | v1 | 1 | the Mac's | arm `v1_b1` |
| 6 Dec window run (0045, `cast_run1.json`) | 1284-1321 | v1 | 38 | the Mac's | arm `v1_window` |
| 20 Dec trial (0052 addendum) | 269-425 | v2 | 40 | its own new stage 3 roster | **nothing here** |

- The 13 Dec answers are read from the registry they were applied to, in that job's Manager archive.
  Gemini refused 97 of 2,070 shots there; those keep stage 3's text cast. That is what the step
  delivers, so it is scored as Gemini's answer. Which 97 was not kept.
- The 20 Dec trial is the only stored Gemini run on today's prompt (v2). Its registry and raw replies
  are not reachable from this job. Its published counts are quoted, never called like for like.
- So the model effect is measured on prompt v1. How Opus does on today's prompt is measured
  without a matching Gemini run.

### Arms (all Opus)

| arm | prompt | shots per call | calls | for |
|---|---|---|---|---|
| `v2_b40` | v2 | 40 | 38 | the step as it is today |
| `v2_b40_repeat` | v2 | 40 | 38 | run-to-run variation |
| `v2_b6` | v2 | 6 | 155 | batch effect |
| `v1_b1` | v1 | 1 | 376 | model effect, against 13 Dec |
| `v1_window` | v1 | 38 | 1 | model effect, against 6 Dec |

Batches are cut from shot 0 as the step cuts them; only batches holding a labelled shot are asked.

### Labels, and what is fresh

**Not fresh** (0056 already scored Opus on these, with another prompt; I know those results):

- 0045: the full cast of 38 shots. Made before any cast pass existed, so not tilted to either model.
- 0052 and its trial extras: `wrong` and `possible` entries, and 36 shots with Uncle Owen. **Tilted
  against Gemini**: they were picked from names Gemini's own passes gave, so they hold its known
  mistakes and none of Opus's. A win here alone proves little. `general_willard` entries are left
  out: this registry has no such entry.

**Fresh:**

- `fresh_labels.json`: the full cast of 60 random shots that no label set covers, from the 38
  batches (film-wide except where no batch falls). Labelled from the same 4 frames before any call.
  **Weakness: the labeller is Opus 5.6 too**, so a mistake both make counts as right.
- Plot limits (`PLOT` in `trial.py`): a name is impossible in a shot if the story rules it out
  (Obi-Wan after his death, Han before the cantina, rebel pilots before Yavin). Fixed from the plot
  with boundary shots checked, so no model's eyesight decides them. They catch only gross errors,
  and are counted on shots with no earlier label.

I looked for labels made by a person or another model family and found none: 0045, 0052 and the
trial extras were all made by Claude agents. 0030's list of wrong Owen and Beru tags is the same
fact as a plot limit. 0050's 12 probe labels name speakers, not casts.

### Metrics

- **Exact**: the answer's cast equals the label's (names marked unsure are ignored). On the 60, on
  0045's 38, and on both (98).
- **Wrong names repeated**, **possible names kept** (the four look-alike pilots left out, as in 0056),
  **Owen found**, **plot-impossible names on unlabelled shots**, **unanswered shots**.
- Paired exact (McNemar) test on shots only one side got right.

### Pass line

**Yes** needs all of:

- L1. Model effect: `v1_b1` beats Gemini's 13 Dec pass on exact over the 98, p < 0.05, and is not
  behind on the fresh 60 alone.
- L2. Today's step, at batch 40 or batch 6: exact on **>= 88 of 98**, and **>= 35 of 38** on 0045 (its
  own line, which Gemini missed by one).
- L3. Same arm as L2: repeats **<= 10%** of the wrong names, finds Owen on **>= 30 of 36**, keeps
  **>= 85%** of the possible names, and has no more plot-impossible names on unlabelled shots than
  Gemini's 13 Dec pass has on the same shots.
- L4. Stable: the repeat gives the same cast on **>= 90%** of all shots asked, and its exact count is
  within 3 of 98.
- L5. **<= 1%** of shots unanswered.

**No** if Opus is behind Gemini on exact over the 98 in `v1_b1`, or neither batch size meets L2 and L3.
Anything else is **not enough evidence**.

Batch effect: `v2_b40` against `v2_b6` on the same shots. If only batch 6 meets L2 and L3, a yes
is for batch 6 only.
