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
  - "research/0051-speaker-gate-strategy-memo/README.md"
  - "tasks/0020-no-manual-tweaks-automated-encode/task.md"
  - "tasks/0021-stage4-per-line-audio-pass/task.md"
  - "tasks/0022-sw4-speakers-local-voice-embeddings/task.md"
  - "tasks/0023-sw4-seeded-voice-names/task.md"
  - "tasks/0024-sw4-split-turns-heldout/task.md"
  - "tasks/0025-sw4-visual-active-speaker/task.md"
---

# SW4 inputs from automated encode steps only (17 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `ec53191d` ([task 0020](../../tasks/0020-no-manual-tweaks-automated-encode/task.md)). Spend: **Gemini only, $8.31 upper bound of the $10 cap** ($3.50 at the
token counts Google returned; the other $4.81 is 270 blocked requests booked at an estimate,
see "Spend"). $0 RunPod, $0 fal, no pod, no full run.

> **Addenda & follow-up:** Six addenda follow below - encode-step defect fixes (`star_wars_iv_v4`)
> plus five speaker passes: [task 0021](../../tasks/0021-stage4-per-line-audio-pass/task.md)
> (`sw4_v5`, 19/35), [task 0022](../../tasks/0022-sw4-speakers-local-voice-embeddings/task.md)
> (`sw4_v6`, 22/35), [task 0023](../../tasks/0023-sw4-seeded-voice-names/task.md) (`sw4_v7`, 27/35),
> [task 0024](../../tasks/0024-sw4-split-turns-heldout/task.md) (`sw4_v8`, 26/35; v7 LOO 26.0), and
> [task 0025](../../tasks/0025-sw4-visual-active-speaker/task.md) (`sw4_v9`, 21/35; LOO 25.5).
> Strategic synthesis: [research 0051](../0051-speaker-gate-strategy-memo/README.md) (retire gate B,
> freeze SW4 speakers at v7).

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

## Addendum (18 Dec 2026): the encode-step defects, fixed in the steps, and the paid re-run

Steady task `bdaf2518`. Spend **$0**: no Gemini, RunPod or fal call, no pod; `star_wars_iv_v2` and
`star_wars_iv_v3` were only read. Everything below was measured on the saved v3 files by scripts in
this directory (no model), and each fix is in the generic step, never in an output file (ADR 0011).
Vision alignment: Have an online presence (goal: the SW4 reconstruction).

### 1. Identity: a refusal no longer ends in a block written without frames

**Cause (read from `identity_pass.json`, not guessed).** On a refused request `asked()` kept the
first half of the frames and tried again, 16 -> 8 -> 4 -> 2 -> 1 -> 0, and at 0 frames it sent the
text alone and took the answer. The same leading frames were kept every time, so one blocked frame
among the first few cost every frame; Luke's entry is `shots: []`, `refused: false`, a rewrite of
stage 3's text recorded as a success.

