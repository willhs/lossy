---
id: adr-0011-no-manual-tweaks
type: decision
purpose: "Every file the decoder reads is made by one generic, automated encode process run on the source; hand-made data may only be an evaluation label."
scope: ["design", "encode", "decode", "data-provenance"]
non_goals: ["which film is reconstructed", "decoder-side model and strategy choices"]
tags: ["adr", "encode", "provenance", "no-manual-tweaks"]
related: ["research/0050-sw4-automated-name-free-encode/README.md", "research/0021-training-data-contamination/research.md", "research/0030-sw4-full-run-preflight/research.md", "research/0049-film-wide-costume-lines/research.md"]
---

# Context

The project's premise is that a film is regenerated from its sub-1 MB compressed form. By Dec 2026
the Star Wars IV run read several files a person or an agent had shaped by looking at the film: a
hand-merged cast roster and shot fixes, 23 hand fixes to identity blocks, 23 hand-checked speaker
lines, an agent-drawn costume file, two hand-picked stitch cuts, a typed style line, an agent recast
of the voices and agent rewordings of 26 refused lines (audit 15 Dec, research 0050). Each one made
the reconstruction better, and each one put knowledge into the "compressed form" that the encoder
did not produce. Will, 15 Dec 2026: "no manual tweaks allowed".

# Decision

**Every file the decoder, stitcher or a post-pass reads is produced by one generic, automated
encode process run on the source film, plus film-independent choices (models, voice bank, prompts,
config). No person, and no agent who looked at the film, its frames or its audio, edits it.**

1. **Allowed inputs to the encoder:** the source file, its subtitle track, and a lookup keyed by the
   film's id (TMDB cast list, stage 3 `--tmdb-id`). The film's id is chosen like the source file is.
2. **Allowed choices:** film-independent ones that would be made the same for any movie or TV show:
   which models, the voice bank, prompt text, flags, caps. A choice made for one film after looking
   at it (a style line, a voice per character, a cut list) is not allowed; it becomes an encode
   step or is dropped.
3. **Hand-made data is an evaluation label only.** It may measure an automated step (research
   0045's `labels.json`, 0030's 23 speaker fixes) and is never read by the decoder.
4. **The encode's output is used as written.** No post-hoc correction pass tuned to the film, and
   no post-hoc name strip at encode time (Will, 17 Dec: such a strip is its own kind of bias).
   Names the describe pass writes stay in `shots.json` and `characters.json`; the models' memory of
   a famous film is an accepted, recorded limitation (research 0021, 0050).
5. **Voice casting is an encode step**, not a human call: `voice_casting.py` writes
   `voice_map.json` and it is used as written. Re-casting means changing the step (prompt or bank).
6. **Fixing an output means fixing the step and re-running it.** A wrong line, shot list or block
   is a defect of the stage that wrote it.

The process for a film (research 0050 lists each run file with its command):

`stage1 -> stage2 -> stage3 --tmdb-id -> cast -> identity -> costumes -> stage4 -> style ->
voice_casting.py`

(`costumes` moved ahead of `stage4`, which refuses to run without `costumes.json`; corrected 23 Dec 2026.)

`characters.json` carries `design` (written by `identity` from the frames) in place of the hand-set
`keep_name`. The decoder reads both through `manifest.is_design`, so older run dirs decode the same.

# Consequences

- Some quality is given up where a hand fix was better than the step (research 0050 measures each:
  speaker accuracy on the 23 hand lines, cast on 0045's window, costume coverage, identity blocks).
  The answer to a regression is a better step, made for every film.
- Lines the TTS provider refuses stay silent: `speech_overrides.json` (hand rewordings) is not in a
  run built under this rule. `scenes.json` (named stitch cuts) is not part of a run.
- The rule is checkable: `check_ready.py` fails a run dir that holds a known hand-made file or a
  registry without encode-made `design` flags.

# Alternatives

- **Keep hand fixes but record them.** Rejected: the premise is the compressed form alone, and a
  recorded fix is still information the encoder did not produce.
- **A name-free encode (a stage that rewrites proper nouns).** Built and dropped the same day (Will,
  17 Dec): it is a film-tuned correction of the encode's own output, not part of one generic process.
