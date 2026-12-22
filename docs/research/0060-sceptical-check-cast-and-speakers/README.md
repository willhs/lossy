---
id: 0060-sceptical-check-cast-and-speakers
type: note
purpose: "Sceptical check of research 0058 (Opus as cast model) and 0059 (film-wide speaker accuracy) before the SW4 full run relies on them: every headline recomputed, label independence, intervals, development shots, a claim table and one recommendation each. $0."
scope: ["research", "encode", "cast", "speakers", "evaluation", "star-wars"]
tags: ["research", "review", "cast", "speakers", "opus", "gemini", "statistics", "no-manual-tweaks", "star-wars"]
related:
  - "research/0058-opus-cast-backend-trial/README.md"
  - "research/0059-sw4-filmwide-speaker-accuracy/README.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Sceptical check of the cast and speaker results (22 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `a94b7d0b`. Spend **$0**, no model call. Run files, registries and frames were only read.

## Answer

**The arithmetic in both notes is right; every headline reproduces. 0059 is solid. 0058 claims more than its
labels can carry.**

- **Cast backend: keep Gemini for SW4. Do not build the Opus backend yet.** Opus makes fewer gross errors,
  but the size of its lead rests on labels Opus made itself, and on today's prompt it never names Dodonna or
  any pilot.
- **Speakers: keep v8**, the one in the launch dir. Score sw4_v10 with `tools/speaker_score.py` before its
  speakers replace v8's.
- **Neither result changes the full run today.**

## Claim by claim

"s1" to "s6" are the sections of [recheck.txt](recheck.txt).

### 0058, Opus as the cast model

| Claim | Verdict | What I found |
|---|---|---|
| Same inputs: Opus 93 of 98 exact, Gemini 84, p = 0.035 | **weaker than stated** | The counts hold. The gap is 9.2 points, 95% interval 2.0 to 16.3 counting shots as independent and 1.2 to 22.7 by 40-shot stretch. It comes from the 60 shots Opus labelled; on the other 38 it is 36 against 35 (s1) |
| The fresh 60 carry it: 57 against 49, p = 0.039 | **weaker than stated** | 10 shots against 2. Three of the 10 are arguable; without them it is 7 against 2, p = 0.18 (s1) |
| Today's prompt at batch 40: 90 of 98, could be chance against 84 | **holds** | Gap 6.1 points, interval -2.0 to 14.3 (s1) |
| Wrong names repeated: 0 of 198 | **weaker than stated** | 105 of the 198 are Dodonna or pilots, whom Opus never names on this prompt, so those cannot fail. On the other 93: Opus 0, Gemini 10 (s1b) |
| Owen found on 36 of 36 | **holds**, but not a fresh test | All 36 are in shots 269-425, where today's prompt was tried. Script labels agree: he is offered on 31 of his 33 lines, against Gemini's 16 (s3) |
| Plot-impossible names: 0 against 67 | **weaker than stated** | 17 of the 67 are Dodonna or pilots, and 8 were there before Gemini's pass. A fair count is 0 against **43** (s2) |
| "Film-wide it put 43 Owens and 30 Obi-Wans outside" their part of the story | **wrong** | Those are counts on 1,520 shots. Film-wide it is 49 and 38, and Gemini's pass added all 49 Owens but only 14 of the Obi-Wans (s2) |
| Possible names kept: 92 of 108 | **holds**, by one name | As the note says |
| 97.8% the same on a repeat; batch size matters little | **holds** | 1,487 of 1,520; 90 against 93, p = 0.25 |
| Opus loses Dodonna and all nine pilots on today's prompt | **holds** | 0 entries in all three runs on that prompt (s1b). I see Dodonna in at least 9 of the 13 shots |
| Yes, add it as an opt-in backend | **weaker than stated** | The pre-registered rule passed, but it could not see the characters that were lost. See the recommendation |

### 0059, speakers

