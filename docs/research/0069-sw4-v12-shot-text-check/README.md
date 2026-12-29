---
id: 0069-sw4-v12-shot-text-check
type: note
purpose: "Every shot description of sw4_v11 checked against its frames by Claude on the subscription ($0), the wrong ones described again by a general encode step, and the result measured on a fresh sample (sw4_v12). Rules set first. 16% of v11 texts were plainly wrong, 1.5% of v12."
scope: ["research", "encode", "prompts", "star-wars", "qa"]
tags: ["research", "prompts", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0065-sw4-v11-claude-cast/README.md"
  - "research/0061-sw4-v10-full-cast-check/README.md"
  - "research/0063-describe-first-cast-trial/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
  - "tasks/0032-shot-text-check-step/task.md"
---

# Every shot description checked against its frames (sw4_v12)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `1a251cf9`, 29 Dec 2026. The rules below were committed before any answer (`9dc07ae`).

## Answer

**About 1 shot text in 6 was plainly wrong in v11, not 1 in 20. In v12 it is about 1 in 70.** The step rewrote
629 of 2,070 texts. All four bars are met, the first exactly at its limit. $0 spent.

| Bar | Result | Met |
|---|---|---|
| at most 3 of 200 texts plainly wrong in v12 | v11: 32 of 200 (16.0%, range 11.6 to 21.7). v12: 3 of 200 (1.5%, range 0.5 to 4.3) | yes, just |
| at least 80% of held-out one-fact changes caught | 60 of 60 (12 of 12 in each part) | yes |
| at most 5% of changed shots worse | 1 of 105 (range 0.2 to 5.2%); 101 better, 3 the same | yes |
| v11 unchanged, $0 | all 288 files have the same sha256; every call was on the plan | yes |

- **Still wrong in v12:** 278, 633 and 1545. The check did not flag them, so their text is v11's.
- **Made worse:** 188. The old text had a dark figure in a rock gap; the new one says nobody is there. Enlarged,
  a dark shape does rise in the gap.
- **How close bar 1 is:** 7 more v12 texts were borderline and counted as right (6 unchanged, 1 rewritten), and 1
  could not be judged. A stricter reader could fail this bar.
- None of the 65 rewritten texts in the sample was plainly wrong.

v12 is `~/lossy-encode/sw4_v12` (`shots.json` sha256 `cd20d227...`). Only `description` and
`temporal_segments` of flagged shots differ from v11. The shot order and encode fingerprint are v11's
(review found the first build wrote the shots sorted, which changed the fingerprint; v12 was rebuilt from the
saved answers with no calls, same text). The page for the yes or no is
`~/lossy-encode/v12-review/index.html`.

**The full run still points at v11.** `check_ready.py` pins v11's `shots.json`. A yes to v12 needs that pin and
the launch block changed first. That is left for Will's answer.

## What the check found

- Flags by part (a shot can have several): action 322, camera 277, people 132, objects 71, place 23. 159 shots
  were flagged for camera only.
- 113 of the 172 shots with segment texts were flagged.
- 167 shots are really two camera views joined. The text can only fit one, and the cut is still at fault.
- 24 flags read at random before the rewrite: 16 plainly wrong, 6 real but borderline, 2 trivial
  (`flags_looked_at.json`). So the flag count (30%) is higher than the plainly wrong rate (16%).
- One shot needed a second rewrite. None was left unresolved.
- Swapped texts (from a shot 2 to 10 away): 26 of 30 caught. The other 4 were noticed but called slight.
- Decode dry run, $0: v12 gives the same plan as v11 (2,070 shots, 2,687 clips, 126.3 min). Prompts of changed
  shots are a little shorter (median 745 characters against 769, longest 920 against 1,389).
- Quota: 1,081 calls. The 5-hour window went from 21% to 68% and the week from 31% to 35%.

## How far to trust it

- The checker, the writer and the reader are all Claude Opus. An error they share does not show here.
- "Blind" was only partly blind. The labels were hidden, but the new texts have their own style and can often be
  told apart. That could favour v12 in the pairs.
- Two cards were changed on a second look before the key was opened (65 and 79, both to right). Neither
  changes v12's count of 3; v11's would be 33 with 79.
- The one-fact changes are easy to catch, and none was in a shot with segments. The 3 misses in the sample are
  a better guide: 3 of the 135 texts it passed were plainly wrong.
- The bar moves with the company: the same untouched shots drew more flags in the full run than among planted
  faults (18 against 6 of 57, and 32 against 19 of 90).
- No clip was rendered, so it is not measured how much better the video gets.
- The cast is unchanged. About 1 line in 5 still has the wrong speaker, and up to 202 shots leave out a
  creature or masked character.
- Running `costumes` again on v12 may read scenes again, because its keys include the subjects text.

## Run it again

```bash
uv run python tools/claude_encode.py encode.py check-text ENCODE_DIR --workers 4   # resumes; done = asks nothing
uv run python docs/research/0069-sw4-v12-shot-text-check/measure.py score          # from verdicts.json
uv run python docs/research/0069-sw4-v12-shot-text-check/review_page.py
```

`verdicts.json` holds every verdict that was not "right", with a reason; `results.json` holds the scores.

## Rules (committed before any answer)

**Plainly wrong.** A video drawn faithfully from the words would show something a viewer of the shot would
call wrong at a glance, in at least one of:

| Part | Plainly wrong | Not plainly wrong |
|---|---|---|
| action | the main thing that happens is not what the frames show, or is an event they rule out | a small gesture, a guess at motion between frames, tone |
| people | a different kind of figure, or a clearly wrong number of main figures | hair shade, age, exact crowd size, a name |
| place | another kind of place (a street for a control room) | a vaguer or fancier word for the same place |
| objects | a main object that is not there, or taken for something else | a small prop, a colour shade |
| camera | shot size two or more steps out, or a move the frames contradict | one step out, a slight move, static against slight |

- Sound and music are not judged: frames cannot show them. Lighting, colour and mood count only when they
  put the shot in another place or time of day.
- A shot that is really two camera views joined is not wrong when the text fits either view. It is
  counted apart: the cut is at fault, not the text.
- Can't tell (too dark, too blurred) is never counted as wrong. It is reported.
- Long shots: every segment text is judged on its own frames. One wrong segment makes the shot wrong.

**The step.** `encode.py check-text`, the same on any film: check every text in a call that sees only the
frames and the text (no cast, names list, speech or earlier reasoning); describe each flagged shot again
from its frames with the reasons for the flag; check the new text; at most two rewrites. Used as written.
The cast list is not changed. The rewrite is given the look of the people cast in the shot, and told that
the frames win.

**What the check misses.** Known wrong texts, made two ways and mixed with untouched ones so that a call
cannot tell: one fact changed by Claude (action, people, place, objects, camera in equal numbers), and the
text of a shot 2 to 10 away. A development half, with shots 407, 1427 and 1937, may be used to
change the prompt. The held-out half is run once, on the final prompt.

**Final sample.** 200 shots drawn at random (seed 69), leaving out 0067's 60 shots and every shot used in
development. I read each v11 text, and each v12 text that differs, against the frames. The cards are
shuffled and do not say which version a text is from or whether it was flagged. Ranges are 95% (Wilson).

**Made worse.** Every changed shot in the final sample plus 40 more changed shots at random (seed 70), old
and new side by side with the order hidden: better, same or worse. Worse means the new text has a plain
error the old one did not have, or loses a main fact the old one had right.

**Done means all of:**

1. at most 3 of the 200 texts plainly wrong in v12 (upper end of the range under 5%);
2. at least 80% of the held-out one-fact changes caught;
3. at most 5% of the changed shots looked at are worse;
4. v11's files have the same sha256 before and after; $0 spent.

If a bar is missed the result is reported as missed. The prompt is not tuned on the final sample.

**Weakness known in advance:** the check, the rewrite and my eye are all Claude Opus, so an error they share
will not show.
