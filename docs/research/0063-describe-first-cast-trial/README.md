---
id: 0063-describe-first-cast-trial
type: note
purpose: "Which model and call shape should cast the film? Gemini 3.5 Flash-Lite and 3.8 Flash, today's one call against describe-then-match, on 101 bad and 153 good shots of sw4_v10 ($1.63), after a free trial on Claude. Rules set first."
scope: ["research", "encode", "cast", "star-wars"]
tags: ["research", "cast", "characters", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0061-sw4-v10-full-cast-check/README.md"
  - "research/0058-opus-cast-backend-trial/README.md"
  - "research/0060-sceptical-check-cast-and-speakers/README.md"
  - "tasks/0028-describe-first-cast-step/plan.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Describe first, match second: which model and call shape should cast the film

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Two trials on the same shots: a free one on Claude (task `dd70b4e4`, 24 Dec 2026) and the paid one on
Gemini (task `1492a5fc`, 26 Dec). No render, and no frame committed.

## Answer

**Cast the film with `gemini-3.8-flash` and today's one call. Leave `--describe-first` off.**
[Direct for these 260 shots: `report.json`; Inferred for the whole film]

- On the 101 worst shots, 3.8 Flash with one call had a main-character error on **3** (3.5
  Flash-Lite: **68**). On the 153 shots v10 had right it made 4. Han was missing from **0 of 66** (v10: 49).
- **Two calls helped neither model.** They made 3.5 Flash-Lite much worse on shots that were right.
- **By the letter of the bars, no Gemini option clears all three.** 3.8 Flash with one call misses
  one: Darth Vader is wrong on 3 of the 20 shots it is cast in (15%, bar 10%). Those three are
  one dark shape at a frame edge that I had already called arguable in the Claude trial. That was a
  look after scoring, so the rule's answer stays "none does". I would still pay for the re-run.
- **Full re-run of the cast step: about $4.60 to $13 up to 31 Dec, double from 1 Jan 2027.** It needs
  Will's OK and has not been started.
- Trial spend: **$1.63 of $2** (81 ledger rows, all served as Flex).

### Results

One run each. "Worst" and "right" count shots with at least one main-character error. `trial.py report` makes the table's numbers (`report.json`);
`scores_gemini-*.json` holds the detail and the ledger totals per arm.

| Model, shape | Worst (of 101) | Right in v10 (of 153) | Projected share of the film | Han missing (of 66) | Main names over 10% wrong | These 260 shots | All 2,070, straight-line |
|---|---|---|---|---|---|---|---|
| v10 as shipped (3.1 Flash-Lite, one) | 101* | 0* | 17.8% | 49 | Luke, Obi-Wan | - | booked $3.41 |
| 3.5 Flash-Lite, one call | 68 | 10 | 17.4% | 43 | Han, Luke, Obi-Wan, Leia | $0.18 | $1.47 |
| 3.5 Flash-Lite, two calls | 54 | 41 | 31.6% | 54 | Han, Obi-Wan | $0.23 | $1.86 |
| **3.8 Flash, one call** | **3** | **4** | **2.7%** | **0** | Vader (3 of 20) | $0.58 | $4.62 ($9.24 from 1 Jan) |
| 3.8 Flash, two calls | 7 | 4 | 3.4% | 0 | Vader (3 of 20), Obi-Wan (6 of 42) | $0.64 | $5.06 ($10.12) |
| Claude Opus, one call ($0) | 0, 0 | 3, 3 | 1.6% | 0 | Vader (3 of 20) | - | - |
| Claude Opus, two calls ($0) | 3, 2 | 1, 0 | 1.1%, 0.4% | 0 | none | - | - |

\* v10's shots were chosen by its own result, so these two are not a measurement.

95% intervals (Wilson) for 3.8 Flash with one call: worst 3.0% [1.0-8.4], right 2.6% [1.0-6.5].

### Does the second call help?

Two calls minus one on the worst shots, by the rules below:

| Model | Difference | 95% interval | New errors on the 153 | By the rules |
|---|---|---|---|---|
| 3.5 Flash-Lite | -13.9 points | -40.2 to +8.7 | 10 to 41 | **does not help** (new errors up by more than 3) |
| 3.8 Flash | +4.0 points | -5.7 to +18.6 | 4 to 4 | **does not help** (favours one call) |

- **3.5 Flash-Lite copies, and stopping the copying did not fix it.** With one call its "looks" held only
  the entry's own words for 63 of 70 people; with two calls for 1 of 71. But the matcher, working
  from text alone, then gave Han to X-wing pilot entries (in 41 of the 54 shots that missed him), and
  all 18 bare-faced-lead-in-armour shots were wrong (14 with one call). The bare-face rule did
  nothing for it.
- **3.8 Flash barely copies with one call** (11 of 66), so there is little for the second call to fix.
  On the bare-faced shots two calls got 18 of 18 and one call 16. But two calls called General
  Dodonna "Obi-Wan" in six shots of one batch, which one call did not.

### What 3.8 Flash got wrong

I looked at the frames after scoring. [Inferred: my eye. This changes no score]

| Shots | One call | Two calls | My reading |
|---|---|---|---|
| 582, 584, 586 | adds Vader | the same | arguable: a dark shape at the frame edge |
| 236 | adds C-3PO and R2-D2 | the same | arguable: near-black machinery |
| 1128 | adds Leia | the same | a real error |
| 1234, 1238 | adds Chewbacca | right | a real error |
| 1235 | adds Luke | the same | cannot tell who it is |
| 1586-1598 (6 shots) | right | adds Obi-Wan | a real error: it is Dodonna |

Under "every name but pilots", one call also misses Motti in 10 shots, the registry fault found before.

### The full re-run

- **Cost.** $4.62 is a straight line from 260 shots, so it is a floor. v10's cast was booked at $3.41,
  about 2.9 times a straight line on its own tokens: 28 of its 90 batches had refusals and were asked
  again in parts, against 1 of the 12 batches here. The same factor gives about $13, much of it holds
  for refused calls that may not be billed. **A $14 cap before 1 Jan covers it.** After that 3.8 Flash
  costs double: about $9 to $26.
- **Refused shots** keep stage 3's text cast. v10 had 73. None of the trial's 260 shots went
  unanswered, so the projected 2.7% leaves them out. 0061 found errors in 12 of them (0.6%).
- **Then** run the steps that read the cast again (identity, costumes, stage 4, style, voices; about
  $0.40 for v10) and the full check, `tools/cast_check.py`, which is $0. The bars are judged on that.
- The cast step itself, on a copy of v10 with stage 3's registry. The pieces ran in this trial; this
  exact command has not been run:

```bash
cp -R $HOME/lossy-encode/sw4_v10 $HOME/lossy-encode/sw4_v11
cp $HOME/lossy-encode/sw4_v11/characters.pre_cast.json $HOME/lossy-encode/sw4_v11/characters.json
LOSSY_ENCODE_MODEL=gemini-3.8-flash uv run python docs/research/0050-sw4-automated-name-free-encode/run_encode.py \
    --tier flex --cap 14 --ledger $HOME/lossy-encode/sw4_v11/cast_ledger.jsonl -- \
    encode.py cast $HOME/lossy-encode/sw4_v11 --batch 20 --workers 4
```

### Limits

- One run per arm. Gemini can answer differently the second time.
- The reference answers are Claude's (0060). That a different model family agrees on 98 of the 101
  worst shots makes them more believable, but an error both share is still invisible.
- The trial's flags were not confirmed on frames the way v10's were.
- 260 shots of one film, chosen where v10 failed. The projection weighs them back to the whole film,
  and the hard scenes it did not sample are unmeasured.
- No fresh 3.1 Flash-Lite arm. 3.5 Flash-Lite still errs on 68 of the same shots, so the gain is the
  model and not a second roll of the dice.

## The free trial on Claude (24 Dec, $0)

Limits: **$0**, no Gemini, RunPod or fal call, no key read. Claude runs through `claude -p` on the
subscription.

**This trial does not show that two calls help.** By the rules set in advance: on Claude there was **no room to
show it**, and the difference on the worst shots favoured one call, which the rules call **"does not help"**.
[Direct: `scores.json`]

- On the 101 worst shots, Claude with **today's one-call prompt** had **0** main-character errors, twice.
  With **two calls** it had 3, then 2.
- On the 153 shots v10 had right, one call made 3 new errors in each run; two calls made 1, then 0.
- **Claude hardly makes the mistake this fix is for.** In these same batches, Gemini's "looks" held only words
  from the registry entry for **74 of 76** people it named. Claude's did for 9 of 62, and with two calls 0 of 62.

So the shape works on Claude and does no clear harm there. Whether it helps Gemini was left to the
paid trial above. I did not tune the prompts after seeing this.

### Scores

Shots with at least one main-character error. Brackets are 95% intervals (Wilson).

| Shots | One call, run 1 | One call, run 2 | Two calls, run 1 | Two calls, run 2 |
|---|---|---|---|---|
| 101 worst in v10 | **0** [0-3.7%] | **0** [0-3.7%] | **3** = 3.0% [1.0-8.4] | **2** = 2.0% [0.5-6.9] |
| 153 right in v10 (new errors) | 3 = 2.0% [0.7-5.6] | 3 = 2.0% [0.7-5.6] | 1 = 0.7% [0.1-3.6] | 0 [0-2.4%] |
| of those, 60 clean stretch | 0 [0-6.0%] | 0 | 0 | 0 |
| of those, 93 neighbours | 3 = 3.2% [1.1-9.1] | 3 | 1 = 1.1% [0.2-5.8] | 0 [0-4.0%] |

Two calls minus one, both runs averaged, whole batches resampled:

| Shots | Difference | 95% interval | Shots only one call got wrong / only two calls (run 1; run 2) |
|---|---|---|---|
| 101 worst | +2.5 points | 0.0 to +5.4 | 0 / 3 (p = 0.25); 0 / 2 (p = 0.5) |
| 153 right in v10 | -1.6 points | -6.7 to +0.8 | 3 / 1 (p = 0.63); 3 / 0 (p = 0.25) |

- **Every name but pilots**: one call 9 and 9 errors on the worst shots, two calls 12 and 11. The 9 are
  Motti, whom neither arm ever names: the registry calls him lean with dark hair, and both saw a
  broad-faced man with receding brown hair. That is a registry fault, as 0058 found for Dodonna.
- **Han**: missing from 0 of the 66 shots he is seen in, in every run. v10 missed him in 49 of them.
- **Bare faces in armour**: all 18 such shots right in both arms, so the new rule was not tested either.
- The code's own rejection never fired: Claude never picked an entry it had marked as disagreeing.
- Each arm gave the same cast on 257 of 260 shots when run again.

### The shots where the arms differ

I looked at the frames after scoring. [Inferred: my eye, and I am the same model]

| Shot | What happened | My reading |
|---|---|---|
| 582, 584, 586 | one call adds Vader | arguable: a dark shape with lit controls at the frame edge |
| 590 | two calls leave Vader out | the same dark edge, which the reference calls Vader this time |
| 236 | two calls add R2-D2, once | arguable: near-black machinery |
| 833 | two calls add Chewbacca, once | arguable: a blurred patch of hair |
| 1128 | two calls add Leia, both runs | a real error: I cannot see her |

So only one of these is clearly wrong, and it is a two-call error. The gap between the arms is
no bigger than the doubt in the reference.

### What this does and does not mean

- **Do not read 0 of 101 as "use Claude".** The reference is Claude's too, so the arms agree with it by
  nature. 0060's advice stands.
- **0061's explanation looks right for Gemini.** Across the whole film, 655 of the 724 people v10 named have
  "looks" made only of the entry's own words. I added this count after scoring, so it was not in the rules.
  It shows the copying is there, not that stopping it fixes the cast.
- **v10's 101 errors are not a fair baseline for the paid trial.** Those shots were picked because that run
  failed on them, so asking Gemini the same thing again may look better by luck. The paid trial
  needs a fresh one-call arm as well.
- Gemini may describe people badly, or match badly from text alone. Nothing here tests either.
- One film, 12 batches, and the two changes (call order and bare-face rule) were tested together.

## Rules (committed before any trial answer)

### Question

With the model held the same, does the two-call shape (`encode.py cast --describe-first`: describe
with no registry, then match and reject what disagrees) put fewer wrong casts on the shots v10 got
wrong, without new errors on the shots it got right?

### What is compared

| arm | calls per batch | prompt |
|---|---|---|
| `one_call` | 1 | today's `CAST_SYSTEM_PROMPT` (v2) |
| `two_call` | 2 | `cast_match.py` (`describe-first-1`), which holds the bare-face rule too |

Both run `encode.py`'s own code, with a stand-in client that sends each request to
`claude-opus-5-6` at medium effort. Same frames, same batches as v10's own cast run, same registry
(`characters.pre_cast.json`, the one v10's cast step was given). Names are hidden from both arms.
Each arm runs twice. Prompts are frozen: no wording changes after this commit.

### Shots (`trial.py plan`)

- v10's batches, ranked by how many of their shots have a **confirmed main-character error** in 0061.
  Taken from the top until there are at least 100 such shots: 9 batches, **101 worst shots**.
- 3 batches drawn at random (seed 63) from the 20-shot batches with no flag at all: **60 clean shots**.
- The **93 neighbours** in the worst batches with no flag are also scored: right answers in hard scenes.

### Scoring

- The reference is 0061's blind `tools/cast_check.py` answers. They never depended on a cast list, so
  they are reused, not asked again. Each arm's cast goes through that tool's `flag_shot`.
- A name whose 0061 flag was judged false or unclear on the frames counts for nobody. Pilots are left out.
- **Main measure**: share of the 101 worst shots with at least one main-character error.
- **New errors**: the same, on the 153 shots v10 had right (60 clean + 93 neighbours).
- Also: every name but pilots, Han's missing rate, errors by 0061's cause, and how often "looks" holds only
  words from the entry it was matched to (0061's copying sign).
- Intervals: Wilson for one arm; for a difference, whole batches resampled, because shots in a batch
  share one answer. Nine batches make that interval rough.

### What counts as an answer

- **Helps**: fewer worst shots with an error than `one_call` in both runs, the 95% interval of the
  difference (both runs averaged) is all below zero, and new errors rise by no more than 3 shots of 153.
- **Does not help**: the average difference on the worst shots is zero or in favour of `one_call`, or
  new errors rise by more than 3 shots.
- **Cannot tell**: anything else.
- **No room to show it**: if `one_call` on Claude already has an error on fewer than 15 of the 101, Claude does
  not make the mistake this fix is for. Then whatever the difference says, this trial cannot show how
  much the shape helps a model that does, and the note must say so first.

### Limits known in advance

- The reference came from Claude, and so do both arms. An error all three share is invisible, and
  Claude will agree with it more than Gemini would. That lifts both arms, not one over the other.
- The real step runs on `gemini-3.1-flash-lite`. No number here predicts its score.
- The worst shots were chosen by Gemini's errors, so any other model looks better on them. Only the
  difference between the two Claude arms means anything, not either arm against v10.
- Two things change at once: the call order and the bare-face rule. Errors by cause show them apart only roughly.
- I made one format test per arm on a batch outside the trial (1240-1259). Both arms named the leads in armour there.

### Run on Claude

72 calls, all `claude-opus-5-6`, none refused, no shot unanswered. $6.07 at list price, $0 paid.

```bash
T=docs/research/0063-describe-first-cast-trial/trial.py
ENC=$HOME/lossy-encode/sw4_v10
uv run python $T ask $ENC one_call run1      # and run2, and two_call; answers/ already holds all four
uv run python $T score $ENC                  # scores.json, no call
```

## Paid trial on Gemini: rules (committed before any Gemini answer)

Steady `1492a5fc`. Will approved **up to $2 of Gemini** on 25 Dec 2026, retries included, not the
full re-run and no render. It replaces the earlier `gemini-3.1-flash-lite` plan: the question is now
**which current model, with which call shape, should cast the film**.

### Models

Flex, Vertex `global`, $ per 1M tokens in / out (thinking is billed as output). Read from Google's
pricing, models and Flex PayGo pages on 26 Dec 2026.

| Model | Price | In the trial |
|---|---|---|
| `gemini-3.5-flash-lite` | $0.15 / $1.25 | yes, the default candidate |
| `gemini-3.8-flash` | $0.375 / $1.875; **double from 1 Jan 2027** | yes, the stronger candidate |
| `gemini-helium` | $0.75 / $3.75 on the Gemini API | **no**: Vertex lists no Flex rate and it is not on the Flex PayGo list, so the ledger refuses it; $2 would not cover it anyway |
| `gemini-3.1-flash-lite` | $0.125 / $0.75 | no: v10's own answers show what it does; shuts down May 2027 |
| `claude-opus-5-6` | $0 | the answers above, reused as a reference only (0060: Claude made the labels) |

### Arms, batches, money

- `one_call` and `two_call` as above, **one run each** (the money does not buy two). "Both runs" in
  the rules above becomes that one run.
- Frozen: both prompts, the 12 batches, the scoring. Call settings are the step's own (temperature 0,
  default thinking and media resolution). The spend gate adds `max_output_tokens` 32768, so that a
  call's hold is a true upper bound.
- Batches are asked in `trial.py plan`'s `order`, worst batches by rank with a clean one after every
  third: 200, 940, 1120, **1540**, 1220, 580, 1580, **1960**, 1860, 820, 900, **960** (bold: clean; 200
  is 40 shots, the rest 20).
- One ledger, `$HOME/lossy-encode/0063_ledger.jsonl`, `--cap 2`. Spent before the first call: $0 (no
  such file).
- Order of spending: (1) batch 200, `one_call`, on each model, to measure its cost (kept as part of
  the run); (2) `gemini-3.5-flash-lite`, both arms, all 12; (3) `gemini-3.8-flash`, `one_call` then
  `two_call`. If the money left cannot cover all 12 in both of its arms, both get the first N of
  `order`, N fixed from the measured cost before any answer is scored, and the models are compared on
  those N only.
- If the cap stops a run, it stops there.

### Judging

- **Does two calls help, per model:** "What counts as an answer" above, unchanged.
- **Projected film-wide error share** = 0.178 x (error share on the worst shots) + 0.822 x (error
  share on the shots v10 had right). 0.178 is 369 of 2,070, v10's shots with a confirmed main-character
  error.
- **Ready bars (0061):** (a) that projected share under 5%; (b) Han missing from under 10% of the
  scored shots he is seen in; (c) no main character with over 10% wrong names, among those cast 20
  times or more in the scored shots. The arms' flags are not checked on frames, so the checker's own
  false flags count against them.
- **Recommendation:** the model and shape with the lowest projected full-film cost that clears all
  three bars, or "none does".

### Command

```bash
T=docs/research/0063-describe-first-cast-trial/trial.py
ENC=$HOME/lossy-encode/sw4_v10
M=gemini-3.5-flash-lite   # or gemini-3.8-flash
uv run python docs/research/0050-sw4-automated-name-free-encode/run_encode.py \
    --tier flex --cap 2 --ledger $HOME/lossy-encode/0063_ledger.jsonl --label "$M one_call" -- \
    $T ask $ENC one_call run1 --model $M [--first N] --workers 2
uv run python $T score $ENC --model $M [--first N] --ledger $HOME/lossy-encode/0063_ledger.jsonl   # no call
```

It uses Google default credentials, so it needs no key. Outside `run_encode.py` a Gemini `--model`
refuses to run.
