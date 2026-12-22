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

**Pass. Opus 5.6 is a usable cast checker, and better than the existing Gemini cast pass on every
pre-registered comparison.** It caught 238 of the 239 labelled wrong names, saw Uncle Owen on all 36
of his shots, and refused nothing. Its weak spot is telling X-wing pilots apart: treat pilot flags as
"cannot be confirmed", not "wrong".

Run on 22 Dec 2026: 346 labelled shots per arm, 58 calls per arm, no refusals, no unparsed replies.
Observed model in every call's `modelUsage`: `claude-opus-5-6`, effort medium. Lossy spend **$0**.
Tool and scorer were committed ("cast_check: blind visual cast check ...") before the first labelled call. Raw answers:
`answers_named.json`, `answers_anonymous.json`; scores: `calibration.json`.

### Pass line (named arm) [Direct: calibration.json]

| line | needed | named | anonymous (not used for the line) |
|---|---|---|---|
| P1 wrong-name recall, 438 entries | >= 0.85 | **0.996** (238/239) | 0.987 (236/239) |
| P1 precision, possible pilots left out | >= 0.80 | **0.964** (238/247) | 0.922 (236/256) |
| P2 Owen seen on his 36 shots | >= 30 | **36** | 36 |
| P2 missing-name flag recall, 0045 | >= 0.80 | **1.00** (10/10) | 1.00 (10/10) |
| P3 refused or unparsed | <= 5% | **0%** | 0% |

Also reported:

- Precision on all 438 entries: 0.728 named, 0.722 anonymous. This would have missed 0.80, so **the
  pass depends on the pilot amendment**, which was committed before any labelled call.
- Flagging everything would score precision 0.679 with the possible pilots left out (0.546 on all
  438), so precision alone says little. The sharper number is how often it flags a "possible"
  entry that is not a pilot: 9 of 113 named, 20 of 113 anonymous.
- Missing-name flag precision on 0045: 10/12 named, 10/11 anonymous.
- Unsure: 15 of 438 entries named (10 are the Jawa entry), 21 anonymous.

### Against the Gemini cast pass

| | Gemini `cast` | Opus named | Opus anonymous |
|---|---|---|---|
| (i) 0045 window, exact | 34/38 | 36/38 | 37/38 |
| (ii) 269-425: wrong names caught | 33/38 | 38/38 | 38/38 |
| (ii) 269-425: possible names wrongly dropped | 1/11 | 0/11 | 0/11 |
| (iii) Owen found | 24/36 | 36/36 | 36/36 |

The anonymous arm sees what Gemini sees (ids and descriptions, no names) and still wins all three, so
the gain is not only from knowing the film by name. It is not a clean model-against-model test:
Gemini's (ii) and (iii) used v7's registry text and batches of 40 shots, Opus the Mac registry and
batches of 6.

### Wrong names, per character

"False flags" are flags on entries labelled possible. Columns 2-5 are the named arm.

| character | recall | precision | false flags / possible | unsure | anon recall | anon false flags |
|---|---|---|---|---|---|---|
| aunt_beru | - | - | 0/11 | 0 | - | 0/11 |
| c_3po | - | - | 0/4 | 1 | - | 1/4 |
| chief_jawa | - | - | 0/10 | 10 | - | 0/10 |
| general_dodonna | 59/59 | 59/62 | 3/13 | 1 | 57/59 | 13/13 |
| general_motti | 7/7 | 7/7 | - | 0 | 7/7 | - |
| general_willard | 41/41 | 41/44 | 3/5 | 1 | 41/41 | 3/5 |
| grand_moff_tarkin | 41/41 | 41/44 | 3/42 | 0 | 41/41 | 3/42 |
| han_solo | 13/13 | 13/13 | - | 0 | 13/13 | - |
| luke_skywalker | 1/1 | 1/1 | 0/2 | 0 | 1/1 | 0/2 |
| obi_wan_ben_kenobi | 23/23 | 23/23 | - | 0 | 23/23 | - |
| princess_leia_organa | - | - | 0/1 | 0 | - | 0/1 |
| r2_d2 | 8/8 | 8/8 | - | 0 | 8/8 | - |
| red_four | 29/29 | 29/52 | 23/23 | 0 | 29/29 | 22/23 |
| red_leader | 1/1 | 1/20 | 19/21 | 2 | 1/1 | 19/21 |
| red_six | 14/14 | 14/30 | 16/16 | 0 | 14/14 | 16/16 |
| red_three | 1/2 | 1/23 | 22/26 | 0 | 1/2 | 14/26 |
| uncle_owen | - | - | 0/25 | 0 | - | 0/25 |

### Who it saw, per character, 0045 window (named arm)

| character | recall | precision |
|---|---|---|
| c_3po | 1/1 | 1/1 |
| chewbacca | 11/11 | 11/11 |
| han_solo | 11/11 | 11/12 |
| luke_skywalker | 13/13 | 13/13 |
| obi_wan_ben_kenobi | 6/6 | 6/6 |
| princess_leia_organa | 12/12 | 12/12 |
| r2_d2 | 1/1 | 1/1 |
| stormtrooper | 15/15 | 15/16 |

### Looking at the disagreements

I looked at the frames after scoring. Not blind, and I am the same model as the checker, so this is
weaker evidence than the labels. No score was changed.

- All 9 non-pilot false flags of the named arm look right to me [Inferred]: Tarkin is not in the frames of 578, 579 or
  580; Dodonna is not in 1643, 1644 or 1973; nobody matching Willard is in 1595, 1680 or 1772.
  "Possible" meant only that the role could be there.
