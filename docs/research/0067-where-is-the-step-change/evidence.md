---
id: 0067-evidence
type: note
purpose: "Evidence behind research 0067: how it was done, the byte and matching measurements, past attempts grouped by premise, assumptions, what each attacker found, cost arithmetic and web sources."
scope: ["research", "strategy", "evidence"]
tags: ["research", "strategy", "escalator", "sources"]
related:
  - "research/0067-where-is-the-step-change/README.md"
---

# Evidence for 0067

## How it was done

1. Wrote down what winning means before reading any project note: someone who knows the film presses play,
   recognises it, follows it and keeps watching; then the same command works on another film.
2. Four fresh agents designed from a blank page, each from a different angle, told not to open the project.
   **Not fully blind**: project instructions and memory lines were visible in their context, and all four said so.
3. Read the project's notes, then measured the leading idea for $0.
4. Two fresh agents with full access tried to kill it. The first took the picture idea, the second a "draw the whole
   film as stills first" version. I re-ran the first one's window scores and got the same numbers.

## What the blank-page designs said

| Angle | Design | Its price per film (guessed) |
|---|---|---|
| Today's tools | LTX-2.5 in 10 s blocks of 2-4 shots, with drawn cast references | $26-28 |
| Delete it | 128-byte picture tokens per keyframe, repaired by klein, moved by LTX-2.5 | $25-30 |
| Another field | Rough animatic first, checked whole, then painted | $23 |
| Price no object | JoyAI-Echo-1.5 (LTX-based, cast memory), extra takes on key shots | $28-39 |

Two of the four chose to send picture or layout data. None got a full-motion film under about $20 at 720p.

## Measured here ($0)

