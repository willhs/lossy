---
id: 0051-speaker-gate-strategy-memo
type: note
purpose: "Strategy memo after five failed tries at speaker attribution gate B (28 of 35): can 35 lines judge the gate, does the gate matter to the 1 MB premise, the three best untried approaches, and a recommendation."
scope: ["research", "encode", "speakers", "full-run", "star-wars"]
tags: ["research", "strategy", "speakers", "gate", "statistics", "no-manual-tweaks"]
related:
  - "research/0050-sw4-automated-name-free-encode/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0032-rate-distortion-protocol/research.md"
---

# Speaker attribution: is gate B worth another try? (20 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `0a5b7a5c`. Spend **$0**: no model call, no footage, no code change outside this
directory. Numbers come from `gate_stats.py` here (output: `evidence/gate_stats.txt`), which reads
research 0050's saved per-line results and read-only copies of the run files on budgie.
Tags: **[measured]** = printed by the script or read in a file; **[estimate]** = my judgment.

## Answer

**Move on. Use v7's `speakers.json` for the run, stop tuning against the 35 lines, and turn gate B
from a pass/fail line into a number that is reported with the film.**

1. **35 lines cannot judge gate B.** 26 of 35 and 28 of 35 are the same result statistically. A
   step that is truly 80% accurate fails the gate 40% of the time; one that is truly 74% passes it
   28% of the time.
2. **Gate B is not a gate for the 1 MB premise.** A wrong speaker changes one thing: which stock
   voice reads the line. It does not touch the picture, the bytes (speakers are about 1% of the
   bundle) or the fidelity measure. No launch checklist ever listed it.
3. **Three untried approaches** are worth naming (below); only one, a stronger text model, is
   likely to move the score much, and its gain on Star Wars would be partly model memory.
4. **The five tries shared a premise that is wrong:** that these 35 lines can tell a good step from
   a bad one. Fix the measure before any further fix to the step.

Premise check on the task itself: the scores are as stated (v4 21, v5 19, v6 22, v7 27 in-sample
and 26.0 held-out, v8 26; 0050 README). One thing the task assumes is not so: gate B was never a
launch gate. It is a step test 0050 set for itself (`0050 README:362`), 80% with no derivation.
0048's go/no-go list has no speaker item; the recorded hold is character continuity plus Will's GO
(`0048 README:239-262`). 0050 already says "Keep v7's `speakers.json` for any render now".

## 1. Is 35 lines enough? No

All **[measured]** (`evidence/gate_stats.txt`, section 1).

| Score | 95% interval (exact) |
|---|---|
| 26 of 35 (v8) | 57% to 88% |
| 27 of 35 (v7) | 60% to 90% |
| 28 of 35 (the gate) | 63% to 92% |

- **28 vs 26 is not distinguishable.** As two samples: p = 0.78. On the same lines (paired), two
  lines gained and none lost gives p = 0.50. v7 and v8 differ by one line (p = 1.0).
- **The gate is close to a coin toss near the line.** Chance of scoring 28 or more, by true
  accuracy: 70% -> 13%, 74% -> 28%, 77% -> 43%, **80% -> 60%**, 85% -> 86%. The swaps <= 3 half
  makes passing rarer still.
- **Not even v4 -> v7 is significant** on these lines (10 gained, 4 lost, p = 0.18). I believe v7
  is better, because the mechanism is clear (the Han/Luke exchange), but the lines do not prove it.
- **No run can now be shown better than v7 here.** The candidate lists cap the score at 31, so the
  most a new run can gain is 4 lines, and 4 gained with none lost is p = 0.125. That includes the
  visual active-speaker run (sw4_v9) unless it also changes the candidates.
- **To tell 74% from 80% needs about 340 independent lines**; a +/-5 point interval needs about 250.
- **The lines are not independent.** They come from two scenes (7 and 28 lines). If lines in a
  scene share their fate even slightly, the 35 are worth 13 to 26 lines.
- **The lines are not a fair sample of the film.**
  - 23 of the 35 are hand fixes, which are by construction lines the old stage 4 got wrong.
  - 32 of the 35 are decided by "nearest seeded voice"; film-wide that is 851 of 1,298 (66%).
    One of the 35 is a certain (seed) line; film-wide 12.6% are.
  - Both scenes are on the Death Star with the leads. The final battle, the homestead and the
    Imperial conference are not sampled. Film-wide problems the 35 lines cannot see:
    - Uncle Owen is not in the roster, so all his lines are wrong (23 in the old file, 12 now
      given to Obi-Wan).
    - "Red Two" has 88 lines, 80 of them in the last quarter of the film. The old file gave 44 of
      those to Luke. The old file is not truth, but a wingman with 88 lines is not plausible.
