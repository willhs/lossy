---
id: 0037-faces-flags-refactor-review
type: note
purpose: "Sceptical review of the two 28 Nov refactors: lossy's faces.py (65c3db5) and deep-footsteps' flag registry (9bd8879). Do they give the same outputs as before? Includes the 0035 re-score."
scope: ["research", "faces", "scoring", "refactor-review", "deep-footsteps", "flags"]
tags: ["research", "review", "faces", "yunet", "sface", "flags", "regression"]
related:
  - "research/0034-sw4-mixed-shot-keyframes/research.md"
  - "research/0035-sw4-first-pass-face-consistency/research.md"
  - "tasks/0018-face-identity-module/task.md"
---

# Review of the 28 Nov refactors: same outputs as before? (29 Nov 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `5445a6d7`. Two refactors landed fast on 28 Nov: lossy **65c3db5** (one face-identity
module, `faces.py`, replacing five copies of the YuNet/SFace code) and deep-footsteps **9bd8879**
(one flag registry and page snapshot replacing ~17 URL parsers; parent **a4562ff**). The question:
does each give the same outputs as before? Run on the MacBook, $0, CPU only.

Premise corrections: the task named lossy "e6fdfa09" and footsteps "585db1f2"; those are Manager
job ids. The commits are 65c3db5 and 9bd8879. An earlier run (on budgie) wrote a note numbered
0036; it was lost with that workspace and never landed, so this note is 0037 and stands alone.

## Answer

- **Lossy: no, one output changed.** Detection, embeddings and the picking rule are identical, but
  `score_window.py` (research 0034's scorer, also used by 0035) now takes a reference sheet's
  identity from its **tallest** face instead of YuNet's **first** face. On the real 0035 sheets
  that is a different panel for Obi-Wan, Leia and Luke, so **every "to sheet" number for Obi-Wan
  and Leia moved** (Obi-Wan up 0.05-0.10, Leia mixed). Across-shot and first-vs-last numbers did
  not move, and **no 0035 verdict flips**. Fixed on this branch: the scorer uses the first face
  again and re-scores 0035 byte for byte. **[Observed]**
- **Footsteps: yes.** Every flag in the registry reads exactly as a4562ff read it (default, on,
  off, empty, repeated, odd values; 507 cases, plus 14 for `theirgroup`, added after the refactor), every consumer reads the same flag name as before,
  and old and new builds draw the same pixels with the same preloads in four views. One
  behaviour change found, not a regression (below). **[Observed]**

## Lossy: faces.py (65c3db5)

### 0035 re-score

0035's evidence (four arms: base, end100, mid50end50, swapped; their `candidates.json`,
`labels.json`, `score.json`; base's sheets and keyframes; the four window videos; the YuNet and
SFace models) was copied into the workspace (`evidence/0035_rescore/`, not committed). Then
`rescore.sh` (this folder) ran three ways per arm and `compare_scores.py` compared each with the
recorded files:

| Run | What it does | Result, all 4 arms |
|---|---|---|
| old | 65c3db5's parent `score_window.py score` on the recorded candidates + labels | `score.json` **byte-identical** to 0035's |
| new | 65c3db5's `score_window.py score`, same inputs | **76-77 values differ per arm** |
| full | 65c3db5's `score_window.py candidates` from the videos, then `score` | `candidates.json`: 0 box/count differences, max embedding difference **0.0**; `score.json` as "new" |
| fixed | this branch's `score_window.py score` | `score.json` **byte-identical** to 0035's |

So detection, embedding and frame sampling through `faces.FaceIdentity`, `shot_times` and
`frame_at` reproduce 0035 exactly. Every difference is in scoring. **[Observed]**

**Every changed value is a sheet cosine** (`to_sheet`, `per_shot_to_sheet`); no `across` or
`first_vs_last` value changed. The cause is one line: the old scorer took `found[0]` on the sheet,
65c3db5 took `faces.sheet_face(found)`, the tallest. The sheets are 2x2 multi-panel images, and
the first face YuNet returns is not the tallest on three of four (`evidence/0035_rescore/sheet_faces.txt`):

| Sheet | Faces | First == tallest? | Cosine first vs tallest |
|---|---|---|---|
| han_solo | 4 | yes | 1 |
| luke_skywalker | 4 | no | 0.650 |
| obi_wan_ben_kenobi | 4 | no | 0.683 |
| princess_leia_organa | 4 | no | 0.804 |

