---
id: 0049-film-wide-costume-lines
type: note
purpose: "How the film-wide costume file for the SW4 full run (decode.py --costume-file) is made and checked: one costume line per named person per scene, read from the film's keyframes. Pre-registration and result."
scope: ["research", "character-continuity", "star-wars", "encode", "wardrobe"]
tags: ["research", "star-wars", "keyframe", "wardrobe", "full-run"]
related:
  - "research/0041-costume-lock-on-the-0035-window/research.md"
  - "research/0043-combined-window-costume-and-swap/research.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0021-training-data-contamination/research.md"
---

# Film-wide costume lines (SW4)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `827cc55e`. Limits: **$2.00 Gemini**, $0 RunPod and fal, no launch, no posts.

## Pre-registration (committed before any Gemini call)

### What was not as the task assumed

- The run's `scenes.json` holds two named cuts for the stitcher (`crawl`, `hologram`), not the
  film's scenes. No list of film scenes exists, so one is made here.
- `--costume-file` (research 0041) reads one scene. It has to read a list of scenes; the old
  one-scene file stays valid.

### Inputs

- **Cast:** budgie's `characters.json` (`~/lossy-runs/star_wars_iv_v2`), with 0045's film-wide
  cast pass applied. It is the registry the run uses. It is not perfect (0045 found 4 of 10
  randomly drawn changed shots wrong); a costume line follows the cast, so it cannot fix that.
- **Frames and text:** the Mac encode's keyframes (read only; its `shots.json` is byte-identical
  to budgie's) and each shot's `subjects` text.
- Only **people** get lines. Design characters (droids, Vader, stormtroopers, Chewbacca, Jawas)
  are refused by the loader: their description already is their look.

### Method

1. **Scene list** (`film_scenes.json`): the agent reads one mid-shot thumbnail per shot, in order,
   and records contiguous shot ranges with a neutral place label. A range is split where a
   person's clothes change (disguises, armour off, flight suit on).
2. **Reading the clothes** (`read_costumes.py`): one Gemini call per scene with people in it
   (`gemini-3.1-flash-lite`, Vertex Flex, hard cap in a ledger). It sees up to 24 frames of the
   scene and each shot's `subjects` text with names removed. People are given as anonymous ids
   with their appearance description, never a name (0021). It returns one sentence per id for what
   is worn on screen, or says the person is not visible.
3. **One sentence per outfit** (`wardrobe.json`): the agent groups the per-scene reads that are the
   same clothes and gives each outfit one sentence, checked against its keyframes, so the same
   outfit reads the same in every scene. Colour is judged across the outfit's scenes, not from one
   scene's lighting.
4. **Build** (`build_costumes.py`): scenes + outfits -> `costumes.json`. It fails on an
   overlapping or unordered range, a person cast in a scene with neither an outfit nor a written
   reason, a design character, or a sentence the decoder's name stripper would change.

Each entry of `costumes.json`'s `scenes` list has the 0041 file's shape
(`first_shot`, `last_shot`, `costumes`).

### Checks

- **A. The 0035 window** (shots 1284-1321): every line against every keyframe of the window.
  Expected, from the film: Luke in a cream/white wrap tunic, tan trousers and a belt; Leia in her
  white gown; Han in a light shirt and black vest; Obi-Wan in a brown robe.
- **B. 10 random scenes** (seed 20261213, drawn from scenes with at least one line), each against a
  contact sheet of its keyframes. A line is **right** when every garment and colour it names is
  what the frames show and it names no garment that is not there; **partly** when the garments are
  right and a detail or shade is not; **wrong** otherwise. Reported as drawn, before any fix from
  this check. **Pass:** no wrong line in A, and at least 9 of 10 scenes in B with no wrong line.
  Wrong lines found are fixed either way and listed.
- **C. Plumbing:** `decode.py --dry-run` with the run's flags plus `--costume-file` passes and
  reports how many video prompts and keyframe prompts carry a costume sentence; a count over all
  shots matches the file. `check_ready.py` passes as before.

### Not measured

No render: whether the model obeys the lines film-wide is not tested here (0041/0043 are the only
evidence, on 38 shots).
