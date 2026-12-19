---
id: plan-0021
type: spec
purpose: "Implementation plan for stage 4 who-is-who clauses and the per-line audio voice pass (research 0050 gate B)."
tags: ["plan", "encode", "stage4", "speakers", "audio"]
related: ["./task.md"]
---

# Stage 4 who-is-who + per-line audio pass: implementation plan

## Overview

**Primary goal**: gate B on the 35 reliable lines (right >= 28, swaps <= 3), measured, not tuned.

**Approach**: one new module, `speaker_voices.py`, owns "how do we tell speakers apart":

1. `CharacterTraits` parsed from each `characters.json` description (no model): sex, age text +
   band, build, hair. `who_is_who(char, costume)` renders the stage-4 candidate clause.
2. `VoiceTraits` per line from Gemini (audio of line +/- 1 s): sex, age band, accent,
   same-voice-as-previous. Cached per line in `voice_traits.json` (resumable).
3. `pick_speakers(...)`: pure function, film order, makes the pick from the text pick, the voice
   traits and the candidate list.

## Current State Analysis

- `encode.py:1930-1937`: candidate text is `name (description[:60])`.
- `encode.py:1864`: `_candidate_characters_for_line(..., pad)`; research 0050 gate A ran pad 2.
- `encode.py:429`: `extract_audio(video, out)` -> `out/audio.wav` (16 kHz mono).
- `costumes.json`: `{"scenes": [{first_shot, last_shot, costumes: {name: sentence}}]}`, shot
  indexes (not list positions).
- Descriptions of people open "A real man, early 20s. He has a slim build ..." (v4).
- `run_encode.py` books every token at the text price; audio input is priced higher
  ($0.50/M vs $0.25/M on Vertex for flash-lite, Vertex pricing page via search, 19 Dec), and its
  estimate counts any inline part as an image.

## Data shapes

```python
@dataclass(frozen=True)
class CharacterTraits:      # from the description, no model
    name: str; display_name: str; design: bool
    sex: str | None          # "male" | "female" | None (design, or not stated)
    age: str | None          # the description's own words, "early 20s"
    age_band: int | None     # 0 child, 1 teen, 2 young adult (20s), 3 adult (30-49), 4 older (50+)
    build: str | None; hair: str | None

@dataclass(frozen=True)
class VoiceTraits:          # from the line's audio, one Gemini read
    sex: str                 # "male" | "female" | "unclear"
    age_band: int | None
    accent: str
    same_as_previous: bool | None   # None = unclear / first line
```

Invariant of the pick: the result is one of the line's candidates, the text pick, or "narrator";
never a name outside the registry.

## Pick rule (code, no model)

```
fits(c)  = c is design, or (sex unknown either side or equal) and (age unknown or |band diff| <= 1)
same     = voice.same_as_previous
if same is True and prev in (cands + ["narrator"]) and (prev == "narrator" or fits(prev)): prev
pool     = [c in cands if fits(c)] minus prev when same is False
text pick in pool -> text pick; else pool[0] (line's own shots first); else text pick
```

## What we're NOT doing

Step 4 (stronger model); RunPod/fal; any per-film or per-label constant.

## Assumptions

- Build/hair/age are read with regexes from the description: generic English patterns, not
  fitted to the labels; a description that does not match gives `None` and the clause is shorter.
- Design characters (droids, armour, creatures) get the description's first sentence cut at 80
  chars, and fit any voice (their voices are not described).
- Age leniency of one band either side: a voice-age read is coarse; strict matching would drop
  true speakers. Han (30s) and Luke (early 20s) both fit a "young adult" or "adult" voice, so
  they are told apart by turn-taking, not age. Stated, not tuned.
- Each audio batch (20 lines) starts with the previous line's clip as context so the first line's
  "same voice as previous?" has its reference.
- `voices` keeps stage 4's text output as `speakers_text.json` (written once) and always reads the
  text picks from there, so a re-run is idempotent and never feeds on its own output.
- Ledger books audio input tokens at $0.50/M (Vertex global, flash-lite) from the reply's modality
  breakdown, and reserves audio parts at bytes/1000 tokens (32 tokens/s, 32 kB/s of 16-bit 16 kHz).

---

## Phase 1: Step 2, who is who

- [ ] `speaker_voices.py`: `CharacterTraits`, `traits_of`, `costume_at`, `who_is_who`
- [ ] `encode.run_stage4` uses `who_is_who` with the scene costume of the line's first shot
- [ ] Tests `tests/test_speaker_voices.py` (traits parse, clause, costume lookup); stage 4 prompt test
- [ ] Run: `uv run python -m pytest tests/test_speaker_voices.py tests/test_encode.py -q` - pass

## Phase 2: Step 3, audio voice traits + pick in code

- [ ] `VoiceTraits`, `parse_voice_reply`, `clip_wav`, `batches`, `fits`, `pick_speakers`
- [ ] `run_voices(args)` + `encode.py voices OUTPUT --video V --candidate-pad N --workers W`
- [ ] `run_encode.py`: audio-modality price and estimate
- [ ] Tests for parse, clip, batches, fits, pick (turn-taking), run_voices with a fake client
- [ ] Run: `uv run python -m pytest tests/test_speaker_voices.py tests/test_encode.py tests/test_speaker_errors.py -q` - pass

## Phase 3: Paid run (cap $0.50)

- [ ] sw4_v5 from budgie v4, fresh ledger; extract audio
- [ ] `stage4 --candidate-pad 2` -> measure (step 2 alone)
- [ ] `voices --candidate-pad 2` -> measure (steps 2+3)
- [ ] `voice_casting.py`; rsync to `budgie:~/lossy-runs/star_wars_iv_v5`; `speaker_errors.py --pad 2` there

## Phase 4: Wrap

- [ ] Research 0050 addendum: right/35, swaps, not_cand, gate B, spend
- [ ] AGENTS.md key-files line for `speaker_voices.py` / `encode.py voices`
- [ ] Commit

## References

- Task: `docs/tasks/0021-stage4-per-line-audio-pass/task.md`
- Research 0050 sections 4-5 (17-19 Dec 2026); ADR 0011