**Fix** (`encode_stages.ask_surviving`). A refused request is split in halves and each half is asked
on its own, so the frames that were never the problem survive; the answer with the most frames wins;
one refused frame is dropped. If every frame is refused (or the character has none) the entry is
`{"status": "no_frames", "refused": true}`, no description is written, `characters.json` gets
`identity_basis: "no_frames"` with stage 3's text kept and no `design` flag, and a warning names the
character on stderr. A re-run asks such a character again (a log entry from before `status` counts
as `no_frames` if it holds no frames, so v3's Luke is picked up). Tests:
`test_ask_surviving_drops_only_the_refused_frames`,
`test_identity_keeps_the_frames_a_refusal_leaves`,
`test_identity_records_no_frames_instead_of_a_text_only_block`,
`test_an_old_pass_log_entry_without_frames_is_asked_again` (run against the old code, `test_identity_keeps_the_frames_a_refusal_leaves` reproduces Luke:
it gets `shots: []` and a block written from text alone).

The fix is unproven on the real blocker: I have not seen which Luke frame is refused (no keyframes on
budgie, no calls allowed). Re-running Luke is part of the paid re-run below.

### 2. Costumes: scenes are cut where the setting text changes, not marked by the model

**Cause.** The scene call returned 75 to 150 "starts" per 150 shots (`costumes.log`: 150, 150, 150,
146, 145, ...), so the 12-shot minimum, not the model, chose the cuts: 136 of 159 scenes were
exactly 12 shots. Asking the model again with the same prompt would give the same answer; the
premise (a per-shot yes/no from a text-only model) is what failed.

**Fix** (`encode_stages.scene_cuts`, `find_scenes`). TextTiling (Hearst 1997) on stage 2's `setting`
text: at every gap compare the words of the 6 shots before with the 6 after (cosine), smooth, score
each valley by its depth, cut at valleys more than 1 standard deviation deeper than average; no scene
shorter than 3 or longer than 60 shots. Deterministic, $0, no model, nothing film-specific (stop words
only). The scene prompt and its batching are deleted. A costume log made by the old method is
discarded on re-run (`scenes_by`), because its reads are keyed by the old scenes.

Measured on v3's `shots.json` (`scene_eval.py`, full sweep in `evidence/scene_eval.txt`):

| | scenes | median length | exactly 12 shots | old scene labels within 3 shots of a cut |
|---|---:|---:|---:|---:|
| old: model starts + 12-shot minimum | 159 | 12 | **136** | not measured |
| new: TextTiling, window 6, 1.0 sd | **128** | 12 | **5** | **46 / 53** |

Read it with these limits. The labels are the agent-drawn costume scenes of 0049: an evaluation label
only, and they cover only stretches with people on screen, so recall is the meaningful number and
precision is not. The window and threshold were chosen after seeing the sweep (13 settings, one
film): 6 and 1.0 give a scene count a film of this length plausibly has and keep recall near the best
(0.0 sd cuts 214 scenes for 48/53; 1.0 sd with window 10 gives 86 for 35/53). That is a judgment, not a
fit to a held-out film, and the cuts are only as good as stage 2's setting sentences. I did not measure
whether outfit lines now vary less from range to range: that needs the paid re-run.

### 3. Voice casting: a design character that barely speaks gets no voice

**Can a generic rule do it?** Partly. The encoder cannot know from a description alone whether a droid
talks (C-3PO and R2-D2 are both "design"), and it must not use what the model remembers about the
film. What it does have is its own stage 4 output: a figure that speaks has lines in a good share of
its shots; one that beeps or roars is credited with stray lines by stage 4's errors. On v3:

| design character | lines credited | shots cast in | share |
|---|---:|---:|---:|
| R2-D2 | 9 | 317 | 2.8% |
| Chewbacca | 1 | 206 | 0.5% |
| Jawa | 1 | 104 | 1.0% |
| stormtrooper | 77 | 304 | 25% |
| Vader | 83 | 180 | 46% |
| C-3PO | 176 | 297 | 59% |

**Rule** (`voice_casting.silent_designs`, `MIN_LINE_SHARE = 0.10`): a `design` character credited
with fewer lines than 10% of its shots gets `null` in `voice_map.json` and is left out of the casting
prompt. A person is never silenced. It finds exactly R2-D2, Chewbacca and the Jawa, the three the
hand-made `voice_map.json` of v2 set to `null` (that file is the evaluation label here, not an
input). Limits: the gap is 3% to 25% on one film with six design characters, and it leans on stage 4,
which is the weakest step; a speaking design character that stage 4 starves of lines falls below the
line, and its lines are then voiced with the fallback voice (not dropped); fixing stage 4 moves it
back. The rule is stated, tested (`TestSilentDesigns`, three tests incl. `main`) and not tuned on any
other film. Lines of a null-voice character still use the decoder's existing fallback.

### 4. Speakers: errors sorted by cause, a plan, a test, a cost

**Correction to the headline first.** "24 of 56" counted 28 lines of window 797-824 as labels. Only 7
of them are hand fixes; the other 21 are the old stage 4's output, which 0030 counted right. Ten of
them give a stormtrooper lines such as "She's rich." and "Rich?" that two named leads trade
(804-813, 815). I do not trust them and have left them out of the score. Reliable labels (`speaker_errors.py`):
the **23 hand-fixed lines** and the full **hand-checked window 959-986** (28 lines, 16 of them fixes),
35 lines in all. **Stage 4 as saved is right on 18 of 35 (51%).** The 17 errors, first cause that fits
(the order stage 4 could have caught them, `evidence/speaker_errors_pad0.json`):

| Cause | Lines | What it is |
|---|---:|---|
| Speaker is not among the line's candidates | **10** | stage 4 only sees characters cast in the shots that overlap the line. The speaker is off screen (a comlink: 975, 976, 977, 979; a voice behind the camera: 959, 967, 986) or a lead in a trooper's armour is cast as "stormtrooper" (800, 824; 802 is unexplained), so the model must pick someone wrong |
| Swapped turn: speaker and the wrong pick are both candidates | **6** | two-handers (Han/Luke 803, 809, 814, 816; Leia/Han 965; Luke/Leia 985). The prompt gets a name and the first 60 characters of a description, which for every person now begins "A real man, 19 years old ..." and cannot tell two people apart, and no audio |
| Label says narrator | 1 | 969, a crowd line the old file called narrator; the pick is a trooper: unclear who is right |
| Picked a character that never speaks | 0 here | R2-D2's 9 lines, Chewbacca's and the Jawa's are outside these windows; 11 lines film-wide |
| Speaker missing from the registry | 0 here | Owen (no TMDB cast entry) would be this; his 23 old lines are outside the windows |

Three-fifths of the errors are the **candidate list**, so no prompt or model can fix them. That is
testable with no model: widen the list and count how often the speaker is on it.

| `--candidate-pad` (shots either side) | speaker is a candidate | mean candidates per line |
|---:|---:|---:|
| 0 (now) | 24 / 34 | 2.8 |
| 2 | **31 / 34** | 5.5 |
| 8 | 33 / 34 | 7.6 |

**Built, because it can be tested with no API call:** `encode.py stage4 --candidate-pad N` (default
0 = unchanged behaviour), tested in `TestCandidateCharactersForLine`, and `speaker_errors.py --pad`,
which sorts a `speakers.json` against the labels. At pad 2 the candidate-missing errors fall from 10 to
3 on the *saved picks* (`evidence/speaker_errors_pad2.json`); the other 7 become swaps (or a narrator pick) until a model
picks again, so this shows the ceiling, not an accuracy. **Not built:** the audio step and a model
change, which cannot be shown to work without calls.

**Plan for stage 4**, in the order the evidence ranks it, each step run and measured before the next:

1. *Candidates* (built): `--candidate-pad 2`; candidates still ordered with the line's own shots first.
   Same model, same prompt. Expect right 18 -> at most 25 of 35.
2. *Say who is who* (not built, no extra cost): replace the 60-character description slice with each
   character's `display_name` and one distinguishing clause (sex, age band, build, costume of the
   scene from `costumes.json`), so a two-hander is not two identical sentences. Decide after step 1's
   swap count.
3. *Audio per line* (not built): send each line's audio (line +/- 1 s) and ask only for voice traits
   (sex, age band, accent) and "same voice as the previous line?"; turn-taking and the pick are made in
   code from those, with the candidate list. This is what separates Han from Luke when text cannot.
   Tokens: 1,298 lines hold 3,612 s of speech; with 1 s either side about 6,200 s, x 32 tokens/s =
   **about 200k audio tokens**, plus about 50k output tokens.
4. *Model*: stage 4 only, one tier up from flash-lite, if swaps remain after 1-3.

**The test that shows it worked** (labels: the 35 reliable lines; `speaker_errors.py`, rerun on the
new `speakers.json`, free):

- gate A, after step 1: `speaker_is_candidate` 31/34 (already true, offline) and `not_cand` <= 3 of 35;
  right >= 22 of 35 (it was 18);
- gate B, after steps 2-4: right >= 28 of 35 (80%), swaps <= 3;
- a failure either way is reported as such: the 21 doubtful lines are not used to pass or fail it.
- Will could settle the 21 unfixed lines of window 797-824 by watching them (about 2 minutes of
  film); then the label set is 56 lines. Not required for the gates above.

