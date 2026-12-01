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
