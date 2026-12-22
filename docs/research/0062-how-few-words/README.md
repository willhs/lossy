---
id: 0062-how-few-words
type: note
purpose: "How far a scene's description can be squeezed before a fresh reader no longer recognises the scene: 22 scenes, four titles, six budgets, three ways of squeezing, with and without names. $0."
scope: ["research", "encode", "rate-distortion", "star-wars"]
tags: ["research", "rate-distortion", "text", "contamination", "compression"]
related:
  - "research/0062-how-few-words/protocol.md"
  - "research/0021-training-data-contamination/research.md"
  - "research/0032-rate-distortion-protocol/research.md"
  - "research/0005-compression-analysis/research.md"
---

# How few words can a scene lose?

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `ed1133b3`. Spend **$0**: `claude -p` on the subscription, text only. The readers were all
Claude, not people. Rules were committed before any reader ran: [`protocol.md`](protocol.md).

## Answer

- **A scene can lose about 90% of its words and still be recognised about half the time.** With names and
  dialogue removed, the full text (about 1,300 words) got the scene right 77% of the time. A rewrite to 127
  words got 50%, 66 words got 36%, and one line of 15 words got 23%. [Direct]
- **Somewhere around 60 to 130 words is where it goes**, if the shortening is done well. Dropping fields and
  shots by rule loses it sooner, between about 310 and 110 words. [Supported]
- **What is lost first is which film, not which scene.** Tell the reader the title and the same 66 words go
  from 36% to 86%, and the same 15 words from 23% to 68%. [Direct]
- **How the words are spent matters more than which kind of detail they carry.** At 5%, a rewrite of the
  whole scene keeps 77% of its visible events. Cutting fields and shots by rule, which
  leaves one cut-off shot, keeps 8%. [Direct]
- **The pictures survive, the plot does not.** No no-name text ever stated the plot point. When a reader
  gave it, it came from memory. [Direct]

## The curve

Share of 22 scenes where a fresh reader named the right title and the right moment. No names, no dialogue.
Brackets are 95% intervals; with 22 scenes they are wide. [Direct]

| Budget | Bytes | Cut by rule | Rewrite shorter | Keep only the unusual |
|---|---|---|---|---|
| 100% | 7,985 | 77% [64-91] | same text | same text |
| 50% | 3,200-3,800 | 59% [41-77] | 68% [50-86] | 59% [41-77] |
| 25% | 1,600-1,800 | 46% [27-64] | 59% [41-77] | 59% [41-77] |
| 10% | 640-730 | **18%** [4-32] | 50% [32-68] | 46% [27-64] |
| 5% | 330-370 | 14% [4-23] | **36%** [18-55] | 46% [27-64] |
| One line | 76 | 4% [0-14] | 23% [9-41] | **18%** [4-32] |

Bold is where it falls off: the first budget under half the full-text rate (39%). The rewrite missed that
line at 5% by less than one scene, so do not read "unusual lasts longer" into it.

- Rewrite beats cut at 5% by 23 points [4 to 41], and unusual beats cut by 32 [14 to 55]. [Direct]
- Rewrite against unusual: no difference shown at 5% (9 points for unusual [0 to 23]) or at one line.

What else the answers got right, for the rewrite: [Direct]

| Budget | Title | Key people picked out | Named | Visible events in the answer | Visible events left in the text |
|---|---|---|---|---|---|
| 100% | 96% | 93% | 74% | 80% | 96% |
| 10% | 82% | 91% | 62% | 67% | 91% |
| 5% | 77% | 86% | 57% | 67% | 77% |
| One line | 55% | 58% | 34% | 23% | 23% |

Six of the 22 scenes were still recognised from at least one of the three one-liners: two from Star Wars, one from
Seinfeld and three from Better Call Saul.

### The four-way matching question was too easy

Picking which of four pairs of unseen shots came from the same scene was right 96 to 100% of the time at
every budget, even one line, and even from sound notes alone. A blank text scored 14% (chance is 25%), so
the layout gave nothing away. I suspected that readers were ruling options out across the 22 items in a
session, so I ran the four hardest cases again, never putting two scenes from one title together: 85 of 88 right. The
real reason is that neighbouring scenes happen in different places. So a line is enough to tell a scene from
its neighbours, but **this question gives no curve**. [Direct]

One cell is missing: the place-only matching session failed twice to give a readable reply. In the re-run
it scored 22 of 22.

## How much is the model already knowing the film?

A lot of the naming, and all of the plot.

| Title | Title named, 5% and one line, all methods | Scene right, same texts | Scene right at 5% rewrite | Same, told the title |
|---|---|---|---|---|
| Star Wars IV | 89% [78-100] | 36% [11-64] | 50% | 67% |
| Seinfeld S01E03 | 72% [56-89] | 11% [0-28] | 17% | 83% |
| Better Call Saul S01E01 | 58% [33-83] | 46% [25-67] | 75% | 100% |
| Curb Your Enthusiasm S01E01 | 14% [6-22] | 8% [0-19] | 17% | 100% |

- **Fame gets the film named, not the scene.** A golden robot gives away Star Wars, but not which corridor.
  Curb was never named from one line, yet once told the title the reader placed all six of its scenes from
  66 words. [Direct]
- **Told the title, readers did as well on the obscure episodes as on Star Wars.** The model knows those
  too, so no title here is a true "never seen it" control. [Supported]
- **Names help most when little else is left.** On one line, names and dialogue double the rate, 23% to 46%
  (gap 23 points [9 to 41]). At 100%, 25% and 5% no gap is shown. For Star Wars, names took one line from
  33% to 83%. [Direct]