**Gemini cost** at the token counts the ledger holds for v3's stage 4 (111,590 in / 38,752 out for the
1,298 lines = $0.086 at flash-lite standard $0.25 / $1.50 per M):

| Run | Estimate |
|---|---:|
| Step 1, pad 2 (about 210k in / 39k out) | **about $0.11** |
| Step 3, audio pass (about 250k in/out tokens, audio possibly priced above text) | about $0.25 |
| Step 4, one tier up, if it costs 10x flash-lite per token (assumed, not looked up) | about $1.1 |

### 5. The paid re-run on v3, for Will to approve

Writes **`star_wars_iv_v4`**; `v2` and `v3` (run dirs and the v3 encode dir) stay as they are. Runs on the
Mac, where the keyframes are (budgie has none, 0045 F8). Not started: no spend before approval. Only the
steps this addendum changed are re-run; `stage3`, `cast`, `style` and the shot list are kept.

```bash
R=docs/research/0050-sw4-automated-name-free-encode/run_encode.py
ENC=/Users/will/workspaces/lossy-no-manual-tweaks-replace-every-3a13e1/encode/sw4   # the v3 encode dir
ENC4=${ENC}_v4 && cp -R $ENC $ENC4 && rm -f $ENC4/ledger.jsonl*      # a copy; a fresh ledger for this cap
L=$ENC4/ledger.jsonl
uv run python $R --ledger $L --cap 2 encode.py identity $ENC4 --workers 6        # asks only the characters with no frames: Luke
uv run python $R --ledger $L --cap 2 encode.py stage4 $ENC4 --candidate-pad 2
uv run python $R --ledger $L --cap 2 encode.py costumes $ENC4 --workers 6        # old costume_pass.json is discarded by itself
uv run python $R --ledger $L --cap 2 voice_casting.py $ENC4
ssh budgie 'mkdir -p lossy-runs/star_wars_iv_v4' && rsync $ENC4/{shots,characters,speakers,voice_map,costumes}.json budgie:lossy-runs/star_wars_iv_v4/
# checks, no model (on budgie, from a checkout of this branch):
uv run python docs/research/0050-sw4-automated-name-free-encode/speaker_errors.py --old ~/lossy-runs/star_wars_iv_v2 --encode ~/lossy-runs/star_wars_iv_v4 --pad 2
uv run python docs/research/0050-sw4-automated-name-free-encode/scene_eval.py --encode ~/lossy-runs/star_wars_iv_v4 --labels ~/lossy-runs/star_wars_iv_v2/costumes.json
python3 -c "import json; print({n: c['identity_basis'] for n, c in ((c['name'], c) for c in json.load(open('$HOME/lossy-runs/star_wars_iv_v4/characters.json'))['characters'])})"
```

| Step | Estimate (flash-lite, standard tier, as in the ledger) | Why |
|---|---:|---|
| identity (Luke; others kept) | $0.02, worst case $0.15 | 177 calls cost $0.70 over four runs; one character is 2 calls, up to about 30 if a frame must be found by splitting |
| stage 4, pad 2 | $0.11 | section 4 |
| costumes | $0.60 | v3 paid $0.599 for 244 calls incl. 14 scene calls and 52 blocked; 128 scenes read instead of 159, the scene calls are gone |
| voice casting | $0.002 | v3: $0.002 |
| **Total** | **about $0.75, cap $2** | the cap leaves room for blocked requests, which the runner books at their input estimate |

RunPod $0, fal $0. What to look at afterwards: (1) Luke's `identity_basis` is `frames` and his block
is not the text-only paragraph; if `no_frames`, the warning names it and that is the answer, not a
failure to hide; (2) `speaker_errors.py` gate A; (3) `voice_map.json` has `null` for R2-D2, Chewbacca
and the Jawa and a voice for the rest; (4) outfit lines per range for the 0035 window: do they vary
less, now that scenes are real? Not decided here and still open: the audio pass and the stage-4 model
change (section 4) each need their own approval and a build that can only be tested with calls.

## Addendum, 19 Dec 2026: steps 2 and 3 built and run ([task 0021](../../tasks/0021-stage4-per-line-audio-pass/task.md)), gate B fails

Will approved the audio pass on 19 Dec (about $0.25, hard cap $0.50 in the ledger). Built, run on
a copy, measured. **Gate B fails: right 19 of 35, swaps 12, not_cand 3.** Steps 2 and 3 together
are worse than v4 (21 of 35). Spend **$0.3187** of the $0.50 cap (ledger: `evidence_0021/ledger_v5.jsonl`).

### What was built

- **Step 2, who is who** (`speaker_voices.traits_of`, `who_is_who`, `costume_at`; used by
  `encode.candidate_clauses` in stage 4). Each candidate is shown as `name (Display name: man, early 20s;
  slim build; short, light-blonde hair; wears a white t-shirt)`, read from the description by
  generic regexes (sex, age, build, hair) and the costume line of the scene the line starts in.
  Design characters get their description's first sentence. No model call.
- **Step 3, voice per line** (`encode.py voices OUT --video FILM --candidate-pad 2`). Gemini hears
  each subtitle line's audio (line +/- 1 s, 20 lines a call, the previous line's clip as context) and
  returns only sex, age band, accent and "same voice as the previous line?" (`voice_traits.json`,
  resumable). The pick is made in code (`pick_line`): same voice keeps the previous speaker; else
  the text pick if the voice fits it (sex equal, age within one band; designs fit any voice);
  else the first candidate that fits; else the text pick. Stage 4's text output is kept as
  `speakers_text.json`. Audio comes from `encode.extract_audio` on the main checkout's
  `media/star_wars_iv.mp4` into the run's encode dir (not in git); its loudness inside subtitle
  lines peaks at offset 0 against +/-1.5 to 6 s shifts (`evidence_0021/audio_alignment.txt`).
- `run_encode.py` books audio input tokens at $0.50 per M (Vertex flash-lite audio price, which
  search returned on 19 Dec) from the reply's per-modality usage.
- Tests: `tests/test_speaker_voices.py` (31, no calls).

### Run

