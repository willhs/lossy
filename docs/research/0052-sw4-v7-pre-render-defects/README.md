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
