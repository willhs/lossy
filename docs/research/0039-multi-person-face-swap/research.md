---
id: 0039-multi-person-face-swap
type: note
purpose: "Does extending the per-shot face swap to shots naming two or three people tighten faces across the 0035 window without swapping the wrong face? Pre-registered pass/fail ($0, Mac CPU)."
scope: ["research", "character-continuity", "star-wars"]
non_goals: ["paid runs", "publishing swapped footage"]
tags: ["research", "star-wars", "face-swap", "character-continuity"]
related:
  - "research/0038-cheap-continuity-experiments-and-bet-date/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
---

# Face swap on shots naming two or three people (1 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `3312d396`, research 0038 experiment 2. Window: shots 1284-1321, 0035's base arm,
stitched. Spend cap **$0**: Mac CPU only, nothing published, no swapped footage in git.

## Pre-registration (committed before any swap was run or any video was scored)

### Premise check (shot map and code; nothing swapped yet)

- `tools/face_swap.py` `one_person_shots` considers 15 shots, 6 of them mixed (1291, 1294, 1295,
  1306, 1308, 1314). Nine shots name two or three people and are never considered: 1288, 1302,
  1304, 1305, 1313, 1315, 1318, 1319, 1320. As the task says. **[Observed]**
- The swap weights (SCRFD, ArcFace, HyperSwap, BiSeNet) are not part of the saved inputs. The
  engine downloads them from Hugging Face at pinned hashes on first use (free, no key). **[Observed]**

### The measure: a wider label set

[`labels.json`](labels.json), labelled by eye on the unswapped base from numbered face boxes
([`wide_set.py`](wide_set.py) `find`: 24 person-holding shots, first / middle / last frame, YuNet
faces at least 40 px tall).

- 0034's rule: the character's own human face; never a helmet, droid or Wookiee; not another
  named person; two that fit equally, the larger; under 60 px or turned away, nothing.
- "Named character" means one the shot map names for that shot. Unnamed bystanders (the man
  beside Leia in 1297 and 1321, the second dark-haired man in 1285 and 1287) are not counted.
- Judgement calls: in 1315 and 1320 the shot's text shows a man and a woman, so the second figure
  is labelled **Leia** (the woman drawn without her sheet), including 1315's, who looks androgynous
  with short dark hair. Armoured figures with a bare head count (1304 Luke, 1306/last Han; 0035
  left 1306/last out). The helmet-capped trooper in 1308/first does not.
- Four of 0034's "first" sampling times land one frame before the stitched cut (1308, 1313, 1315,
  1321), so they would show the previous shot. Those four are taken from the shot's first frame.
  This also differs from 0035, whose numbers are therefore not comparable with these.
- Scored with 0034's `score_window.py score`, unchanged. The headline is **pooled across-shot
  similarity** as 0035 defines it: each shot's labelled frames averaged into one face per
  character, mean pairwise cosine across shots, weighted over characters by number of shots.
- Base and swapped are scored on the same (shot, position, character) keys. A face not found
  again in the swapped video (box IoU >= 0.5) is dropped from both, and reported.

### The swap rule

Per shot, over the characters the shot map names (one to three; design characters not counted):

1. Follow each face through every frame (0035's `full_tracks`; a face missing from any frame is
   not followed).
2. Each followed face belongs to the character whose sheet it is most like (ArcFace, median over
   the shot).
3. A character takes at most one face: the one most like them. A face that loses gets nobody; it
   is not offered a second choice. Two followed faces that ever land on the same detection count
   as one, and only the stronger is kept.
4. It is swapped on every frame if it reaches **0.10** against that character's sheet on any
   frame (the existing line), else on none.

With one named character this is exactly the rule 0035 shipped.

### Pass (all lines; otherwise FAIL)

1. Pooled across-shot over the wider set rises **>= +0.08** against no swap.
2. **0 switches** inside any shot: `swap_flicker.py --window 38 --thresh 5` on all 24 person
   shots, and the same test inside each swapped face's own box (the whole-frame measure cannot see
   one of two faces switching off).
3. **0 swaps onto the wrong person, a helmet, a droid or Chewbacca.** Audit: every swapped face of
   every shot, cropped on its first frame, every 6th frame and its last, unswapped | swapped,
   labelled with the assigned character. Wrong: the face under the swap is not that character by
   the labelling rule above (an unnamed bystander counts as wrong; Han on the woman of 1315 or
   1320 counts as wrong).
4. **<= 2 of 8** picked crops look wrong (0035 rule 3: a skin-tone or lighting seam, a face too
   large or small or at the wrong angle for the head, or features that read as a mask). The 8 are
   faces swapped in the two- and three-person shots whose hair or head differs most from the
   sheet, picked from the unswapped column before the swapped one is looked at; if fewer than 8
   exist, the rest come from other shots.

Also reported, not part of pass: shots swapped out of 38; Mac time for the window and scaled to
the film; the same score against the shipped one-person swap; a check that every one-person shot
comes out byte-identical to the shipped tool's.