`sw4_v5` was built from `budgie:~/lossy-runs/star_wars_iv_v4` (the decoder files stage 4 and casting
read). The v4 encode dir sits in another job's workspace, which this job may not open. Then:
`stage4 --candidate-pad 2`, `voices --candidate-pad 2 --workers 4`, `voice_casting.py`, all under one
ledger with `--cap 0.5`. Rsynced to `budgie:~/lossy-runs/star_wars_iv_v5` (with
`speakers_text.json` and `voice_traits.json`). `speaker_errors.py --pad 2` against v2, run on budgie,
gives the same numbers. v2, v3 and v4 are untouched (mtimes unchanged).

| run (35 reliable lines, pad 2) | right | swap | not_cand | label narrator | spend |
|---|---:|---:|---:|---:|---:|
| v4 (60-char slice) | 21 | 11 | 2 | 1 | (v4 run) |
| v5 step 2 only (`speakers_text.json`) | 21 | 11 | 2 | 1 | $0.1176 |
| v5 steps 2 + 3 (`speakers.json`) | **19** | **12** | 3 | 1 | +$0.1991 |
| gate B | >= 28 | <= 3 | | | |
| voice casting | | | | | +$0.0020 |

Tokens: stage 4 214k in / 43k out (26 calls); voices 203k in, of which 163k audio, 72k out (65
calls, 1,297 of 1,298 lines read).

### Why it failed (`voice_read_check.py`, `evidence_0021/voice_read_check.txt`)

- **The "who is who" clause changed which lines are wrong, not how many.** The model now gives
  Han most of the 800-816 exchange instead of Luke, and Leia lines in 964/965 go to Han.
- **The sex read is good:** it matches the labelled speaker on 22 of 24 lines where both are known.
  It fixed 964 and 965 (Leia, which the text model gave to Han).
- **The turn-taking read is not:** "same voice as the previous line?" matches the labels on 19 of 32
  lines. It says "same" on 16 of 35 lines where the labels change speaker on all but 9. Han and Luke,
  two American men a few years apart, are "same voice" across the whole 800-816 exchange. So
  "same voice keeps the previous speaker" locks in the text model's error, and copies a wrong pick
  forward (959: Chewbacca).
- **Designs fit any voice, and that is a hole.** The fallback "first candidate that fits" reaches droids
  and creatures. Film-wide, R2-D2 goes from 5 lines to 44 and Chewbacca from 2 to 36. So
  `silent_designs` no longer silences them: v5's `voice_map.json` gives both a voice, and only the
  Jawa stays `null`. "narrator" goes from 18 lines to 0, because the code can keep a narrator only by
  turn-taking.
- Diagnostic, not used for the gate: the same reads with turn-taking ignored (sex and age as a
  filter on the text pick only) give 22 of 35. That is still far from 28.

### What this means

Gate B failed as measured. **v5's `speakers.json` should not feed a render.** It is worse than v4's on
the labels, and it voices R2-D2 and Chewbacca. Use v4's `speakers.json` (or v5's `speakers_text.json`,
the same score) until something passes. The text model cannot tell Han from Luke, and
flash-lite's ear cannot either, at least as asked here (yes/no per pair, with 1 s of the neighbours
in each clip). Options, none run or approved: (a) a voice embedding (speaker verification model,
local, $0) that clusters each line's voice film-wide, so "same speaker" comes from a measured
distance and not a yes/no; this is the direct fix for the failing read; (b) keep only the sex
filter and stop designs absorbing lines (a design fits only a voice read as non-human, or is never
the fallback); (c) step 4, a stronger model, which section 4 priced at about $1.1 and which is
not approved. Also seen in passing, not caused by this task: both v4 and v5 casting give Red Two
(a man) a female voice bank name ("Jessica" in v4, "Laura" in v5).

## Addendum, 19 Dec 2026 (later): local voice embeddings and the design guard ([task 0022](../../tasks/0022-sw4-speakers-local-voice-embeddings/task.md)), gate B fails

**Verdict: no-go for gate B.** The best pre-set run is **right 22 of 35, swaps 9, not_cand 3**
(gate: >= 28, <= 3). That is one line better than v4 and three better than v5, and it stops the
droids and Chewbacca taking lines, but it is nowhere near the gate. Spend **$0**: no Gemini, fal or
RunPod call (the run ledger, cap 0, is empty); the embeddings ran on the Mac's CPU in 45 s.

### What was built (all in code, tested without a model: `tests/test_speaker_voices.py`, 47 tests)

