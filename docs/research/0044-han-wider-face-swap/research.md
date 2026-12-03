---
id: 0044-han-wider-face-swap
type: note
purpose: "Can the face swap be widened to Han's 8 unswapped shots in the 0043 window for $0, and does Han then read as one man? Pre-registration; Will's eye decides."
scope: ["research", "character-continuity", "star-wars", "face-swap"]
tags: ["research", "star-wars", "face-swap"]
related:
  - "research/0043-combined-window-costume-and-swap/research.md"
  - "research/0039-multi-person-face-swap/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
---

# Widen the face swap to Han's 8 unswapped shots (0043 window)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task ff93393c. **$0**: no RunPod, no fal, no Gemini; Mac CPU only. Nothing is posted, uploaded or
committed as footage.

## Pre-registration (committed before any swap is run)

### Why

Will watched the 0043 character reels and said Han "looks roughly similar, great costume, in each clip
but ranges from late twenties to 40s men who look similar". Han is named in 12 shots of the window;
the swap covered 4 (1285, 1287, 1307, 1315). The other 8 are the raw render, which is where the age
drift comes from.

### Premise check (done first; read-only)

[Observed] `costume_swap_window.mp4.json` (0043) agrees with the task: Han is swapped in exactly
1285, 1287, 1307 and 1315. The 8 left alone, and the report's reason for each:

| Shot | Names | Report says | Han median / max sim |
|---|---|---|---|
| 1288 | Han, Leia | no face on every frame | 0.066 / 0.268 |
| 1302 | Luke, Han, Leia | no face on every frame | 0.054 / 0.150 |
| 1304 | Luke, Han, Leia | no face on every frame | 0.042 / 0.184 |
| 1306 | Han | no face on every frame | 0.046 / 0.165 |
| 1308 | Han | no face on every frame | 0.055 / 0.232 |
| 1313 | Luke, Han | swapped (Luke only); Han's face not claimed | 0.173 / 0.209 |
| 1314 | Han | never reaches the similarity line (0.10) | -0.007 / 0.072 |
| 1320 | Luke, Han, Leia | swapped (Luke only); Han's face not claimed | 0.147 / 0.234 |

The report cannot tell the margin from "no track on every frame", so a read-only diagnostic
(`diag.py`, output in `diag_*.txt`) counted faces per frame and each face's likeness to the sheets, and
a contact sheet of first / middle / last frames was looked at by eye. [Observed]:

- **Five shots (1288, 1302, 1306, 1308, 1320) fail the "a face followed through every frame of the
  shot" rule**, not the likeness lines. Han is clearly on screen for part of each (a close-up that
  becomes a wide, a head that turns away, a face that shrinks under the 40 px floor, a head that
  ducks behind Luke) and has 0 detections on other frames.
- **1313 and 1314 fail on likeness.** In 1313 the one other face (right of frame) is Han by eye, but
  scores about 0 against Han's sheet (Luke's already swapped face takes the big one). In 1314 the
  left face (long dark hair) is Han and the right face is an ape-like creature; Han's left face
  scores 0.04 to 0.07 and the creature -0.04 to -0.11, so Han's face is the higher of the two but
  below the 0.10 line.
- **1304 has no clearly visible Han**: Luke's face, troopers, and Leia from behind. Nothing to swap
  is expected there.

So the cause is two-fold: the every-frame rule, and a raw-render Han who does not resemble the sheet.

### What is changed (and nothing else)

`tools/face_swap.py`, its defaults and every library file stay untouched. A research script
`swap_wide.py` in this folder imports the tool's functions and changes three things, **only for the
8 shots above** and **only for Han's face** (Luke's and Leia's faces in those shots are left as the
0043 window has them; the window's other shots are copied through unchanged from the 0043 costume
swap window):

1. **Partial tracks (arm P).** A face is followed for as long as it is found (box IoU >= 0.3, the
   tool's own rule), bridging gaps of up to 3 frames by interpolating its landmarks (3 is the
   tool's own cut-search width), and a followed run of at least 8 frames is a track. It is swapped on
   each frame it has. The tool's "every frame of the shot or none" becomes "every frame the face is
   there". Identity per track is the tool's rule, on that track's own frames: the named character it
   is most like (median), beating the runner-up by MIN_MARGIN 0.05 and reaching MIN_SIM 0.10 in some
   frame. Nothing else is relaxed in arm P.
2. **Loosened likeness lines (arm L)**, applied **only to shots arm P leaves without a Han swap**:
   MIN_MARGIN 0 and MIN_SIM off, so Han claims the face most like him among the tracks the shot's
   other named characters did not claim, the same one-face-per-character rule as the tool. These two
   knobs are the "lower confidence bar or margin" the task suggests; a shot that arm L swaps is
   labelled as such.
3. **Han only.** Other named characters take part in the decision (so Luke's face is not offered to
   Han) but only Han's cast is pasted.

Same engine, same weights, same `--crf 16` re-encode as 0043's swap; audio copied from 0043's window.

### What is made

In `~/projects/lossy/output/0044-han-wider-swap/` (new; nothing in `output/0043-combined-window/` is
touched):

- `window_wider_swap.mp4` (+ `.json` report), 0043's window with Han's wider swap
- `reel_han_wider.mp4`, in 0043's reel format: title card, then each of Han's 12 shots with base on
  the left, new on the right, shot number shown. The right side is the wider-swap window.
- `crops/`: every newly swapped face, unswapped | swapped, first / every 6th / last frame

### Numbers reported

1. Han shots swapped, **before and after, out of 12**, with the arm (P or L) that did each new one.
2. Frames swapped per new shot, and the median / max sim of the face claimed.
3. **Wrong swaps found by eye** from the crops (wrong person, helmet, droid, Chewbacca, a switch
   inside a shot) and every shot **undone** for it, by name. An undone shot is left raw in the final
   files and counts as not swapped.
4. `0039/audit.py switches` on the new window: toggles inside any swapped face.
5. Why any shot stays unswapped.
6. Whether pinning Han's age in the prompt (a paid re-render, about $0.20, **not part of this task**)
   still looks needed. This is an opinion from looking at the new reel; one reader, an agent.

### Reading the result (no pass line)

**There is no pass or fail line.** Will watches the reel and decides whether Han reads as one man.
The sim scores are not used to judge it: the swap pastes the sheet face, so a swapped face scores
high against that sheet by construction (0043). The by-eye crop audit is the check on wrongness.

### Honest limits

- The shot map is the source of "Han is in this shot" and is known wrong in places (0043: 1315, 1320,
  1321). Arm L drops the likeness lines that guard against that, so it is the riskier arm.
- Partial tracks can start or end a swap mid-shot (the face is swapped on frames 0-60 and raw after).
  Where Han is still visible but undetected, that shows as a pop. The crop audit and the switches
  audit look for it.
- The input is 0043's already-swapped window, because the unswapped costume window lives in another
  job's workspace and is not read here. The 8 shots are raw render in it, so the swap sees the same
  pixels as 0043's pass did; the other shots are copied unchanged.
