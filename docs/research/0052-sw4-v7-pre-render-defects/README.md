---
id: 0052-sw4-v7-pre-render-defects
type: note
purpose: "Before the ~$38 SW4 render: what the v7 automated inputs would get wrong, how many shots each defect touches, which step fixes it, and a fix-first / ship-as-is list."
scope: ["research", "encode", "full-run", "star-wars"]
tags: ["research", "preflight", "cast", "identity", "costumes", "speech", "no-manual-tweaks", "star-wars"]
related:
  - "research/0050-sw4-automated-name-free-encode/README.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0030-sw4-full-run-preflight/research.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# SW4 v7 inputs: pre-render defect report (20 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `4c5b6d13`. Spend **$0**: no paid API, no pod, no model call by the script. Run files were
only read. No pipeline code changed.

## Answer

**Do not render v7 as it is.** The worst defect is new: **the per-shot cast list puts the wrong
people in shots.** At least 228 cast entries on 201 shots are wrong, and 86 shots would get a drawn
first frame with a wrong person's face. The most visible case: Uncle Owen is not in the roster, so
on 36 shots another character stands in for him, mostly Obi-Wan (white hair and beard).

## Fix first / ship as is

**Fix first** (each is baked into the clips or the launch, so finding it later means paying again):

*Update 20 Dec (task `a769c595`): fixes 3 and 5 are done on v7. Dialog is split (115 subtitles,
1,298 -> 1,413 lines, identical to v8), `voice_casting.py` offers each speaker only voices of their
sex, and v7 has a `voice_map.json` ($0.002). 102 of the 115 split subtitles got two different
speakers. 50 of the 1,183 unsplit lines also changed speaker (fewer seed lines), and on the 35
labelled lines the split run scores 26 against 27 before (0050, task 0024). The rest of this note
describes v7 before the change.*

