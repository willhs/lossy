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
