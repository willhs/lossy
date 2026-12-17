---
id: 0050-sw4-automated-encode
type: note
purpose: "Replace every hand/agent-made SW4 decoder input with automated encode steps (ADR 0011), rebuild the run's inputs into star_wars_iv_v3, and measure automated vs hand-fixed."
scope: ["research", "encode", "full-run", "provenance", "star-wars"]
tags: ["research", "no-manual-tweaks", "star-wars", "encode", "full-run"]
related:
  - "design/adr/0011-no-manual-tweaks.md"
  - "research/0021-training-data-contamination/research.md"
  - "research/0030-sw4-full-run-preflight/research.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0049-film-wide-costume-lines/research.md"
---

# SW4 inputs from automated encode steps only (17 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `ec53191d`. Spend: **Gemini only, $8.31 upper bound of the $10 cap** ($3.50 at the
token counts Google returned; the other $4.81 is 270 blocked requests booked at an estimate,
see "Spend"). $0 RunPod, $0 fal, no pod, no full run.

The directory is named "name-free" because the task began that way. **Will dropped the
name-free part mid-run (steer, 17 Dec):** one generic, automated process for any film or show,
its output used as written; a post-hoc name strip is its own kind of bias. A `namefree` stage was
built and removed the same day; nothing here strips names. Model familiarity with SW4 is an
accepted limitation, counted below and not acted on.

## Answer

**`budgie:~/lossy-runs/star_wars_iv_v3` holds the SW4 run's inputs, every one written by an
automated encode command and used as written. `check_ready.py` gives 1 FAIL (speech, which the run
makes), 2 WARN (keys unset outside `op run`), 15 PASS, and the keyframe dry run passes at native
1280x704.** `star_wars_iv_v2` is untouched (md5 of its four JSON files checked before and after).

What the automation gives up, plainly:

- **Speakers are worse.** On the 23 lines hand-fixed in 0030, the new stage 4 is right on **8**.
  Across the two hand-checked windows (56 lines) it agrees with the hand-fixed file on **24 (43%)**;
  the original stage 4 agreed on 14. Swapped turns in two-handers are the main error, as before.
- **The roster is smaller: 20 characters, not 26.** TMDB-seeded stage 3 has no **Uncle Owen**
  (23 lines in the old file), no Wedge and no Gold squadron pilots. Owen's shots and lines go to
  others.
- **Some identity blocks are wrong because the minor characters' shot lists are wrong:**
  Dodonna's block describes Tarkin (gaunt, grey, slicked back; one sentence is shared word for
  word), Motti is "20s". Two blocks carry a word 0030 banned (Jawa "hunched", Chewbacca "sharp").
- **Luke's identity block was written without any keyframe.** On a refusal the identity stage
  keeps the first half of the frames and tries again; for Luke that halved down to zero, so his
  block is a text-only rewrite of stage 3's description (`identity_pass.json`: `shots: []`,
  `refused: false`). A defect of the step, to fix and re-run before trusting his sheet.
- **The costume "scenes" are mostly a fixed grid.** The model marks scene starts almost
  everywhere, so the 12-shot minimum picks the cuts: 136 of 159 scenes are exactly 12 shots. This
  is likely part of why outfit lines vary from range to range.
