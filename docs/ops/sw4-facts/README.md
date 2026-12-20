---
id: sw4-facts-and-limits-sheet
type: reference
purpose: "One-page facts and known-limits sheet to publish with the Star Wars IV reconstruction: bundle size, ratio, models, the no-manual-tweaks rule, and the limits we know of, with every number cited and the final-run blanks marked."
scope: ["ops", "publishing", "sw4"]
non_goals: ["wording or posting (Will's)", "new measurements", "run files or footage (public repo)"]
tags: ["publishing", "facts", "limits", "sw4"]
related:
  - "research/0050-sw4-automated-name-free-encode/README.md"
  - "research/0051-speaker-gate-strategy-memo/README.md"
  - "research/0021-training-data-contamination/research.md"
  - "research/0052-sw4-v7-pre-render-defects/README.md"
  - "research/0054-sw4-money-sheet/research.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# SW4 facts and known limits (draft, 21 Dec 2026)

Vision alignment: Have an online presence. Facts only: wording and posting are Will's. Numbers
were taken on the `star_wars_iv_v7` run dir (budgie, split dialog + voice map of 20 Dec) before
the render. **[BLANK: ...]** marks what the final run fills. Tags: **[script]** = printed by
`bundle_size.py`; **[doc]** = read from the cited note, not re-measured here.

## 1. Bundle size and ratio

Re-run: `uv run python docs/ops/sw4-facts/bundle_size.py RUN_DIR --source media/star_wars_iv.mp4 --table`
(tar of the decoder's input files in name order, xz -9e; same method as research 0050, which got
458,072 B for v3).

| File | Raw B | xz -9e B |
|---|---:|---:|
| shots.json (2,070 shots, dialog, style line) | 4,312,260 | 442,572 |
| characters.json | 53,079 | 6,312 |
| costumes.json | 193,555 | 7,656 |
| speakers.json | 223,471 | 6,136 |
| voice_map.json | 535 | 352 |
| **Bundle (tar)** | 4,782,900 | **461,064** |

- Source film: 124.7 min, 632,378,356 B (the encoded Blu-ray file). **Ratio about 1,372 : 1** by
  file size (632,378,356 / 461,064) **[script]**; about 3.7 KB of bundle per source minute, 223 B per shot.
- The bundle is the decoder's *only* film-derived input besides model weights (`keyframes` and
  frames are drawn at decode time from it). Not counted: the decoder code, model weights, and the
  fixed voice bank.
- **[BLANK: final bundle size]** re-run the script on the run dir the render actually used; the
  figure above moves if the film is re-encoded (research 0055 covers a pending re-encode).
- **[BLANK: final voice map size]** v7's is 535 B raw / 352 B xz, 18 voices (17 speakers + narrator,
  15 male and 2 female speakers, `voice_casting.py`; 3 characters silent) **[script, doc: 0048]**.
  The final run's `voice_map.json` fills this.

## 2. Models and how each is used

All from the code and the launch page (`docs/research/0048-sw4-dress-rehearsal/README.md`,
`config.py`, `strategies_video.py`) **[doc]**.

| Step | Model |
|---|---|
| Encode: shot descriptions, cast, identity, costumes, style, speaker attribution, voice casting | Gemini (`gemini-3.1-flash-lite` on Vertex AI for the v7 encode; `config.ENCODE_MODEL` default `gemini-2.5-flash-lite`) |
| Keyframes (first frames for shots with people) | FLUX.2 klein 4B fp8, self-hosted on the render pod |
| Video | LTX-2.5 22B distilled (int8), native 1280x704, `runpod-ltx25-keyframe` strategy |
| Ambience | LTX-2.5's own soundtrack (`--audio-strategy native`) |
| Dialogue | ElevenLabs Turbo v2.5 via fal, one stock voice per speaker from `voice_map.json` |
| Face scoring (checks only) | YuNet + SFace |

Whether a face-swap post-pass (HyperSwap, research/non-commercial weights) is applied to the
published cut is **[BLANK: yes/no, set by the run job]**; swapped footage is never committed.

