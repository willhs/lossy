---
id: 0063-describe-first-cast-trial
type: note
purpose: "Does describing people before showing the registry help the cast step? Claude with today's one-call prompt against Claude with the two-call shape, on the same 101 bad and 153 good shots of sw4_v10. Rules set first, $0."
scope: ["research", "encode", "cast", "star-wars"]
tags: ["research", "cast", "characters", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0061-sw4-v10-full-cast-check/README.md"
  - "research/0058-opus-cast-backend-trial/README.md"
  - "research/0060-sceptical-check-cast-and-speakers/README.md"
  - "tasks/0028-describe-first-cast-step/plan.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Describe first, match second: a free trial on Claude

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `dd70b4e4`. Limits: **$0**, no Gemini, RunPod or fal call, no key read, no render, no
frame committed. Claude runs through `claude -p` on the subscription.

## Answer

**This trial does not show that two calls help.** By the rules set in advance: on Claude there was **no room to
show it**, and the difference on the worst shots favoured one call, which the rules call **"does not help"**.
[Direct: `scores.json`]

- On the 101 worst shots, Claude with **today's one-call prompt** had **0** main-character errors, twice.
  With **two calls** it had 3, then 2.
- On the 153 shots v10 had right, one call made 3 new errors in each run; two calls made 1, then 0.
- **Claude hardly makes the mistake this fix is for.** In these same batches, Gemini's "looks" held only words
  from the registry entry for **74 of 76** people it named. Claude's did for 9 of 62, and with two calls 0 of 62.

So the shape works and does no clear harm, but whether it helps Gemini is still unknown. Only the paid
trial can say. The flag stays off. I did not tune the prompts after seeing this.

## Scores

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

## What this does and does not mean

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

## Run on Claude

72 calls, all `claude-opus-5-6`, none refused, no shot unanswered. $6.07 at list price, $0 paid.

```bash
T=docs/research/0063-describe-first-cast-trial/trial.py
ENC=$HOME/lossy-encode/sw4_v10
uv run python $T ask $ENC one_call run1      # and run2, and two_call; answers/ already holds all four
uv run python $T score $ENC                  # scores.json, no call
```

## The paid trial (Steady `1492a5fc`): needs Will's OK

The same 12 batches (260 shots) on `gemini-3.1-flash-lite`, both arms through the same code, one ledger:

```bash
T=docs/research/0063-describe-first-cast-trial/trial.py
ENC=$HOME/lossy-encode/sw4_v10
for ARM in one_call two_call; do
  uv run python docs/research/0050-sw4-automated-name-free-encode/run_encode.py \
      --tier flex --cap 2 --ledger $HOME/lossy-encode/0063_ledger.jsonl -- \
      $T ask $ENC $ARM run1 --model gemini
done
uv run python $T score $ENC --model gemini   # scores_gemini.json, no call
```

**Expected cost: about $0.90, hard cap $2.** [Inferred]

- v10's cast step was booked at $3.41 for 2,070 shots on Flex, refusals and retries included. That is about $0.43
  for 260 shots, for each arm.
- The second call sends text only, so it adds a few cents, not a second set of frames. 0061 allowed for
  double. A full two-call re-cast should be nearer $3.60 than $7.
- Flex can queue for minutes. `--tier standard` costs twice as much and could reach the cap.
- It uses Vertex and Google default credentials, so it needs no key. Outside `run_encode.py`, `--model gemini` refuses to run.

I ran this exact loop with a fake Google client: 36 calls, all in one ledger, and a low cap stopped it.

**What would count as a yes**: on the 101 worst shots, `two_call` has clearly fewer errors than the fresh
`one_call` (an interval all below zero), and adds no more than 3 new errors on the 153. If the copying
stops but the errors do not fall, the next fix in 0061's list is reference pictures.
