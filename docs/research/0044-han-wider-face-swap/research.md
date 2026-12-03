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

## Amendments made after the first run (said here, not hidden)

Run 1 followed the pre-registration (arm P, then arm L for shots P left without Han). Looking at its
tracks showed two gaps the registered arms could not close, both clearly Han by eye:

- **1302 frames 0-40** (Luke and Han, close two-shot): Han's face scores 0.066 to his sheet and 0.118
  to Luke's, so the "most like" rule gives it to Luke; Luke already has a stronger face, so it
  claimed nobody.
- **1288 frames 190-396** (the wide shot): two faces with Han's sims at 0.025 and 0.062, 0.03-0.05
  above the runner-up, so under the 0.05 margin in arm P.

**Arm F (added)**: after arm P/L, Han also takes any face that is not already followed as him, in
time that Han's own tracks do not cover, taking the best-ranked name that is free at that time (the
same lines as arm L: no margin, no sim floor). Same by-eye audit. It is a bigger step than arm L, so
its additions are named in the results.

**`--drop SHOT:FROM`** was added to leave one track raw once the audit finds it wrong (the audit's
say, same as the task's "undo"). It is used twice, below. Everything else in the pre-registration
stands.

## Result (4 Dec 2026): Han swapped in 11 of 12 shots (was 4); two wrong tracks found and removed. Will's eye decides

$0 spent (Mac CPU only, 4 runs of about 4-6 min). Nothing posted, uploaded or committed as footage.

### Files for Will (not in git)

In **`/Users/will/projects/lossy/output/0044-han-wider-swap/`** (new; `output/0043-combined-window/`
is untouched):

| File | What |
|---|---|
| `reel_han_wider.mp4` | 0043's Han reel format: title card, then Han's 12 shots, base left, wider swap right, shot number shown, long shots cut at 4 s. 29.8 s, same length as 0043's `reel_han.mp4` |
| `window_wider_swap.mp4` (+ `.json`) | the whole 0043 window (shots 1284-1321, 121.8 s, 3046 frames, same cuts and audio) with Han's wider swap. The `.json` has each Han run's frames, sims and boxes |
| `crops_final/` | per shot, unswapped \| swapped Han face on first, every 6th and last frame of each run: what is in the final window |
| `crops_audit_all_candidates/` | the same for every run found before the audit, including the two removed (1288 and 1302 pages) |

### Han shots swapped, before and after: 4 of 12 -> 11 of 12

Before: 1285, 1287, 1307, 1315 (0043). After: those plus 1288, 1302, 1306, 1308, 1313, 1314, 1320.
Only 1304 is still raw. Frames swapped are Han's own; per shot (final window, `window_wider_swap.mp4.json`):

| Shot | Why it was skipped | Frames swapped / shot | Runs (frame in shot), arm | Median / max sim |
|---|---|---|---|---|
| 1288 | no face on every frame | 358 / 396 | 0-152 P; 190-396 F | 0.060 / 0.252; 0.062 / 0.224 |
| 1302 | no face on every frame | 90 / 236 | 141-191 L; 0-40 F | 0.021 / 0.116; 0.066 / 0.114 |
| 1304 | no face on every frame | **0 / 126** | none | n/a |
| 1306 | no face on every frame | 86 / 129 | 0-86 P | 0.069 / 0.165 |
| 1308 | no face on every frame | 44 / 49 | 0-28 P; 33-49 P | 0.145 / 0.220; -0.004 / 0.105 |
| 1313 | Han's face is unlike his sheet (about 0.0) | 19 / 19 | 0-19 L | -0.007 / 0.018 |
| 1314 | never reached the 0.10 line (0.072) | 86 / 86 | 0-86 L | -0.006 / 0.072 |
| 1320 | no face on every frame (Han ducks behind Luke) | 24 / 32 | 0-24 P | 0.174 / 0.239 |

Sims are to Han's sheet **before** the swap and are not a quality number (the swap pastes the sheet
face, so a swapped face scores high by construction, as 0043 said). Arm P decided 1288's first run,
1306, 1308 and 1320 at the tool's own 0.05 / 0.10 lines. Arm L (lines off) was needed for 1302, 1313
and 1314, whose Han never matches his sheet; arm F added 1288 190-396 and 1302 0-40.

### Wrong swaps found by eye (crops of every run, `crops_audit_all_candidates/`)

**Two wrong tracks, both removed (`--drop`), no whole shot undone:**