Luke has no single-person shots in this window, so in 0035 only Obi-Wan and Leia moved. Han's
numbers are identical. **[Observed]**

### What it does to 0035's pre-registered numbers

`summarise.py` on the recorded scores reproduces `evidence/summary.txt` exactly. On 65c3db5's
scores:

| Arm | K-mid recorded -> 65c3db5 | dK | drift k->l | M | pooled |
|---|---|---|---|---|---|
| base | 0.445 -> 0.462 | - | 0.153 -> 0.154 | 0.292 (same) | 0.391 (same) |
| end100 (E1) | 0.507 -> 0.546 | +0.062 -> **+0.084** | -0.122 -> -0.125 | same | same |
| mid50end50 (E2) | 0.486 -> 0.494 | +0.040 -> **+0.032** | -0.127 -> -0.118 | same | same |

Against 0035's rules: E1 still passes the numbers (and still fails by eye, the freeze); E2 still
misses K-mid >= +0.05; rule O stays closed (Obi-Wan's keyframes 0.53 / 0.64 / 0.65, mean 0.61,
were 0.54; both >= 0.45); rule 4's pooled across-shot is unchanged. **No verdict flips. The
numbers in 0035's tables are only reproducible with the first-face rule.** **[Observed]**

The Ingredients addendum (7048032, landed after 65c3db5) says re-scoring base gave "0.445
exactly", so it was scored with the first-face rule on both sides; its comparison is consistent.
**[Inferred from its text]**

### The fix (this branch)

`score_window.py` takes the sheet's first face again, with a comment saying why.
`tests/test_score_window.py` fakes a sheet whose first face is short and second is tall and checks
"to sheet" uses the first: it **fails on 65c3db5's scorer and passes here**
(`evidence/0035_rescore/test_fails_on_head.txt`). `faces.sheet_face` (tallest) is unchanged: 0035's
`look_crops.py` used the tallest before the refactor too, so the module's rule is right for it.
65c3db5's message said "score.json byte-identical" on SW4 reference images; that check cannot have
used multi-panel sheets whose first and tallest faces differ.

Which rule is better for new work (a sheet stands for the character, and its tallest panel is
usually the front view) is a separate question; changing it should be a deliberate re-score, not
a refactor side effect. Not filed: no current work depends on it.

### Other checks

| Claim | Result |
|---|---|
| Research scripts that imported each other now import `faces` | Yes. No research script imports another for face code (`git grep "import score_window"`: none; 0035's `look_crops.py` dropped its import of 0034's). Remaining `sys.path` inserts are `tools/` (`face_swap`, `config`) or 0029's own `make_refs`, none face scoring. **[Observed]** |
| Nothing loads screenquote by absolute path | Yes. `git grep projects/screenquote` matches only `.md` docs (0018's task and plan, 0035's research.md run command, this note), no code; `tools/face_swap.py` and 0034's `face_swap_trial.py` load the engine through `faces.load_swap_engine` (`LOSSY_FACE_SWAP_ENGINE`, threads 6 as before). **[Observed]** |
| No YuNet/SFace copies left | Yes. `FaceDetectorYN`, `FaceRecognizerSF`, `class Faces`, `OpenCVFaceEmbedder` appear only in `faces.py`. **[Observed]** |
| Keyframe sheet gate unchanged | Yes by reading: `FaceIdentity.faces` keeps every face (min_h 0) as `OpenCVFaceEmbedder.faces` did, and `faces.signature` is the old `_signature` mean-and-normalise. Missing models still raise `KeyframeSetupError` before any pod. **[Inferred from code]** |
| 0029 `score.py` order | Same: old sorted by int box area, `faces.by_area` sorts by int box area, stable. **[Inferred from code]** |
| 0029 `score_keyframes.py` order | **Minor change:** old sorted by YuNet's float `w*h`, now by the int box area, so two faces within a pixel of each other in area can swap order. Research-only, near ties only; not fixed, not filed. **[Inferred from code]** |

## Footsteps: flag registry (9bd8879 vs a4562ff)

### Every flag, default and on/off

