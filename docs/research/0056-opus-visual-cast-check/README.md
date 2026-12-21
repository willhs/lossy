---
id: 0056-opus-visual-cast-check
type: note
purpose: "Can Claude Opus 5.6, shown a shot's keyframes and the character registry but not the pipeline's answer, flag wrong and missing people in a cast list well enough to check a new encode before the ~$40 SW4 render? Pre-registered pass line, calibrated on existing eye labels, $0."
scope: ["research", "encode", "cast", "star-wars", "qa"]
tags: ["research", "cast", "characters", "opus", "calibration", "no-manual-tweaks", "star-wars"]
related:
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0055-encode-changes-pre-reencode-review/README.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# A $0 visual cast check with Opus 5.6

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `cdf65439`. Spend **$0** of Lossy budget: the model runs through `claude -p` on the
Claude subscription. No Gemini, RunPod or fal call. Keyframes are read from the Mac's
`output/star_wars_iv_v2/keyframes` (read-only). No frame is committed.

## Pre-registration (committed before any model call on a labelled shot)

### Question

v7's per-shot cast list had a wrong person in 201+ shots (0052). A re-encode (v10) is being made
with the task 0026 fixes. Before paying for the render, can an independent model check a sample of
the new cast lists and say how many entries are wrong or missing? The check only flags. It never
edits a cast list (ADR 0011): its output is an evaluation, like the eye labels.

### The check (`tools/cast_check.py`)

- One `claude -p --model claude-opus-5-6` call per batch of up to 6 shots (sorted by index, so a
  batch is usually a run of neighbours), no tools, a fixed system prompt, `--setting-sources ""`.
- Input: the registry (one id per character, its display name and its `description`) and 4
  keyframes per shot, evenly spread (the cast step's own `shot_keyframes`). **Never** the shot's
  cast list, its `subjects` text, or any label.
- Output per shot: `seen` (registry ids visibly on screen in at least one frame), `unsure` (ids
  that may be there but cannot be told), `strangers` (count of people who match no entry), and a
  refusal flag. The observed model is read from the reply's `modelUsage` and recorded.
- Comparing with a cast list, per shot the model answered:
  - **wrong-name flag**: a cast entry the model put in neither `seen` nor `unsure`;
  - **missing-name flag**: a `seen` id the cast list lacks;
  - an entry in `unsure` is never a flag (reported as a count).
- Arms. **Primary: named** (display names given). The check is QA, not an encode input, so world
  knowledge of the film is allowed to help it; this is a stated limitation for less famous titles.
  **Secondary: anonymous** (ids and descriptions only, as the `cast` step sees them), reported,
  not used for the pass line.

### Calibration registry

The labels name v7's roster, which lives only on budgie (out of bounds). The Mac's
`output/star_wars_iv_v2/characters.json` is an automated stage 3 roster holding every labelled
name except `general_willard`, whose entry is taken from the same dir's
`backup_encode_20260804/characters.json`. Both are encode outputs; neither was hand-edited.

### Labels (evaluation only)

1. 0052 `cast_labels.json`: 385 v7 cast entries, 228 `wrong` (cannot be in the shot), 157 not
   wrong ("possible", not verified right), and `stand_ins.uncle_owen`: 36 shots where Owen is on
   screen and v7 lacks him.
2. 0052 `trial_extra_labels.json`: 11 wrong, 43 possible entries (one, 425 `aunt_beru`, is also in
   set 1 with the same label).
3. 0045 `labels.json`: the full set of registry characters on screen in 38 shots (1284-1321), one
   `unsure` name (1311 `han_solo`, not scored).

### Metrics

- **Wrong names** (sets 1+2, 438 entries): a positive is an entry labelled wrong.
  Precision = flagged-and-wrong / flagged; recall = flagged-and-wrong / wrong. Per character too.
  Precision is a lower bound: a "possible" entry may still be wrong.
- **Missing names**: (a) Owen seen on the 36 stand-in shots; (b) on 0045, flags against the Mac
  map's shot lists (the "before" map 0045 scored at 24/38): missing = truth minus map; recall and
  precision of the missing-name flags. Also per character: precision and recall of `seen` against
  the 0045 truth.
- **Refusal / unsure**: share of shots refused or unparsed; share of scored entries in `unsure`.

### Pass line

All must hold (named arm):

- P1. Wrong-name recall **>= 0.85** on the 438 entries, and precision **>= 0.80** on them
  leaving out the 86 "possible" entries of `red_leader`, `red_three`, `red_four` and `red_six`
  (amended before any labelled call: those labels mean only that the role could be there, and
  the four pilots' descriptions are near-identical, so a right "cannot tell which pilot" answer
  would count as a false flag). Their `wrong` entries stay in. Precision on all 438 is reported
  too.
- P2. Owen seen on **>= 30 of 36** stand-in shots, and 0045 missing-name flag recall **>= 0.80**.
- P3. Refused or unparsed shots **<= 5%**.

### Better than the existing pass?

The Gemini `cast` step (prompt v2, task 0026) is the existing pass. Same shots, same labels:

- (i) 0045 window, exact match of the answer's `seen` set to the truth: Gemini cast pass 34/38.
- (ii) 0052 labels on 269-425 (38 wrong, 11 possible): the trial removed 33 wrong and kept 10
  possible. Opus: wrong-name flags on the 38, false flags on the 11.
- (iii) Owen on his 36 shots: the trial cast him on 24.

For (ii), better means more wrong flagged with no more false flags, or as many flagged with fewer
false flags. Opus is **no better** if it beats Gemini on none of (i)-(iii); then the
note says so and stops (no documented command). Otherwise it is a usable second opinion and,
if the pass line holds, gets one documented command for a ~200-shot stratified sample.

## Result

(pending)
