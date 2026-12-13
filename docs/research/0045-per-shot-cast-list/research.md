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

## Result (6 Dec 2026): 24/38 -> 34/38 exact, 1313/1315/1320 right, no wrong names left; NOT PASSED by one shot

Spend: **$0 RunPod**, Gemini about **$0.13** (three window runs on `gemini-3.1-flash-lite` via Vertex,
489k input / 5k output tokens at $0.25 / $1.50 per M; the AI Studio key returned 429 with a quota of
0). Nothing rendered, posted or uploaded. The full film's encode was only read; every new
`characters.json` is in `output/0045-cast/` in the job worktree (gitignored). The answers are
committed here (`cast_run1.json`, `cast_run2_allframes.json`), so the window's cast can be rebuilt
without Gemini.

### Before and after (`score_before.txt`, `score_run1.txt`)

| Map | Exact (of 38) | Missing names | Extra (wrong) names | 1313 | 1315 | 1320 |
|---|---|---|---|---|---|---|
| current `characters.json` (stage 3, text only): the **Mac** copy | 24 (63%) | 10 | 11 | wrong | wrong | wrong |
| the **run's** registry (budgie, 22 Nov: Mac + 0030's shot fixes), added 9 Dec | **27 (71%)** | 10 | **4** | wrong | wrong | wrong |
| **cast pass, as registered** (4 frames/shot, one call) | **34 (89%)** | 4 | **0** | right | right | right |
| same answers applied to the run's registry, added 9 Dec | 34 (89%) | 4 | 0 | right | right | right |

**Correction (9 Dec, review 2026-12-09 F7):** the "current" map scored here was the Mac's
`output/star_wars_iv_v2/characters.json`, which is **not** the registry the full run uses. Against
the run's own registry the gain is **27 -> 34 exact and 4 -> 0 wrong names**, not 24 -> 34 and
11 -> 0. The Owen/Beru (1285, 1307, 1314) and Tarkin (1291) rows of the table below were already
fixed in the run's copy by 0030. See "Which registry is canonical" at the end.
| repeat of the registered run | 34 (identical answers; temperature 0) | 4 | 0 | right | right | right |
| post-hoc, not registered: every keyframe (up to 8) | 32 (84%) | 5 | 4 | right | right | right |

**Pass line: not passed.** 34 is one short of 35; the must-get-right shots are all right. The
all-frames arm was tried because every registered miss is someone seen in only part of the shot;
it did worse (it put Luke, Han and Leia into 1298, a wide shot of the Falcon with tiny troopers),
so it is reported and dropped, not adopted.

### Why the current map was wrong (14 shots, from each shot's `subjects` text)

| Shot | Wrong | Why |
|---|---|---|
| 1285, 1307, 1314 | + Uncle Owen, + Aunt Beru | vague text ("a man with brown hair and a vest") matched as a pair to the Lars couple; the refine step is told to "be generous" |
| 1313 | + Luke | "a human male with a blaster rifle" (vague); Luke added beside Han |
| 1315, 1320 | + Han | text names only "a young man" and "a woman"; the Luke-Han-Leia trio carried in from the scene |
| 1317 | + Chewbacca | text has only troopers; name carried from the Chewbacca shots around it |
| 1291 | + Tarkin | "a person in a dark robe operating a control panel" guessed as the Death Star's commander |
| 1285, 1287, 1288, 1321 | - Luke | "a younger man with blond hair / in a light tunic" never matched to Luke |
| 1297 | - Luke, - Han, - Chewbacca | the text describes all four by look; only Leia was matched |
| 1316 | - Luke, - Leia | the describe pass called Leia "a second man in light brown robes"; nobody matched |
| 1302 | - stormtrooper | the trooper is only in the last frames and the text leaves him out |

The common cause: stage 3 never looks at the film. It matches appearance text to names, and when
the text is vague it guesses (and its refine prompt asks it to). The sheet cap
(`_cap_to_most_prominent`, two per shot) is not a cause here: it acts after the map, in decode.