- **Design guard** (`speaker_voices.pick_line`): a design the casting rule calls silent
  (`voice_casting.silent_designs` on stage 4's text picks: R2-D2, Chewbacca, the Jawa) is never
  picked from the voice and never carried by "same voice as previous"; a design is never the
  fallback "first fitting" candidate (it is now the first fitting *person*). A speaking design
  (C-3PO) is still kept when stage 4 picked it.
- **`encode.py voices --no-ask`**: re-picks from the saved `voice_traits.json` with no client
  (the v5 sex/age reads, already paid for, are reused).
- **`encode.py voice-embed OUT --video FILM`** (`speaker_embed.py`, optional extra `speakers`):
  one SpeechBrain ECAPA-TDNN (VoxCeleb, Apache-2.0) vector per subtitle line from the film mix,
  plus one per half of each line of 3 s or more -> `voice_embeddings.npz` (vectors only, no audio).
- **Pure functions** in `speaker_voices`: `calibrate` (label-free cuts: "same" = 95th percentile of
  cosines between lines read as opposite sexes; "different" = 10th percentile of the cosines between
  the two halves of one line), `turn_links` (same/different/unclear vs the line before, replacing
  Gemini's yes/no when embeddings exist), `neighbour_votes` (for each line, stage 4's picks of
  every other line at least "same"-close: a film-wide vote). `pick_line` takes the vote first when
  its winner among the fitting candidates has >= 2 voices and a majority. All weights and cuts were
  set before the first measurement.

### The probe (before building)

On the 34 reliable lines with a speaker, ECAPA separates voices partly: pair AUC 0.79, nearest
neighbour 26 of 34. Vocal separation first (demucs) gave AUC 0.80 and 1-NN 24, so it was not used;
WavLM-base-plus-sv was worse (1-NN 17). Partial separation, so the job went on rather than stopping.

### Run (`sw4_v6`, from `budgie:~/lossy-runs/star_wars_iv_v5`)

Each step re-picked on the copy with `encode.py voices --candidate-pad 2 --no-ask` under
`run_encode.py --cap 0`, then `speaker_errors.py --pad 2 --old <v2>` (`evidence_0022/`). Rsynced
to `budgie:~/lossy-runs/star_wars_iv_v6` (no `audio.wav`); `speakers.json` and the npz hash the same
on both machines, and v5's files on budgie keep their mtimes.

| run (35 reliable lines, pad 2) | right | swap | not_cand | label narrator | R2-D2 / Chewbacca lines film-wide |
|---|---:|---:|---:|---:|---:|
| v4 (text only) | 21 | 11 | 2 | 1 | |
| v5 (Gemini voice pass) | 19 | 12 | 3 | 1 | 44 / 36 |
| v6 step 1: design guard alone | 21 | 11 | 2 | 1 | 2 / 0 |
| v6 step 2a: + embedding turn links (votes off) | 17 | 14 | 3 | 1 | 2 / 0 |
| **v6 step 2b: + neighbour votes (the run, `speakers.json`)** | **22** | **9** | 3 | 1 | 1 / 0 |
| gate B | >= 28 | <= 3 | | | |

### Why it still fails (`embed_check.py`, `evidence_0022/embed_check.txt`)

- **The embeddings answer "same voice?" well:** the link matches the labels' turn on **27 of 31**
  lines, where Gemini's yes/no got 19. That part of task 0021's failure is fixed.
- **But "same voice" is not "who".** A link only says whether the speaker changed. The name still
  comes from stage 4's text pick, which is wrong for most of the Han/Luke exchange (800-816), so
  "same voice keeps the previous speaker" carries a wrong name forward and step 2a loses 4 lines.
  A joint decode of the whole sequence (Viterbi: text pick + vote per line, +/-1 per link) was
  tried after seeing this, and scored 20 (links) / 21 (links + votes); it was not kept.
- **The film-wide vote is noisy.** Cosines on the film mix are low (same-speaker halves median 0.38;
  different-sex pairs 95th percentile 0.16), so the "same" cut admits 14% of different-speaker
  pairs, and each vote is made of stage 4's picks, which are half wrong on the hard lines.
- Ablations (diagnostic, chosen after seeing the labels, not used for the gate): sex/age filter
  with no turn read 22; neighbour votes with no turn read **24**, the best seen, still 4 short.
- `not_cand` rose from 2 to 3 at line 986: Han is not among its candidates, stage 4 named him
  anyway (right), and the vote moved the line to a candidate (Luke). The candidate list is unchanged.

### What this means

- **Use v6's `speakers.json` over v4's or v5's** if a render needs one now: it is the best on the
  labels (22/35) and keeps R2-D2, Chewbacca and the Jawa silent. It does not pass gate B.
  v6 has **no `voice_map.json`**: v5's (copied in) gave R2-D2 and Chewbacca voices from v5's
  absorbed lines, and re-casting is a Gemini call ($0.002) this task could not make. Run
  `voice_casting.py` on v6 before a render; with v6's picks `silent_designs` gives all three `null`.
- Gate B needs **identity**, not just turn-taking: something that says *which* person a voice
  cluster is. Options, none run: (a) seed each voice cluster's name from lines where the speaker is
  certain (alone in shot, a single candidate) instead of all text picks, then propagate along the
  links; free, and the links are now good enough to carry it; (b) a stronger stage-4 model on the
  text (section 4 step 4, about $1.1, not approved); (c) cleaner audio for the votes (dialogue stem
  from a 5.1 source; this file is stereo).

## Addendum, 19 Dec 2026 (latest): voice names seeded from certain lines ([task 0023](../../tasks/0023-sw4-seeded-voice-names/task.md)), gate B fails by one

**Verdict: no-go for gate B, narrowly.** The run scores **right 27 of 35, swaps 4, not_cand 3**
(gate: >= 28, <= 3). That is the best so far, 5 lines and 5 swaps better than v6, but one line and
one swap short. Spend **$0**: `encode.py voices --no-ask --seeded` under `run_encode.py --cap 0`
made no model call (ledger empty); `voice_casting.py` was not run.

### What was built (`speaker_voices.py`, tested without a model in `tests/test_speaker_voices.py`)

- `seed_lines`: a line is *certain* when it has a voice vector, exactly one candidate is left once
  silent designs and names whose sex/age do not fit the line's (saved) voice read are dropped, and
  stage 4's text pick is that same name. Two independent sources must agree; a disagreement is no
  seed.
- `voice_centroids`: each name with >= 2 seeds gets one voice, the unit mean of its seed vectors,
  and a `bias`, its mean cosine to every line of the film. A role that is many people
  ("stormtrooper") averages to a voice close to everyone; the score is `cosine - bias`, so it cannot
  win by being average (score normalisation, as in speaker verification).
- `pick_seeded`: a seed keeps its name; any other line goes to the candidate whose seeded voice
  scores highest. Conflicts: a line whose text pick has no voice (or is not a candidate, e.g.
  narrator) keeps the v6 pick instead of being forced onto a name that merely has seeds; with fewer
  than two scored candidates, likewise. Silent designs never get a voice. The sex/age filter is used
  for seeds only, not for the propagated pick.
- `encode.py voices --seeded` (needs `voice_embeddings.npz`); `speakers.json` records the seed count
  and the voices (`voices.embeddings.seeded`).

### The probe (before building)

Seed rules (candidate pad 0 or 2, with or without the voice-fit filter, with or without stage 4
agreeing) crossed with propagation (seed votes through v6's `same` cut, k nearest seeds, centroid
raw / bias / z-scored), on the 35 lines. Votes gave 17-24, k nearest seeds up to 26, the centroid up
to 27 (`evidence_0023/probe2.txt`, `probe4.txt`). Seeding beat v6, so the job went on. **The rule run was chosen on that probe, which saw the
labels**, so 27 is an upper estimate of what this rule does on unseen lines; it still misses the gate.

### Run (`sw4_v7`, a copy of `budgie:~/lossy-runs/star_wars_iv_v6`)

Rsynced to `budgie:~/lossy-runs/star_wars_iv_v7`; `speakers.json` hashes the same on both machines
and `speaker_errors.py --pad 2` run on budgie gives the same numbers. v6's files keep their mtimes;
v2-v5 were not opened for writing.

| run (35 reliable lines, pad 2) | right | swap | not_cand | label narrator | R2-D2 / Chewbacca lines film-wide |
|---|---:|---:|---:|---:|---:|
| v4 (text only) | 21 | 11 | 2 | 1 | |
| v5 (Gemini voice pass) | 19 | 12 | 3 | 1 | 44 / 36 |
| v6 (embedding links + neighbour votes) | 22 | 9 | 3 | 1 | 1 / 0 |
| **v7 (seeded voices, the run, `speakers.json`)** | **27** | **4** | 3 | 1 | 1 / 0 |
| gate B | >= 28 | <= 3 | | | |

Ablations (`seed_check.py`, `evidence_0023/seed_check.txt`; diagnostic, not used for the gate):
no bias 26/5; stage 4's text pick as the fallback instead of v6's 28/4 (still 4 swaps); seeds
without stage 4 agreeing (195 seeds) 23/8, so the agreement is what makes a seed trustworthy.

### What is left (`evidence_0023/speaker_errors_v7.json`)

- **164 seeds film-wide, 9 named voices** (C-3PO 44, Obi-Wan 28, Luke 26, Red Two 24, Han 18,
  Leia 9, Vader 6, stormtrooper 4, Aunt Beru 3). Only one seed falls on the 35 reliable lines, so
  the score is almost all propagation. 116 of the 164 seeds agree with the old run's film-wide
  `speakers.json` (an earlier model's output, not truth).
- **The labelled lines of the Han/Luke exchange (800-816) are now right**: each line's voice is
  nearer its own speaker's seeded voice. This was v4-v6's main failure.
- The 4 swaps: 977 holds two speakers in one subtitle ("- Are you safe? - For the
  moment."), which one name per line cannot get right; 976 ("Yes, sir.", 0.5 s) is a near tie;
  983 ("Get back to the ship!", shouted over blaster fire) is nearer Luke's voice; 967 goes to the
  stormtrooper voice. The 3 not_cand lines (824, 975, 986) are the per-shot cast lists' miss, not
  the pick's: no pick rule can reach them. The best possible with these candidates is 31.
- Names with no seeds (Tarkin, Dodonna, Willard, Red Leader) cannot be scored, so they keep only
  the lines whose text pick names them: Tarkin 55 (v6) -> 41 lines. R2-D2, Chewbacca and the Jawa
  stay silent (1 / 0 / 0).

### What this means

- **Use v7's `speakers.json`** if a render needs one now: best on the labels and the droids stay
  silent. Like v6, v7 has no `voice_map.json`; run `voice_casting.py` on it before a render.
- Gate B is one line and one swap away, and one of the four remaining swaps (977) is a two-speaker line.
  Options, none run: (a) split two-speaker subtitles ("- A - B") into two lines before stage 4 and
  embed each half, which also fixes their speech; (b) the per-shot cast fix for the 3 not_cand
  lines; (c) re-seed after a first pass (the propagated picks with a wide margin become seeds),
  free but chosen after seeing these labels, so it would need a fresh labelled window to judge.

## Addendum, 19 Dec 2026 ([task 0024](../../tasks/0024-sw4-split-turns-heldout/task.md)): split two-speaker subtitles, held-out check, gate B fails

**Verdict: no-go for gate B.** No number at or above the gate here is a held-out pass of a rule
that was fixed beforehand:

| what (35 reliable lines, pad 2) | kind | right | swaps |
|---|---|---:|---:|
| v7's rule on v7 (task 0023's run) | in-sample: rule chosen on these labels | 27 | 4 |
| choosing a rule from 0023's family, v7 dialog | **held-out (LOO)** | **26.0** | **5.0** |
| v8 = v7's rule + split subtitles + distinct turns (the run, `speakers.json`) | pre-set (base rule chosen on these labels) | 26 | 5 |
| v8 without distinct turns (ablation) | pre-set | 26 | 5 |
| choosing a rule from 0023's family, v8 split dialog | **held-out (LOO)** | **28.5** | **2.5** |
| best rule of the family on v8 (5 nearest seeds, seed pad 0) | in-sample | 29 | 2 |
| gate B | | >= 28 | <= 3 |

Spend **$0**: `voices --no-ask --seeded` under `run_encode.py --cap 0` (no ledger entry), the
embeddings ran locally (93 s, Mac CPU); no Gemini, no `voice_casting.py`.

### 1. The honest number for v7 (`heldout_check.py`, `evidence_0024/heldout_v7.txt`)

Task 0023 picked its rule by trying a family of rules on the same 35 lines. `heldout_check.py`
rebuilds that family (seed pad {0, 2} x seed pool {speaking, people} x voice fit for seeds x stage 4
agreement x scoring {raw, cosine - mean bias, z, 5 nearest seeds} x voice fit in the pick; 128 rules,
256 with stage 4's text pick as the fallback) and, for each line, chooses the rule best on the other
34 (most right, then fewest swaps; ties averaged), then scores the held-out line. It reproduces v7's
`speakers.json` exactly (1,298 of 1,298 lines) for v7's rule.

- **Held-out: 26.0 right, 5.0 swaps** (27 / 4 in-sample). The wider family (text fallback too) is
  worse held-out: 25.5 / 5.9. So 27 was about one line optimistic.
- In every fold the choice is not v7's rule but 5 nearest seeds with seed pad 0 (28/3 in-sample);
  its gain does not survive holding lines out.
- Caveat: the family is a reconstruction. 0023's own 5-NN variant scored at most 26; this one
  (vote among the 5 nearest seed lines whose name is a candidate) scores up to 28.

### 2. Splitting two-speaker subtitles (`dialog_turns.py`, `encode.py split-dialog`)

- `split_turns` (stage 2 calls it on every new encode): a subtitle that starts with a dash and has
  another " - " turn becomes one dialog line per turn, each lasting its share of the letters, marked
  `"part": [k, n]`; `manifest.subtitle_of` maps lines back to subtitles. SW4: **115 of 1,298
  subtitles split, 1,298 -> 1,413 lines**.
- `encode.py split-dialog OUT` does it to an existing encode: stage 4's picks are copied to each
  turn marked `inherited` (stage 4 never saw the turn and re-running it is paid), the voice reads
  are dropped for turns (the read heard both voices), and the stale embeddings / voices-made
  `speakers.json` are removed. `voices --seeded` never seeds from an inherited pick.
- Distinct turns (`speaker_voices.distinct_turns`, fixed before measuring): two turns of one
  subtitle that the voice gave the same name are split, the less certain turn taking its runner-up.
  It moved 25 turns film-wide; on the labelled lines it changed only two window-1 picks (801, 808,
  labelled "stormtrooper", wrong either way), so the ablation without it is also 26 / 5.
- The embeddings re-made for v8 match v7's bit for bit on unsplit lines (cosine 1.0, 1,183 lines).
- **The split separates voices** (`turns_check.py`, `evidence_0024/turns_check.txt`): the two turns
  of a split subtitle have median cosine 0.07 (91 of 109 below the "different" cut), the two halves of
  a one-speaker line 0.40. Turns are short (median 1.3 s; 6 of 230 under 0.5 s get no vector).

### 3. Run (`sw4_v8`, a copy of `budgie:~/lossy-runs/star_wars_iv_v7`)

`split-dialog` -> `voice-embed --video media/star_wars_iv.mp4` -> `voices --candidate-pad 2
--no-ask --seeded`, then `speaker_errors.py --pad 2 --old <v2>` (split-aware: a split subtitle is
scored on its longest turn by words, then letters, the labels' own convention, "the speaker of most
of its words"). Rsynced to `budgie:~/lossy-runs/star_wars_iv_v8` (no `audio.wav`); `speakers.json`,
`shots.json` and the npz hash the same on both machines, `speaker_errors.py` and `heldout_check.py`
run there give the same numbers, and v2-v7's `speakers.json` keep their mtimes.

| run (35 reliable lines, pad 2) | right | swap | not_cand | label narrator | R2-D2 / Chewbacca lines film-wide |
|---|---:|---:|---:|---:|---:|
| v6 | 22 | 9 | 3 | 1 | 1 / 0 |
| v7 | 27 | 4 | 3 | 1 | 1 / 0 |
| **v8 (split + distinct turns, the run)** | **26** | **5** | 3 | 1 | 1 / 0 |

What moved (`evidence_0024/speaker_errors_v8.json`):

- **977 is still wrong**: its turn "For the moment." (C-3PO) is nearer the stormtrooper voice. One
  second of C-3PO over a comlink does not land near his seeded voice.
- **959 got worse**: "Chewie, come here." (Han, 1.2 s) now goes to Luke; v7 had the whole line right.
- Film-wide: 154 seeds (164 in v7: seeds that fell on split subtitles are gone, as designed), and
  the label-free cuts collapsed to one (same = different = 0.16) because the two-speaker halves no
  longer drag the "same speaker" halves down, so v6's turn links have no "unclear" band.

### What this means

- **Splitting is right for the data and wrong for this score.** One speaker per dialog line is
  what speech needs (a two-voice subtitle can now get two voices), and the turns do carry two
  voices. But the nearest-seeded-voice rule cannot name a 1 s turn reliably, so the pre-set run
  loses a line.
- **The one figure at the gate is a held-out estimate, not a pass**: choosing among the family on
  the split dialog gives 28.5 / 2.5 held-out, but (a) it chooses a rule that is not the one built
  (5 nearest seeds, seed pad 0), (b) the family itself was assembled after these labels were
  seen, (c) the 35 lines come from two scenes, so held-out lines are not independent of the rest,
  and (d) on window 1 (21 lines, doubtful labels, never used to choose) it gets 4.5, no better
  than v7's rule (4-5). Half a line over the gate on that footing is not evidence of a pass.
- Keep **v7's `speakers.json`** for any render now (best pre-set score; needs `voice_casting.py`).
  The split is in stage 2 for new encodes; it changes line indices, so a split encode is a new
  encode (the fingerprint changes and speech resumes from scratch).
  *Superseded 20 Dec: Will approved splitting v7 itself before any speech or render, so the v7 run
  dir now equals v8 (26/35) plus `voice_map.json` (task `a769c595`).*
- Next, none run: (a) build "5 nearest seeds, seed pad 0" on split dialog as a pre-set rule and
  judge it on a **fresh labelled window** (labels need Will or a paid labeller; the 35 lines are
  used up); (b) stage 4 on the turns (paid, about $1.1 film-wide) so turns get their own text pick
  and can seed; (c) the per-shot cast fix for the 3 not_cand lines.

## Addendum, 20 Dec 2026 ([task 0025](../../tasks/0025-sw4-visual-active-speaker/task.md)): visual active-speaker detection fused with the voice, gate B fails

**Verdict: no-go for gate B, and no-go for sight as a speaker signal on this source.** Who is seen
moving their lips never beats the voice alone on the 35 reliable lines, in-sample or held out:

| run (35 reliable lines, pad 2) | kind | right | swaps | not_cand |
|---|---|---:|---:|---:|
| v7 (seeded voices) | in-sample (rule chosen on these labels) | 27 | 4 | 3 |
| v7, rule chosen leave-one-out (task 0024) | held-out | 26.0 | 5.0 | |
| v8 (v7's rule + split subtitles) | pre-set | 26 | 5 | 3 |
| **v9 = v8 + sight, rule chosen on window 1 (the run, `speakers.json`)** | **held-out (chosen off the 35)** | **21** | **10** | 3 |
| v9 family, rule chosen leave-one-out over the 35 | held-out | 25.5 | 5.5 | |
| v9 family, best rule on the 35 ("speak off, silent off" = v8) | in-sample | 26 | 5 | 3 |
| gate B | | >= 28 | <= 3 | |

Spend **$0**: Light-ASD and the face models ran locally (Mac CPU, about 80 min film-wide);
`voices --no-ask --seeded --sight` ran under `run_encode.py --cap 0` (no ledger entry). No Gemini,
fal, RunPod or `voice_casting.py`.

### What was built

- `encode.py sight OUT --video FILM` (`speaker_sight.py`): every dialog line's frames at 25 fps,
  YuNet faces linked frame to frame (IoU >= 0.3, gaps <= 3 frames, cut at shot changes), each track
  of >= 10 frames and faces >= 24 px scored by **Light-ASD** (Liao et al., CVPR 2023, MIT, AVA
  weights; the network is rewritten in the module so its weights load with `weights_only`, the
  weights stay outside git at `LOSSY_ASD_MODEL`) against the line's audio, and embedded with SFace.
  -> `visual_tracks.npz`. SW4: 2,162 tracks on 1,413 lines.
- Face names with no labels: a track alone in a shot whose per-shot cast holds exactly one person
  (designs never count) seeds that name (547 seeds, 12 named faces); other tracks take the nearest
  seeded face among the line's candidates if it clears SFace's same-person line 0.363 (1,639 of
  2,162 named; 1,002 lines with a named face).
- Fusion in code (`FusionRule`, `pick_sighted`, `fuse`; tests in `tests/test_speaker_sight.py`,
  no model): a named candidate seen speaking above `speak_at` replaces the pick; a pick seen
  silent below `-silent_at` moves to the next candidate by voice not also seen silent; seeds can be
  protected. A pick never moves to a silent design (task 0022's rule).
- `voices --seeded --sight` applies `speaker_sight.DEFAULT_RULE` after distinct turns. Off by
  default; given this result, not recommended.

### The probe (before building the fusion; `asd_probe.py`, `evidence_0025/asd_probe.txt`)

On the labelled lines, 12 of 56 scored turns show exactly one face. Named by eye from crops
(evaluation labels only, `evidence_0025/probe_eye_labels.json`; the crops are film frames and stay
out of git), ASD's verdict (mean score > 0) matched "this face is the speaker" on **5 of 10**
(narrator lines left out): 50% wrong, under the task's 60% stop line, so the run went on. But every
right answer was "silent, and not the speaker"; **none of the 4 visible speakers scored above 0**
(C-3PO's mask, Leia at 185 px, Luke, Han shouting at 28 px).

The scorer was checked before trusting it (one track, line 857): silent audio drops the score from
+0.5 to -3.4 and a frozen face to -2.8, so both branches work; but the line's audio shifted by up to
30 s scores the same as the real one. On this source Light-ASD reads "speech is present and a mouth
moves", not lip sync.

### Rule choice and run (`sight_check.py`, `evidence_0025/sight_check.txt`)

Family: `speak_at` {off, -0.5, 0, 0.5} x seeds {kept, too} x `silent_at` {off, 0.5, 1.0, 1.5}, 31
rules. **Chosen on window 1** (21 lines outside the 35; most right, then fewest swaps, then fewest
lines changed): "speak off, seeds kept, silent < -0.5", 7/11 on window 1 (v8: 4/14). On the 35 it
scores 21 / 10. That is the `sw4_v9` run: 220 lines changed film-wide, R2-D2 / Chewbacca lines 1 / 0
(as v8). Rsynced to `budgie:~/lossy-runs/star_wars_iv_v9` (no `audio.wav`); `speakers.json` and
`visual_tracks.npz` hash the same on both machines, `speaker_errors.py` and `sight_check.py` run
there give the same numbers, and v2-v8's `speakers.json` keep their mtimes
(`evidence_0025/speaker_errors_v9.json`).

Every "seen speaking" rule leaves the 35 at 26/5: the few lines where a seen face scores above 0
already had the right voice pick. Every "seen silent" rule loses lines.

### Why it fails (`sight_lines.py`, `evidence_0025/sight_lines.txt`)

- **Absolute scores lean silent.** Of the 34 spoken reliable lines, a named face is seen on 21 and
  the speaker's own face on 17, but only **3** of those score above 0. At 640x272 a face is 25-100
  px tall; AVA's faces are larger and sharper.
- **The relative order is right, but it is not where the errors are.** The speaker is the
  top-scoring named face on 15 of the 21 seen lines, and v8 already gets 14 of those right. The
  exception is 983 (Han shouting): Han is the only named face but scores -2.53, so only a relative
  rule could use it. v8's other errors are lines sight cannot help with: C-3PO (976, 977: a mask),
  a comlink voice (967), off-screen or not-candidate speakers (824, 986), and two whose one visible
  face is named wrong (959: Chewbacca named Luke; 975: Luke named Han).
- **"Seen silent" drains picks onto masks.** A visible lead who scores below zero (as most do) is
  moved to the next voice, and the characters who can never be seen silent are the masked ones:
  800, 814, 816 go to C-3PO and 964, 980, 981 to "stormtrooper". Window 1 rewards exactly this,
  because 10 of its labels are "stormtrooper" for lines the two leads speak in stormtrooper armour
  (the doubt research 0050 already noted), so the held-out split chose the most harmful rule.
- **Face names from cast lists are rough**: of 12 single-face probe tracks, 7 are named right, 2
  left unnamed (an officer and a stormtrooper) and 3 misnamed (a mask and a Wookiee given a lead's
  name, and one lead given the other's).

### What this means

- Keep **v7's `speakers.json`** for a render (best pre-set score; needs `voice_casting.py`). v9 is
  worse and should not be used.
- Gate B stays failed. Sight could only help on lines whose speaker is an unmasked, on-screen
  person, and on SW4's labelled lines the voice already gets those right bar one (983). Most of
  the rest are masks, comlinks and off-screen voices, which no lip reader sees.
- Not tried: TalkSet-finetuned weights, TalkNet, upscaling faces before ASD, or a relative rule
  ("the seen face that scores highest"). Choosing among them would need a fresh labelled window;
  the 35 are used up and window 1's labels mislead. The upside is capped by the error mix above.