[`filmstrip.py`](filmstrip.py) packs the middle frame of all 2,070 SW4 shots into one AV1 stream and asks SigLIP2
(0033's yardstick) to pick each shot from its 9 neighbours. 300 shots in three runs of 100. No frame is committed.
Results: [`strip_results.json`](strip_results.json).

| Picture | Whole film | Bytes a shot | Same frame | A different frame of the shot |
|---|---|---|---|---|
| 192x80 | 258 KB | 125 | 13% | 13% |
| 256x108 | 363 KB | 176 | 14% | 12% |
| **256x108** | **704 KB** | **340** | **27%** [22-32] | **24%** |
| 384x160 | 1,120 KB | 541 | 42% [37-48] | 34% |
| Sharp frame (ceiling) | | | | 78% [73-82] |

The score punishes blur, so it probably understates what a repainted picture would get (guessed). By eye at 340
bytes: layout, light, colour and shot size are there; faces are smears, and one alien is gone.

On 0035's window (shots 1284-1321), same question. Intervals overlap, so no order is shown between renders and
thumbnails. The renders come from older encodes, not v11.

| Input | Right shot picked |
|---|---|
| Three existing LTX renders | 34%, 34%, 40% [21-55 across them] |
| 340-byte picture | 29% [17-45] |
| 541-byte picture | 42% [28-58] |
| Another real frame | 76% [61-87] |

**Bytes, v11, xz.** The five files as they are: about 466 KB, so with the strip 1.17 MB, **over the limit**.
Keeping only timing, dialogue, who, action, sound and music (222 KB) plus cast, costume, speaker and voice files (23 KB)
gives 245 KB, and **949 KB** with the strip.

## Past attempts, grouped by the premise they share

My grouping, from the notes' own verdicts.

| Premise | Notes | Best real gain |
|---|---|---|
| Better words and labels will fix the picture | 18: 0020, 0021, 0028, 0041, 0045, 0049-0052, 0055, 0056, 0058-0061, 0063, 0065, 0066 | Confirmed main-cast errors 17.8% to 0.5% (0065). Its effect on a render is unmeasured |
| An invented face can be held steady | 9: 0029, 0034, 0035, 0038-0040, 0042-0044 | Face swap, +0.107 likeness (0039). Mixed shots, anchors, best-of-3 and end frames all failed |
| A better or cheaper renderer | 4: 0017, 0018, 0022, 0025 | LTX-2.5, 2.1 to 2.7-2.8 of 5 |
| Make the long run safe | 10: 0023, 0024, 0026, 0030, 0046-0048, 0053, 0054, 0064 | A run that can be left alone |
| Does it look like the film? | 3: 0032 (chart never run), 0033, 0062 | The 35% figure |

About 99 of 284 commits since 1 August name cast, speakers, identity, costume, voice, style or faces (a keyword count).

## Assumptions

| Assumption | From | State |
|---|---|---|
| No picture from the film | 0029, one table row on full-quality face crops | assumed; tiny pictures never considered |
| Text only | README, `docs/philosophy/vision.md`, the public post | a product choice, Will's |
| Under 1 MB | the public post, ADR 0011 | a product choice; kept |
| A6000 or A40 is cheapest | 0025, at $0.33/h | expired: RunPod now lists $0.69 and $0.59, and no community prices |
| One shot per generation | the first model used | assumed; LTX-2.5 lists multi-shot (0031 item 4, never tried) |
| klein cannot draw droids or empty scenes usefully | routing rule in `keyframes.py` | assumed; droid-only and space stills were never tested |
| Label accuracy predicts enjoyment | implied by the work since November | assumed |
| No hand edits (ADR 0011) | Will, 15 Dec | kept: the strip is one automatic step |

## What the attackers found

**On the picture idea: wounded.** All accepted and in the README.
- The thumbnail alone does not beat today's renders.
- The first version's "cheaper" claim was false.
- Its "removes identity and costume" claim was false.
- Its byte budget was over 1 MB with today's words.
- A middle frame is the wrong *first* frame: the clip would start halfway through the action. Use the first clean frame.
- Scoring the frame that was shipped rewards copying. Score another frame, and use blind eyes.
- *Vertigo Vertigo* used real keyframes at both ends of each clip; its 73.1% comes from the authors' own metric cut-offs.

**On stills first: wounded, and dead as a $6 finished film.**
- 372 shots of 5 s or more hold half the film.
- Background sound comes from the video model, so stills are silent between lines.
- 1,454 of 2,070 stills are of kinds never tried.
- A good still does not predict a good clip (0034, 0035, 0042).
- Its useful remainder: the run draws its 616 stills before any clip, so they can be looked through early for free.

Both said v11 should not wait.

## Cost arithmetic (guessed from measured rates)

- **First test:** 202 images x 7.3-10 s (0030) + 15 min start-up = 0.66-0.81 h, at $0.59-0.69/h = $0.39-0.56.
- **Extra stills in a full film:** 1,454 x 7.3-10 s = 2.9-4.0 h = $1.74-2.79.
- **5090 film:** 2,687 clips x 28.7 s = 21.4 h x $1.39 = $29.8, before stills and start-up. The tester's clip is 121 frames,
  longer than our average, but it was a home machine, not a pod. RunPod lists 35 GB of RAM with this card, and 0025
  ran out of memory at 50 GB with another model. The card is not in the strategy's list, so it needs a one-line change.
- **0066's test on a 5090:** 12 x 28.7 s + 15 min = 0.35 h = $0.48.
- **Stills film:** $2.48-3.97 of stills + about $2.66 speech + start-up.

## The first test's rules

[`stills.py`](stills.py) applies these to every shot alike. No shot is edited by hand (ADR 0011).

| What | Rule |
|---|---|
| Shots | the 34th, 68th, ... of v11's 2,070: 60 |
| First clean frame | from 2 frames after the cut, within 1 s: not black, and at least 0.8 of the window's median sharpness |
| A's words | the prompt v11's keyframe editor gets (checked word for word). A shot v11 renders from text gets the video prompt after "A single film frame, not a grid." |
| B and C's short words | the shot's `subjects` (who) and `action` (what happens) as encoded, after the same identity blocks and costume lines as A. No style line, shot type, camera, light, colour, mood, setting or sound |
| B's picture | all 2,070 first frames in one AV1 stream at 256x108, crf 50 (the strip above) |
| C's picture | one AV1 still at 640x272, the sharpest that fits in 5,120 bytes |
| Sheets and seed | the run's sheet code and look-alike check; people only, at most two a shot; seed = shot number; the same in all arms |
| Still size | 1280x544 in all arms: the film's own shape. v11 renders 1280x704, which would crop differently from the source |
| Score | SigLIP2, centre square: the still against the shot's **middle** frame and the middle frames of its 9 nearest shots |
| Will's page | 120 pairs (A-B and A-C for each shot), order and sides shuffled, no arm named; a "wrong or merged person" mark on either side |

"Wrong or merged person in B" counts the shots where Will marked B. "Picks" are the share of that arm's 60 pairs.

**Read the result with these in mind.**

- "Short" words are not very short: median 1,444 characters against A's 2,177, mostly identity blocks.
- Today's prompt often leaves `subjects` out (only an action under 50 characters brings it in). B always has it,
  so B against A is not only the picture.
- A few shots pan, wipe or hide a cut, so their middle frame differs a lot from their start. That hurts all arms
  alike, and Will's page shows both frames.
- 31 of the 60 shots have no person to make a sheet for.

## Web sources (read 26 Dec 2026)

Opened:
- GPU prices, updated 15 Dec 2026: <https://www.runpod.io/pricing>
- LTX-2.5 on a 5090, one tester, 11 Sep 2026 (28.67 s whole flow, 121 frames at 1280x704, 31.7 of 32 GB used): <https://ai-muninn.com/en/blog/ltx25-vs-minimax-h3-rtx5090>
- A second tester, 10 s clips in 48.75 s: <https://cosmo-edge.com/ltx-2-5-rtx-5090-benchmark-comfyui/>
- LTX-2.5 card (images at chosen frames, multi-shot, licence): <https://huggingface.co/Lightricks/LTX-2.5>
- FLUX.2 klein 4B card (Apache 2.0, edits from images): <https://huggingface.co/black-forest-labs/FLUX.2-klein-4B>
- *Vertigo Vertigo*, a whole film from 3,416 real keyframes, silent, no cost given: <https://arxiv.org/abs/2607.00047>
- CoD picture codec (128 bytes for 512x512; crops to square; faces not discussed): <https://arxiv.org/abs/2511.18706>, <https://github.com/microsoft/GenCodec>
- JoyAI-Echo 1.5 (weights out, no speed given): <https://huggingface.co/jdopensource/JoyAI-Echo>

Read by a blank-page agent, not re-checked by me:
- Hosted prices: <https://openrouter.ai/blog/insights/ai-video-generation-api-pricing/> (18 Nov 2026), <https://runway.com/en/pricing>, <https://platform.minimax.io/docs/pricing/overview?tab=api-enterprise>

Seen only in search results: NVIDIA SANA-Video 2.5 (weights reported 7 Dec 2026). Speed and first-frame support
unconfirmed, and its fast version is reported to carry the licence that ruled out MiniMax H3 (0025).

## Not checked

How klein repaints these thumbnails (no image was generated), live GPU stock, and whether a viewer enjoys any version.
