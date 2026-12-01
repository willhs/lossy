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

## State on 1 Dec 2026: paid arm NOT run, no verdict yet

**$0 spent. No pod, fal or Gemini call.** The job had no secrets: `RUNPOD_API_KEY` did not load,
and `op-scope` refused (`manual desktop authentication is forbidden inside Manager jobs`).
Whether the costume line works is unknown.

Done for free:

- The flag: `decode.py --costume-file costumes.json` (off by default; `tests/test_costumes.py`).
- With the file, exactly 24 window prompts change: the 14 keyframe shots and the 10 mixed shots
  ([`changed_prompts.py`](changed_prompts.py)). Without it, prompts for all 2070 shots are
  identical to `main`'s.
- The fork of base: 32 clips and 14 keyframes removed, 14 clips kept, all four sheets cache hits.
- On the copied base, `score_window.py` finds the same face candidates as 0035 and
  `summarise.py` gives 0.445 / 0.292 / 0.391 with 0035's labels.

### Remaining

1. Render (paid, about $0.45, capped at $1.00), from the repo root, in a job with secrets or from
   a terminal:
   `op-scope lossy -- env WS=<job workspace> bash docs/research/0041-costume-lock-on-the-0035-window/window_costume.sh`
2. Count costumes blind: `costume_sheet.py <prefix> <WS>/runs/base <WS>/runs/costume`.
3. `score_window.py candidates` on the new video with `--keyframes`, label the crops by eye,
   `score`, then `summarise.py` with base first.
4. `anchor_eye_check.py` on the 14 keyframe shots, base against costume.
5. Verdict against the pre-registered pass rule; report spend, final balance and the pod journal.
