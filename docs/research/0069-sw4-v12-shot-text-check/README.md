---
id: 0069-sw4-v12-shot-text-check
type: note
purpose: "Every shot description of sw4_v11 checked against its frames by Claude on the subscription ($0), the wrong ones described again by a general encode step, and the result measured on a fresh sample (sw4_v12). Rules set first."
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

Steady task `1a251cf9`, 29 Dec 2026. Results to come: this commit holds only the rules.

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
