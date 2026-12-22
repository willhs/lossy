---
id: 0059-sw4-filmwide-speaker-accuracy
type: note
purpose: "Film-wide SW4 speaker accuracy of runs v4, v7, v8 and v9 on 1,220 evaluation labels aligned from a public transcript and screenplay, with intervals, invariant checks, causes of error and a reusable scorer."
scope: ["research", "encode", "speakers", "evaluation", "star-wars"]
tags: ["research", "speakers", "evaluation", "statistics", "no-manual-tweaks", "star-wars"]
related:
  - "research/0051-speaker-gate-strategy-memo/README.md"
  - "research/0050-sw4-automated-name-free-encode/README.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# Film-wide speaker accuracy, SW4 (22 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `7d9c888b`. Spend **$0**: no Gemini, RunPod or fal call. Run files were copied from
budgie and only read. Screenplay, transcript and subtitle text stay out of git; `evidence/` holds
scores, line ids and person ids.

## Answer

**The speakers the SW4 run will use name the right person on about two lines in three: 801 of
1,220, 65.7%.** Counting the 116 lines of named speakers that have no label as all wrong or all right, this
film lies between 60.0% and 68.6%. (Corrected by [0060](../0060-sceptical-check-cast-and-speakers/README.md):
the 56.7% to 73.9% interval given here first is the spread to expect on similar film, not the doubt about this one.) That is well under the 77% to 80% that the 35
hand-checked lines suggested (0051).

| Run | What it is | Right | 95% interval | Speaker in the registry | By time |
|---|---|---:|---:|---:|---:|
| v4 | stage 4, text only | 64.2% | 56.9 to 70.8 | 69.6% | 68.6% |
| v7 | seeded voices, whole subtitles | 63.4% | 54.9 to 71.2 | 68.8% | 66.5% |
| **v8** | v7's rule on split subtitles (**in the launch dir**) | **65.7%** | 56.7 to 73.9 | 71.2% | 67.7% |
| v9 | v8 plus lip movement | 56.1% | 48.4 to 63.4 | 60.9% | 58.6% |

"By time" weights each line by its length, capped at 10 s (the last subtitle's end time runs 382 s, to
the end of the film).

Same lines, paired (`difference` is the second run minus the first):

| Pair | Gained / lost | Difference | 95% interval |
|---|---:|---:|---:|
| v7 -> v8 | 48 / 21 | +2.2 points | +1.0 to +3.4 |
| v7 -> v9 | 38 / 127 | -7.3 points | -10.1 to -4.5 |
| v8 -> v9 | 8 / 124 | -9.5 points | -12.4 to -6.6 |
| v4 -> v8 | 136 / 118 | +1.5 points | -3.5 to +5.9 |

- **v8 beats v7**, and 52 of the 69 changed lines are turns of split subtitles (0060). The 35 lines had it one line worse (26 vs 27); that was noise. Nothing to
  change: the launch dir already holds v8.
- **v9 is clearly worse.** Keep lip movement off.
- **The voice work has not been shown to beat text alone.** v4 and v8 disagree on many lines
  and end up level.
- Leaving out the two windows the v7 rule was tuned on changes little (v7 62.7%, v8 65.1%).

**Premise check.** "v7" is now two things. `budgie:~/lossy-runs/star_wars_iv_v7` was split on
20 Dec (task `a769c595`), and its `speakers.json` is byte for byte v8's. v7 as measured here is
`star_wars_iv_v7_presplit_20261220` (it reproduces 27 of 35). Voice casting on it was already done
by that task.

## Checks that need no accuracy line

v7's `voice_map.json` applied to every run.

| Check | v4 | v7 | v8 | v9 |
|---|---:|---:|---:|---:|
| Lines given to a silent character (R2-D2, Chewbacca, Jawa) | 9 | 1 | 1 | 1 |
| Characters whose voice is the wrong sex | 0 | 0 | 0 | 0 |
| Labelled lines read in the other sex | 56 | 59 | 42 | 63 |
| Speakers with no voice | 0 | 0 | 0 | 0 |
| Lines with no speaker | 0 | 0 | 0 | 0 |
| Right stock voice (speaker has a voice) | 802 / 1,125 | 799 / 1,125 | 829 / 1,125 | 705 / 1,125 |

- 0051 said no wrong line crosses sex. That held on its 35 lines, not film-wide: v8 reads 42
  labelled lines (3.4%) in the other sex. The largest group is 17 of Luke's lines given to Leia.
- Right stock voice is a little above name accuracy (73.7% vs 71.2% for v8) because some
  characters share a voice.

## Where v8 goes wrong

419 wrong lines:

| Cause | Lines | Meaning |
|---|---:|---|
| Speaker not cast in any shot around the line | 197 | the pick is held to that list, so it cannot be right |
| Swap between candidates | 127 | a pick error |
| Speaker not in the character registry | 95 | Owen 33, Greedo 13, Gold Leader 11, Tagge 10, Jabba 10, others |

- **The cast lists are the ceiling, but not the only limit** (0060): Dodonna was a candidate on 18 of his 21
  lines and was never picked. The speaker is a candidate on only 927 of 1,220 lines (76%).
  Widening the window helps slowly: 813 at pad 0, 927 at pad 2, 954 at 5, 987 at 10, 1,056 at 30
  (`evidence/candidate_pad.txt`).
- **Largest confusions:** Red Leader -> Red Two 27, Luke -> Red Two (Wedge) 22, Han ->
  stormtrooper 21, Owen -> Obi-Wan 20, Dodonna -> Obi-Wan 18.
- **The end battle is the worst stretch:** 52 of 181 lines right (29%) between 6,000 and 7,000 s,
  against 75% to 83% before 3,000 s. My guess at why: masked pilots, comlinks and wrong cast entries
  meet there.
- **By speaker:** C-3PO 169/180, Obi-Wan 126/143, Leia 69/79, Han 158/203, Vader 42/61, Luke
  167/269, Tarkin 31/56; Red Leader 1/35, Dodonna 0/21, Owen 0/33.
- **The text step names people off its own list.** v4 gets 31 lines right where the speaker is not
  a candidate; v8 gets 1. A pick held to a wrong cast list throws those away.

## How the labels were made

`tools/speaker_score.py` matches the words of each dialog line to two public sources that name
speakers: a transcript (starwarsscripts.com) and the screenplay (IMSDb text, mirrored at irif.fr).
Matching runs in script order, then searches for passages the film moved. A line is labelled when
60% of its words are found and one speaker says 75% of those. If the sources name different people
it is dropped. Names map to registry entries through `sw4_people.json` (hand made, evaluation only,
ADR 0011; call signs checked against TMDB's credits).

Of 1,413 lines: **1,220 labelled** (1,098 by both sources), 77 spoken by unnamed voices (no right
answer), 3 disagreements, 113 not found (mostly ad-libs and one-word lines).

How far to trust them:

- **Against the 35 hand-checked lines:** 27 agree, 2 differ, 5 have no script label, 1 is not comparable. The two that differ are lines 0051 had already flagged as
  probably wrong in the hand labels, and the transcript gives the names 0051 expected.
- **Random sample:** I read 80 labelled lines against the matched script line. All were the script's
  attribution; one two-word line could belong to either of two speakers.
- **Thresholds and sources** (`evidence/sensitivity.txt`): from loose to exact matching (950 to
  1,245 lines), or with one source only, no run moves more than 3 points and the order v8, v4, v7,
  v9 holds.

## Limits

- The labels follow the script. Where the film gives a line to someone else, the label is wrong. I
  did not check against audio or picture.
- The two sources share one origin (the screenplay), so their agreement catches parsing slips, not
  script-versus-film differences.
- Unlabelled lines are mostly short or ad-libbed, probably harder than average, so true accuracy is
  unlikely to be above these figures.
- The intervals resample 3-minute stretches of film, because errors come in stretches. They describe film like
  this, and suit the comparisons between runs; for this film's own accuracy use the 60.0% to 68.6% bounds (0060). A per-line
  interval would look tighter (63.0% to 68.3% for v8) and overstate what is known.
- One film, and a famous one.

## Scoring v10

v10 reuses v7's split `shots.json`, so it pairs line for line with v8. With the v10 encode at
`$ENC` and v8 copied to `$V8` (`rsync budgie:lossy-runs/star_wars_iv_v7/ $V8/`):

```bash
R=docs/research/0059-sw4-filmwide-speaker-accuracy
uv run python tools/speaker_score.py --sources $R/sw4_sources.json --people $R/sw4_people.json \
  --transcripts /tmp/sw4-transcripts --fetch --run v8=$V8 --run v10=$ENC --out /tmp/v10_scores.json
```

The parsed text of each source is pinned by hash, so a changed page stops the run instead of moving
the score. A registry name the people file does not list also stops it: add the name and re-run.
Watch `speaker_is_candidate` first. It is the ceiling, and the cast fix (task 0026) and Owen in the
registry should both raise it.

## Files

- `tools/speaker_score.py`, `tests/test_speaker_score.py`
- `sw4_sources.json`, `sw4_people.json`: the pinned sources and the name map
- `gold.py`: rebuilds 0050's 35 labels for `--gold`
- `sensitivity.py`: the threshold and source variants
- `evidence/scores.json` (with the sha1 of every run file read), `scores.txt`, `sensitivity.txt`,
  `candidate_pad.txt`