`footsteps-web/lib/flagContract.test.ts` (new, deep-footsteps) holds each pre-refactor parser as
a4562ff wrote it (rule and file:line, copied from the grep of a4562ff's source: `!== '0'` for
off-switches, `=== '1'` for opt-ins and `still`, the raw `get()` for value flags and the `lng`/`z`
aliases). It walks the registry, so a registry spelling without a pinned legacy rule fails, and
checks 14 query strings per spelling (absent, `=0`, `=1`, empty, `true`, `false`, `00`, both
repeat orders, `ON`, `%30`, `%31`, no query). **507 cases pass** for the 36 a4562ff spellings. One
flag landed after the refactor (`theirgroup`, 2f39f30, opt-in): it had no a4562ff parser, so it is
pinned to its registry rule (`=== '1'`) and labelled with that commit; 521 cases in all. A mutant that loosens the opt-in
rule to "any value" fails 24 of them (`evidence/footsteps/flagContract_mutant.txt`). The registry
itself is the old `scripts/flags-lib.mjs` list moved, text unchanged, and `MENU_FLAGS`'
`on`/`defaultOn`, now derived from it, equal the old hand-written values. **[Observed]**

Every consumer was checked in 9bd8879's diff: each old call (`treesParam(window.location.search)`,
`iceParam`, `settlementsFromParams`, ...) became `flags().enabled('<same name>')` in the same
place; none changed name. **[Observed]**

### Read once vs read live

Old parsers re-read `window.location.search` on every call; the snapshot is read once (by the
preload head script, after the saved-choices script has rewritten the URL). The URL changes later
in two places, the mode button and a live menu toggle (`humans`), and every reader of those flags
ran once on mount before too. No consumer saw a different value. **[Inferred from code]**

### One behaviour change (not a regression)

`useGlobeViewState`'s `useState` initialiser used to call `parseInitialViewState()` with an empty
search (the globe), then a layout effect applied the URL's view. Since 9bd8879 the initialiser
reads the snapshot, so the first render already has the deep-link view. The comment said this
kept static HTML and the first client render equal, which would make it a hydration bug, but
`FootstepsViz` mounts only after `app/page.tsx`'s effect sets `started`, so it never renders on the
server and there is no mismatch. The earlier lost run called it a regression and reverted it;
here the stale comment is corrected instead. The browser pass shows no visible difference.
**[Observed + inferred from code]**

### Browser pass, old vs new builds

Static exports of a4562ff and 9bd8879 (same lockfile) served with the real data (the
`pnpm visual` server and data roots), headless Chromium on the GPU, `?still=1`, four views:
default, Nile 3D with `trees=0&smoke=0`, Rome Grid with `explain=1&coast=1`, Doggerland 3D with
`sky=0&ice=0&pastwater=0&spread=0`. Each view was screenshotted once it held still, then compared
(pixelmatch, threshold 0.1), along with console errors and the `<link rel=preload>` list. The
script and pictures are in the job workspace's `evidence/footsteps/browser/`, not committed.

| View | Pixels differing | Preloads | Console errors |
|---|---|---|---|
| default | **0** | same 5 | same (local-data 404s) |
| Nile 3D, trees and smoke off | **0** | same 4 | same |
| Rome Grid, explain and coast on | **0** | same 5 | same |
| Doggerland 3D, sky/ice/pastwater/spread off | **0** | same 5 | same, plus one transient `ERR_FAILED` in the **old** build |

Preloads are compared without the webpack runtime chunk, whose hash changes with any code change.
The 404s are data missing from the local data folder (`terrain/detail/*`, `grid/adjusted/*`), and
they are identical in both builds. **[Observed]**

Two things seen in **both** builds, so not from the refactor, and not investigated: the Rome
1000 BCE Grid view draws no cells locally ("Cells, whole map 0"; the 21 Nov baseline drew dots),
and its stats panel says "Past water: Basin of Mexico lakes" while looking at Italy.

### Tests

`pnpm --dir footsteps-web test --runInBand`: the whole Jest suite on this branch, run once after the
last edit: 1428 passed, 6 skipped (after rebasing onto `theirgroup`'s 2f39f30 and pinning it: 1459 passed, 6 skipped); `tsc --noEmit` and `lint` clean. Lossy: `tests/test_score_window.py`, `test_faces.py` and
`test_keyframes.py` pass (111, including the real-model test with `LOSSY_FACE_MODELS` set).

## Not done

- 0029's float-vs-int area tie order: noted only.
- Whether new scoring should use the tallest sheet face: a deliberate choice for future work, not
  this review's.