### What the cast pass still misses (all omissions)

| Shot | Missing | What is on screen |
|---|---|---|
| 1291 | Kenobi | only his arm and robe at the panel edge |
| 1302 | stormtrooper | one trooper, small, late in a 9 s shot |
| 1308 | Han | from behind, in shadow, facing a hall of troopers |
| 1316 | Leia | in one frame of four, half hidden behind Luke |

None puts the wrong person on screen. An omitted person gets no identity block (the shot text still
describes them), which is the failure 0041/0043 could live with; a wrong name is what made 1313 a
Luke close-up. **[Observed]** on this window only (38 shots, one labeller).

### 0021's rule

The model saw anonymous ids and appearance text only; its answers name nobody. Its roster used one
genre word ("brown Jedi robes" for Kenobi's costume), which is world knowledge in a costume note,
not an identity claim. Ids were mapped back to names in code.

### Costume file

0041's `costumes.json` now gives Luke "a plain white long-sleeved tunic and tan trousers". No render.

### Recommendation

Adopt the cast pass for this window's re-render even though it missed the line by one shot: it
removes every wrong name (11 -> 0), fixes all three shots Will flagged, and its four misses are small
or partial figures. To build the window's `characters.json` for the re-render:

    LOSSY_GEMINI_BACKEND=vertex LOSSY_ENCODE_MODEL=gemini-3.1-flash-lite \
      uv run python encode.py cast output/star_wars_iv_v2 --start-index 1284 --limit 38 --out <new dir>

(about $0.04), then decode with that `characters.json`. **Do not copy that file to budgie as it
is** (9 Dec, F7): it is built from the Mac's registry and would put 72 Owen and 29 Beru tags back
outside the window (76 shots) and revert all 26 photographic descriptions. Apply its `cast_pass.json` answers
to the run's registry instead (see "Which registry is canonical" below). The re-render (about $0.40-0.60) waits for
Will's yes. A film-wide cast pass (2,012 shots, about 55 calls at 38 shots each, roughly $2 at
these rates) is the follow-up if Will wants the same fix for the full run; it would need batches
cut at scene boundaries rather than every 38 shots.

## Keyframe alignment check (9 Dec 2026, review 2026-12-09 F8): ALIGNED, film-wide

