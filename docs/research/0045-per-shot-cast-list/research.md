---
id: 0045-per-shot-cast-list
type: note
purpose: "Is the per-shot cast list (characters.json shot map) right on the 0035 window (SW4 shots 1284-1321), measured against the film's keyframes, and does an encode-time cast pass that looks at the frames fix it? Pre-registered pass line."
scope: ["research", "character-continuity", "star-wars", "encode"]
tags: ["research", "star-wars", "cast", "characters", "encode"]
related:
  - "research/0041-costume-lock-on-the-0035-window/research.md"
  - "research/0043-combined-window-costume-and-swap/research.md"
  - "research/0044-han-wider-face-swap/research.md"
  - "research/0021-training-data-contamination/research.md"
---

# The per-shot cast list on the 0035 window

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task 1aa7876f. Limits: **$0 RunPod**, Gemini under **$0.25**, no render, nothing posted
or uploaded. The full film's encode (`output/star_wars_iv_v2`) is read, never written.

## Pre-registration (committed before any label is made or any code changed)

### Question

The decoder learns who is in a shot only from `characters.json`'s per-character `shots` lists
(`decode.build_character_shot_map`). Checking the combined window (0043/0044) against the film
suggested the list is wrong in at least 1313, 1315 and 1320 (Luke or Han put where they are not).
How wrong is it across the window, why, and does an encode-time pass that looks at the film's
keyframes fix it?

### Shot numbering

Shot numbers here are the `index` field of `shots.json`, which is what `characters.json` lists and
what `decode.py --start-index` filters on. The window is index 1284-1321 (38 shots). Keyframe
files are named index + 1 (`manifest.json` `keyframes`), so shot 1313's frames are `1314-*.jpg`.

### Hand labels (the truth)

- Source: the film's own keyframes, `output/star_wars_iv_v2/keyframes/` (2-8 per shot, evenly
  spaced), seen as one contact sheet per 4 shots (`contact_sheets.py`). One reader (the agent),
  done before the new pass's output exists.
- A shot's truth is the set of **registry characters** (the 26 `name`s in `characters.json`)
  visibly on screen in at least one of its keyframes. A character seen from behind or in part
  counts when their costume or build identifies them within the scene (who is in the corridor
  with whom). Several stormtroopers count once as `stormtrooper`. People who are not in the
  registry, and people too small or blurred to tell, are left out.
- Each shot also gets an `unsure` list for a character I cannot call either way; it is reported,
  and the shot is scored on the main label.
- Labels are committed as `labels.json` before the new pass runs.

### Metric

For each shot, compare the predicted set (the map's names for that shot) with the truth set:

- **exact** when the sets are equal;
- **missing**: truth names the map lacks; **extra**: map names the truth lacks.

Reported: exact-match count out of 38, total missing and extra names, and a per-shot table. For
each miss of the current map I record why it happened, from the shot's `subjects` text and the
registry (vague text, a name carried from a nearby shot, a "generous" refine match, ...).

The decoder caps identity blocks at the two most prominent characters (`_cap_to_most_prominent`),
but the metric scores the full list, which is what the encode writes.

### The fix (method, fixed now)

An encode-time **cast pass**: Gemini (the encode model) sees each shot's keyframes in order with
neighbouring shots of the same stretch, and the registry, and returns, per shot, which registry
characters are visibly on screen. Its answer replaces those shots' entries in a **copy** of
`characters.json` written to a new output folder. To keep 0021's rule (identity must not come from
world knowledge), registry entries are given to the model as anonymous ids (`P1`, `P2`, ...) with
their appearance description only, never names, and the prompt says to list only people visible
in the frames. Within a stretch the model is asked to keep each person on one id (track who's who
by face, hair and costume). Mapping ids back to names happens in code.

Changes made to the pass while developing it (prompt wording, frames per shot, batch size) are
logged in `decisions.tsv`, and the final result is scored once on the committed labels.

### Pass line

**Pass** when the cast pass's map is an exact match on **at least 35 of 38 shots (90%)** **and** on
1313, 1315 and 1320. Otherwise not passed, with the misses listed.

### Costume file

Separately, 0041's costume file gets Luke's trousers changed from white to tan (the film's
costume after the trash compactor). One line; no render.

### Out of scope

The re-render (about $0.40-0.60) waits for Will's yes on spend. The full film's encode is not
rewritten; a film-wide cast pass is a follow-up if this passes.