| # | Fix | Why | Cost to fix |
|---|---|---|---|
| 1 | Point the launch command at `star_wars_iv_v7` | 0048's command still says `RUN=.../star_wars_iv_v3` | $0 |
| 2 | Cast step: get Owen into the roster, stop generic blocks attracting strangers | 201+ shots with a wrong person | **paid**, Gemini: about $0.50 to try on the Owen stretch, about $4-9 to re-encode from stage 3 |
| 3 | Run voice casting on v7 | No `voice_map.json`: all 1,298 lines get one voice | **paid**, about $0.002 (fix the step's sex check first, $0) |
| 4 | Name strip in the decoder | 153 shots get broken text | $0 (decoder code) |
| 5 | Decide on two-voice subtitle splitting | 115 lines hold two speakers. Splitting changes the encode fingerprint, so it cannot be added after the render without losing resume | $0 (local), belongs to task `7d9c888b` |

**Ship as is:** shots with no cast (mostly ships and space); shots with a droid or armour going to
text; the two-block cap; missing costume lines (21 of 1,366); banned words (both on creature
blocks); long prompts; the 73 refused cast shots; film and actor names on 5 credit shots.

**Fold into the re-encode if fix 2 is done** (not worth a run of their own): the Dodonna/Tarkin
shared block; "expression" sentences; headgear and "is seen" wording in person blocks.

## Defects, by shots touched

Of 2,070 shots. "Prompt" means a prompt the decoder's own code builds. Full numbers:
[report.json](report.json).

| Defect | Shots touched | Encode step that fixes it | Fix |
|---|---:|---|---|
| Wrong person in the cast (eye labels, lower bound) | 201 (137 in prompts, 86 drawn) | `cast` | paid |
| ...of which Uncle Owen's place taken by others | 36; his 23 lines go to other voices, 12 to Obi-Wan | `stage3` (roster), then `cast` | paid |
| Video prompt omits the shot's `subjects` text | 2,066 | none (decoder: `format_prompt`) | $0, untested |
| Shot with a droid/armour: text only | 1,061 (490 also hold a person, so no sheet for them) | none (decoder routing, 0034) | ship |
| Neutral "expression" in 12 person blocks | 950 | `identity` | paid |
| No cast at all | 306 (78 mention a person or droid) | `cast` | paid |
| 3+ cast, only 2 blocks used | 305 | none (decoder cap) | ship |
| Block describes the frames, not the person | 182 | `identity` | paid |
| Name strip leaves broken text | 153 (60 orphan `'s`, 93 lose "Red", "Two" or "Three") | none (decoder) | $0 |
| Motti and Red Two share a sentence | 142 | `identity` | paid |
| Banned words: "sharp" (Chewbacca), "hunched" (Jawa) | 137 and 81 | `identity` | paid |
| Dodonna's block is Tarkin's look | 89 | `identity` | paid |
| Cast request refused, shot kept its stage-3 cast | 73 (20 with no cast, 37 keyframed, 3 labelled wrong) | `cast` | paid |
| Helmet or cap in a person block (Red Three, Red Four) | 47 | `identity` | paid |
| Person with no costume line | 18 (5 with no garment in the shot text either) | `costumes` | paid |
| Film title or a real person's name in the prompt | 5 | `stage2` | ship |
| Video prompt over 300 words | 619 of 2,687 clips (median 249, max 389) | none | ship |

Speech (1,298 lines):

| Defect | Lines | Step | Fix |
|---|---:|---|---|
| No `voice_map.json` in v7 | 1,298 | `voice_casting.py` | paid, about $0.002 |
| Casting gave a man a female voice (v4's map, applied to v7's speakers) | 88 (Red Two) | `voice_casting.py`: filter the bank by sex | $0 code |
| Two speakers in one subtitle, one voice | 115 | `split-dialog` | $0 |
| Refused by the speech filter last time, override now dropped | up to 26 | `decode.py --speech` | check after the speech step, before the video |

## Notes on the main defects

### Wrong people in the cast

Stage 3 (text only) listed Dodonna in 13 shots, Willard in 4, Red Four in 4 and Tarkin in 28.
The frame-based `cast` pass raised them to 71, 46, 52 and 83. It gets frames and anonymous
descriptions, and several minor blocks are generic ("a man, 20s, short dark hair"), so strangers match them.

| Cast as | Entries checked | Wrong | Where the wrong ones are |
|---|---:|---:|---|
| General Dodonna | 71 | 58 | homestead, Death Star, Falcon |
| General Willard | 46 | 41 | cantina, Death Star |
| Grand Moff Tarkin | 83 | 41 | includes 17 shots of the Obi-Wan/Vader duel |
| Red Four | 52 | 29 | Death Star officers, streets |
| Obi-Wan, before he first appears | 23 | 23 | all Uncle Owen's scenes |
| Red Six | 30 | 14 | Death Star conference |
| Han, before he first appears | 12 | 12 | |
| General Motti | 7 | 7 | all at the rebel base |
| Red Three, Red Leader | 50 | 3 | |
| Aunt Beru | 11 | 0 | |

**How labelled** ([cast_labels.json](cast_labels.json)): by the agent, from one source keyframe per
shot (the middle one). "Wrong" means the role cannot be there (setting or costume), not a face
match. Everything else is "possible", not verified right. Luke, Leia and most of Obi-Wan's and
Han's shots were not checked. So 228 is a floor. The labels are evaluation only (ADR 0011):
nothing the decoder reads is made from them.

**Uncle Owen, a correction to 0050.** 0050 says TMDB has no cast entry for him. It does: he is
11th in film 11's credits, inside the 30 that stage 3 fetches (checked 20 Dec). The likely reason
he was dropped: stage 3 matches names against shot text, no shot text says "Owen", and the model
did not assign the unnamed man to him. Six subtitle lines do name him, but stage 3 does not read
subtitles.

**Fix for `cast` (not built, not tested).** A $0 filter (keep a cast entry only if stage 3 lists
that character within N shots) is not good enough: at N=25 it still keeps 48 of the 228 wrong
entries and throws away 62 of 157 possible ones, and it cannot help Owen (stage 3 also reads him
as Obi-Wan). Chosen after seeing the labels, so even that is flattering. The fix has to be in the
steps: add Owen to the roster, and make `cast` able to say "an older man who is none of these".
Try it on one stretch first, scored against the labels:
`encode.py cast ENC --start-index 269 --limit 157 --out DIR` (about $0.50 at v3's ledger rate).

### Name strip

The decoder removes person names from the composed prompt. It treats every word of a display name
as a name, so "Red" (Red Two), "Two" and "Three" are removed from ordinary sentences, and a
possessive is left behind as a bare `'s`. Fix in `strip_character_names` /
`_all_character_names`.

Fixed (fix 4): a part of a display name that the encode also writes in lower case ("red", "two",
"general") is stripped only inside the whole name, and a possessive goes with its name. Same v7
inputs, same script: shots left with an orphan `'s` 60 -> 0, shots losing "Red", "Two" or "Three"
93 -> 0 (153 -> 0 with either); shots changed by the strip 171 -> 81. No person name is left in
any video clip prompt. No render. `report.json` keeps the before numbers.

### Speech

`check_ready.py` would not stop a run with no voice map: that check is a WARN, not a FAIL.
Speaker accuracy is out of scope (task `7d9c888b`).

### Prompt length

ComfyUI's tokenizers for LTX (Gemma) and klein (Qwen3) set `max_length=99999999`, so nothing is
cut (read from ComfyUI's `master`; the pod runs `runpod/comfyui:latest`). Whether long prompts
render worse was not measured.

## Re-run

```bash
mkdir -p /tmp/sw4_v7 /tmp/sw4_v3enc /tmp/sw4_v2
for f in shots characters speakers costumes; do rsync budgie:lossy-runs/star_wars_iv_v7/$f.json /tmp/sw4_v7/; done
rsync budgie:lossy-runs/star_wars_iv_v3_encode/{cast_pass,characters.pre_cast}.json /tmp/sw4_v3enc/
rsync budgie:lossy-runs/star_wars_iv_v4/voice_map.json /tmp/sw4_v3enc/voice_map_v4.json
rsync budgie:lossy-runs/star_wars_iv_v2/{characters,speakers,speech_overrides}.json /tmp/sw4_v2/   # labels only
uv run python docs/research/0052-sw4-v7-pre-render-defects/defect_report.py /tmp/sw4_v7 \
    --cast-log /tmp/sw4_v3enc/cast_pass.json --stage3 /tmp/sw4_v3enc/characters.pre_cast.json \
    --voice-map /tmp/sw4_v3enc/voice_map_v4.json --old-speakers /tmp/sw4_v2 \
    --out docs/research/0052-sw4-v7-pre-render-defects/report.json
```

The script stops if `cast_labels.json` names a cast entry the run does not have, so after a
re-encode the labels are a test set for the new cast, not a silent pass. No run file, subtitle or
frame is in git.

## Not done

- No render, so no defect's effect on picture quality was measured.
- The cast fix was not built or tried (paid, and pipeline code is out of scope).
- Cast entries for Luke and Leia, and later Obi-Wan and Han, were not checked.

## Addendum (task 0026, 20 Dec 2026): cast fix trial on Uncle Owen's stretch

Will approved fix 2 as a trial only. [Task 0026](../../tasks/0026-sw4-cast-fix-trial/task.md).
Spend **$0.659** of the $1.00 cap (stage 3 $0.053, cast $0.606; run_encode.py ledger, 72 calls).
Nothing was written to budgie, no film-wide re-encode, no render.

### What changed in the encoder (general, no film-specific rule)

1. **Stage 3 reads the subtitles for names.** After the TMDB-seeded pass, a credited character the
   roster still lacks whose full credited name is spoken in a shot's dialogue gets a roster entry
   (shots: where the name is spoken; description: the usual stub prompt plus the lines that name
   them). Existing entries are never grown by it: a spoken name does not put a person on screen.
   Full names only ("Uncle Owen", not "Owen"), since single words of names are ordinary words.
2. **`cast` can say "none of these".** The model lists every person it sees; each gets a registry id
   only if face, hair, age and build fit, else a stranger id `N1`, `N2`, ... which never becomes a
   cast entry. The log records the strangers per shot. Prompt version 2; v1 logs are not resumed.

### Result on shots 269-425

"Before" is v7's cast (v3's cast pass). "After" is the trial: a fresh stage 3, then `cast` on the
window. Labels: 0052's `cast_labels.json`, plus my eye labels of every entry the trial added or
removed that those labels do not cover ([trial_extra_labels.json](trial_extra_labels.json), 4
keyframes per shot; 3 entries could not be told and are left out).

| | Before | After |
|---|---:|---:|
| Wrong entries, 0052 labels (38) | 38 | **5** |
| Wrong entries, extra labels (11) | 7 | 4 |
| Right/possible entries kept, 0052 labels (11) | 11 | 10 |
| Right/possible entries kept, extra labels (43) | 14 | 30 |
| Uncle Owen's 36 shots cast as Uncle Owen | 0 | **24** |
| ...still with a wrong stand-in | 36 | 5 |
| Cast entries in the window | 283 | 261 |

Scored by [score_cast_trial.py](score_cast_trial.py) -> [trial_score.json](trial_score.json).

- **Of the 5 labelled wrong left, 3 are refusals** (379, 381, 393: Gemini refused the frames, so the
  shot keeps stage 3's text cast, which names Obi-Wan). Two are real misses (311, 314: Owen in a wide
  shot with Jawas, still called Obi-Wan).
- **New wrong entries:** Han on 292, R2-D2 on 313, Luke on 368, Dodonna on 397 (a close-up of Owen,
  one shot after three close-ups the same batch called Owen).
- **Lost:** "Chief Jawa" on 10 shots of ordinary Jawas, now strangers. The registry has one Jawa
  entry describing one Jawa, and the model now refuses to stretch it to a crowd. Jawas are a design
  (text only), so the prompt still gets them only if the shot text says so. C-3PO lost on 277 and
  408, Luke on 292, Beru on 395.
- **Owen not cast on 12 of his 36 shots:** 3 refusals; 3 cast as someone wrong (Obi-Wan on 311 and
  314, Dodonna on 397); on the other 6 (289, 303, 305, 377, 424, 425) the model saw him but answered
  "none of these", so the shot has only the others in it, or nobody.
- The model used the stranger answer on 21 of 148 answered shots.

The defect report on v7 with this window's cast spliced in (`defect_report.py --fixed-ok`, new flag:
counts a labelled wrong entry the run no longer has as fixed instead of stopping; default unchanged,
v7 still gives 228): wrong entries 228 -> 195, wrong shots 201 -> 169, shots with a wrong block in
the prompt 137 -> 110, drawn first frames with a wrong sheet 86 -> 70, Owen's shots drawn as someone
else 36 -> 5 ([report_trial.json](report_trial.json)). All 33 fixed entries are in this 157-shot
window; the other 195 are outside it and untouched.

### Two caveats

- **Stage 3 is not deterministic.** In this run the TMDB-seeded model found Uncle Owen by itself
  (shots 280-288; a good description: weathered, greying brown hair, no beard), so the new dialogue
  rule added only Gold Five here. Run on v3's own stage-3 roster (no Owen), the rule adds Uncle Owen
  (302, 303, 309, 616, 617), Gold Leader and Gold Five at $0 (no model call). That guarantee is the
  point of fix 1: Owen no longer depends on the model's mood. But when the rule is what adds him, his
  description comes from weak shot text (those shots' subjects mostly describe Luke and C-3PO), so
  it will be vaguer than this run's, or may describe someone else (likely the young man in most of
  those shots), which could make `cast` confuse the two. That path was not run with a real model.
  Read his description before paying for `cast`. The same run also dropped General Willard from the
  roster.
- **One run, both fixes together.** The budget allowed one cast pass, so how much each fix gives is
  not separated. 3 of the 9 remaining wrong entries are refusals, which neither fix touches.

### Recommendation: re-encode from stage 3 (needs Will's yes, about $8-9)

Yes. On the stretch with the worst defect, wrong entries fell from 45 to 9 (by both label sets) and
right ones kept rose from 25 to 40, at a cost of the Chief Jawa entries. The v3 pass ran $8.31 for
stage 3 to voice casting (cast alone $6.92); the new prompt's answers are slightly longer.

On the Mac (keyframes are only there), standard tier, not under `op run` (memory: Vertex ADC):

```bash
R=docs/research/0050-sw4-automated-name-free-encode/run_encode.py
ENC=$HOME/lossy-encode/sw4_v10      # new dir: never the v7 run dir
mkdir -p $ENC && rsync budgie:lossy-runs/star_wars_iv_v7/{shots.json,voice_embeddings.npz,voice_traits.json} $ENC/
cp output/star_wars_iv_v2/manifest.json $ENC/ && ln -s $PWD/output/star_wars_iv_v2/keyframes $ENC/keyframes
L=$ENC/ledger.jsonl
TMDB_API_KEY=$(op read op://proj-lossy/TMDB_API_KEY/credential) \
uv run python $R --ledger $L --cap 10 encode.py stage3 $ENC --tmdb-id 11
python3 -c 'import json,sys; [print(c["shots"][:10], c["description"]) for c in json.load(open(sys.argv[1]))["characters"] if c["name"]=="uncle_owen"]' $ENC/characters.json
```

Stop here. Go on only if that printed Owen and the description is of an older man: the next step is
the paid one.

*Research [0055](../0055-encode-changes-pre-reencode-review/README.md) (20 Dec): the chain is
projected at ~$9.4-9.6 on this ledger, so `--cap 10` may stop it near the end (all steps but
stage 4 resume); Will to choose $12 or accept that. Re-running stage 3 here is now safe: it
removes a stale `characters.pre_cast.json` and `cast` will not resume a log from another registry.*

```bash
uv run python $R --ledger $L --cap 10 encode.py cast $ENC --workers 6
uv run python $R --ledger $L --cap 10 encode.py identity $ENC --workers 6
uv run python $R --ledger $L --cap 10 encode.py costumes $ENC --workers 6   # before stage4, which reads costumes.json (moved 23 Dec)
uv run python $R --ledger $L --cap 10 encode.py stage4 $ENC --candidate-pad 2
uv run python $R --ledger $L --cap 10 encode.py voices $ENC --video media/star_wars_iv.mp4 --candidate-pad 2 --no-ask --seeded   # v7's rule, $0
uv run python $R --ledger $L --cap 10 encode.py style $ENC
uv run python $R --ledger $L --cap 10 voice_casting.py $ENC
uv run python docs/research/0052-sw4-v7-pre-render-defects/defect_report.py $ENC --fixed-ok --out /tmp/v10_report.json
```

Then rsync `$ENC` to `budgie:lossy-runs/star_wars_iv_v10` and point the launch at it. The new
speakers must be re-scored (research 0050's `speaker_errors.py`): Owen now exists to be picked, so
they will move. Worth a $0 follow-up first: give the cast prompt a rule that a crowd of one design
(Jawas) is the matching design entry, so Chief Jawa is not lost film-wide.

Run files (cast_pass.json, the trial's characters.json, the contact sheets) are in the job's
`evidence/` dir, outside git.

## Addendum (task 0027, 20 Dec 2026): identity fixes folded into the step

[Task 0027](../../tasks/0027-identity-step-0052-fixes/task.md). Spend **$0**: no model call, no
re-encode, nothing written to budgie (run files only read). The next re-encode from stage 3 (the
command above) picks these up with no extra flag. General rules only (ADR 0011).

### What the `identity` step now does

1. **Frames from trusted shots** (`identity_shots`). Diagnosis: all 8 shots shown for Dodonna
   were shots stage 3's text read gives to someone else (Obi-Wan x4, Luke x2, **Tarkin x2**); the
   pool rule skipped his 5 shots both reads agree on because 5 < 8. So his block was Tarkin's look.
   Now shots fill tier by tier: every agreed shot, then shots stage 3 gives to nobody, and a
   *contested* shot (stage 3 names someone else there and not him) only if the character has no
   other shot.
2. **Prompt** (`IDENTITY_DESCRIPTION_SPEC`, also stage 3's): no headgear (helmet, cap, hat, hood,
   headset, visor), no expression, gaze or mood, no talk about the frames ("is seen", "is
   captured", "often in profile", "consistent with") for a human. The intensifier ban is said to be
   for humans: a creature's "sharp teeth" or "hunched" posture is literal.
3. **Cleaner** (`clean_person_block`), on every person block before it is written: drops each
   clause holding a fixed expression/gaze, clothing or headgear, or frames talk, and the caricature
   intensifiers; a sentence whose main clause breaks a rule goes ("He has <expression> with <a firm
   mouth>" keeps the mouth). `identity_pass.json` keeps the model's own answer.
4. **Twin check** (`twin_blocks`): two person blocks sharing a sentence or >= 8 four-word runs are
   written to `identity_pass.json` `twins` and warned. No re-ask (that would cost calls; the cause,
   wrong frames, is fix 1).

### Offline result on v7 ([identity_fix_offline.py](identity_fix_offline.py) -> [identity_fix_offline.json](identity_fix_offline.json))

Blocks: v7's own blocks through the cleaner, measured with `defect_report.identity_section`.

| Defect (0052 table) | Before | After cleaner | Prevented by |
|---|---:|---:|---|
| Fixed "expression" in person blocks | 12 blocks, 950 shots | 0 | prompt + cleaner |
| Block describes the frames | 3 blocks, 182 shots | 0 | prompt + cleaner |
| Helmet or cap in a person block | 2 blocks, 47 shots | 0 | prompt + cleaner |
| Banned words in a person block | 0 | 0 | cleaner (designs exempt, see below) |
| Dodonna's block is Tarkin's look (shared sentence) | 89 shots | not measurable at $0 | frame choice; twin warning |
| Motti and Red Two share a sentence | 142 shots | not measurable at $0 | frame choice (partly); twin warning |

Frames: shots v3's identity pass showed vs what `identity_shots` now picks from the same cast
lists, counting contested shots: Dodonna 8/8 -> 0/7, Red Six 7/8 -> 0/8, Red Three 8/8 -> 0/8,
Red Four 5/5 -> 0/8, Red Leader 2/7 -> 0/8, Willard 1/4 -> 0/8; Tarkin, Luke, Han, Beru, Obi-Wan,
Red Two unchanged at 0. Dodonna's frames are now his 5 agreed rebel-briefing shots (1592-1608)
plus two no one else claims.

### Decided not a defect

- **"sharp" on Chewbacca, "hunched" on the Jawa.** The ban exists because those words turn a
  *person* into a cartoon (research 0028). On a creature they describe what is there ("sharp
  teeth"). The spec now says so; `defect_report.py` gained `banned_words_in_person_blocks`, the
  measure that matters (0 before and after).

### Still open

- **Motti**: the cast pass puts him on 7 shots, all contested (stage 3 reads them as Leia, Luke,
  Obi-Wan) and none agreed, so he falls back to them unchanged. The re-encode's cast (task 0026,
  "none of these") is what moves this; the twin warning shows whether it did.
- Red Three and Red Four now draw 4 of their 8 shots from the same multi-pilot briefing shots (the
  cast pass lists both). Watch the twin warning for that pair.
- The prompt wording was not tested against a model ($0); the cleaner is what guarantees the
  three cleared rows.

### How to measure after the re-encode

`defect_report.py $ENC --fixed-ok --out /tmp/v10_report.json` (the command above), then in
`identity_blocks`: `fixed_expression_in_a_person_block`, `describes_the_frames_not_the_person`,
`clothing_or_headgear_in_a_person_block` and `banned_words_in_person_blocks` should all be empty;
`shared_sentences` and `near_twin_blocks_(shared_4_word_runs)` should no longer pair Dodonna with
Tarkin or Motti with Red Two. Also read `identity_pass.json` `twins` and the step's WARNING lines.

## Addendum (22 Dec 2026): sw4_v10 re-encode on Flex tier ($3.83 of $5.00 cap)

Steady task `96927b5e`. Ran on `MacBook-Pro` in `$HOME/lossy-encode/sw4_v10` (resumed from
`stage4` after an earlier session completed `stage3`, `cast`, `identity` and `costumes`, and was
interrupted at 25/29 batches of `stage4`). Every step passed `--tier flex --cap 5` to
`run_encode.py`, which books Flex at half of standard price (`$0.125/$0.75` per M text tokens,
`$0.25` per M audio tokens; verified against the ledger to `<$0.000001` per token-bearing row)
`[Direct]`. No RunPod or fal call, no render, no write to budgie, no change to job `08db840b`,
no hand edit to any encode file (ADR 0011).

**Answer:** all steps finished under the $5.00 cap (`$3.8259` ledger total, `$2.3033` at returned
token counts only), and every task 0027 identity check cleared. **Do not render v10 without
reviewing three new cast/identity findings first:** `uncle_owen` absorbed 67 shots after shot 617
(and 13 of his 31 spoken lines are after 2,500 s), `red_leader` got Darth Vader's armor description
(`is_design=True`), and `gold_five` has 0 cast shots (`identity_basis=no_frames`), failing
`check_ready.py`.

### Spend (`$HOME/lossy-encode/sw4_v10/ledger.jsonl`)

| Step | Calls | Token calls | Blocked | Ledger USD | Token-only USD | Blocked est. USD | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `stage3` | 10 | 10 | 0 | $0.0253 | $0.0253 | $0.0000 | 93,839 | 18,050 |
| `cast` | 626 | 307 | 319 | $3.4090 | $1.9344 | $1.4746 | 12,733,953 | 456,869 |
| `identity` | 40 | 40 | 0 | $0.0760 | $0.0760 | $0.0000 | 577,958 | 5,034 |
| `costumes` | 173 | 125 | 48 | $0.1987 | $0.1507 | $0.0480 | 1,044,959 | 26,746 |
| `stage4` (25 prior + 29 full) | 54 | 54 | 0 | $0.1138 | $0.1138 | $0.0000 | 387,668 | 87,134 |
| `voices --no-ask --seeded` | 0 | 0 | 0 | $0.0000 | $0.0000 | $0.0000 | 0 | 0 |
| `style` | 1 | 1 | 0 | $0.0022 | $0.0022 | $0.0000 | 17,254 | 53 |
| `voice_casting.py` | 2 | 2 | 0 | $0.0009 | $0.0009 | $0.0000 | 2,206 | 872 |
| **Total** | **906** | **539** | **367** | **$3.8259** | **$2.3033** | **$1.5227** | **14,857,837** | **594,758** |

All counts `[Direct]` from `ledger.jsonl`. Audio tokens were `0` on every call; errors were `0`.
The 25 interrupted `stage4` calls cost `$0.0538`; the completed 29-batch `stage4` run cost
`$0.0600`. `cast_pass.json` itself records `8,709,101` input / `141,377` output tokens (`$1.1947`
at Flex); `ledger.jsonl`'s higher `cast` token-only sum (`$1.9344`) includes thought tokens and
retries not kept in `cast_pass.json` `[Inferred]`. Individual ledger rows round to 6 decimals, so
`token_only + blocked_est` differs from `ledger_total` by `$0.000014`.

### Defect report: v7 vs trial (spliced) vs v10

Scored by `defect_report.py --fixed-ok` on `sw4_v10` against 0052's `cast_labels.json`
`[Direct]`:

| Metric | v7 | Trial (269-425 spliced) | v10 |
|---|---:|---:|---:|
| Wrong entries (`cast_labels.json`, of 228) | 228 | 195 | **7** (221 no longer cast) |
| Wrong shots | 201 | 169 | 7 |
| Shots with a wrong block in the prompt | 137 | 110 | 5 |
| Drawn first frames using a wrong sheet | 86 | 70 | 5 |
| Possible entries kept (`cast_labels.json`, of 157) | 157 | n/a | **42** |
| Uncle Owen's 36 shots cast as `uncle_owen` | 0 | 24 | **32** |
| Uncle Owen's 36 shots with a wrong stand-in | 36 | 5 | 4 (all Obi-Wan) |
| Refused cast shots | 73 | n/a | 73 (20 no cast, 36 keyframed, 3 labelled wrong) |
| No-cast shots (mentioning a person/droid) | 306 (78) | 310 (81) | 459 (225) |
| Keyframe / design / no-cast routes | 703 / 1061 / 306 | 702 / 1058 / 310 | 623 / 988 / 459 |
| Costumes: person-shot pairs missing a line | 21 / 1366 | 43 / 1360 | 27 / 1252 (14 are `uncle_owen`) |
| Video clip prompts >300 words (median / max) | 619 (249 / 389) | 613 (248 / 389) | 331 (228 / 372) |
| Name strip: orphan `'s` / lost ordinary word | 60 / 93 | 60 / 93 | **0 / 0** (81 shots changed) |
| Lines using the fallback voice | 1298 / 1298 | 1298 / 1298 | **0 / 1413** |
| Two-speaker subtitles left | 115 | 115 | **0** |

The headline `228 -> 7` drop is flattering for two reasons `[Direct]`:

- **Two characters dropped from stage 3's roster:** `general_dodonna` (58 wrong, 13 possible in
  0052) and `general_willard` (41 wrong, 5 possible) are absent from v10, removing 99 wrong entries
  and 18 possible entries by omission.
- **Most minor characters shrank heavily:** `possible` kept fell to `42/157`: Tarkin `38/42`
  (wrong `1/41`), Red Three `2/26` (wrong `0/2`), Aunt Beru `2/11` (wrong `0/0`), Red Four `0/23`
  (wrong `2/29`), Red Six `0/16` (wrong `0/14`), Red Leader `0/21` (wrong `0/1`). The remaining 7
  wrong entries are `obi_wan_ben_kenobi` (`400, 402, 424, 425`), `red_four` (`581, 588`) and
  `grand_moff_tarkin` (`1951`); none of those 7 was a refused cast request.

Window 269-425 (`cast_labels.json` plus `trial_extra_labels.json`) `[Direct]`:

| Metric (shots 269-425) | v7 | Trial | v10 |
|---|---:|---:|---:|
| Wrong entries, 0052 labels (of 38) | 38 | 5 | **4** |
| Possible entries kept, 0052 labels (of 11) | 11 | 10 | 2 |
| Wrong entries, extra labels (of 11) | 7 | 4 | **0** |
| Possible entries kept, extra labels (of 43) | 14 | 30 | **37** |
| Uncle Owen cast / wrong stand-in (of 36) | 0 / 36 | 24 / 5 | **32 / 4** |
| `chief_jawa` cast shots in window | 26 | 16 | **26** |
| Total cast entries in window | 283 | 261 | 261 |

**Chief Jawa was not lost in v10** `[Direct]`: `26` shots in 269-425 (matching v7, vs `16` in the
trial) and `82` film-wide (stage 3: `53`).

### Uncle Owen and new defects found

- **Uncle Owen passed the stage-3 gate and absorbed later scenes** `[Direct]`: pre-cast
  description starts `"A real man, 50 years old, with a medium build and sun-weathered, tanned skin."`
  (20 stage-3 shots); post-identity starts `"A real man, 60 years old, ..."`. On his 36 labelled
  shots he is cast on `32` and missed on `4` (`400, 402, 424, 425`, all Obi-Wan). Three of the 36
  (`379, 381, 393`) were refused in `cast_pass.json` and fell back to stage 3, which kept Owen.
  **Outside those 36 shots he has `74` more entries** (`106` total: `34` in 269-425, `5` in
  426-617, `67` after shot 617), overlapping v7's wrong shots for Dodonna (21), Obi-Wan (19),
  Willard (6), Red Six (5), Han (3) and Red Four (2). In `speakers.json`, `13` of his `31` lines
  are after `2,500 s` (shots `693-1505`). Because 0052 never labelled Owen as wrong, `defect_report.py`
  does not count those 67+ late shots as errors `[Supported]`.
- **`red_leader` got Darth Vader's description** `[Direct]`: `cast` placed `red_leader` only on
  shots `[580, 581, 588]` (Death Star conference room); `identity` saw `[581, 581, 588, 588]` and
  described polished black armor and an angular black helmet, marking `is_design=True` (silenced,
  0 dialog lines, `"angular"` flagged in `banned_words` though exempt from
  `banned_words_in_person_blocks`).
- **`gold_five` has no frames and fails `check_ready.py`** `[Direct]`: `cast` gave `gold_five` 0
  shots, `identity_pass.json` recorded `status="no_frames"`, `refused=True`, and
  `check_ready.py --before-speech --no-fetch` returned `FAIL registry is encode-made ... hand-set or unflagged: ['gold_five']`.
- **Task 0027 identity checks all cleared** `[Direct]`: `shared_sentences` `0`,
  `fixed_expression_in_a_person_block` `0`, `describes_the_frames_not_the_person` `0`,
  `clothing_or_headgear_in_a_person_block` `0`, `banned_words_in_person_blocks` `0`.
  `chewbacca` still carries `"sharp"` (145 shots, literal teeth, exempt). `identity_pass.json`
  `twins` flagged 4 pairs (none pairing Dodonna/Tarkin or Motti/Red Two): `general_motti` /
  `gold_leader` (12 shared runs, 8 shots), `red_two` / `gold_leader` (10, 5),
  `obi_wan_ben_kenobi` / `uncle_owen` (8, 289) and `general_motti` / `red_four` (8, 8).
- **Voice casting and fingerprint** `[Direct]`: fingerprint is `fa5351e7cfe9` (matches research
  0055). `stage4` attributed all `1,413` lines (`0` batch failures); `voices --no-ask --seeded`
  changed `447` lines from the text pick (`192` certain lines, `7` named voices, `231` with no voice
  read). `voice_map.json` has `0` sex mismatches and `0` fallback-voice lines; 4 voices are shared
  across the 15 male speakers (`Eric`: stormtrooper/red_four; `Brian`: red_two/red_six; `George`:
  obi_wan_ben_kenobi/gold_leader; `Daniel`: c_3po/grand_moff_tarkin). `uncle_owen` uses `Bill`.

### What is left before the render

1. **Decide whether to accept or fix v10's cast/identity issues** (`uncle_owen`'s 67 shots after
   shot 617, `red_leader`'s Vader description, `gold_five`'s `no_frames` failing `check_ready.py`,
   dropped `general_dodonna`/`general_willard`, and the `459` no-cast shots, `225` of whose text
   mentions a person or droid).
2. **Re-score speakers film-wide with `tools/speaker_score.py`** (research 0059). Note: 0050's
   `speaker_errors.py` compares raw dialog indices against unsplit v2 (`1,298` vs `1,413` lines;
   `0/25` exact text matches on lines `797-821`), so it cannot score split dialog.
3. **Sync `$HOME/lossy-encode/sw4_v10` to `budgie:lossy-runs/star_wars_iv_v10`** (fresh run dir,
   never v7's), update the launch command, and run `check_ready.py` from a clean `origin/main`
   checkout with `LOSSY_FACE_MODELS` present and keys injected.
4. **Generate speech** (`0/1413` done; `check_ready.py` estimates `~$2.66` fal ElevenLabs for
   53,171 chars) and check for content-filter refusals before launching video.

### What we don't know

- How many of `uncle_owen`'s `74` entries outside the 36 labelled shots are visually wrong (we did
  not open film frames; `67` are after shot 617 and `13` of his `31` spoken lines are after
  `2,500 s`, strongly indicating most are wrong `[Inferred]`).
- Film-wide speaker accuracy on v10 (local transcript pages for `tools/speaker_score.py` were not
  fetched here, and `speaker_errors.py` does not align split dialog).
- Exact billing on Google's invoice for the `367` blocked calls (`$1.5227` is the ledger's
  input-only upper-bound estimate, not returned usage).
- Why `cast` had `319` blocked calls on Flex when `cast_pass.json` lists `90` batches and `73`
  refused shots (likely recursive splitting of blocked batches `[Inferred]`, not traced in this
  run).