| Claim | Verdict | What I found |
|---|---|---|
| v8 names the right person on 801 of 1,220 lines, 65.7% | **holds** | Output identical to the committed `scores.json` |
| ... "95% interval 56.7% to 73.9%" | **weaker than stated** (wrong question) | That is the spread for film like this one. For this film nearly every line is labelled: 801 right, 419 wrong, 116 unknown, so it is **between 60.0% and 68.6%** (s4) |
| v8 beats v7: +2.2 points | **holds** | Interval stays above zero for blocks of 1 to 10 minutes. 52 of the 69 changed lines are turns of split subtitles, so it is the split that helped (s4, s5) |
| v9 is clearly worse: -9.5 points | **holds** | Same at every block length, and -9.3 outside the tuning windows (s4, s5) |
| Voice work not shown to beat text alone | **holds** | +1.5 points, -3.5 to +5.9; +0.5 outside the tuning windows |
| "The cast lists are the ceiling" | **weaker than stated** | True as a limit (927 of 1,220). But Dodonna was a candidate on 18 of his 21 lines and got none. Better casts alone will not fix him (s6) |
| 27 agree, 2 differ with the hand labels | **holds** | Of 35: 5 more have no script label and 1 was not comparable |
| No label threshold or source changes the order | **holds** | Identical output |

## The four questions

### Are the labels independent of the systems scored?

**0058: only partly.** There are three kinds:

| Labels | Made by | Independent? | Opus / Gemini |
|---|---|---|---|
| fresh 60 | Opus 5.6, the model on trial | **no** | 57 / 49 |
| 0045's 38 | an earlier Claude agent, before any cast pass | mostly | 36 / 35 |
| 0052's names and Owen's shots | Claude agents, picked from Gemini's mistakes | **no**, tilted against Gemini | not in the 98 |

- **How much of the gap survives without the tilted labels? All 9 shots**, because the 98 never used them.
  They feed only the wrong-name, possible-name and Owen rows.
- **Without the labels Opus made too, one shot of 38 survives** (36 against 35, p = 1.0).
- Three of Opus's ten fresh wins need no eyesight: 136, 1588 and 1678 are impossible by the plot. Three are
  arguable to my eye: 68 and 79 are silhouettes in smoke, and 632 has what may be Jawas round a fire. On the
  other side, 1241 does show a distant trooper, as Opus said. Dropping all four gives 7 against 1, p = 0.07.
  [Inferred: I am Opus 5.6 as well, so this is not an outside opinion.]

**So I tested the casts on labels no model made**: does the cast list offer the person the script says is
speaking? (s3; Gemini's 13 Dec pass against Opus on today's prompt, same registry.)

| Lines | Opus | Gemini | Gap, 95% interval |
|---|---:|---:|---:|
| Shots under the line only | 750 of 925 | 709 | +4.4 (0.1 to 8.7) |
| 2 shots either side, **as the speaker step runs** | 791 of 914 | 809 | -2.0 (-7.1 to 2.2) |
| ...without Dodonna and pilots | 791 of 811 | 770 | +2.6 (0.1 to 5.6) |

Opus is better on Luke and Owen and lists fewer names. It loses that again on Dodonna (0 of 21 lines against
20) and the pilots. **For speakers, swapping in Opus's cast as it stands would not help.** This test only sees
missing people, not wrong extra ones, and the two sides differ in prompt and batch.

**0059: yes.** The labels come from the script; no encode step reads it. Two limits remain. The script is not
the film (0059 says so), and Gemini may know this script by heart, so expect less on an unknown film
[Inferred]. I read 50 labelled lines, half with one source only, and found no wrong label.

### Are the samples big enough?

- **0058: enough for the direction, not the size.** The lead rests on 15 shots, and 14 of the film's 52
  stretches were never asked. The fresh 60 hold no Dodonna, and pilots there were marked "unsure", so 98 shots
  say nothing about them.
- **0059: yes.** It covers 1,220 of the film's roughly 1,336 lines by named speakers. Single characters are thinner:
  Biggs has 13 lines and Wedge 14.