- The one wrong name it did not flag (1745 `red_three`) looks like a label error: a moustached pilot
  fitting that role fills the first frame [Inferred].
- 1315: a stormtrooper is visible behind Luke in two frames, and the 0045 truth lacks it. 1312: a tiny
  figure in a dark vest; it cannot be settled from the frames.
- Many pilot flags are on wide hangar shots with only distant ground crew (1661, 1669), where no
  named pilot can be made out. In cockpit shots it often picks a different pilot than the cast list does,
  and nothing here says which is right.
- Missing-name flags outside 0045 have no labels. In the 60-shot trial below it raised 17 on 13 shots:
  11 clearly right, 3 plausible (1582 Luke, 698, 1241), 3 I could not settle (1254, and 1849 twice:
  helmeted or dark).

### What this does not show

- **The labels are easy ones.** "Wrong" means the role cannot be in that setting. A subtler mistake,
  such as a swap between two men in the same scene, is barely tested. Expect lower recall there.
- **The labels were made by an agent by eye**, not by a person, and may share the checker's blind spots.
- **Jawas**: the named arm answered "unsure" on all 10 `chief_jawa` entries (it will not say which
  Jawa is the chief), so it never flags them. The anonymous arm saw a Jawa on all 10.
- **Duplicate registry entries** (`red_two` and `red_two_wedge_antilles`) can give false flags for one
  of the two.
- **Film knowledge**: with names given it may lean on knowing Star Wars. The anonymous arm's near-equal
  score suggests this matters little here; a less famous title is untested.
- One run per arm; run-to-run variation was not measured.

## The command

```bash
uv run python tools/cast_check.py ENCODE_DIR --out REPORT_DIR --sample 200
```

- Reads `characters.json`, `shots.json`, `manifest.json` and `keyframes/` from ENCODE_DIR and never
  writes there (it refuses a REPORT_DIR inside it). Run it where `claude` is logged in. If the encode
  is on another machine, copy those four over first.
- Half the sample is spread evenly over the film: **use that row for a film-wide rate**. The other
  half tops up characters with few sampled shots, so its rate runs high by design.
- Writes `answers.json` and `report.md` (rates, per character, every flagged shot). Re-running the
  same command resumes; use a new REPORT_DIR for a new encode.
- Tried end to end on the Mac's old `star_wars_iv_v2` encode with `--sample 60`: 10 calls, 25 s with
  4 workers (load average 16-22 on 18 cores). 200 shots is about 34 calls.
- Reading it: non-pilot wrong-name flags were right 193 of 202 times by the labels, though the true
  share depends on how many names are wrong in the encode being checked. Look at the frames of a few
  flags before acting.
- It only flags (ADR 0011). Never edit a cast list from the report: fix the encode step, re-run it,
  then check again.

## Addendum (23 Dec 2026): the 200-shot sample on sw4_v10, and does a sample tell the truth?

The command above, run unchanged on a copy of `sw4_v10`: 200 shots, 34 calls, 81 s (load average
24-29 on 18 cores), 0 refused, observed model `claude-opus-5-6`, **$0**. [Direct]

**v10 does not pass: about 1 shot in 4 has a flag.** Research
[0061](../0061-sw4-v10-full-cast-check/README.md) checked every v10 shot while this job was waiting, so
use its rates, causes and fixes (Steady `1492a5fc`). What this run adds is a check of the method, since
0061 is a separate run of the same checker on the same encode.

**The sample gave the right picture.** The even half against the whole film [Direct: v10_sample.json]:

| | even sample, 100 shots | whole film, 2,070 shots (0061 run) |
|---|---|---|
| Shots with any flag | 27 (27%) | 517 (25%) |
| Wrong names, of names cast | 14/130 (11%) | 342/2,720 (13%) |
| Shots missing a name | 19 (19%) | 353 (17%) |
| Han missing, of shots he is seen in | 7/15 | 153/285 |

X-wing pilots are included here, so the film column is a little higher than 0061's headline rates.
100 shots is a small sample: 11 shots with a wrong name means anywhere from 6% to 19% (Wilson, 95%).
The top-up half flags 62 of 228 names (27%); it over-samples rare characters, so it is not a film rate.

**Two runs mostly agree** on the same 200 shots [Direct]:

| | flagged by both | this run only | 0061's run only |
|---|---|---|---|
| Wrong names | 75 | 1 | 3 |
| Missing names | 39 | 7 | 6 |

Wrong-name flags are repeatable. Missing-name flags are less so: most of the 13 that changed are
pilots, or people who are dark, from behind or partly in frame. 175 of 200 shots got exactly the same names.

**Frames.** I looked at every flagged shot. 73 of the 76 wrong-name flags look right, 1 looks false
(1438 `c_3po`, a gold figure by the ramp) and 2 I cannot settle (225, 1163). Of the 46 missing-name
flags, 34 look right, 9 I cannot settle, and 3 look false (1244 and 1798 `luke_skywalker`, 1796
`red_six`). Same limit as before: I am the same model as the checker and saw the flag first. [Inferred]

**So:** 200 shots (about 1.5 minutes) is enough to say "not ready". To pass an encode or to rank
causes, check every shot (`--sample 2070`, about 10 minutes, also $0).

Keyframe files are numbered from 1 and shots from 0, so shot 585 is `0586-*.jpg`. Use
`encode.shot_keyframes` when looking at frames by hand; my first look was off by one and was redone.

Files: `v10_sample_answers.json`, `v10_sample.json`. To redo the comparison:
`uv run python docs/research/0056-opus-visual-cast-check/v10_sample.py ENCODE_DIR docs/research/0056-opus-visual-cast-check/v10_sample_answers.json`
