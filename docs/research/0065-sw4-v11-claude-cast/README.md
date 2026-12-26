---
id: 0065-sw4-v11-claude-cast
type: note
purpose: "The whole film's cast list made again by Claude on the subscription ($0, sw4_v11), then every shot checked against v10, 0061's ready bars and the paid Gemini answers of 0063. Rules set first."
scope: ["research", "encode", "cast", "star-wars"]
tags: ["research", "cast", "characters", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0061-sw4-v10-full-cast-check/README.md"
  - "research/0063-describe-first-cast-trial/README.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# The whole film cast again by Claude (sw4_v11)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `adb53645`, 26 Dec 2026. Spend **$0**: Claude on the subscription by Will's decision, no paid
call of any kind, no render. v10 was only read (same sha256 before and after).

## Answer

**v11's cast list is good enough to render. It clears all three of 0061's bars with a lot of room.**
[Supported: the check and my eye are Claude too; two independent checks agree]

| | v10 | v11 | Bar |
|---|---|---|---|
| Shots with a main-character flag, all 2,070 | 386 = 18.6% | **19 = 0.9%** | |
| ...confirmed on the frames | 369 = 17.8% (0061) | **10 = 0.5%** [0.3-0.9] | under 5% |
| Han missing, of the shots he is seen in | 148 of 280 = 53% | **3 of 280 = 1.1%** | under 10% |
| Worst main character for wrong names | Obi-Wan 19% | Darth Vader and Chewbacca 1.9% | under 10% |
| Same main names as Gemini 3.8 Flash, 260 shots | 148 | **253** | |
| Speakers right against public transcripts, 1,220 lines | 62.7% | **79.1%** | |

- **The independent checks agree.** Gemini 3.8 Flash (paid for in 0063, a different model family) gives the
  same main names on 253 of 260 shots. The transcripts, which no model made, say 200 more lines have
  the right speaker (218 gained, 18 lost).
- **Every later step ran free**, so v11 is a complete encode. No paid step is left before speech.
- **Not checked: how v11 renders.** Claude writes longer descriptions than Gemini did, so prompts are
  longer (below). That is the main open risk, and only a render can settle it.
- **Dodonna and the X-wing pilots are still unnamed**: about 27 and 124 shots.

## What was run

`tools/claude_encode.py` (new) runs an encode step unchanged, with each Gemini call answered by
`claude -p`. All 2,070 shots were answered, none refused. [Direct]

| Step | Calls | 5-hour window, first to last call | List price, **not paid** |
|---|---|---|---|
| cast (`--batch 20`) | 104 | 3% to 11% | $15.09 |
| identity | 30 | 11% to 12% | $1.16 |
| costumes | 107 | 12% to 18% * | $3.62 |
| stage 4 (`--candidate-pad 2`) | 29 | 18% to 30% * | $3.67 |
| voices (`--no-ask --seeded`) | 0 | | |
| style, voice casting | 3 | 30% | $0.11 |
| check (`cast_check.py`) | 345 | alongside the steps marked * | $26.03 |

**Quota.** The first four batches moved the window from 2% to 3%, which projected at most 26 points for the
film. The cast took about 8, in under 4 minutes of calls. The window is shared with other jobs, so these are
upper limits. The whole job took it from 2% to 30%, and the weekly window from 42% to 45%.

**Nothing was billed.** [Direct] The Claude CLI reports `apiKeySource: none` and a Max plan. Paid overage is
switched off for the organisation (`org_level_disabled`). API keys are removed from each call's
environment, and the runner now stops if any call reports a key or paid overage.

**A restart repeats nothing.** [Direct] I killed the cast run (`SIGKILL`) after 60 s. The 26 replies on
disk were untouched by the second run, and the film ended with exactly 104 calls for 104 batches. A test does the same
with the step's own log deleted.

## The shots I looked at

[Inferred: my eye, seeing the flag. `verdicts.json`]

**All 19 flagged shots** (22 flags): 10 shots with a real error, 3 false, 6 can't tell.

| Shots | What v11 did | Verdict |
|---|---|---|
| 721, 723 | names Chewbacca for a dark-haired person's back at the frame edge | real |
| 726, 732, 734 | names Obi-Wan for a dark-haired person's back in a light top | real |
| 1198, 1200 | names Han; it is Luke, in trooper armour in the dark | real |
| 1217 | names Chewbacca; I see only three people | real |
| 1493, 1769 | misses Han (blurred, from behind) and Luke (helmet) | real |
| 786, 1870, 1905 | right: the hooded robe is Obi-Wan's, 1870's pilot has a red droid so is not Luke, and 1905 shows a sliver of R2-D2's dome | false flag |
| 582, 584, 586 | names Vader for a dark shape at the edge (the same as in 0063) | can't tell |
| 705, 1235, 1256 | near-black or edge-of-frame figures | can't tell |

**All 7 shots where v11 and Gemini differ**: v11 right on 3 (1128, 1234, 1238), **Gemini right on 2** (236,
1583), 2 can't tell (216, 831). In 236 and 1583 a droid is barely in frame. Claude's own check
flagged neither, so this is a real case of the shared blind spot.

**Shots v10 had right.** Main names changed in only 63 of 1,674. Of 40 drawn at random: v11 better on 13,
**worse on 4** (721, 723, 1200, 1769), can't tell on 23. Most changes add someone at the frame edge, seen
from behind or in a closed helmet.

## Everyone else

| Group (fresh check) | Wrong names, v10 | v11 | Missing names, v10 | v11 |
|---|---|---|---|---|
| Main characters | 154 of 2,175 | 15 of 2,371 | 305 of 2,260 | 7 of 2,260 |
| Others, not pilots | 171 of 519 | **0 of 378** | 41 of 314 | 14 of 314 |
| X-wing pilots (not reliable) | 17 of 26 | 1 of 26 | 63 of 71 | 50 of 71 |

- **Uncle Owen** goes from 106 shots to 39. All 36 of his hand-labelled shots (0052) are his, and one of 0052's 228
  labelled wrong names is left (v10: 7).
- **Six entries got no shot at all**: Motti, Red Two, Red Leader, Red Four, Gold Leader, Gold Five. All 14
  "missing" names among the others but one are Motti's: a fault in his registry text, as 0063 found.
- **Chief Jawa** is cast in 71 shots and the checker is unsure which Jawa is him in most of them.

**Unnamed people** (counted from the cast step's own descriptions, so approximate). Nothing was edited.

- **Dodonna: about 27 shots** have an older officer with a white or grey beard. A few may be Willard, the
  other bearded officer. Neither has a registry entry, so no cast step could name them.
- **Rebel pilots: about 124 shots** have an unnamed pilot, crowds included. v11 names one in 25 shots; the
  checker names one in 68.
- **What it costs the film:** these people are drawn from the shot's own text, so the same man can look
  different from shot to shot. The end battle is also the weakest stretch for speakers: 66 of 181 lines
  right between 6,000 and 7,000 s (v10: 56).

## The later steps

- **Speakers: 965 of 1,220 lines right (79.1%) against 765 (62.7%)**, +16.4 points [12.1 to 21.2]. The launch
  dir's v8 speakers scored 65.7% in 0059. Part of the gain is the cast: the true speaker is now a candidate on
  1,059 lines, up from 938. The rest is Claude in stage 4, which may partly know the script by heart.
- **Prompts are longer.** Median video prompt 318 words (v10: 228), 1,549 of 2,687 over 300 words (v10: 331),
  longest 506. No render has used prompts like these.
- **The style line names a frame shape** ("2.39:1 widescreen") and goes in front of every prompt. It could draw
  black bars into a 1280x704 picture. [Inferred: not tested]
- **`check_ready.py --before-speech` has one FAIL that is v11's own**: the six entries with no shots have no
  design flag. v10 failed the same way on one entry. The other three FAILs come from running it on the Mac in a job.
- Dry run: 2,070 shots, 2,687 clips, 616 keyframe shots, at most 643 klein images. Size and cost are as for v10.

If the longer text does render badly, identity, costumes, style and voice casting can be made again on
Gemini for about **$0.28** (v10's ledger), keeping v11's cast. That is paid and was not run.

## How far to trust this

- **The cast, the check and my eye are all Claude Opus**, and Claude also made 0061's answers, which v11 meets
  just as well (20 flagged shots). That agreement is partly circular.
- **How big could the blind spot be?** Gemini was right against v11 on 2 of 260 shots, neither flagged. Those shots
  were picked where v10 failed, so this does not scale to the film exactly, but it points to about
  1%, not 5%. An error Gemini and Claude share is still invisible.
- The model may know this film. The registry reached the cast step without names, but costumes and faces are
  famous. This says nothing about how the step does on an obscure film.
- One run. The two checks gave the same main names on 2,042 of 2,070 shots, so expect small changes
  on a re-run.

## Re-run

```bash
ENC=$HOME/lossy-encode/sw4_v11        # a copy of v10 with characters.pre_cast.json as characters.json, and
                                      # v10's pass logs, costumes, speakers and voice map removed
uv run python tools/claude_encode.py encode.py cast $ENC --batch 20 --workers 8
uv run python tools/claude_encode.py encode.py identity $ENC --workers 8
uv run python tools/claude_encode.py encode.py costumes $ENC --workers 6
uv run python tools/claude_encode.py encode.py stage4 $ENC --candidate-pad 2
uv run python encode.py voices $ENC --video FILM --candidate-pad 2 --no-ask --seeded   # no model call
uv run python tools/claude_encode.py encode.py style $ENC
uv run python tools/claude_encode.py voice_casting.py $ENC
uv run python tools/cast_check.py $ENC --out REPORT_DIR --sample 2070 --seed 0
A=docs/research/0065-sw4-v11-claude-cast/analyse.py
uv run python $A slim REPORT_DIR/answers.json
uv run python $A score $ENC $HOME/lossy-encode/sw4_v10     # compare.json, no call
```

`usage.json` is the runner's quota report, `speaker_scores.json` is 0059's scorer on both encodes (counts and
line ids only), `decisions.tsv` the trail. No frame is committed.

## Rules (committed before any v11 answer)

- **Cast step:** `encode.py cast --batch 20` (one call, prompt v2, 4 frames a shot) from stage 3's
  registry (`characters.pre_cast.json`, key `5201a8f4dd27`, the one v10 and 0063 used), through
  `tools/claude_encode.py`. `--describe-first` off. Used as written.
- **Later steps** (identity, costumes, stage 4, voices, style, voice casting) run the same way with
  v10's flags, or not at all if one needs audio or a paid model.
- **Check:** `tools/cast_check.py --sample 2070 --seed 0` on v11, unchanged, and 0061's groups and
  flag rules (pilots apart).
- **Ready bars (0061):** (a) under 5% of shots with a confirmed main-character error; (b) Han missing
  from under 10% of the shots he is seen in; (c) no main character with over 10% wrong names.
- **Frame check:** every main-character flag, marked real, false or can't tell. Can't tell never counts
  as real, and the bars are also given on raw flags, where it does.
- **Independent check:** v11 against `gemini-3.8-flash`, one call (0063), on its 260 shots, main names.
  I look at the frames of every shot where they differ, or 40 drawn at random (seed 65) if more.
- **Shots that used to be right:** of the shots where v10 had no main flag in 0061, those whose main
  names changed in v11. I look at all, or 40 drawn at random (seed 65) if more.
- **Unnamed people:** count the shots with General Dodonna or a pilot and no such name in v11.
- **Weakness known in advance:** the cast, the check and my eye are all Claude Opus. Only the
  Gemini comparison is independent, on 260 shots picked where v10 failed.