### Were test shots used to build the prompt or rules?

| Set | Used in building? |
|---|---|
| 0045's 38 shots | **Partly.** Prompt v1 was written after studying the old map's errors there. Labels and pass line were fixed first |
| Shots 269-425 (all 36 Owen shots, 49 of 198 wrong names) | **Yes, for prompt v2.** Written to fix these errors and tried here once. Both models' v2 scores on them are flattering |
| Fresh 60 | No. Labelled and committed before any call on them; the smoke tests used other shots |
| 0059's lines | Two windows tuned the voice rule. Without them v8 scores 65.1%, and no comparison changes |

### What changes for the full run?

Nothing to launch differently. These are still likely to be wrong:

- **Speakers in v8** (right of labelled): Owen 0 of 33, Dodonna 0 of 21, Red Leader 1 of 35, Greedo 0 of 13,
  Biggs 1 of 13, Motti 0 of 11, Gold Leader 0 of 11, Jabba 0 of 10, Tagge 0 of 10, Wedge 6 of 14,
  Tarkin 31 of 56, Luke 167 of 269. The worst stretch is 6,000 to 7,000 s (52 of 181).
  sw4_v10's roster should add Owen; nobody has shown the rest will improve.
- **Casts if Opus were used on today's prompt**: every pilot, and Dodonna on 1592, 1594, 1597, 1598, 1604,
  1607, 1608, 1764 and 2014. Also 1054 and 1090 (Luke and Han named under trooper helmets), 1260, 1312, 1315,
  1348 and 1622.
- **Casts from Gemini's 13 Dec pass**: Owen on Yavin extras (1588, 1678), Luke cast as Wedge (1913, 1917),
  Obi-Wan in the cantina crowd (674), Motti on 136 and 1054, Tagge on 1828, Obi-Wan missing on 1291 and
  Han on 1308.
- **Unknown until v10 exists**: whether Gemini on today's prompt drops Dodonna and the pilots too.

## Recommendations

**Cast backend: stay on Gemini, and do not build the Opus option yet.** This is stricter than 0058. Run the
$0 replay again first, on sw4_v10's registry, scored on s3's script check and on fresh labels that Opus did
not make (Steady `6adf4f3a`). Build it only if Dodonna and the pilots come back.

**Speakers: launch with v8, and stop work on lip movement.** When v10 is scored against v8 with 0059's
command, take v10's speakers unless the paired interval is wholly below zero. If it is, find the broken step
and fix that (ADR 0011). Look at Owen and Dodonna first.

## What I could not check

- Opus's own descriptions of Dodonna: the raw replies were never committed.
- 0058's statement that Gemini refused 97 shots: which ones was not kept.
- Any label against the film's audio.

## Re-running

The Gemini files are the ones 0058 names; the run dirs are copies from budgie, as in 0059.

```bash
A=docs/research/0058-opus-cast-backend-trial; R=docs/research/0059-sw4-filmwide-speaker-accuracy
uv run python $A/trial.py score GEMINI_AFTER.json                  # rewrites scores.json: no diff
uv run python $A/checks.py GEMINI_AFTER.json GEMINI_BEFORE.json    # same but for the order of ties
uv run python $R/gold.py V2_DIR gold.json
uv run python tools/speaker_score.py --sources $R/sw4_sources.json --people $R/sw4_people.json \
  --transcripts T --fetch --run v4=V4 --run v7=V7_PRESPLIT --run v8=V8 --run v9=V9 \
  --voice-map V7/voice_map.json --exclude 797-824,959-986 --gold gold.json --out scores.json   # identical
uv run python $R/sensitivity.py T v4=V4 v7=V7_PRESPLIT v8=V8 v9=V9                              # identical
uv run python docs/research/0060-sceptical-check-cast-and-speakers/recheck.py \
  GEMINI_AFTER.json GEMINI_BEFORE.json T V4 V7_PRESPLIT V8 V9      # recheck.txt, about 10 s
```
