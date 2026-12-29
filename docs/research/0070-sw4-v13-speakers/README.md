---
id: 0070-sw4-v13-speakers
type: note
purpose: "Why 255 of sw4_v12's 1,220 labelled lines have the wrong speaker, by cause, and two general fixes tried at $0 on Claude against a bar and a held-out half set first."
scope: ["research", "encode", "speakers", "star-wars"]
tags: ["research", "speakers", "opus", "evaluation", "no-manual-tweaks", "star-wars"]
related:
  - "research/0059-sw4-filmwide-speaker-accuracy/README.md"
  - "research/0060-sceptical-check-cast-and-speakers/README.md"
  - "research/0065-sw4-v11-claude-cast/README.md"
  - "research/0051-speaker-gate-strategy-memo/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
  - "tasks/0033-scene-aware-speakers/task.md"
---

# More SW4 lines spoken by the right person (sw4_v13)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `e6115425`, 29 Dec 2026.

## Why the 255 wrong lines are wrong

`analyse.py causes`, saved in `causes.json`. Each line is in one row. "Most to gain" is every line in the row put right.

| Cause | Lines | Most to gain | Who |
|---|---:|---:|---|
| 1. No registry entry | 67 | 5.5 points | Dodonna 21, Greedo 13, Tagge 10, Jabba 10, six others 13 |
| 2. Registered, but cast in no shot of the film | 77 | 6.3 | Red Leader 35, Red Two 14, Motti 11, Gold Leader 11, Gold Five 6 |
| 3. Cast elsewhere, not near the line | 17 | 1.4 | Obi-Wan 6, Luke 3, Han 3, five others |
| 4. A candidate, another was picked | 94 | 7.7 | Luke 29, Han 22, Leia 11, Tarkin 10, others |

Groups that cut across those rows: 169 of the 255 speakers are not cast in the line's own shot (off screen,
on a radio, or missed by the cast step); 87 are fighter pilots; 115 fall between 6,000 and 7,000 s. A turn of a split
subtitle is wrong 60 times in 197 (30%), other lines 195 in 1,023 (19%).

**Cause 4 is the voice step.** On the tuning half (below) all 50 such lines were right in stage 4's text pick
and were changed by `voices --seeded`. That step broke 50 right picks there and fixed 3. It was built when
stage 4 ran on Gemini flash-lite; 0059 already could not show that it helped.

## Rules (committed before any fix was run)

**Halves.** The film in 3-minute stretches (0059's block), taken in turn: even ones are the tuning half (615
labelled lines), odd ones the held-out half (605). Both halves cover the whole film. Prompts and choices may use the tuning
half only. The held-out half is scored once, after the step is frozen.
What was seen before: the table above counts causes on the whole film, as the task asks, and 0059 lists the
confusions. The split of cause 4 was looked at on the tuning half only.

**The two changes.**

- **A. Leave the voice step out.** Stage 4's text picks are the speakers. No call: they are saved in
  `speakers_text.json`. Aims at cause 4.
- **B. Stage 4 reads the scene (`stage4 --scene`).** It gets the shot descriptions in order with the lines in
  place, lines before and after the ones asked, and may name anyone in the registry, not only people cast nearby. Aims at
  causes 2 and 3, on top of A.
  This is 0051's first untried idea. The candidate cap and the bare list of lines were in every try so far
  (tasks 0021 to 0025); this removes both.

Cause 1 is left alone: it needs new registry entries (stage 3 with TMDB, whose key this job does not have), and the
task allows only speaker fields to change.

**Which one.** The one with more right tuning lines. B must lead by at least 6 lines, or A wins as the simpler.

**The bar, on the held-out half against v12 (474 of 605 right):**

1. at least +5.0 points, and the 95% interval of the difference (resampled by 3-minute stretch) above 0;
2. at most 14 lines that were right become wrong (3% of 474);
3. no speaker with 10 or more held-out lines loses more than a tenth of them, net;
4. lines whose speaker has no name or no registry entry are given a character's name no more often than in v12;
5. every speaker used has a voice, and no line goes to a silent character;
6. v11 and v12 keep the same sha256, only speaker files differ in v13, the decode dry run gives the same shot
   plan, and $0 is spent.

All six, or there is no v13.

**Memory of the script.** Two tests, reported whatever they say; neither is part of the bar.

- **Line alone.** Every labelled line by itself, shuffled, 50 to a call, with only the list of names. How often the
  speaker is guessed is roughly what the words alone give away.
- **Disguise.** The chosen step on a copy of v12 where every name is replaced by an invented one, every line is
  reworded, and registry ids are `person_NN`. The pictures' descriptions stay. If the gain over v12 is
  mostly still there, it does not rest on knowing the lines. It cannot rule out knowing the plot.

**Known weakness.** The labels follow the script, not the film (0059). One film, a famous one.