0025's "Gotchas" (repeated in 0031) said `keyframes/` "is misnumbered from about shot 405 on". If
that were true, the cast pass above, which reads shot `i`'s frames from `keyframes/{i+1:04d}-*.jpg`
(via the manifest's list, or the files on disk when the manifest lacks the shot), and this note's
hand labels, cut from the same frames, would both be built on the wrong shot. Checked before any
film-wide pass. **They are aligned. 0025's gotcha is wrong.** $0, read-only, on the Mac.

**Method** (`check_keyframe_alignment.py`). 33 shots: 20 spread over 0-2069 (including 404, 405,
406 either side of 0025's boundary) plus every third shot of 1284-1321. For each shot, cut a fresh
frame from `media/star_wars_iv.mp4` at every keyframe's own timestamp (stage 1's formula from
`shots.json`'s `start_s`/`duration_s`) and diff it with `keyframes/{i+1:04d}-{j:02d}.jpg` (mean
absolute grey difference at 64x36, 0-255). Control: the same fresh frames against shots `i-1` and
`i+1`'s keyframes, which is what an off-by-one would read. Also cut the `start_s`/`end_s` midpoint
and ask which of shots `i-3..i+3` has the closest keyframe.

**Result.** All 33 aligned.

- Same-timestamp diff, worst frame per shot: **0.7-6.0** (JPEG noise; 31 of 33 under 4).
- Off-by-one control, best frame per shot: **3.6-78**, and above the same-timestamp diff on every
  one of the 33 shots. The tightest margins (shot 0 1.1 vs 3.6, 406 2.4 vs 4.1, 2030 2.1 vs 4.4)
  are static or continuous setups where the neighbour shot looks almost the same.
- Midpoint nearest shot: its own shot for 32 of 33. The one exception, 1850 (a 0.7 s trench-run
  shot), is a near tie with 1851 (12.4 vs 12.5), and its same-timestamp diff is 3.2 against 12.6 for
  the control. By eye, 405 (two suns), 900, 1314, 1850 and 2030 show the same shot on both sides.

**Metadata agrees, for all 2,070 shots, not just the sample.** The files on disk give every shot
`i` exactly `frames_for_duration(shots.json duration)` frames under `{i+1:04d}-`. `shot_index.json`
(written with the keyframes, March) has the same `start_s` as `shots.json` for every index.
`manifest.json` has 2,012 entries (58 shots missing, e.g. 112), but every entry's times match
`shots.json` and its keyframe names are `{index+1:04d}-*`.

**Likely source of 0025's mistake (not verified; its `/tmp/lossy0025/align` evidence is gone).**
`shots.json`'s `shots` list is not in index order. Position equals index only for positions 0-96
and 402-450; 97-399 are shifted by 1-2, 451-2068 by 1, and indices 97, 334 and 451 sit out of
place. Code that takes `shots[p]` as shot `p`, or that names keyframes `{idx:04d}` without the
`+1` (as `tools/model_pilot/build_benchmark.py` now names its own copies), sees the wrong shot. The
cast pass keys on `index`, so it is not affected.

**So:** no keyframe re-extract is needed, and nothing was filed for one. A film-wide cast pass may
read `keyframes/` as it is. The other F8 points still stand and are not addressed here: the
budgie full-run dir has no `keyframes/` or `manifest.json` (run the pass on the Mac copy), and
`CAST_BATCH` cuts every 40 shots rather than at scene boundaries.

Evidence (outside git, the repo is public): side-by-side jpgs and `alignment.json` in the job
workspace's `evidence/keyframe_alignment/`.

## Which registry is canonical (9 Dec 2026, review 2026-12-09 F7): budgie's

Research 0046 found two SW4 `characters.json` files and that this note measured the one the full run
does not use. Diffed film-wide here, $0, read-only, no Gemini, no render
(`diff_registries.py`, output in the job workspace's `evidence/registry_diff.txt`).

| | Mac `output/star_wars_iv_v2/characters.json` | budgie `~/lossy-runs/star_wars_iv_v2/characters.json` |
|---|---|---|
| Date | 8 Aug | 22 Nov (staged by 0030) |
| Characters | 26 | the same 26 names, `display_name`s and `keep_name` flags (6 designs) |
| Shot lists | stage 3's | the Mac's minus 0030's `sw4_character_shot_fixes.json`: **-75 Owen, -32 Beru, -1 Tarkin (1291)**; nothing added; the other 23 characters identical |
| Descriptions | stage 3's sketches, all 26 | 0030's photographic identity blocks, all 26 |
| Shots whose cast differs | | 80 of the 1,842 named shots (4 in the 1284-1321 window: 1285, 1291, 1307, 1314) |
| 0045 window score | 24/38, 11 wrong | **27/38, 4 wrong** (`score_cast.py`, re-run here; same as 0046) |

`shots.json` is byte-identical on both. The budgie file is fully explained by committed data: Mac
shot lists minus the 0030 fixes equals budgie's shot lists exactly, and its 26 descriptions equal
`0030-sw4-full-run-preflight/data/sw4_characters_photographic.json` as of `ea7b459`, i.e. **before**
18e2855.

**Premise corrected: budgie does not carry 18e2855's Chewbacca and Leia rewrites.** Its two blocks
are the older ones (Chewbacca still "mane", "clawed hands", "primate-like"; Leia has no gown at all). 0030 said so on 23 Nov ("the run dir
on budgie still carries the old blocks until the spec is copied over"); it was never done. The
other 24 descriptions match the repo spec today.

**Canonical: budgie's run registry**, i.e. the repo's `sw4_characters_photographic.json` (current,
with 18e2855) plus `sw4_character_shot_fixes.json` applied. The Mac copy is stage 3's raw output
and is kept only as the cast pass's source of keyframes (budgie has no `keyframes/`, F2/F8).
Before the full run:

1. Bring Chewbacca's and Leia's 18e2855 blocks to budgie's `characters.json` (descriptions only;
   shot lists untouched).
2. For any cast-pass result, run the pass on the Mac (it needs the keyframes) with `--out`, then
   apply its `cast_pass.json` answers to budgie's file with `encode.apply_cast`, not the pass's own
   `characters.json`. `apply_cast` keeps every field of its **source** registry outside the decided
   shots, so the pass's file carries the Mac's shot lists and descriptions. Checked here: 0045's
   recorded window answers applied to budgie's file give 34/38, 0 wrong
   (`evidence/score_budgie_plus_0045_cast.txt`), and change only the window's shot lists.
3. Caveat for a film-wide pass: the pass shows the model the registry's descriptions. 0045's window
   answers were made with the Mac's sketches; with the photographic blocks they may differ. Not
   measured (would need Gemini).

**[Observed]** for the diff and scores; the 18e2855 gap is read from the files, not rendered.

## Film-wide attempt stopped at the budget gate (13 Dec 2026)

Steady task `8eee0014-c816-49b2-98cb-efe2f3713f59`, Manager job `d8659ee7`.
**Incomplete: no film-wide cast has been applied to budgie.** The task explicitly says to
stop and report when the projection exceeds $3.00. No additional paid call was made in
the recovery session. No RunPod, fal, render, launch, or post.

The recovery session inherited 738 answers covering part of shots 0-753, with
`complete: false`. These are **not the task's requested one-call-per-shot run**:
the earlier attempt used batches up to 40 (the CLI default), Flex PayGo, and an
uncommitted encoder modification that narrowed refused requests and dropped frames.
Do not apply these answers or silently resume them as the registered method. They
do not cover the 0035 window. A completed window or film score cannot be claimed.
The original research's "one call" wording and CLI default should not be mistaken
for this task's explicit "one call per shot" requirement.

The inherited ledger starts with a **$1.65 estimate**, then records another
$0.3904885, totalling **$2.0404885 estimated spend**. This is not a verified bill or
a proven upper bound: the earlier wrapper only recorded responses, so a timeout
or exception could escape accounting. Its cap checked the next request rather
than the projection to finish the film, which did not implement the task's stop rule.

Read-only selection with `shot_keyframes(..., 4)` finds 1,876 four-frame shots and
194 two-frame shots, all 2,070 with frames. The retained Flex ledger's modal input
counts are 6,405 tokens for four images and 5,334 for three. Extrapolating that
slope/intercept gives **12,842,802 input tokens** for separate calls over the film.
This is a measured projection, not a tokenizer guarantee. At Google's published
[global Vertex pricing](https://cloud.google.com/model-garden/pricing) checked on
13 Dec ($0.25/M input standard, $0.125/M Flex), that is:

| Projection, input only | Fresh full pass | Including inherited spend estimate |
|---|---:|---:|
| Standard | $3.2107 | $5.2512 |
| Flex | $1.6054 | $3.6458 |

Outputs, refusals and retries would add to these projections. The remaining budget
cannot conservatively cover a compliant fresh pass even at Flex rates. **Stopped;
revised budget/method authorization is needed before another paid attempt.**

Budgie's `characters.json` was read back and compared byte-for-byte to the saved
pre-attempt registry. **Zero shots changed, zero names added, zero names removed.**
No backup was created because there was no replacement; this session wrote nothing
in the canonical run directory. The requested `apply_cast(old, film_answers)` result
and 10 random changed-shot visual checks remain undone: there is no compliant film
answer set and no applied changed-shot population to sample. The existing registry's
window score is emitted by the audit below; the expected new 34/38 was not measured.

0048's read-only readiness check with the baseline environment
(`LOSSY_FACE_MODELS=/home/will/lossy-runs/face_models`) still reports
**1 FAIL / 3 WARN / 11 PASS**, matching the baseline. The failure is the pre-existing
three missing speech lines. An initial recovery check without that variable gave
2 FAIL / 3 WARN / 10 PASS; setting the documented baseline path resolved that
observation error without changing any file on budgie. Keys were unset in both
baseline and recovery checks; no account or paid-model calls were needed.

The out-of-scope encoder/test modifications and the runner were archived under the
workspace's `evidence/` and removed from the final source diff. No library files
are changed by this commit. Paid partial answers remain in the job workspace for
inspection, not in the public repository.

Reproduce the read-only budget/registry audit (no Gemini client is constructed):

```bash
uv run python docs/research/0045-per-shot-cast-list/audit_film_cast.py \
  /Users/will/projects/lossy/output/star_wars_iv_v2 ../evidence
```

Evidence in the Manager workspace: `evidence/budget_registry_audit.json`,
`partial_cast_pass.json`, `partial_ledger.jsonl`, `cast_pass.log`,
`budgie_characters_before.json`, `budgie_characters_after.json`,
`check_ready_before.txt`, `check_ready_after.txt`, and
`check_ready_after_matched_env.txt`. The repeatable audit deliberately has no apply
mode. Before a future run, keep its one-shot output separate from this off-protocol
partial pass and gate on the projected total, including all prior attempts.

## Film-wide cast pass applied ($6 cap approved, 13 Dec 2026)

Will approved raising the Gemini cap to **$6.00** total and running fresh 1-call-per-shot
over all 2,070 SW4 shots (`run_film_cast.py`, `--batch 1`, 4 frames/shot,
`gemini-3.1-flash-lite` via Vertex Flex PayGo, 10 parallel shards `s00`–`s09` sharing one
`flock`-guarded `ledger.jsonl`, seeded with `$2.0405` prior spend). Deterministic
`PROHIBITED_CONTENT` refusals were recorded as unanswered so `encode.apply_cast` kept
those shots' existing cast without modifying `encode.py`.

- **Coverage and spend:** `1,973 / 2,070` shots answered, `97` refused (`PROHIBITED_CONTENT`,
  kept existing cast). Total spend upper bound: **$3.800 of $6.00** (`~$1.76` for the
  compliant 1-call-per-shot film pass).
- **Film-wide diff** (`apply_film_cast.py`): **1,007 shots changed**, **1,085 names added**,
  **1,014 names removed**. Only `shots` lists changed; all 26 character `name`,
  `display_name`, `description`, and `keep_name` fields are identical.
- **0035 window (1284–1321) against `labels.json`:** **27/38 -> 35/38 exact** (`10 -> 2`
  missing, `4 -> 1` extra). `1313` (`['chewbacca', 'han_solo']`) and `1320`
  (`['luke_skywalker', 'princess_leia_organa']`) are exact; `1315` has one extra
  (`['luke_skywalker', 'princess_leia_organa', 'stormtrooper']`).
- **10 random changed shots checked by eye** (`--seed 20261213`, contact sheets in
  `../evidence/eye_check/`): **5 right, 1 mostly right, 4 wrong**:
  - `704` (`[] -> han_solo, obi_wan_ben_kenobi, uncle_owen`): **wrong** (cantina confrontation; Obi-Wan present, Owen/Han not visible).
  - `706` (`darth_vader -> []`): **right** (two cantina aliens, no Vader).
  - `876` (`luke_skywalker, obi_wan_ben_kenobi -> han_solo, luke_skywalker, obi_wan_ben_kenobi, r2_d2`): **mostly right** (Han added correctly on Falcon; `r2_d2` not visible).
  - `1146` (`stormtrooper -> chewbacca, han_solo`): **wrong** (Luke in stormtrooper armor firing; neither Han nor Chewbacca in frame).
  - `1156` (`chewbacca, darth_vader, stormtrooper -> chewbacca, stormtrooper`): **right** (Chewbacca and troopers in corridor, no Vader).
  - `1265` (`stormtrooper -> princess_leia_organa, stormtrooper`): **wrong** (Han in stormtrooper armor on intercom + troopers; no Leia).
  - `1397` (`darth_vader -> darth_vader, obi_wan_ben_kenobi`): **right** (Obi-Wan vs Vader duel).
  - `1744` (`luke_skywalker -> red_two`): **right** (Wedge Antilles in X-wing cockpit, not Luke).
  - `1887` (`luke_skywalker -> red_two_wedge_antilles`): **right** (Wedge Antilles in X-wing cockpit, not Luke).
  - `1893` (`luke_skywalker -> red_two_wedge_antilles`): **wrong** (Luke Skywalker in X-wing cockpit, misassigned without neighbour-shot context).
- **Budgie canonical registry:** backed up old `characters.json` (`sha256: 40718691...`) to
  `~/lossy-runs/star_wars_iv_v2/characters.json.bak-20261213` and replaced `characters.json`
  (`sha256: 2d52ec04...`). Nothing else was written in the run directory.
- **0048 `check_ready.py` afterwards:** `2 FAIL, 3 WARN, 10 PASS` (pre-existing 3-line speech
  FAIL plus unrelated `checkout at origin/main: ca7d566, 1 behind origin/main`; `identity
  blocks` PASS; `keyframe dry-run` PASS with `747` keyframe shots / `1,323` text shots, down
  from `793` / `1,277`, `<= 795` klein images vs `<= 829`).

## Live recheck of the applied pass (13 Dec 2026)

The paid execution and application already exist in `c369fe4`; no further paid
calls or canonical writes were made in this recheck. Live readbacks verify that
budgie's registry equals `apply_cast(dated_backup, film_answers)`, only character
`shots` fields differ, and the run directory differs from its saved pre-pass hash
inventory only by the replaced `characters.json` and dated backup. Window score
remains 35/38. Evidence: `evidence/cast_recheck.json`, the readback JSON files, and
`rundir_recheck.sha256` in Manager workspace `d8659ee7`.

At this recheck, the task's readiness acceptance criterion was **still unmet**: a fresh 0048 check
reports **2 FAIL / 3 WARN / 10 PASS**, versus baseline **1 / 3 / 11**. The extra
failure is checkout drift: budgie is at `ca7d566`, one commit behind `origin/main`
(`cf52f0f`, a separate face-swap change including `tools/face_swap.py`). No checkout
update was made in this cast-only task. The other failure remains the three missing
speech lines. Identity blocks and keyframe dry-run pass. See
`evidence/check_ready_recheck.txt`. The applied cast is verified, but the whole
Steady task must remain incomplete until the checkout readiness requirement is met.

## Checkout readiness fixed (13 Dec 2026)

Confirmed `/home/will/projects/lossy` on budgie was clean on `main`, fetched
`origin`, and fast-forwarded it from `ca7d566` to `cf52f0f` with
`git merge --ff-only origin/main`. This resolves the extra checkout failure.
No encode inputs or generated run files were changed by this fix.

Reran the real 0048 readiness check from that canonical checkout:

```bash
env -u RUNPOD_API_KEY -u FAL_KEY \
  LOSSY_FACE_MODELS=/home/will/lossy-runs/face_models \
  .venv/bin/python docs/research/0048-sw4-dress-rehearsal/check_ready.py \
  /home/will/lossy-runs/star_wars_iv_v2
```

Result: **1 FAIL / 3 WARN / 11 PASS**, meeting the absolute readiness baseline.
Checkout: `cf52f0f`, zero behind `origin/main`, clean. Identity blocks and keyframe
dry-run pass (747 keyframe shots, 1,323 text shots, 2,687 clips). The remaining
failure is speech at 1,295/1,298 lines; the three warnings are fallback voices and
the two unset API keys. Exit 1 is expected for that known speech failure; this
meets the cast task's baseline, not the full run's zero-failure launch gate.
No paid calls, pod allocation, or rendering occurred.