- **The labels have noise of about the size of the gap.** Line 969 is labelled "narrator" for a
  line troopers say; v7 names a trooper and is marked wrong. From my memory of the published
  screenplay, **not checked against the film** [estimate, medium confidence]: 967 ("Give me regular
  reports") is an officer, not Obi-Wan, and 986 ("I think we took a wrong turn") is Luke, not Han.
  v7 picks a trooper and Luke. If so, v7 is right on up to 30 of 35 and the same four or five
  lines hold the failure in every run (never right in v4 to v8: 969, 975, 977, 986).
- **The lines are used up.** Five runs and a 256-rule family were chosen while looking at them
  (0050, task 0024).

A rough film-wide cross-check, **[measured]** but weak: v4 (text) and v7 (voice) name the same
speaker on only 66.6% of the film's lines, so their two error rates add up to at least 33%.
Weighting the 35 lines by whether v4 and v7 agree gives about 78% for v7 film-wide. That is the
same as the 77% on the labels, and just as uncertain.

## 2. How much do speaker errors hurt? Less than what is already accepted

What a wrong speaker changes **[measured: code read, `decode.py:664-681`, `manifest.py:401-416`]**:

- Only the voice. The line's words and timing are the same. The picture never reads
  `speakers.json`; there is no lip sync and no "who is talking" in any prompt.
- The voices are 19 stock ElevenLabs voices, no cloning (`voice_casting.py:28-50`). No line sounds
  like its actor even when the speaker is right. A speaker error is a consistency error: this
  line is in a different stock voice from that character's other lines.
- **All 8 of v7's wrong lines on the labels swap one male voice for another** (16 s of 82 s; by
  time v7 is 80% right). None crosses sex. The worst kind of error (a woman in a man's voice, a
  droid given lines) is the kind the voice step already fixed: the sex read is right on 22 of 24,
  and R2-D2 and Chewbacca hold 1 and 0 lines.
- Bytes: `speakers.json` is 5.5 KB xz as written, 2.8 KB as names only, of a 458 KB bundle. Right
  or wrong costs the same.
- The fidelity measure (0032) is "video-channel text only. Dialogue and sound text are excluded".

Against other error sources **[measured in the cited notes; ranking is my estimate]**:

| Error | Size | Reaches |
|---|---|---|
| Wrong or drifting faces | Will "didn't see the character consistency I was hoping for" (0034); Han "late twenties to 40s" (0044) | every shot with a person |
| Wrong costume | 7 of 14 shots in costume at base (0041) | every shot with a person |
| Wrong person on screen | 4 wrong of 10 changed shots by eye (0045); Owen drawn 75 shots after death (0030) | the picture |
| Shot not recognisable | shot-level top-1 34.9% at N=10, Seinfeld (0033) | the picture |
| Lines with no speech at all | the 26 lines the provider refused before are no longer reworded; refused again, they stay silent (0050, ADR 0011) | silence |
| Speaker missing from the roster | Owen, Wedge, Gold squadron (0050) | every line of theirs |
| **Speaker swapped (gate B)** | about 1 line in 4 on the labels, same sex | one stock voice for another |

Speech covers 48% of the runtime (3,612 of 7,484 s), so a quarter of lines in the wrong voice is
audible. But it sits at the bottom of this table, and the project's own text says "Output quality
being bad is a feature, not a bug" (`docs/philosophy/vision.md:29`) and that model memory and lost
hand fixes are accepted and recorded (ADR 0011). A 6 Sep log entry already accepted a
speaker-error floor as a known limit (`docs/log.md:34-35`).

## 3. The three most promising untried approaches

Ranked by expected gain per cost. Gains are **[estimate]**; none was run. Tried already and not
repeated: who-is-who clauses, Gemini voice reads, ECAPA links and votes, seeded voices, split
turns, a Viterbi decode, vocal separation, WavLM (0050). In flight and not duplicated: visual
active speaker (sw4_v9).

