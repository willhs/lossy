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

## Result

> **Corrected by [0060](../0060-sceptical-check-cast-and-speakers/README.md) (22 Dec 2026).** The counts below
> reproduce, but the lead is less certain than this note says. It comes from the 60 shots Opus labelled itself;
> on the other 38 it is 36 against 35. On the script's speaker labels, at the window the speaker step uses,
> Opus's casts are no better than Gemini's. **0060 advises not building the backend yet.** Changed lines are
> marked "0060".

**The pre-registered answer: yes, as an optional backend at the step's own batch of 40.** Every line of the pre-registered rule
held. Shown exactly what Gemini was shown, Opus got 93 of 98 shots exactly right and Gemini 84.
**But do not swap an Opus cast into SW4 as it stands:** on today's prompt it left out General Dodonna
and every rebel pilot in all 1,520 shots asked (see "What it loses").

Run on 22 Dec 2026: 608 calls, no refusal, no unusable reply, no shot unanswered. Every call's
`modelUsage` says `claude-opus-5-6`. Two arms hit the subscription's 5-hour limit and were resumed
after it reset. Every saved answer was kept; the few batches in flight at that moment were not saved,
so they were asked again without their first answer being seen. Scores: `scores.json`. Answers: `answers/`.

### Pass line [Direct: scores.json]

| line | needed | got | |
|---|---|---|---|
| L1 model effect, `v1_b1`, exact of 98 | beat Gemini, p < 0.05 | 93 against 84, p = 0.035 | held |
| L1 fresh 60 alone | not behind | 57 against 49 | held |
| L2 today's step at batch 40, exact of 98 | >= 88 | 90 | held |
| L2 0045 window | >= 35 of 38 | 36 | held |
| L3 wrong names repeated | <= 10% | 0 of 198 | held |
| L3 Owen found | >= 30 of 36 | 36 | held |
| L3 possible names kept | >= 85% | 92 of 108 (85.2%) | held **by one name** |
| L3 plot-impossible names, 1,204 unlabelled shots | <= Gemini's | 0 against 67 | held |
| L4 same cast on a repeat | >= 90% | 1,487 of 1,520 (97.8%) | held |
| L4 exact count on a repeat | within 3 | 90 and 90 | held |
| L5 unanswered | <= 1% | 0 | held |

0060, on two L3 rows: 105 of the 198 wrong names and 17 of the 67 plot-impossible ones are Dodonna or pilots,
whom Opus never names on this prompt, so it could not fail on them. On the rest it is 0 of 93 (Gemini 10), and
0 against 43 plot-impossible names that Gemini's own pass added.

### Model effect: same prompt, registry text, frames and batch

| | Opus | Gemini |
|---|---|---|
| one shot per call: exact, fresh 60 | **57** | 49 |
| one shot per call: exact, 0045's 38 | 36 | 35 |
| one shot per call: missing / extra names, all 98 | 0 / 5 | 4 / 12 |
| one shot per call: known wrong names repeated (tilted against Gemini) | 1 of 198 | 14 of 198 |
| one shot per call: Owen found (same tilt) | 36 of 36 | 20 of 36 |
| 38 shots per call, 0045 window: exact | 36 | 34 |

- The fresh shots carry the result (10 shots only Opus got right, 2 only Gemini, p = 0.039). On the
  0045 window the two are level. 0060: the gap over all 98 is 9.2 points, 95% interval 1.2 to 22.7 by 40-shot
  stretch; three of the 10 (68, 79, 632) are arguable, and without them p = 0.18.
- Gemini's typical mistake is putting a named person on a stranger: Owen on two Yavin extras (1588,
  1678), Obi-Wan in a cantina crowd (674). On the 1,520 shots, 43 Owens and 30 Obi-Wans are outside the
  part of the story they are in; its own pass added all 43 Owens but only 9 of the Obi-Wans (0060: this line said
  "film-wide", where the counts are 49 and 38).
- Of Gemini's 128 plot-impossible names on the 1,520 shots, 97 were added by its own pass and 31 were
  there before it.
- Refusals do not explain the gap: none of the 14 shots Gemini got wrong still had its old cast,
  which a refused shot would. Refusing 97 shots film-wide is still a cost only Gemini had.

### Batch effect: today's prompt

| | batch 40 | batch 40, repeat | batch 6 |
|---|---|---|---|
| exact, 98 | 90 | 90 | **93** |
| exact, fresh 60 | 54 | 54 | 57 |
| Owen found | 36 | 36 | 34 |
| possible names kept, of 108 | 92 | 92 | 90 |
| calls, for the same labels | 38 | 38 | 155 |

- The batch makes little difference: 3 shots of 98 (p = 0.25). So 0056's lead did not come from its
  small batches.
- Batch 6 **misses** L3 (83.3% of possible names kept, 85% needed). Batch 40 passes with 85.2%. Two
  names apart: read that line as "both about 84%".
- Two of batch 40's extra misses are 1054 and 1090: having seen Luke and Han put stormtrooper armour
  on, it names them under the helmets and drops `stormtrooper`. That is true to the story, but the
  label wants the trooper, and the decoder would be told to draw their faces.
- On today's prompt at batch 40 the lead over Gemini's stored pass (90 against 84) could be chance
  (p = 0.24), and that comparison is not like for like: the prompts and batches differ.

### Against the 20 Dec trial, not like for like

