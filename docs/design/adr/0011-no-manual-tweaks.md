---
id: adr-0011-no-manual-tweaks
type: decision
purpose: "Every file the decoder reads is made by automated encode steps run on the source, with no proper nouns; hand-made data may only be an evaluation label."
scope: ["design", "encode", "decode", "data-provenance"]
non_goals: ["which film is reconstructed", "decoder-side model and strategy choices"]
tags: ["adr", "encode", "name-free", "provenance", "no-manual-tweaks"]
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

The encode also named characters, places and ships throughout (Darth Vader 398 times in
`shots.json`). Research 0021 showed names let the video models draw from their memory of the film
instead of from the encode. Will, 17 Dec: the SW4 encode is to be name-free.

# Decision

**Every file the decoder, stitcher or a post-pass reads is produced by an automated encode step run
on the source film, plus generic, film-independent choices (models, voice bank, prompts, config).
No person, and no agent who looked at the film, its frames or its audio, edits it.**

1. **Allowed inputs to the encoder:** the source file, its subtitle track, and a lookup keyed by the
   film's id (TMDB cast list, stage 3 `--tmdb-id`). The film's id is chosen like the source file is.
2. **Allowed choices:** film-independent ones: which models, the voice bank, prompt text, flags,
   caps. A choice made for one film after looking at it (a style line, a voice per character, a
   cut list) is not allowed; it becomes an encode step or is dropped.
3. **Hand-made data is an evaluation label only.** It may measure an automated step (research
   0045's `labels.json`, 0030's 23 speaker fixes) and never be read by the decoder.
4. **Name-free:** the decoder sees no proper nouns. Names may live inside the encode dir (TMDB
   roster, stage 4's candidates), and the last encode step, `encode.py namefree`, writes the decoder
   bundle with every name rewritten as a generic visual description and characters as neutral ids
   (`p01`, `d01`). Dialogue text is not rewritten: it is the film's spoken words and goes only to TTS.
5. **Voice casting is an encode step**, not a human call: `voice_casting.py` runs on the name-free
   bundle and its `voice_map.json` is used as written. Re-casting means changing the step (prompt or
   bank), never the file.
6. **Fixing an encode output means fixing the step and re-running it.** A wrong line, shot list or
   block is a defect of the stage that wrote it.

The pipeline for a film (research 0050 lists each output with its command):

`stage1 -> stage2 -> stage3 --tmdb-id -> cast -> identity -> stage4 -> costumes -> style ->
namefree --out BUNDLE -> voice_casting.py BUNDLE`

`characters.json` carries `design` (written by `identity`) in place of the hand-set `keep_name`.
The decoder reads both (`manifest.is_design`) so older run dirs decode the same.

# Consequences

- Some quality is given up where the hand fix was better than the step (research 0050 measures each:
  speaker accuracy on the 23 hand lines, cast on 0045's window, costume coverage, identity blocks).
  The answer to a regression is a better step.
- Lines the TTS provider refuses stay silent: `speech_overrides.json` (hand rewordings) is not read
  in a run built under this rule. `scenes.json` (named stitch cuts) is not part of a run.
- The rule is checkable: a run dir holds only the bundle files the encode wrote, and
  `check_ready.py` checks the registry is name-free.

# Alternatives

- **Keep hand fixes but record them.** Rejected: the premise is the compressed form alone, and a
  recorded fix is still information the encoder did not produce.
- **Strip names at decode time only** (the old `strip_character_names` + `keep_name`): rejected, it
  catches registry names only (not "Death Star", "lightsaber"), and `keep_name` was itself a hand
  judgement.
