---
id: 0041-costume-lock-on-the-0035-window
type: note
purpose: "Does one costume line per character per scene, added to the keyframe and video prompts, keep clothes the same across shots on the 0035 window (SW4 1284-1321)? Pre-registration and result."
scope: ["research", "character-continuity", "star-wars", "keyframe", "wardrobe"]
tags: ["research", "star-wars", "ltx-2.5", "keyframe", "wardrobe", "go-no-go"]
related:
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
---

# Costume lock on the 0035 window (research 0038, experiment 1)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

## Pre-registration (committed before any base frame was counted or anything rendered)

### The one change

One costume line per character for this scene ([`costumes.json`](costumes.json), written from the
shots' own text, shots 1284-1321 only) is appended to that character's identity block, in both the
keyframe prompt and the video prompt. A character gets the line only where it already gets a block
(the two-person cap). `characters.json` is not edited, so sheets do not change.

Where the shots' text disagrees, the line takes the commonest wording: Han's shirt is "tan",
"white" or "light-colored" (line: light tan); Luke's top is "white robe", "white tunic" or
"light-colored tunic" (line: white tunic).

**The shot map is not fixed.** In 1315 and 1320 the text shows a man and a woman, but the map names
Luke, Han and Leia, and the cap gives blocks and sheets to Luke and Han. So the woman gets no
sheet, no block and no costume line there, and Han's line goes into a shot whose text has no Han.
Fixing the map would be a second change, so this test does not.

### Labelling rule

- **Frame:** the middle frame of each of the 14 keyframe shots (1285, 1286, 1287, 1290, 1292,
  1296, 1297, 1305, 1307, 1315, 1318, 1319, 1320, 1321), taken from the stitched 1280x704 video at
  `faces.shot_times(...)["middle"]`, as 0034's scorer takes it.
- **Who is judged:** every person the shot map names for the shot whose clothed upper body is
  visible in the frame. Who is who: the blond young man is Luke, the dark-haired man is Han, the
  white-bearded old man is Obi-Wan, the woman is Leia. A named person not visible is skipped.
  People the map does not name for that shot, troopers, droids and Chewbacca are skipped.
- **Only upper-body clothes are judged** (most shots are medium close-ups):
  - Luke: a white, cream or pale top. Fails: mid or dark grey, blue or brown, or a vest or jacket
    over it.
  - Han: a black or very dark vest AND a light shirt (white, cream, tan, pale yellow) under it.
    Fails: no vest, or a dark shirt.
  - Obi-Wan: a brown robe as the outer garment.
  - Leia: a white or off-white garment covering shoulders and arms.
- "White" is judged against the scene's blue-grey light: it must read as a pale garment, not as a
  grey one.
- **A shot counts** only if at least one named person is judged and every judged person passes.

### Pass rule (all lines)

1. The costume-lock arm counts **>= 12 of 14** shots, **and >= base's count + 4**.
2. K-mid, M and pooled across-shot each fall by **no more than 0.03** against base (0.445 / 0.292 /
   0.391), with 0034's `score_window.py` and labelling rule and 0035's `summarise.py`, unchanged.
3. **<= 2 of 14** keyframe shots damaged by eye (0035's rule: visibly frozen or static where base
   moves, snaps or pops near its end, or doubles or merges a person), using
   `anchor_eye_check.py` unchanged.

Otherwise FAIL.

**Stop rule:** if base already counts 11 or more, line 1 cannot be met: stop and spend nothing.

**Blinding:** base is counted first, unblinded, because the stop rule needs it. After the render,
the arm is counted from a sheet that mixes base and costume-lock middle frames in shuffled order
with the arm hidden. That blind count decides line 1; base's committed count is the "+4" baseline,
and any change in base's count on relabelling is reported. One reader.

**Spend caps:** $1.00 RunPod (`tools/capped_run.py`, one baseline for the whole task), $0 fal,
at most $0.25 Gemini. End with 0 pods and an empty ownership journal. Base is not re-rendered.

## Base count (free, after the rules above were committed): 7 of 14

| Shot | Named | What base shows | Counts |
|---|---|---|---|
| 1285 | Han | black vest over a black tee | no |
| 1286 | Leia | white gown | yes |
| 1287 | Han | black vest over a tan shirt | yes |
| 1290 | Obi-Wan | brown robe | yes |
| 1292 | Obi-Wan | black top, no robe | no |
| 1296 | Obi-Wan | brown robe | yes |
| 1297 | Leia | white gown (dim) | yes |
| 1305 | Luke, Leia | Luke in a grey polo | no |
| 1307 | Han | tan shirt, no vest | no |
| 1315 | Luke, Han, Leia | second runner has short dark hair, read as Han: white wrap top, no vest | no (borderline) |
| 1318 | Luke, Leia | Luke in a dark grey jumper | no |
| 1319 | Luke, Leia | white top and white gown | yes |
| 1320 | Luke, Han, Leia | Luke in a grey tee | no |
| 1321 | Leia | white gown | yes |

1315 is the one judgement call: read as Leia it would pass and base would be 8. The count stays 7.
Either way base is under 11, so the stop rule does not fire. The arm needs **>= 12**. One reader.
Sheets: `costume_sheet.py` ([source](costume_sheet.py)); the images stay out of git.

## Result (1 Dec 2026): NOT PASSED (inconclusive). Closed without more spend

**The render stopped at the spend line with 3 of its 24 shots missing (1319, 1320, 1321).** On
what rendered, the costume line clearly changes the clothes, but the pass rule still turns on the
missing clips. Will chose to accept this as inconclusive rather than spend past the $1.00 cap, so
no pass is claimed and `--costume-file` stays off by default.

For [0038](../0038-cheap-continuity-experiments-and-bet-date/research.md)'s 6 Dec checkpoint,
experiment 1 counts as not passed (experiment 2, [0039](../0039-multi-person-face-swap/research.md),
passed).

| Pass line | Needs | Measured | State |
|---|---|---|---|
| 1. Shots in costume | >= 12 of 14, and >= 11 | **10 of 11** rendered (base 7 of 14) | open: needs 2 of the 3 missing |
| 2. K-mid (0.445) | fall <= 0.03 | 0.437 (-0.009), 8 shots of 9 | open (needs 1321) |
| 2. M (0.292) | fall <= 0.03 | 0.281 (-0.010) | open (needs 1321) |
| 2. Pooled (0.391) | fall <= 0.03 | **0.358 (-0.033)** | open, over the limit so far |
| 3. Damaged by eye | <= 2 of 14 | 0 of 11 | open, on course |

### Costumes

Blind count from the shuffled sheet (labels in [`costume_labels.json`](costume_labels.json), key in
[`blind_key.json`](blind_key.json)). Base relabelled blind gave the same 7 shots as the committed
count. The one failure is 1315: Han has the black vest but no shirt under it. The reader had
already seen base's frames, so the blinding is weak for base.

**Not the registered measure:** all 14 keyframes were drawn, and on the 11 rendered shots each
keyframe's verdict matched its middle frame's. The three missing shots' keyframes are all in
costume, which would make 13 of 14.

**What the rule misses:** in the 1320 keyframe the shot's woman became a second man (Han), where
base drew a woman; in 1315 the second runner is now clearly Han, though the text says a woman.
This is the unfixed shot map (above), and the costume line makes it more obvious. The rule counts
both as clothes on the person drawn. Han also gets white trousers, because the shots' text says so.

### Faces

0034's scorer and 0035's summary, unchanged; labels in [`face_labels.json`](face_labels.json).
1319 and 1320 hold several people and are not scored, so only 1321 is missing from these numbers.

- Pooled needs 1321's two similarities to Leia's other shots to add to about 0.76. Base's own
  were 0.25 and 0.42 (0.68). A similar 1321 would leave pooled about 0.036 down: a fail.
  **[Projection, not measured]**
- With 1321 left out of both arms ([`like_for_like.py`](like_for_like.py)): K-mid -0.032, M -0.022,
  pooled -0.042.
- On only the frames where both arms have a labelled face ([`pooled_sensitivity.py`](pooled_sensitivity.py),
  not registered): K-mid -0.032, M -0.041, pooled **-0.102**. The registered numbers flatter the
  costume arm, partly because it has faces in mixed shots where base had only helmets.
- By shot, the loss is in Han: 1287 middle 0.58 -> 0.38, 1307 middle 0.63 -> 0.38. 1307 was
  redrawn wider, with a smaller face (232 px against 352). **[Inferred cause]**

So even if line 1 passes, line 2 is at real risk.

### Spend and pods

**$0.8165 of the $1.00 RunPod cap** (balance $25.445 -> $24.6285), $0 fal, $0 Gemini. 0 pods,
ownership journal empty. The balance is account-wide.

| Attempt | Spent | Outcome |
|---|---|---|
| 1 | $0 | stopped before renting: no ssh key under `op run` (the $0.047 seen then was another job's pod) |
| 2 | $0.181 | killed by my own 2 h background timeout, mostly used up waiting for other jobs; nothing kept |
| 3 | $0.635 | 21 shots; then the pod and the balance API dropped, `capped_run` assumed $3/h and stopped at the $0.70 line |

The $0.18 left under the cap does not safely cover a new pod (boot and downloads alone took
about 7 minutes at $0.69/h), so the three clips were not attempted.

### Before using the costume line again

1. **Fix the shot map for 1315 and 1320** (and wherever it names someone the text does not show),
   or the line will keep turning that person into someone else.
2. **Find out why Han's face scores fell** (1287, 1307) before treating clothes as free of cost.
3. A full run still needs a scene list, since the line is per scene (0038).

If the three clips are ever wanted: copy the job's run dir out first, then delete
`<WS>/evidence/costume/baseline.txt` and run `window_costume.sh` with `CAP=0.50` (about $0.15
expected) through `op run`.

### What was built

- The flag: `decode.py --costume-file costumes.json` (off by default; `tests/test_costumes.py`).
- With the file, exactly 24 window prompts change: the 14 keyframe shots and the 10 mixed shots
  ([`changed_prompts.py`](changed_prompts.py)). Without it, prompts for all 2070 shots are
  identical to `main`'s. The 10 mixed shots are not judged by the pass rule and were not reviewed.
- Base was not re-rendered or changed. On the copied base, the scorer finds the same face
  candidates as 0035 and gives 0.445 / 0.292 / 0.391.