The only stored Gemini run on today's prompt kept 5 of 38 wrong names on 269-425 and found Owen on 24 of
36 shots. Opus at batch 40 repeated 0 of all 198 and found Owen on 36. The trial used its own registry,
with a different description of Owen, so this is context and not a measurement.

### What it loses

On today's prompt Opus never uses `general_dodonna` or any of the nine pilots, at either batch size.
Gemini's stored pass gave them 239 entries on the same 1,520 shots.

- **It is the prompt and the registry, not eyesight.** On the old prompt Opus gave Dodonna 8 shots and
  pilots 28, of 376. Today's prompt adds "none of these" and "being the same sex and roughly the same
  age is NOT enough".
- **Dodonna's registry text is wrong**: "short, grey hair ... strong jawline ... stocky", with no beard.
  Opus describes him in the briefing as "older man with grey-white hair and a full white-grey beard" and
  calls him a stranger. I looked at the frames: he is on screen in at least 9 of the 13 "possible"
  shots it dropped [Inferred: my eye, after scoring]. Tarkin, dropped on 578-580, is not in the frames
  of 578 and 580, so those look right (0056 says the same of all three).
- **The pilots' texts are near-identical**, so refusing to pick is honest, and most of Gemini's pilot
  names cannot be trusted either: it called Luke "Wedge" in both labelled cockpit shots (1913, 1917).
- **Why it matters** [Inferred from the code, not run]: later steps read the cast. A character with no
  shots has no frames for `identity`, and stage 4 only offers a line the characters cast nearby, so
  the pilots' battle lines could not be given to them.
- Whether Gemini on today's prompt loses them too is unknown. It dropped Chief Jawa in the 20 Dec trial
  for the same kind of reason. Check this on tonight's re-encode, which runs that prompt.

This showed up only because I looked past the pass line: the rule left the four look-alike pilots out of
"possible names kept", and the 98 fully labelled shots hold no scored pilot or Dodonna.

### How far to trust this

- **The fresh labels were made by the model under test.** Gemini's errors on them are mostly gross
  (Owen at Yavin), which limits the risk, but nobody independent has checked them.
- Some misses are probably my labels: a trooper is visible in the distance in 1241. I changed none.
- The plot limits need no one's eyesight and point the same way, but catch only gross errors.
- One film, which both models may know. The names were hidden; the faces were not.
- The p-value behind L1 rests on 15 shots. 0060: the direction is well supported, the size is not.
- 0060: Owen's 36 shots and 49 of the 198 wrong names are in 269-425, where prompt v2 was tried, so v2 scores
  there are not a fresh test for either model.
- Effort was medium only.

## Recommendation

> **Superseded by [0060](../0060-sceptical-check-cast-and-speakers/README.md):** keep Gemini, and
> do not build this until a replay on sw4_v10's registry, scored on labels Opus did not make, brings Dodonna and the pilots back.

**Yes: add it as an opt-in backend, default unchanged.** It is as good or better on the main cast, never
refused a frame, and costs no API money. Before its output feeds a render:

1. Fix the descriptions the cast step is given (Dodonna's beard, pilots that differ), by fixing stage 3.
   Never by hand (ADR 0011). This would help either model.
2. Re-run the cast and check that Dodonna and the pilots have shots.

Nothing here is a reason to stop or change tonight's re-encode.

### The smallest change (not built)

1. **One setting**: `LOSSY_CAST_BACKEND=gemini` (default) or `claude-cli`, read in `config.py`.
2. **One shared caller**: move `call_claude` out of `tools/cast_check.py` into a small module, with the
   system prompt and model as arguments. `cast_check.py` then imports it.
3. **`encode._cast_batch`** picks the caller. Prompt, registry text, frames, batch, parser, halving of
   refused batches and `apply_cast` stay as they are. The Claude side needs three things:
   - cut the reply to its outer `{...}` before parsing;
   - skip `_require_gemini_client`;
   - treat a usage-limit error as "stop, resume later", not as something to retry three times.
4. **`cast_pass.json` must record the model that answered.** `_resume_cast_log` compares `ENCODE_MODEL`
   today, so without this an interrupted Gemini run could be finished by Opus unnoticed.
5. Tests with a fake `claude` on PATH, and one line in the docs.

Only `cast` changes. Every other encode step still needs Gemini.

### Without a Claude subscription

They change nothing: Gemini stays the default, with their own key (v3's film-wide cast cost $6.92).
Opus through the paid API would take the same prompt, but costs more: the CLI put these 38 calls at $10.17
at list price, so about **$14** for a film's 52. It would need its own small caller, because
`call_claude` removes API keys on purpose. Not worth building until someone asks.

### What it costs on the subscription

A film is 52 calls. The 38 here took about 3 minutes with 8 at once. All five arms together were $46 at
list price and, on top of other work, used up a 5-hour window that was 72% full. By that measure one
film pass is roughly a tenth of a window [Inferred].

## Re-running

```bash
T=docs/research/0058-opus-cast-backend-trial
uv run python $T/trial.py plan                          # calls per arm
uv run python $T/trial.py ask v2_b40 --workers 8        # resumes; answers/ already holds every arm
uv run python $T/trial.py score GEMINI_AFTER.json       # writes scores.json, no call
uv run python $T/checks.py GEMINI_AFTER.json GEMINI_BEFORE.json   # the after-the-fact checks
```

The two Gemini files are `recheck_characters_current.json` and `recheck_characters_backup.json` in Manager
job `d8659ee7`'s archived evidence.
