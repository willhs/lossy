---
id: 0061-sw4-v10-full-cast-check
type: note
purpose: "Every shot of the sw4_v10 encode checked with the blind Opus cast checker (0056): wrong and missing names film-wide, per character and by stretch, flags confirmed against the frames, causes in the encode step, and a render or fix-first recommendation. $0."
scope: ["research", "encode", "cast", "star-wars", "qa"]
tags: ["research", "cast", "characters", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0056-opus-visual-cast-check/README.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0058-opus-cast-backend-trial/README.md"
  - "research/0060-sceptical-check-cast-and-speakers/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Every shot of sw4_v10, checked

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `27823a78`. Spend **$0**: `claude -p` on the subscription. The encode dir is only read.

## Answer

**Do not render v10. Fix the cast step first.** [Supported]

- 369 of 2,070 shots (17.8%) have at least one main-character error that I confirmed on the frames.
- The worst one is a lead: **Han is left out of 153 of the 285 shots he is seen in**, and in 47 of
  those the cast list says Uncle Owen instead.
- Re-running the paid encode steps costs **about $3.80**, or up to about $7 if the fix adds a second
  call per batch. The render it protects costs about $39 to $48. Checking the result again with this tool costs $0 and takes about 10 minutes.

## What was run

`tools/cast_check.py` on all 2,070 shots, unchanged: 345 calls, 2,070 answered, 0 refused. Every
call reported `claude-opus-5-6`. The 14 encode files have the same sha256 before and after. [Direct]

## How often the cast list is wrong

Flags, X-wing pilots left out. Brackets are the 95% spread between stretches of film. [Direct]

| | Wrong names | Missing names | Shots with a flag |
|---|---|---|---|
| Everyone but pilots | 325 of 2,694 = 12.1% [8.8-15.5] | 363 of 2,597 = 14.0% [11.3-16.8] | 483 = 23.3% [19.3-27.2] |
| Main characters | 155 of 2,175 = 7.1% [4.6-10.0] | 319 of 2,273 = 14.0% [10.9-17.3] | 396 = 19.1% [15.5-22.8] |
| Others | 170 of 519 = 32.8% [22.1-44.2] | 44 of 324 = 13.6% [7.3-21.4] | 199 = 9.6% [6.8-12.5] |

"Wrong" is a share of the names cast. "Missing" is a share of the names the checker saw.

### Are the flags real?

I looked at the frames for 406 shots. [Direct]

| Flags looked at | Real | False | Can't tell | Real, 95% interval |
|---|---|---|---|---|
| Random 40, all flags | 33 | 1 | 6 | 68-91% |
| The 35 of those that are not pilots | 32 | 1 | 2 | 78-97% |
| All 155 main wrong names | 139 | 0 | 16 | 84-94% |
| All 319 main missing names | 296 | 8 | 15 | 89-95% |

So for main characters at least 139 of 2,175 cast names are wrong (6.4%) and at least 296 of 2,273
are missing (13.0%). For "others" only the random draw was looked at (13 of 14 wrong names real), so
their exact count is an estimate, not a count.

### Per character

| Character | Cast | Wrong | Unsure | Seen | Missing | Confirmed wrong / missing |
|---|---|---|---|---|---|---|
| Han | 140 | 5 | 3 | 285 | **153** | 3 / 146 |
| Luke | 565 | 56 | 15 | 553 | 59 | 48 / 54 |
| Obi-Wan | 266 | 51 | 6 | 226 | 17 | 50 / 15 |
| R2-D2 | 274 | 8 | 7 | 299 | 40 | 6 / 33 |
| C-3PO | 296 | 8 | 4 | 305 | 21 | 6 / 20 |
| Darth Vader | 171 | 19 | 8 | 149 | 5 | 18 / 5 |
| Leia | 258 | 3 | 12 | 257 | 14 | 3 / 14 |
| Chewbacca | 205 | 5 | 11 | 199 | 10 | 5 / 9 |
| Uncle Owen | 106 | **72** | 0 | 39 | 5 | not looked at one by one |
| Stormtrooper | 243 | 56 | 14 | 187 | 14 | |
| Tarkin | 65 | 17 | 1 | 54 | 7 | |
| Chief Jawa | 82 | 15 | 54 | 13 | 0 | |
| Motti | 19 | 9 | 0 | 18 | 8 | |
| Aunt Beru | 4 | 1 | 0 | 13 | 10 | |

### By stretch of film

| Shots | Wrong | Missing | Shots with a flag |
|---|---|---|---|
| 0-199 | 2.7% | 6.1% | 6.5% |
| 200-399 | 1.6% | 11.3% | 18.0% |
| 400-599 | 11.1% | 7.4% | 20.0% |
| 600-799 | 9.7% | 13.2% | 23.5% |
| 800-999 | 12.4% | 14.8% | 24.5% |
| 1000-1199 | 15.3% | 21.4% | **35.0%** |
| 1200-1399 | 10.5% | 17.3% | 30.5% |
| 1400-1599 | 14.8% | 15.8% | 24.5% |
| 1600-1799 | 24.1% | 15.9% | 26.0% |
| 1800-1999 | **34.5%** | 12.2% | 24.0% |
| 2000-2069 | 10.4% | 11.5% | 25.7% |

Only the opening is clean. 1000-1199 is mostly the leads in trooper armour. 1600 on is officers and
pilots who are in no registry entry.

### X-wing pilots (separate, not reliable)

17 of 26 cast names flagged wrong and 51 of 59 names seen flagged missing, over 57 shots. Helmets
and tight cockpits make these hard to confirm: 4 of the 5 in the random draw were "can't tell".
They are in no rate above and play no part in the recommendation.

### Against v7

- Of the 228 wrong entries 0052 labelled in v7, **7 remain** (Obi-Wan in 400, 402, 424, 425;
  red_four in 581, 588; Tarkin in 1951). The faults v10 set out to fix are mostly fixed. [Direct]
- But 52 of v7's 201 labelled shots have a *different* or remaining wrong-name flag in v10. [Direct]
- 0052 labelled selected names only, so its 201 shots is a lower bound. v10's 292 shots with a
  wrong-name flag is a film-wide count. **The two do not show that v10 is worse, or better.**

## Why it happens

Each flag has one cause, first match wins. "Confirmed" means a flag seen to be real on the frames.
Many flags on "others" were not looked at, so confirmed is a floor. [Supported]

| Cause | Shots flagged | Shots confirmed |
|---|---|---|
| A. Someone in no registry entry is given a name (Dodonna and officers as Obi-Wan, Tarkin or Owen; other pilots as Luke; TIE pilots and gunners as Vader) | 135 | 87 |
| B. Missing: the step listed an *unnamed* person there and did not match them | 97 | 73 |
| C. One registered person named as another (Han as Owen, Motti or Luke) | 86 | 82 |
| D. A bare-faced lead in trooper armour (cast as the armour, not the person) | 86 | 69 |
| E. Missing: not listed at all (small, dark or partly in frame) | 66 | 49 |
| F. A name with nobody there who fits it | 26 | 17 |
| G. Refused shots that kept stage 3's text cast | 12 | 12 |

A shot can have more than one cause, so the rows do not add up.

**A likely mechanism behind C.** [Supported] The step asks for a person's looks and their registry
id in one reply. In all 9 entries where Owen's id was given to Han (47 shots), every word of "looks"
is in Owen's registry text: "50 years old, greying hair, trimmed beard". The man on screen is in his
30s and clean-shaven. So the model seems to pick an id, then copy that entry's description instead of
describing the frames. "Describe, then match" cannot catch its own error, and one bad id spreads
through a whole 20-shot batch. B is often the other half: Han described correctly, but left as "N1".

D was found with a shot range (1000-1274) that I set after looking at the film. That is fine for
sorting errors here, but no encode step may use it.

**D is older than the cast step.** 112 of its 131 flags are the same error already in stage 3. [Direct]

## Fixes, ranked

General steps only: no film-specific rule, no edited cast list (ADR 0011). Ranked by the shots their
causes reach in the table above, which is the most each could fix. None has been tried. [Inferred]

1. **Describe first, match second (A, C, some of B).** First call: describe the people, registry not
   shown. Second call: match descriptions to the registry, and reject a match whose age, hair or
   beard disagrees. Unmatched stays unnamed.
2. **Give the matcher pictures (A, B, C).** Pick reference keyframes per character automatically,
   and check every unnamed person against them.
3. **Put recurring unnamed people in the registry (A).** Someone unnamed who recurs across shots
   gets their own entry, so Dodonna has somewhere to go other than Obi-Wan.
4. **A bare face beats the costume (D).** A visible face in shared armour is matched as a face. The
   armour entry is only for a closed helmet.
5. **Refused shots (G).** Use an empty cast or a neighbour's, not stage 3's text guess. Only 12 shots.

Start with 1 and 4: they are prompt and call-order changes that need no new data.
Filed as Steady `1492a5fc`; its paid trial needs an OK first.

Opus as the cast model is another route. 0060 left it unbuilt because its labels were made by Opus.
This check has the same weakness, so it does not settle that question (Steady `6adf4f3a`).

## Cost

From v10's ledger (0052 addendum): cast $3.41, identity $0.08, costumes $0.20, stage 4 $0.11, style
and voice casting under $0.01. **Total about $3.80**, or $3.83 with stage 3. Fix 1 adds a call per
batch, so allow up to about twice the cast cost, near $7. A trial on the worst 400 shots is about
$0.65 to $1.30. New speech (about $2.66) is not included.

**Ready to render when**, on a fresh full check: Han is missing from under 10% of the shots he is seen
in, no character has more than 10% wrong names among the leads, and under 5% of shots have a confirmed
main-character error. These are my proposed bars, not measured limits of what a viewer notices.

## What this check cannot catch

- **Its own blind spots.** Checker and frame reviewer are the same model, and I saw the flag as I
  looked. An error both of us make is invisible, so the confirmed share may be too high.
- **Unflagged errors.** I looked only at flagged shots, so nothing here measures what it missed.
- **Swaps** between similar people in one scene, which 0056 also found hard.
- **Closed helmets** (counted as false when the flag needed a face), pilots, and which Jawa is the
  chief (54 of 82 "unsure").
- **Tiny or dark figures.** These are most of the "can't tell".
- **Film knowledge.** The registry's real names are shown, so some answers may come from memory.
- **Run-to-run change.** This is one run.
- **Registry errors.** `red_leader`'s registry text describes Vader; a name can match a bad entry.

## Re-run

```bash
uv run python tools/cast_check.py ENCODE_DIR --out REPORT_DIR --sample 2070 --seed 0   # $0, ~10 min
cd docs/research/0061-sw4-v10-full-cast-check
uv run python analyse.py score ENCODE_DIR     # rates, stretches, frame check -> scores.json
uv run python analyse.py causes ENCODE_DIR    # causes -> causes.json
```

`analyse.py slim` makes `answers.json` from the raw run; `sheets` makes frame sheets and refuses to
write inside the repo. `verdicts.json` holds my frame verdicts, for evaluation only. No frame is
committed.

## Rules (committed before any flag was read)

- **Input:** all 2,070 shots of `sw4_v10`, `tools/cast_check.py --sample 2070 --seed 0`, unchanged
  (a sample as large as the film already returns every shot).
- **Flags** as in 0056: wrong = cast entry neither seen nor unsure; missing = seen but not cast.
- **Groups:** *main* = Luke, Leia, Han, Obi-Wan, C-3PO, R2-D2, Chewbacca, Vader; *pilots* = every
  `red_*` and `gold_*` entry, never counted in a headline rate; *others* = the rest.
- **Frame check:** every main flag, plus 40 flags drawn at random (seed 61) from all flags. Each is
  marked real, false or can't tell from the same keyframes. Can't tell never counts as real.
- **Rates:** every shot is asked, so a flag rate has no sampling error. The interval on a *real*
  rate comes from the frame check (Wilson, 95%), and one on the spread between stretches from a
  bootstrap over 40-shot stretches, the cast step's batch.
- **Weakness known in advance:** I am the same model as the checker, and I see the flag when I look.

**Corrections after the run.** v10's cast step used 40-shot batches only up to about shot 559 and
20-shot batches after that, so 40 is not "the cast step's batch" throughout. The spread still uses 40.
