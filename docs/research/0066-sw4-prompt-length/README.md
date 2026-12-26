---
id: 0066-sw4-prompt-length
type: research
purpose: "How much prompt text the SW4 video model and keyframe editor read, from their own code and docs, whether sw4_v11's prompts are cut off (they are not), the paid test of the long-prompt risk and its result, and the off-by-default fix for creatures and robots the prompts name but never describe: its two failed tests (the second with a face sentence), so it stays off."
scope: ["research", "decode", "prompts", "star-wars"]
tags: ["research", "prompts", "ltx-2.5", "flux-klein", "star-wars", "cost"]
related:
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0065-sw4-v11-claude-cast/README.md"
  - "research/0054-sw4-money-sheet/research.md"
---

# Are sw4_v11's prompts cut off?

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

26 Dec 2026, Steady task `4c6eb78e`. **$0**: no pod, no render, no paid call.

## Answer

**No. Nothing on the pod cuts a prompt, and every video prompt is inside the 1,024 tokens
Lightricks' own code reads.** The longest is 672. So the prompts are left as they are.
[Supported: source code read, tokens counted with the pod's tokenizer]

Two things are still unproven, and only a render shows them:

- **Longer than the maker advises.** Lightricks suggests about 200 words or less. v11's median is 308
  (v10: 228, also over).
- **The shot's own action comes late.** The style line, identity blocks and costume lines go first:
  a median 255 tokens before the shot's text starts (v10: 152).

## What each model reads

| | Video (LTX-2.5) | Keyframe editor (FLUX.2 klein 4B) |
|---|---|---|
| Text encoder | Gemma 4 12B | Qwen3 4B |
| Limit in the maker's code | **1,024 tokens**, the end is cut | **512 tokens**, the end is cut |
| Limit on the pod (ComfyUI) | none | none |
| Maker's advice | "Keep within 200 words" | not checked |

**Video, maker's code** (`Lightricks/LTX-2` at `c3a7efb`, 24 Nov 2026):

- [`gemma_assets.py`](https://github.com/Lightricks/LTX-2/blob/c3a7efb18256cba2d76cc32f5b47811d7c9ad642/packages/ltx-core/src/ltx_core/text_encoders/gemma/gemma_assets.py):
  `TOKENIZER_MAX_LENGTH = 1024`.
  [`tokenizer.py`](https://github.com/Lightricks/LTX-2/blob/c3a7efb18256cba2d76cc32f5b47811d7c9ad642/packages/ltx-core/src/ltx_core/text_encoders/gemma/tokenizer.py)
  tokenizes with `truncation=True` and left-pads to that length.
- [README, "Prompting for LTX-2"](https://github.com/Lightricks/LTX-2/blob/c3a7efb18256cba2d76cc32f5b47811d7c9ad642/README.md):
  "Keep within 200 words."
- Their prompt enhancer for Gemma 4
  ([system prompt](https://github.com/Lightricks/LTX-2/blob/c3a7efb18256cba2d76cc32f5b47811d7c9ad642/packages/ltx-core/src/ltx_core/text_encoders/gemma/encoders/prompts/gemma4_t2v_system_prompt.txt))
  aims for "roughly 150-220 words".
- [Docs, prompting guide](https://docs.ltx.io/api-documentation/implementation-guides/prompting-guide.md):
  4 to 8 sentences for a simple shot; longer is fine "provided every sentence adds concrete visual or
  audio detail".
- The [model card](https://huggingface.co/Lightricks/LTX-2.5) is gated (HTTP 401) and was not read.

**Video, what the pod runs** (ComfyUI `v0.39.2`, the version `ensure_comfyui_version` installs):

- [`lt.py`](https://github.com/comfyanonymous/ComfyUI/blob/v0.39.2/comfy/text_encoders/lt.py)
  `ltxav_gemma4_tokenizer` sets a minimum of 1,024 (padding).
  [`gemma4.py`](https://github.com/comfyanonymous/ComfyUI/blob/v0.39.2/comfy/text_encoders/gemma4.py)
  `Gemma4SDTokenizer` has `max_length=99999999`. No chat template is added.
- [`embeddings_connector.py`](https://github.com/comfyanonymous/ComfyUI/blob/v0.39.2/comfy/ldm/lightricks/embeddings_connector.py)
  fills the sequence to at least 1,024 with learned registers and drops nothing.
- If the pod image ever ships ComfyUI 0.32 or later, it is kept and this was not read for it.

**Keyframe editor:**

- [diffusers `pipeline_flux2_klein.py`](https://github.com/huggingface/diffusers/blob/0fe91f0368/src/diffusers/pipelines/flux2/pipeline_flux2_klein.py)
  (`max_sequence_length=512`, `truncation=True`) and
  [BFL `text_encoder.py`](https://github.com/black-forest-labs/flux2/blob/50fe516277/src/flux2/text_encoder.py)
  (`MAX_LENGTH = 512`).
- ComfyUI's [`flux.py`](https://github.com/comfyanonymous/ComfyUI/blob/v0.39.2/comfy/text_encoders/flux.py)
  pads to 512 and has no maximum.

## Measured

`measure.py count`, every prompt built as `decode.py --dry-run` builds it, after this task's style
line and frame-word change.

| | v11 | v10 |
|---|---|---|
| Video prompts | 2,687 | 2,687 |
| Words, median / max | 308 / 496 | 228 / 372 |
| Tokens (Gemma 4), median / p99 / max | 414 / 600 / **672** | 308 / 455 / 509 |
| Video prompts over 1,024 tokens | **0** | 0 |
| Keyframe editor prompts | 616 | 623 |
| Tokens (Qwen3), median / max | 498 / 727 | 387 / 574 |
| Editor prompts over 512 tokens | 241 | 26 |

The editor prompts over 512 are **not cut on the pod**. They are longer than klein's own pipeline
ever sends, and the line saying which sheet to copy comes after the scene text. No render has shown
what that does. The keyframes are all drawn before the first clip, so they can be looked at early in
the run at no extra cost ([launch page, stop lines](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched)).

## The smallest paid test (not run)

**Question:** does v11's long text render worse than a short text for the same shot?

Six shots, two versions each, same seed: 12 clips, 35.7 s of video. `measure.py manifest` picks them
by rule: the longest one-clip shots with two identity blocks and no keyframe (nothing but the text
holds them), no two within ten shots.

| Shot | Frames | `full`, words | `short`, words |
|---|---|---|---|
| 680 | 97 | 456 | 265 |
| 1141 | 33 | 474 | 238 |
| 1156 | 65 | 468 | 294 |
| 1182 | 81 | 448 | 270 |
| 1346 | 73 | 449 | 253 |
| 2063 | 97 | 482 | 301 |

`full` is the run's prompt. `short` keeps the order, cuts each identity block to its first sentence
and drops lighting, palette and mood.

**Cost: about $0.40** [Inferred]: 12 clips at 91.8 s (0030, native) is 18 min, plus a ~15 min boot,
at $0.63-0.74/h. About $0.80 on the dearest fallback GPU. Cap $1.50.

```bash
T=$HOME/lossy-test/0066; mkdir -p $T
uv run python docs/research/0066-sw4-prompt-length/measure.py manifest ~/lossy-encode/sw4_v11 $T/ab_manifest.json
uv run python decode.py $T --strategy runpod-ltx25 --ab-manifest $T/ab_manifest.json --dry-run
# paid from here
uv run python tools/with_keys.py uv run python tools/capped_run.py --cap 1.5 --no-project \
  --output-dir $T --progress $T/ab_progress_runpod-ltx25.json \
  -- uv run python decode.py $T --strategy runpod-ltx25 --ab-manifest $T/ab_manifest.json
```

Clips land in `$T/clips/runpod-ltx25-ab/{full,short}/`.

**Judge each pair** on: black bars or written text; does the shot's action happen; are both people
there, not merged into each other or into a droid or creature.

**Rule:** `full` worse than `short` on 2 or more of the 6: shorten the texts before the full run.
Otherwise launch v11 as it is. Six shots catch a large effect only.

### Result (26 Dec 2026, run after this note): keep the long texts

12 of 12 clips rendered, **$0.26**, every pod gone. Judged by an agent from four frames a clip, not blind,
and not yet by Will.

| | `full` (v11's texts) | `short` |
|---|---|---|
| Black bars round the picture | 1 of 6 (1156, slight, rounded corners) | 4 of 6 (1141, 1156, 1182, 1346) |
| Main person lost or wrong | none that `short` gets right | 680 (dark-haired Luke), 1141 (no Chewbacca), 1182 (headless opening) |

`full` is not worse on any of the 6, so by the rule above the texts stay as they are.

### What the test turned up: some characters are named but never described

Shots 1156, 1182 and 2063 should show Chewbacca. `full` draws a man each time, because the prompt
never says what Chewbacca looks like. `_cap_to_most_prominent` describes at most two characters a shot, the
two with the most shots in the film. That stopped faces blending (0023), but a creature left out
becomes a person.

[`count_undescribed.py`](count_undescribed.py) on v11: 276 of 2,070 shots have three or more of the cast, and
**202 leave out a creature, robot or masked character** (Chewbacca 92 of his 216 shots, R2-D2 77 of 305,
stormtroopers 44 of 199). Fix to try before the full run: one short sentence for each one left out. Whether
that brings blending back needs a render of these shots: [the test](#the-left-out-creatures-test-ran-sentence-1-only).

## The fix: two sentences each, off by default

`decode.py --describe-left-out` (26 Dec, $0). Each design character (`manifest.is_design`) the
two-block cap drops gets, with its label, after the two full blocks and their costume lines:

1. the **first sentence of its own description**, and
2. the **sentence that names the most face or head words** (muzzle, mask, helmet, dome, eye, nose and
   so on; `prompt_format.identity_and_face`). The earliest wins a tie, so a first sentence that already
   ties for the most stands alone.

No film-specific words and no hand edits (ADR 0011). People left out still get nothing. Without the flag
every prompt is as before: all 4,377 video and editor prompts of v11 match `main`'s, byte for byte.

The first version (task `c687f67c`) sent sentence 1 only. Its test failed on faces
([result](#the-left-out-creatures-test-result-26-dec)), so sentence 2 was added (task `0e587c76`).

| v11, video prompts | off | sentence 1 only | on (both) |
|---|---|---|---|
| Shots that leave a creature, robot or masked character undescribed | 202 | 0 | **0** |
| Prompts that change (of 2,687) | 0 | 368 | 368 |
| Tokens (Gemma 4), median / p99 / max, all prompts | 414 / 600 / 672 | 414 / 641 / 737 | 414 / 707 / **827** |
| Tokens, median / max, the 368 changed prompts | 527 / 672 | 574 / 737 | 614 / 827 |
| Over the 1,024 limit | 0 | 0 | 0 |

A changed prompt gains 27 to 213 tokens over off (median 92). Keyframe editor prompts do not change on
the launch flags, since these shots render from text there. With `--keyframe-mixed-shots` (not in the
launch) 188 would.

### The sentences for each creature and robot (v11)

| Character | Sentence 2, new (sentence 1 is as before) |
|---|---|
| Chewbacca | "Short projecting muzzle, small glossy black dog-like nose, greyish fur on the upper lip, thin pink-brown lips, ivory lower fangs and pointed canines, small deep-set eyes under a heavy furred brow." |
| C-3PO | "Smooth domed oval head with a raised seam ridge over the crown, round disc-shaped ear housings, two large circular recessed eye lenses glowing pale amber, a small flat nose plate and a narrow rectangular mouth slot." |
| R2-D2 | none: sentence 1 already names its dome, and no sentence names more |
| Darth Vader | "Black sculpted face mask with large rounded dark lenses, heavy angled brow ridges, faceted cheek planes and a triangular grilled respirator with a small silver-tipped chin." |
| Stormtrooper | "Domed white full-face helmet with a black band across the brow, dark angular eye lenses, grey trapezoid panels at the temples and below the eyes, a downturned grey-black slotted mouth grille, ribbed tube-like cheek flares, and two round black filter tips flanking a black chin vent." |
| Chief Jawa | "The oversized hood rises to a soft peak and frames a deep oval opening filled with pure black shadow, no face visible, only two small glowing orange eyes." |

**No wording that says the creature is separate from the people.** In 1141 the man was kept beside
Chewbacca's full description and only the trooper's sentence was added, so it is not clear such words
would touch that mix. It would also be a second untested change in the same eight shots.

**The ranking is left as it is.** The cap still keeps the two with the most shots in the film, even when
the action names someone else. Of the 276 shots, the action names a dropped creature or robot in 22: those
now get a sentence. It names a dropped person in 15, and in 13 of them it names a kept character too. Two
clear cases do not justify changing who gets the full blocks, costume lines and keyframe sheets.

## The left-out creatures test (ran, sentence 1 only)

As written before it ran; the [result](#the-left-out-creatures-test-result-26-dec) is below.

**Question:** does the extra sentence get the creature or robot drawn, without blending it into the people?

Eight shots, same seeds. `current` is today's prompt, `new` is with the option on. **10 clips to render,
31.4 s of video**: the six shots of the first test reuse their `full` clips as `current` (their prompts,
seeds and frame counts are unchanged), so only `new` is rendered for them. Two more are picked by rule
(most sentences gained, then longest prompt, ten shots apart) and rendered both ways.
[`left_out_manifest.json`](left_out_manifest.json) holds the exact prompts.

| Shot | Cast | Sentences added | Frames | `current` draws, of those left out |
|---|---|---|---|---|
| 680 | 3 | 1 | 97 | no Chewbacca |
| 906 | 6 | 3 | 113 | to render |
| 1141 | 3 | 1 | 33 | the armour, on the man; no separate trooper |
| 1156 | 4 | 2 | 65 | troopers yes, no Chewbacca |
| 1182 | 4 | 1 | 81 | only dark fur behind the man, no Chewbacca |
| 1346 | 3 | 1 | 73 | the trooper already there |
| 1446 | 6 | 3 | 57 | to render |
| 2063 | 6 | 3 | 97 | no C-3PO, R2-D2 or Chewbacca |

The last column is from four frames a clip of the reused clips, read before any `new` render. 680 is a
fourth shot without Chewbacca, beside the three above.

**Cost: about $0.25** [Inferred from the first test: 12 clips, 35.7 s, $0.26], under $0.50 on the dearest
fallback GPU. **Hard cap $1.00.** `capped_run` holds $0.50 of the cap in reserve, so it stops at $0.50
spent; if it stops there, ask before raising it. Run no other paid RunPod job at the same time.

From a checkout of `main`, on the Mac (which has the first test's clips):

```bash
T=$HOME/lossy-test/0066-left-out; mkdir -p $T
M=docs/research/0066-sw4-prompt-length/left_out_manifest.json
uv run python decode.py $T --strategy runpod-ltx25 --ab-manifest $M --dry-run
# paid from here
uv run python tools/with_keys.py uv run python tools/capped_run.py --cap 1.0 --no-project \
  --output-dir $T --progress $T/ab_progress_runpod-ltx25.json \
  -- uv run python decode.py $T --strategy runpod-ltx25 --ab-manifest $M
```

`new` clips land in `$T/clips/runpod-ltx25-ab/new/`. `current` is in the same place for 906 and 1446, and
in `~/lossy-test/0066/clips/runpod-ltx25-ab/full/` for the other six.

**Judge each pair** on four frames a clip (start, one third, two thirds, end), then by watching it.
Anything unclear counts against `new`.

**Pass rule, all three:**

1. **Gain.** Of the four shots that miss someone today (680, 1156, 1182, 2063), `new` draws at least one
   missing creature or robot in **2 or more**: a face or body you can tell is one, not a person and not a
   patch of fur behind someone.
2. **No new blend.** In **no** pair does `new` alone give a person fur, metal plating or a mask they do not
   wear, give a creature or robot a human face, or merge two figures.
3. **No harm.** `new` loses something `current` got right (a described person, the action, a clean frame
   with no black bars or written text) in **at most 1** of the 8 shots.

Pass: add `--describe-left-out` to the `decode.py` line in part A of the
[launch page](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched). Fail any one: leave
it off and launch v11 as it is. One seed and eight shots catch a large effect only.

`measure.py left-out ~/lossy-encode/sw4_v11 <out> --reuse ~/lossy-test/0066` made the manifest, at
commit `3626606`.

## The left-out creatures test: result (26 Dec)

10 of 10 clips, **$0.25**, no pods left. Read on four frames a clip by one reader who knew which was which.
**It fails rule 2 as written, so `--describe-left-out` stays off.** The idea works; the sentence is too thin.

| Shot | Gained | Went wrong in `new` only |
|---|---|---|
| 680 | a furred creature at the bar | it has a man's face, and horns |
| 906 | Chewbacca, a clear R2-D2 | Chewbacca has a man's face; C-3PO is a man in gold armour |
| 1141 | a separate trooper | the man wears fur in the middle of the clip |
| 1156 | a furred figure in the last frame | it has a man's face |
| 1182 | a recognisable furred face behind the man | none seen |
| 1346 | a clearer trooper | none seen |
| 1446 | Darth Vader | none seen (black borders in both) |
| 2063 | C-3PO, R2-D2 and Chewbacca, all missing before | Chewbacca's face is part human |

- **Rule 1, gain (2 or more of 4): pass.** All four gain a creature or robot, 2063 clearly; 1156 only just.
- **Rule 2, no new blend: fail.** A creature with a human face in 680, 906 and 1156, and a man in fur in 1141.
- **Rule 3, no harm (at most 1): pass.** Only 1141 loses something (the man's armour, mid-clip).

**Likely cause** [Inferred]: the first sentence for Chewbacca is about size and fur and never mentions a
face, so the model supplies a man's. In 1141 his full description gives him a muzzle. C-3PO's sentence
says "mechanical robot" and nothing about a mask-like face. Next: a sentence that also says what the
face is, chosen by a rule from the design's own description, then the same shots again.

## The rerun with the face sentence (ran, failed)

As written before it ran; the [result](#the-face-sentence-result-26-dec) is below. Same eight shots, seeds and frame counts. Only `new` is rendered:
**8 clips, 24.6 s of video**. [`left_out_face_manifest.json`](left_out_face_manifest.json) holds the
exact prompts; all eight differ from the last test's. The `current` clips are reused: 906 and 1446 from
`~/lossy-test/0066-left-out/clips/runpod-ltx25-ab/current/`, the other six from
`~/lossy-test/0066/clips/runpod-ltx25-ab/full/`.

**Cost: about $0.20** [Inferred from the last test: 10 clips, 31.4 s, $0.25]. **Hard cap $1.00.**
`capped_run` holds $0.50 of the cap in reserve, so it stops at $0.50 spent; if it stops there, ask
before raising it. Run no other paid RunPod job at the same time.

From a checkout of `main`, on the Mac:

```bash
T=$HOME/lossy-test/0066-left-out-face; mkdir -p $T
M=docs/research/0066-sw4-prompt-length/left_out_face_manifest.json
uv run python decode.py $T --strategy runpod-ltx25 --ab-manifest $M --dry-run
# paid from here
uv run python tools/with_keys.py uv run python tools/capped_run.py --cap 1.0 --no-project \
  --output-dir $T --progress $T/ab_progress_runpod-ltx25.json \
  -- uv run python decode.py $T --strategy runpod-ltx25 --ab-manifest $M
```

New clips land in `$T/clips/runpod-ltx25-ab/new/`.

**Judge it** as before: the [same three pass rules](#the-left-out-creatures-test-ran-sentence-1-only),
each new clip against its `current`. Watch 1141 for a helmet on the man: the trooper's sentence is now
about one, and the man there already wears the armour.

Pass: add `--describe-left-out` to the `decode.py` line in part A of the
[launch page](../0048-sw4-dress-rehearsal/README.md#the-run-as-it-will-be-launched). Fail any one: leave
it off and launch v11 as it is.

To remake the manifest (it checks that each reused clip was made from today's prompt):

```bash
D=docs/research/0066-sw4-prompt-length
uv run python $D/measure.py left-out-rerun ~/lossy-encode/sw4_v11 $D/left_out_face_manifest.json \
  --previous $D/left_out_manifest.json --first ~/lossy-test/0066 --second ~/lossy-test/0066-left-out
```

`measure.py count ... --describe-left-out` and `count_undescribed.py --describe-left-out` give the "on"
column of [the fix's table](#the-fix-two-sentences-each-off-by-default).

## The face sentence: result (26 Dec)

8 of 8 clips, **$0.26**, no pods left. Read on four frames a clip by one reader who knew which was which.
**It fails rules 2 and 3, so `--describe-left-out` stays off and v11 launches as it is.** Chewbacca's face
is fixed: a muzzle and fangs in 680, 906, 1156 and 2063, where the last test gave him a man's. But a longer
sentence takes attention from someone else in the shot.

| Shot | Better than today | Went wrong in `new` only |
|---|---|---|
| 680 | Chewbacca, with an animal's face | Obi-Wan has large pointed ears, and no hood |
| 906 | Chewbacca, a clear R2-D2 | none seen; still no C-3PO |
| 1141 | a separate trooper, with a helmet | **Chewbacca is gone**; today draws him well |
| 1156 | Chewbacca between the troopers, in the last frame | none seen |
| 1182 | nearer troopers | none seen; still no Chewbacca |
| 1346 | none | **Luke turns into a trooper** in the last frame, with Luke's belts |
| 1446 | Darth Vader, small behind the others | wider black bars |
| 2063 | Chewbacca, R2-D2 | **C-3PO and R2-D2 are merged** into one gold barrel robot |

- **Rule 1, gain (2 or more of 4): pass.** 680, 1156 and 2063.
- **Rule 2, no new blend: fail.** 680 (ears), 1346 and 2063.
- **Rule 3, no harm (at most 1): fail.** 1141 and 1346 each lose a main character.

**Stop here with sentences.** Two wordings, $0.51: each fixed one character and broke another. [Inferred]
The model shares one text among everyone in the shot, so describing one more character crowds out the rest.
A further try should change the approach, such as the small picture per shot in
[0067](../0067-where-is-the-step-change/), and needs Will's yes.

## Frame-shape words

v11's style line said "35mm anamorphic ... 2.39:1 widescreen" and sat in front of all 3,303 video and
editor prompts. Two general fixes:

- `encode.py style` now asks for nothing about the picture's shape. Re-run on v11 (Claude, $0): the
  new line names 35mm stock and no shape.
- `prompt_format.strip_frame_shape` removes ratios, widescreen, anamorphic, letterbox, black bars and
  format names from every prompt the RunPod identity strategies compose, whatever wrote them. On the
  old v11 copy it changes all 3,303 prompts and leaves none with such a word; on the new v11 it
  changes none.

Film stock and gauge ("35mm", grain) stay: they describe the look, not the shape. Whether any of
these words ever drew bars was not tested.

## Sources and re-run

The Gemma tokenizer is the `tokenizer_json` tensor of the pinned text encoder
(`RunPodLtx25Strategy.PINNED_MODELS`), fetched by HTTP range; the Qwen one is ComfyUI `v0.39.2`'s
`comfy/text_encoders/qwen25_tokenizer/`. Commands: [`measure.py`](measure.py). A first copy of v11
with the old style line is at `~/lossy-encode/sw4_v11_0065`, so 0065 still reproduces.
