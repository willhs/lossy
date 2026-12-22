---
id: 0062-how-few-words-protocol
type: note
purpose: "Rules for research 0062, committed before any reader saw a text: scenes, budgets, squeezing methods, arms, questions, scoring and comparisons."
scope: ["research", "encode", "rate-distortion", "protocol"]
tags: ["research", "pre-registration", "rate-distortion", "text", "contamination"]
related:
  - "research/0062-how-few-words/README.md"
---

# Rules, fixed before the test

Committed after the texts were made and before any of them was read. Code:
[`squeeze.py`](squeeze.py) makes and tests, [`analyse.py`](analyse.py) scores.

## Scenes

Copies of four finished encodes' `shots.json`: Star Wars IV (`star_wars_iv_v2`), Seinfeld S01E03,
Better Call Saul S01E01 (first ten minutes) and Curb Your Enthusiasm S01E01, from most to least famous
(my order). A model split each into scenes. Scenes with 8 or more shots are eligible; the list is cut into
equal parts by time and one scene is drawn from each by a seeded generator: 6 a title, but 4 for Better Call
Saul, which only has 4. That makes **22 scenes** ([`data/scenes.json`](data/scenes.json)). Up to 12 evenly
spaced shots of a scene make its full text. Two more shots are held out for the matching question.

The answer key ([`data/key.json`](data/key.json)) was written by Opus from the unsqueezed text plus the
dialogue, and I read all of it. It has where the scene sits in the story, 1 to 4 people, three things that can
be seen, and one plot point.

## Texts

| Arm | What | Budgets |
|---|---|---|
| anon | Names, invented words ("lightsaber") and on-screen writing swapped for plain ones, no dialogue; three methods | 100, 50, 25, 10, 5%, one line (80 bytes) |
| field | anon, but only one kind of detail: people, action, place, sound, look (light, colour, mood, camera) | 10% |
| named | Names and dialogue kept; rewrite only; same byte budgets as anon | 100, 25, 5%, line |
| told | The anon rewrite, and the reader is told the title | 5%, line |

Methods: **cut** drops whole fields in a fixed order (sound, colour, light, mood, camera), then whole shots,
then words off the end, with no model. **Rewrite** asks Opus for the best shorter version. **Unusual** asks
Opus to keep only what would be surprising in another film. A text over its budget is trimmed by the script.
100% is the whole anon text of that scene, about 8,000 bytes. Seinfeld's encode has no dialogue in it.

## Questions

Every call is a fresh `claude -p` Opus 5.6 session with no tools, settings or files.

- **Reading**, 27 conditions by 22 scenes: title, which moment, who, what happens, and which words helped. A
  session sees up to four texts, one from each title, all in the same condition, so it never sees a scene
  twice or two scenes of one title.
- **Matching**, no-name texts only: which of four pairs of shots came from the same scene. The right pair is
  the held-out shots; the other three pairs come from the nearest other scenes. One session answers all 22 for
  one condition. Chance is 25%. One blank-text session measures guessing.

## Scoring

- `title`: the right film or show is named (a word match, no judge).
- **`scene`, the main measure**: title right, and a blind judge says the answer points to this moment.
- `picked`, `named`: share of key people picked out at all, and by character name.
- `seen`, `plot`: share of the three visible events, and the plot point, that the answer states.
- `seen_left`, `plot_left`: the same, but stated by the text itself. `added` is the share of the four that
  the answer has and the text does not: what the reader brought.
- `match`: right choice out of four.

The judge marks all of a scene's answers in one call, shuffled, without conditions. I will check a random 40
of its scene marks myself.

**Falls off** means the first budget whose mean is below half the full-text rate (for matching, half way
from chance). Intervals are 95% bootstraps over scenes within titles. With 22 scenes only large gaps will
show, and a gap whose interval includes zero is reported as not shown.

Comparisons fixed now: the three methods at 5% and one line; named against anon; told against anon; each
field against the 10% cut; Star Wars against the other titles.

A failed call is retried once, then counted as missing. Hard cap 300 calls, 6 at a time.