| # | Approach | Why it could work | Expected gain | Cost |
|---|---|---|---|---|
| 1 | **Stage 4 with a stronger text model and real context.** One tier above flash-lite; send the scene's shot descriptions; batch by scene instead of 50 lines with no overlap; allow any roster name, not only candidates. | Stage 4 today sees only the line text and a candidate list (`encode.py:1946-1963`). Its picks are also the seeds and the fallback of the voice step, so every later step inherits its errors. The candidate cap (3 lines) goes away. | +3 to +5 of 35 on SW4. Much of it would be the model's memory of the film, which ADR 0011 accepts but which will not carry to the control title. | Paid: about $1 to $3 film-wide, cap $3. Needs Will's approval. Size M. |
| 2 | **Dialogue from the centre channel.** Embed voices from the front-centre channel of a 5.1 source instead of the stereo film mix. | Voice vectors on the mix are weak: pair AUC 0.79, same-speaker cosine 0.38. Music and effects are the likely cause, and the centre channel carries dialogue almost alone. Every voice step gets better input, most of all the 1 s turns v8 lost. | +1 to +3 of 35; larger film-wide (battle, comlink lines). | $0. Needs a 5.1 source file for SW4; the current file is stereo. Generic for any disc. Size S to M. |
| 3 | **Cast voices by voice cluster, not by name.** Cluster the line vectors film-wide, give each cluster one stock voice chosen from what was heard (sex, age band, accent, already paid for in v5). Names stay for the picture only. | The decoder needs "which lines share a voice", not "who". 0050 found "same voice?" works (27 of 31 links) and "who" is what fails. A person missing from the roster (Owen) still gets his own voice. Scored by pair agreement, which needs no name labels to be right. | Unknown on the 35 (the score changes meaning). Removes roster and candidate errors by design. Risk: one actor split into two voices. | $0, probe first on the saved vectors. Size M. Best after #2. |

Not in the top three: re-seeding from confident picks, and scene-wide candidate lists. Both are
free, both are small changes to the v7 rule (+0 to +2), and neither can be judged on the 35 lines.

**Before any of them: new labels.** Align the subtitles to a public screenplay or transcript by
text and take its speaker names as **evaluation labels only** (ADR 0011 allows hand-made data for
that and nothing else). $0, size S to M, probably 800+ lines across the whole film, which gives
about +/-3 points. The screenplay differs from the final cut, so unmatched lines are dropped. It
must never feed the encoder.

## 4. Recommendation

| Option | For | Against |
|---|---|---|
| Keep pushing at 28 of 35 | One more idea might pass | A pass would be luck as often as skill (section 1); each try costs a job; the labels are spent |
| **Change the gate** | The run needs a number it can report, not a line it cannot judge | Needs the new label set (one small job) |
| **Move on with errors acknowledged** | Speakers never blocked the run; the error is the mildest in the film; fits ADR 0011 and the vision | About 1 line in 4 is in the wrong stock voice, and that ships |

Do both bold rows, in this order:

1. **Freeze speakers at v7.** Run `voice_casting.py` on it ($0.002), as 0050 says. Speakers do not
   block the full run.
2. **Retire "28 of 35, swaps <= 3" as a gate.** Let sw4_v9 finish, but read it as gained and lost
   lines against v7, not as pass or fail. Start no v10 on these lines.
3. **Build the screenplay-aligned labels** (evaluation only) and measure v7 and v9 film-wide.
   Publish that number with the film as a known limit, next to the roster gaps.
4. **Replace the gate with checks that can be judged:** silent designs hold no lines; no labelled
   line crosses sex; every speaker has a voice; film-wide accuracy is reported, with its interval.
5. **At most one more attempt, approach 1,** only if Will wants better speech for the Star Wars
   film itself, judged on the new labels, cap $3. Approaches 2 and 3 are better kept for the
   control title, where model memory will not help.

Will's calls, not made here: whether to spend on approach 1, and whether a floor on film-wide
accuracy should exist at all once it can be measured.

## What I looked for and did not find

- Any note or checklist that makes gate B block the run.
- Any verdict from Will on the voices or the speech; nobody has listened yet (0030).
- Any render that uses v3 to v8 inputs, so nobody has heard a v7 speaker error in the film.
- A fidelity score for SW4 (0033 is Seinfeld only).
- A check of the suspect labels (967, 986) against the film: this task may not open footage.

## Files

- `gate_stats.py`: the statistics and film-wide counts. `--runs DIR` wants copies of
  `budgie:~/lossy-runs/star_wars_iv_v{2,4,5,6,7}` JSON files (and v7's `shots.json`).
- `evidence/gate_stats.txt`: its output for this memo.
- `decisions.tsv`: what was ruled out and why.
