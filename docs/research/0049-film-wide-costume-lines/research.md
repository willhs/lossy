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

## Result (13 Dec 2026)

**The film-wide file is made, is in budgie's run dir, and passes checks A and B.** No render.

### Coverage

- 61 film scenes over shots 0-2070; **53 have a costume line**, for 20 characters (shots 83-2065).
- **1,095 of 2,070 shots** get a line in their prompts.
- 1,525 of 1,747 person-and-shot pairs in the cast have a line. The other **222 are cast
  mistakes**: the person is not on screen in that scene (for example Vader tagged as the uncle, a
  dead character tagged in the briefing). They get no line.
- Gemini: **$0.30 of $2.00** (ledger upper bound; 129 calls, 54 blocked as PROHIBITED_CONTENT and
  billed here at the estimate). A few trial calls before the script existed are not in the ledger,
  a few cents. $0 RunPod and fal.

### Costume changes

| Character | Outfits (in film order) |
|---|---|
| Luke | farm tunic, brown belt, tan trousers; poncho (town, jungle base); stormtrooper armour (1005-1270); tunic, **white** belt, **tan** trousers (1271-1455); tunic and trousers on the ship; flight suit; flight suit and helmet; ceremony jacket |
| Han | cream shirt, black vest; stormtrooper armour (1005-1270); vest with white belt (1271-1455); vest; ceremony |
| Leia | gown with hood up; gown; white hooded robe (the recorded message); ceremony gown |
| Obi-Wan | dark brown cloak; cream robe indoors (hut, cargo ship) |
| Dodonna | tan jacket; cream tunic at the ceremony |
| `commander_1` | 5 uniforms. It is a catch-all role, so these are different extras, not changes |
| Pilots | flight suit, with or without helmet |

The known miss is fixed: after the compactor Luke's trousers are tan.

### A. The 0035 window (shots 1284-1321): pass

All four lines match every keyframe where the person is visible.

| Person | Line |
|---|---|
| Luke | He wears a cream-white wrap tunic, a white equipment belt and tan trousers. |
| Leia | She wears a plain white floor-length long-sleeved gown with a high neckline. |
| Han | He wears a cream open-collared shirt under a black vest, a white equipment belt and dark trousers. |
| Obi-Wan | He wears a dark brown hooded cloak over a cream tunic. |

0041's window file had Han in white trousers; they are dark.

### B. 10 random scenes: pass (10 of 10 with no wrong line)

Judged by the agent against contact sheets, not by Will.

| Shots | Scene | Verdict |
|---|---|---|
| 96-98 | ship alcove | right |
| 403-406 | sunset outside the farm | right (belt and trousers show only in the wide shots) |
| 754-775 | bar booth | right |
| 812-815 | ship takes off | right; Luke's belt and trousers are out of frame, so not confirmed here |
| 1003-1004 | control room | right |
| 1005-1048 | control room in armour | right |
| 1096-1104 | detention cell | right |
| 1271-1297 | corridor out of armour | right |
| 1609-1611 | station commander | right; the rank badge is below the frame in 1611 |
| 2032-2065 | medal ceremony | right |

No line needed fixing.

### C. Plumbing: dry run passes; check_ready has 2 FAIL that were already there

Run on budgie from a scratch clone of `696583d` plus this change, against the real run dir:

- `decode.py --dry-run` with the run's flags: rc 0, 2,070 shots, 2,687 clips, and **`Costume
  lines: 1095 of 2070 shots; in 1412 of 1412 video prompts, 692 of 692 keyframe editor prompts`**.
- An independent count from `characters.json` finds 1,112 shots whose cast has a line. 17 of them
  lose it to the existing 2-character cap on identity blocks (0023), leaving the same 1,095.
- `check_ready.py`: 11 PASS, 3 WARN, **2 FAIL**, neither from this change. budgie's checkout is at
  `cf52f0f`, 4 commits behind main; and 3 speech lines are missing (~$0.01). The dry-run and
  costume-file checks pass.
- With and without the file, the prompts of all 2,070 shots differ only by the costume sentences,
  no shot changes route, and the longest prompt grows by 77 characters (2,800). Not checked:
  whether the text encoders truncate prompts of that length.
- The two commands wrote nothing under the run dir (the only write there is `costumes.json`
  itself). budgie's checkout was not changed.

**Before the launch:** `git pull` budgie's checkout after this lands. The code there now reads only
a one-scene file and refuses this one before any pod.

### Where the method differed from the plan above

- Up to 30 frames per scene, not 24.
- A blocked request is halved and asked again; 37 of 703 frames were never answered. The first
  prompt wording ("never use knowledge of any film...") was itself being blocked and was
  shortened to "only what you can see in these frames".
- Five ranges were split after the reads where clothes change (hood, booth, officers, poncho,
  Han's return), and their outfits decided from the keyframes.

### Limits

- The costume follows the cast, so a wrong name in the cast gives that extra the named person's
  clothes when the person is elsewhere in the same scene.
- A line is per scene, not per shot.
- The cast mistakes (222 pairs) still put a wrong identity block in those shots. Not fixed here.

### Files

`film_scenes.json` (scene list), `wardrobe.json` (outfits and per-scene choices), `costumes.json`
(the run's file, built by `build_costumes.py`), `read_costumes.py` (Gemini reads),
`sheets.py` (contact sheets), `costume_scenes.py`, `draw_checks.py` (the 10 scenes).
Keyframes and contact sheets are film footage and are not committed.