## 3. The rule: no manual tweaks (ADR 0011)

Every file the decoder, stitcher or a post-pass reads is made by one generic, automated encode
step run on the source film, plus film-independent choices (models, voice bank, prompts, flags).
No person, and no agent who has looked at the film, edits a run's inputs. Hand-made data is used
only as an evaluation label. To fix an output, fix the step and re-run it (ADR 0011). Earlier
runs did use hand fixes (23 identity fixes, 23 speaker lines, a drawn costume file, two stitch
cuts); research 0050 audited and replaced each with an automated step.

## 4. Known limits

1. **Speakers (who says each line).** Held-out accuracy of the speaker step is about 26 of 35
   hand-labelled lines (74%; 95% interval about 57-88%) **[doc: 0050 task 0024, 0051]**. 35 lines
   cannot tell 26 from 28 (0051). A wrong speaker only changes which stock voice reads the line;
   not the picture. 11 lines go to characters with no voice and use the narrator's voice
   (`commander_1`, `general_motti`, `general_taggi`, `gold_leader`) **[doc: 0048, before the split]**.
   **[BLANK: film-wide speaker accuracy, task 7d9c888b]**
2. **Roster gaps.** The character list is 20 entries. Uncle Owen, Wedge, Gold squadron and Taggi are
   not in the automated roster, so another character stands in on those shots (36 for Owen, mostly
   Obi-Wan) **[doc: 0050 (b), 0052]**. 0052 counts at least 201 shots with a wrong person in the
   cast list (lower bound, eye-labelled). **[BLANK: whether the final encode fixed this, from the
   re-encode's cast pass]**
3. **Training-data contamination.** Star Wars is the most contaminated plausible choice: the
   describe model once named a visibly female hologram "Obi-Wan Kenobi" from world knowledge, and
   that one noun reached the rendered video as a hooded figure that read as Vader. The fix is the
   prompt (it no longer invites naming) and a name strip at decode time. A control on a
   less-famous title (Better Call Saul) showed naming drift there too, so it is not Star Wars only
   **[doc: 0021]**. Proper nouns are still in the run files (e.g. 398 "Darth Vader" in
   `shots.json` v3, 0050); recorded, not stripped by hand (ADR 0011).
4. **Characters keep a look, not an identity.** Costume lines vary between shots; face
   consistency is reference-guided, not locked (0035, 0041 per 0050/AGENTS). Droids and armour go
   to text-only prompts: 1,061 shots **[doc: 0052]**.
5. **Not a copy.** Output is a generative reconstruction from about 461 KB of text and a model's
   own priors; it will not match the film frame for frame, and a famous film is partly rebuilt
   from the model's memory.
6. **Tests of the whole thing at length are thin.** An end-to-end full-length run had never been
   done before this one (longest earlier run ~27 min); render time and cost at film scale were
   forecast, not measured **[doc: 0054]**.

## 5. Cost and time

- Forecast render: about 62-72 pod-hours; RunPod about $37-45 (secure A6000/A40) or $20-25
  (community); speech about $2.7 **[doc: 0054, inferred, never measured on SW4]**.
- **[BLANK: final total cost]** from the supervisor's final spend line (`capped_run.log`) plus fal's
  speech charge and the encode ledger.
- **[BLANK: final wall time and clip count]** from the run's progress file.

## 6. Where each number comes from

| Number | Source |
|---|---|
| Bundle, ratio, per-minute | `bundle_size.py` on `budgie:~/lossy-runs/star_wars_iv_v7` (5 files) |
| Source duration and size | ffprobe on `media/star_wars_iv.mp4` (script) |
| 458,072 B (v3) | research 0050, measure (a) |
| Speaker 26/35, intervals | research 0050 (task 0024), 0051 section 1 |
| Roster 20, Owen 36 shots, 201 wrong cast | research 0050 (b), 0052 |
| Contamination | research 0021 findings 1-3 |
| Cost, hours | research 0054 |
| Models | `config.py`, `strategies_video.py`, 0048 launch page |
