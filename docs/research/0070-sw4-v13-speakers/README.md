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

Steady task `e6115425`, 29 Dec 2026. The rules below were committed (`1904667`) before any fix was run.

## Answer

**On the held-out half, sw4_v13 has the right speaker on 562 of 605 labelled lines (92.9%), up from 474 (78.3%).**
89 lines gained, 1 lost, $0 spent. All six bars are met. Of the 43 held-out lines still wrong, 40 belong to people
with no registry entry.

| Held-out half, 605 lines | v12 | A: no voice step | **B: stage 4 with `--scene` (v13)** | Bar |
|---|---:|---:|---:|---|
| Right (565 is the most this registry allows) | 474 = 78.3% | 515 = 85.1% | **562 = 92.9%** | |
| Points over v12 [95%] | | +6.8 [3.6 to 10.3] | **+14.5 [6.6 to 24.4]** | at least +5, interval above 0 |
| Right lines made wrong | | 1 | **1** | at most 14 |
| Speakers with 10+ lines who lose more than a tenth | | 0 | **0** | 0 |
| Nameless or unregistered speakers' lines given a character's name, of 78 | 53 | 7 | **2** | no more than v12 |
| Between 6,000 and 7,000 s, of 102 | 30 | 35 | **76** | |

The other bars: every speaker has a voice and no line goes to a silent character; v11 and v12 have the same sha256 as
before; the decode dry run prints the same plan word for word (2,070 shots, 2,687 clips, 126.3 min).

- **Two things were wrong, and both were ours.** The voice step overturned right picks, and stage 4 could only name people
  the cast step had seen nearby.
- **Claude knows this script by heart, so do not expect 93% on another film.** But the gain does not need that: on
  four films invented for the test, the old stage 4 gets 157 of 308 lines and `--scene` 299.
- **The full run still points at v11.** `check_ready.py` pins v11's files. Using v13 (which is also v12's shot
  texts) needs Will's yes and new pins.

v13 is `~/lossy-encode/sw4_v13`. Against v12 it has a new `speakers.json`, no `speakers_text.json` (the voice step's
copy of the old picks) and 24 more saved replies. Nothing else differs.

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
subtitle is wrong 60 times in 197 (30%), other lines 195 in 1,023 (19%). Most to gain from each group, all its lines
put right: 13.9, 7.1, 9.4 and 4.9 points. Merged turns (two speakers in one line): the scorer
set no line aside as split between two speakers, though a second one under a quarter of the words would pass.

**Cause 4 is the voice step.** On the tuning half (below) all 50 such lines were right in stage 4's text pick
and were changed by `voices --seeded`. That step broke 50 right picks there and fixed 3. It was built when
stage 4 ran on Gemini flash-lite; 0059 already could not show that it helped.

## How much is memory

| Test, held-out half | Right, of 605 | What it says |
|---|---:|---|
| v12 | 474 (78%) | |
| Each line alone, shuffled, no context | **496 (82%)** | Claude names the speaker of a lone line more often than v12 did |
| Each line alone, names replaced and line reworded | 512 (85%) | rewording does not hide the film from it |
| `--scene` on the disguised film | 560 (93%) | the gain survives, but see the row above |
| `--scene` (v13) | 562 (93%) | |

- **Memory could explain most of the gain on this film.** Of the 89 gained lines, Claude can name 77 from the
  line alone. The disguise test was meant to rule this out and cannot, because the disguise does not work.
- **So a third test was added, after seeing the first two** (not in the rules): four short films written by Claude for the
  test (`invented.py`), with cast lists damaged as v12's are. Nobody can remember these.

| Invented films | Lines | Old stage 4 | `--scene` |
|---|---:|---:|---:|
| Speaker was a candidate for the old step | 199 | 157 | 193 |
| Speaker was not | 109 | 0 | 106 |
| All | 308 | 157 | 299 |

  38 + 106 lines gained, 2 lost. Claude wrote these and Claude read them, so they are tidier than a real film. The share of
  speakers never recognised was my choice, so read the direction, not the size.
- ADR 0011 accepts a model knowing a famous film, as a limit to record. This is that record.
- A mistake in my own test: at first the lone lines kept their real line numbers, which say where in the film a line
  is (1,090 of all 1,220 right, against 1,013 without them). The table is from the second run, numbered 0 to 49 in
  each call.

## What to know about v13

- **Lines made worse, 3:** 673 (Darth Vader to narrator, held-out), 798 (a trooper to narrator) and 1383 (C-3PO to Luke).
- **Whole file:** 1,147 of 1,220 (v12: 965), 185 gained. This includes the tuning half, so it is not the result. Of the
  73 still wrong, 67 have no registry entry.
- **The narrator voice reads 161 lines, up from 80.** Dodonna, Greedo, Tagge, Jabba and nameless officers all share
  it. Before, most of those lines were in a main character's voice.
- **Some voices are shared.** `voice_map.json` is v12's. It gives Gold Leader Obi-Wan's voice, Biggs Han's, and Motti
  the troopers'. That mattered less while Gold Leader and Motti had no lines. Nobody has listened.
- **No labelled line is now read in the wrong sex** (v12: 29).
- 336 of all 1,413 lines changed. 193 lines have no label, so their changes are not scored.
- Run again from nothing, the step gives the same speaker on 1,410 of 1,413 lines and the same score.
- **Not measured on Gemini**, whose flash-lite is the default model. That is why `--scene` is a flag.
- The labels follow the script. A model that knows the script agrees with it even where the film differs, so the score
  may flatter v13 a little.
- 224 calls in all, every one on the plan (the runner stops on an API key or paid overage). The 5-hour window went from
  68% to 83%, shared with other jobs.

**Next, if wanted:** registry entries for Dodonna, Greedo, Tagge, Jabba and the last pilots (up to 5.5 points). It needs
stage 3 with a TMDB key, then cast again.

## Run it again

```bash
uv run python tools/claude_encode.py encode.py stage4 ENCODE_DIR --scene     # then do not run `voices`
A=docs/research/0070-sw4-v13-speakers/analyse.py
uv run python $A causes TRANSCRIPTS V12_DIR
uv run python $A score TRANSCRIPTS V12_DIR B=V13_DIR/speakers.json --held-out
```

`TRANSCRIPTS` is filled by 0059's scorer with `--fetch`. `held_out.json`, `memory.json` and `invented.json` hold the
scores above, `speaker_scores.json` is 0059's scorer on v11, v12 and v13.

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