- **R2-D2 gets 9 lines, Chewbacca 1, the Jawa 1** (stage 4's misattributions), now voiced with a
  cast voice instead of the hand-set `null` fallback.
- **26 lines fal refused before** (`speech_overrides.json`, hand rewordings) are not reworded; if
  refused again they stay silent.

What holds or improves: the cast on 0045's window is **35/38 exact, the same as the hand-fixed
registry**; the `design` set the encoder found from the frames is **exactly** the six characters
`keep_name` marked by hand; costume lines reach **1,613 of 1,668** person-shot pairs (old: 1,525
of 1,747).

## The rule

ADR [0011](../../design/adr/0011-no-manual-tweaks.md) and `AGENTS.md` Guardrails: every file the
decoder, stitcher or a post-pass reads is made by an automated encode step run on the source, plus
film-independent choices. Hand-made data is an evaluation label only. Fixing an output means fixing
the step. Voice casting is an encode step.

## Audit: each hand-made input and what replaced it

Verified against the code and research before changing anything. Two inputs were not in the 15
Dec audit: `speech_overrides.json` and the agent recast of `voice_map.json`.

| # | Old input (v2) | Hand part | Now | Producing command |
|---|---|---|---|---|
| 1 | `characters.json` roster + shot lists | merged into 26; 0030's Owen/Beru/Tarkin shot fixes | stage 3 (TMDB-seeded) roster, shot lists re-decided from keyframes | `encode.py stage3 ENC --tmdb-id 11`, then `encode.py cast ENC --workers 6` |
| 2 | `characters.json` identity blocks, `keep_name` | 23 hand fixes, Leia/Chewbacca rewrites, hand-set `keep_name` | block and `design` flag from each character's keyframes | `encode.py identity ENC --workers 6` |
| 3 | `speakers.json` | 23 hand-checked lines | stage 4, no overrides | `encode.py stage4 ENC` |
| 4 | `costumes.json` | agent scene ranges, agent outfit sentences | scenes from shot text, outfits from keyframes | `encode.py costumes ENC --workers 6` |
| 5 | `scenes.json` | 2 hand-picked stitch cuts | **dropped** (stitch extras only; the film stitches without it) | - |
| 6 | `--style-prefix` | typed by Will | `shots.json` `style_prefix` from 16 keyframes | `encode.py style ENC` |
| 7 | `voice_map.json` | agent recast (0030) | casting step, unedited | `voice_casting.py ENC` |
| 8 | `speech_overrides.json` | agent rewordings of 26 refused lines | **dropped** | - |
| - | `shots.json` | none found | kept: stage 1 + 2 output (Aug 2026), byte-identical to v2 except the added `style_prefix` | `encode.py stage1`, `stage2` (not re-run) |

Every call ran through `run_encode.py` (this dir), which caps and books Gemini spend
(`gemini-3.1-flash-lite` on Vertex, standard tier):

```bash
R=docs/research/0050-sw4-automated-name-free-encode/run_encode.py
ENC=<encode dir: v2's shots.json + manifest.json, keyframes/ from the Mac encode>
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 encode.py stage3 $ENC --tmdb-id 11
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 encode.py cast $ENC --workers 6
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 encode.py identity $ENC --workers 6
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 encode.py stage4 $ENC
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 encode.py costumes $ENC --workers 6
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 encode.py style $ENC
uv run python $R --ledger $ENC/ledger.jsonl --cap 10 voice_casting.py $ENC
rsync $ENC/{shots,characters,speakers,voice_map,costumes}.json budgie:lossy-runs/star_wars_iv_v3/
```

The encode dir (every pass log, the pre-cast registry, the ledger; no keyframes) is on budgie at
`~/lossy-runs/star_wars_iv_v3_encode`. Encode ran on the Mac: budgie has no Gemini credentials
and no keyframes (0045 F8).

### Encode changes this needed (all generic)

- **`cast` split refused batches** (`GeminiRefused`): a blocked batch is halved until single shots;
  a refused shot keeps its stage-3 cast. Before, a refusal crashed the pass after 3 retries.
  **`--workers`** asks batches in parallel. 73 of 2,070 shots were refused and kept their cast.
- **`identity`** (new). Took four runs to get right on SW4, each a generic change:
  1. As one free choice ("person" or "design"), the model described a blond man for the armoured
     soldiers: one of the soldier's shots was a lead in armour with the helmet off.
  2. Shots are chosen where the frame-based cast pass and stage 3's text lists **agree**
     (`characters.pre_cast.json`, written by `cast`), alone in frame first, closer framings first.
  3. **Kind is counted in code**: the model marks each frame "face covered or not", the majority
     decides, and the block is written from the frames that agree.
  4. An open-face helmet, hood or hat counts as a visible face (pilots had been marked "design").
- **`costumes`** (new; 0049's reader, with the scene list made by the encoder). The model marked up
  to 148 scene starts in 150 shots, so scenes are held to 12-60 shots in code; a read that covers an
  outfit change splits it by shot range.
- **`style`** (new): one call on 16 keyframes spread through the film (5% trimmed at each end).
- **`design` flag** replaces `keep_name` in the decoder (`manifest.is_design`; keyframe routing,
  costume loader, the decoder's existing name strip and label, face swap). Old run dirs still work.

## Measures

Script: `measure.py` (no model calls); output `evidence/measures.json` in the job workspace.

### (a) Decoder-input bundle size (xz -9e)

| | Files | Raw | xz -9e (tar) |
|---|---|---:|---:|
| Old v2 | shots, characters, speakers, voice_map, costumes, scenes, speech_overrides + style line | 4,473,276 B | **455,088 B** |
| New v3 | shots (with style_prefix), characters, speakers, voice_map, costumes | 4,640,010 B | **458,072 B** |

`shots.json` is 440 KB of both. The new `costumes.json` is 7.9 KB xz (924 entries, one per run of
identical lines; old 2.2 KB, 53 hand-compacted scenes). Both bundles are under 1 MB.

### (b) Automated vs hand-fixed

| Item | Old (hand-fixed) | New (automated) | Verdict |
|---|---|---|---|
| Speakers, the 23 hand-fixed lines | 23/23 (they are the labels) | **8/23** | regression |
| Speakers, 56 lines of the two hand-checked windows, agreement with the hand-fixed file | 56/56 | **24/56**; original stage 4: 14/56 | regression vs hand, better than old stage 4 |
| Cast, 0045's 38-shot window (exact) | 35/38 (2 missing, 1 extra) | **35/38** (3 missing, 1 extra); stage 3 alone 28/38 | same |
| Roster | 26 | **20** (no Owen, Wedge, Gold squadron, Taggi, commander_1) | regression |
| Design characters | 6, hand-set | **the same 6**, from frames | same |
| Identity blocks: persons opening "A real man/woman" | all | all | same |
| Identity blocks: banned caricature words | 0 | 2 (Jawa "hunched", Chewbacca "sharp") | regression |
| Identity blocks: shared sentences | 4 | 2 (a pilot sentence; Dodonna = Tarkin's hair) | mixed |
| Costume lines: person-shot pairs with a line | 1,525 / 1,747 | **1,613 / 1,668** | more |
| Costume lines: shots with a line (cast character) | 1,112 | 1,173 | more |
| Characters dressed | 20 | 14 | fewer (smaller roster) |
| Lines voiced with a cast voice for a droid/creature | 0 (null voices) | 11 (R2 9, Chewbacca 1, Jawa 1) | regression |

0035 window costume lines (hand-checked in 0049) vs new:

| Person | Old (0049) | New (one line per outfit range; 1-4 in the window) |
|---|---|---|
| Luke | cream-white wrap tunic, white belt, tan trousers | cream tunic, white belt, cream trousers; light tan tunic, white belt with holster, tan trousers; light-colored tunic; white robe and white belt |
| Leia | plain white floor-length gown, high neckline | white dress and silver belt; white high-necked long-sleeved dress (and two shorter variants) |
| Han | cream shirt, black vest, white belt, dark trousers | black vest over cream shirt, white belt; cream shirt, dark brown vest, dark trousers; cream shirt, dark vest, **white pants** |
| Obi-Wan | dark brown hooded cloak over cream tunic | brown hooded robe over cream tunic |

The garments are right; the new lines vary from shot range to shot range where the hand file had
one sentence per outfit (0049's compaction step was an agent's), and Han's "white pants" is wrong.

### Proper nouns (recorded, not acted on)

Case-insensitive counts in the files, as the task's 15 Dec grep. `shots.json` is the v2 stage-2
output, so its counts are unchanged; `characters.json` counts are the same within one.

| Term | shots.json | characters.json (new) | in prompt-side text (no dialog) |
|---|---:|---:|---:|
| Darth Vader | 398 | 1 | 394 |
| Han Solo | 105 | 1 | 103 |
| Millennium Falcon | 94 | 0 | 89 |
| Death Star | 87 | 0 | 76 |
| stormtrooper | 1,467 | 2 | 1,462 |
| lightsaber | 485 | 0 | 484 |
| Wookiee | 296 | 1 | 287 |
| Star Wars | 11 | 0 | 11 |
| Harrison Ford | 2 | 0 | 2 |

Also: R2-D2 480, C-3PO 401, TIE fighter 273, X-wing 262, Luke 251, Chewbacca 218, Obi-Wan 191 in
`shots.json`. The decoder still removes person names (not design names) from prompts at decode
time, as before this task (`strip_character_names`); whether that strip should also go, under
"output used as written", is a call for Will (not changed here). One stage-1 artefact: shot 0's
prompt names the studio logos.

## Spend

| Stage | Ledger (upper bound) |
|---|---:|
| stage 3 | $0.03 |
| cast (2,070 shots, 209 answered calls + 263 blocked) | $6.89 |
| identity (4 runs + 1 crash) | $0.70 |
| stage 4 | $0.09 |
| costumes | $0.60 |
| style, voice casting | $0.004 |
| **Total** | **$8.31 of $10** |

Blocked requests return no token counts. Before 20:25 they were booked at the full pre-call
estimate including 4,000 output tokens; after, at the input estimate only (a blocked prompt
produces no output). At returned token counts alone the spend is $3.50. Vertex Flex queued each
call for minutes, so the run used the standard tier (twice the price).

## Not done / open

- No render: none of the new blocks, costume lines or the style line has been drawn.
- `check_ready.py` and the dry run ran from a scratch copy of this branch on budgie, with the git
  checks on budgie's `~/projects/lossy` (pulled to `eee607c`). After this lands, pull budgie again
  before launch; `check_ready` will then run from the checkout itself.
- Speech for all 1,298 lines (~$2.69 fal) is the run's step 1 (0048 launch command).
- Native 1280x704 is two-stage LTX-2.5; its SW4 pod time is not measured (about $38 by 0025's
  per-clip ratio, vs $22 one-stage).