- **Plot is pure memory.** Readers gave the plot point in 27% of full-text answers although it was in none
  of the texts. Over all no-name texts it was 50% for Better Call Saul, 18% Seinfeld, 4% Curb and 0% Star
  Wars. [Direct] Star Wars' plot points in the key are longer, which may explain its zero. [Speculative]
- **It knows when it is guessing.** Below 20 on its own 0-100 confidence, the reader named the right title 26%
  of the time; from 60 up, at least 98%. Of its 157 wrong titles, 15 were "Seinfeld". [Direct]

## What kind of detail is worth its bytes?

One kind of detail only, each at the 10% budget (630 to 720 bytes). [Direct]

| Kind | Share of the encoder's words | Title | Scene | People picked out | Visible events in the answer |
|---|---|---|---|---|---|
| People | 15% | 77% | 18% | 86% | 30% |
| Action | 23% | 46% | 23% | 54% | 32% |
| Place | 12% | 36% | 18% | 26% | 9% |
| Sound | 14% | 32% | 14% | 25% | 11% |
| Look (light, colour, mood, camera) | 36% | 46% | 14% | 24% | 6% |
| *All kinds, rewritten* | | *82%* | *50%* | *91%* | *67%* |

- **People are the best single buy for naming the film; people and action for saying what happens.** Look,
  place and sound are 62% of the encoder's words and did least for events.
- For the scene itself, **no kind beats another**: every gap against the 10% cut includes or touches zero.
- **The mix beats every single kind**, at the same size. A scene is a combination.
- The words readers said helped most were usually one odd object with a person: a unicorn on a legal pad,
  Scrabble with a man holding a bowl of food, a furry creature with a bandolier, a hand near a trouser zip,
  cinnamon rolls in black and white. [Supported: read from the `clue` answers, not scored]

## What this suggests for the encoder

These are ideas to test, not changes to make. This test asked whether a **reader** recognises the scene. A
video model needs look and camera words a reader does not.

1. **Add one scene line.** The encoder describes each shot on its own, so a scene repeats itself. About 66
   words across the shots kept 77% of the visible events. A scene line of that size, shared by all its shots,
   costs about 5% more text. Cheapest first test: does the line fix who and what in shots the encoder now
   gets wrong?
2. **If text must shrink, rewrite across shots. Never drop shots or cut strings short.**
3. **Protect the odd object.** Tell the describe prompt to name the one thing that would be strange in
   another film. It costs a few words, and those words did the work here.
4. **Look and sound are the first place to look for savings**, but only after a render test. Here they are
   50% of the words.
5. **Plot lives in the dialogue.** Shot descriptions never carry it, so a "film as text" needs the subtitles.

## Funny ones

The wrong guesses are other titles this repo does not name, so they are described here instead.

| What was left | What the reader saw |
|---|---|
| "Awkward handshakes at a movie theater; raised warning finger; crossed-arms wait" (Curb) | The cinema date in a teenage vampire romance |
| "Five diners hold menus; bald man looks down as woman stares; a bell rings" (Curb) | The last scene of a famous mob series |
| "Scrabble with a pointer; man in beaded necklace looms with plastic bowl of food" (Seinfeld) | A drama set in a care home |
| "Masked man in black armor chokes red-haired man, slams his face onto a table" (Star Wars) | A superhero interrogating a clown |
| "Shadow arm gestures over urinals; pink urinal screen close-up; guard stares" (Better Call Saul) | A documentary about finding a public toilet, 58% sure |
| "...a fantasy illustration of a muscular warrior riding a unicorn..." (Better Call Saul) | A comedy about a teenage fantasy writer |
| "...both sitting in a hospital bed" (Seinfeld: the encoder's mistake, they are Jerry's parents in his bed) | The weepy end of a romance |

And the best save, from 15 words: "Man and older woman play Scrabble and talk; a curly-haired man holds
food." The reader named the episode, Kramer, and the made-up word "quone", which is nowhere in the text.

## Limits

- 22 scenes, and one reader model. People may do worse on obscure titles and better on beloved ones.
- The same model family wrote the answer key, squeezed the texts, read them and judged them. I read the
  key and marked 40 random right-title answers without the judge's marks beside them, though a couple had
  already appeared on my screen: we agreed on 36. I
  was more generous on three, the judge on one. [Direct]
- Replacement words can leak: Vader became "the masked man", and C-3PO is still a golden robot. That is
  the description doing its job, but it favours Star Wars.
- A right title is a word match, as fixed in the rules. In 11 answers it was another Star Wars entry; none of
  those was marked right for the scene.
- Answers were held to three short sentences, so "events in the answer" is capped below what the text holds.
- The descriptions carry the encoder's own mistakes. `star_wars_iv_v2` is an old encode, not `sw4_v10`.

## Run it again

```bash
python3 docs/research/0062-how-few-words/analyse.py     # every number above, from data/, about 20 s
python3 docs/research/0062-how-few-words/squeeze.py STAGE --scratch DIR   # needs the four encodes
```

289 model calls reached Claude, under the cap of 300 and 6 at a time. Another 205 attempts were refused by the
subscription's 5-hour limit and were run again later; no prompt or text changed. The four encodes have the
same sha256 before and after. The texts with names and dialogue are not committed (public repo); in
`data/answers.json`, guesses at titles this repo does not name are blanked out. Trail:
[`decisions.tsv`](decisions.tsv).