1. **1302 frames 124-141**: Han's face pasted on a blurred, blond-haired figure in a white top, who
   is Luke at a distance. [Observed: `crops_audit_all_candidates/1302.jpg`, bottom rows.]
2. **1288 frames 168-178**: Han's face pasted on the furry face of Chewbacca (a 10-frame, 8-detection
   track, the "never a Wookiee" case the task named). [Observed: `1288.jpg`, last row.]

No helmet or droid was found. No switch to a different person inside a run. Every other run is Han by
eye, including 1313 and 1314 (arm L), which scored about 0 against his sheet and were decided by the
face being the only non-Luke, non-ape one.

Blemishes left in (small, brief, not removed): 1302 frame 39 has a ghost edge where Han's head
turns away; 1320 frame 23 has faint lines on the sleeve where an arm crosses his face; the blurred
turning profiles (1288 frames 66-72 and 150; 1302 frames 183-190) get a plausible but soft face.

### Switches and pops

By construction each run is one decision for all its frames, so a face does not switch person inside
a run. `0039/audit.py switches` was **not** run: it assumes one box per frame from the shot's first
frame and this window's runs start mid-shot. What can be seen instead: three shots swap in two runs
with raw frames between them, so the face goes from swapped to raw and back: **1288 frames 152-190**
(38 frames; Han in profile, blurred, tiny gap of detections), **1302 frames 40-141 and 191-236**
(corridor from behind, no face), **1308 frames 28-33** (5 frames of motion blur). 1306 frames 86-129 and
1320 frames 24-32 are raw once the face is turned away, shrunk under the
40 px floor, or covered by an arm. Those edges are where a pop would show; they are unaudited beyond
looking at the reel.

### Why it remains unswapped

- **1304 (all of it)**: Han is not visible; the shot shows Luke's face, troopers and Leia from
  behind. Nothing to swap, [Observed] on first, middle and last frames and in the per-frame detections.
- **The raw stretches above**: no face found (back to camera, profile and blur, shrunk under 40 px).

### Does Han now read as one man? (for Will)

I looked at the reel at several points, one reader, an agent; Will's eye decides. In the shots swapped
the face is now one face: same eyes, nose and jaw from 1288 to 1320, also a 1314 face that was a
different man in the raw. **The face is not the whole drift**: hair and build still vary, since the
swap pastes a face and leaves the render's hair. Han's hair is long and wavy in 1288 and 1314, short
and neat in 1287, and his build and costume vary a little shot to shot.

### Does pinning Han's age in the prompt still look needed?

**Partly.** [Opinion] For faces, no: wherever the face is swapped, age is the sheet's, so a prompt pin
would only matter in 1304 (not visible) and the raw gaps above. What a swap cannot fix is hair length
and body, so a $0.20 re-render that pins Han's hair and build (with age) would help the whole man read
as one; it is not needed to fix the face. Not part of this task, and not spent. Look at the reel
first: if hair is what bothers you, that is the case for the pin.

### Method notes and checks

- Input is 0043's already-swapped window; its 8 shots are raw render. The output is a second
  CRF 16 encode of the whole window: on run 2 (same code, before arm F) the mean PSNR to 0043's window
  was 43.0 dB, min 32.3 dB in swapped regions. Not re-measured on the final file.
- Numbers come from `window_wider_swap.mp4.json`; the final run's log is `swap_run_final.log`.
- `tools/face_swap.py` and every library file are untouched; defaults on main are unchanged.

### Files in this folder

[`diag.py`](diag.py) (read-only detections and sims; output in `diag_*.txt`), [`swap_wide.py`](swap_wide.py)
(arms P, L, F, `--drop`), [`audit_reel.py`](audit_reel.py) (crops, reel), `swap_run_final.log`.
Re-run, from the repo root, with `$PY` screenquote's venv and `LOSSY_FACE_SWAP_ENGINE` set, `O` the main
checkout's `output/`:

```
$PY docs/research/0044-han-wider-face-swap/swap_wide.py $O/0043-combined-window/costume_swap_window.mp4 \
    $O/sw4-consistency-20261125/base 1284 38 $O/sw4-consistency-20261125/face_models OUT.mp4 \
    --spans $O/0043-combined-window/costume_swap_window.mp4.json --drop 1302:124,1288:168
python3 docs/research/0044-han-wider-face-swap/audit_reel.py reel $O/0043-combined-window/base_window.mp4 OUT.mp4 OUT.mp4.json reel.mp4
```
