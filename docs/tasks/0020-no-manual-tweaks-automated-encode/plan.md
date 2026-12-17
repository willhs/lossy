---
id: plan-0020
type: spec
purpose: "Implementation plan for task 0020: replace every hand-made SW4 decoder input with automated, name-free encode stages and rebuild the run's inputs."
tags: ["plan", "encode", "name-free", "star-wars"]
related: ["./task.md"]
---

# No manual tweaks: automated, name-free encode — plan

## Overview

**Primary goal**: a new SW4 run dir whose every decoder input comes from an automated encode
command, with no proper nouns, and `check_ready.py` passing (speech aside).

**Approach**: keep the encoder's named intermediates in an encode working dir on the Mac (names are
useful *inside* the encoder: TMDB roster, stage 4's candidate lists). Add the missing stages
(identity blocks from keyframes, costumes, style line) and finish with a `namefree` stage that
writes the decoder bundle: neutral character ids, Gemini-rewritten text with proper nouns replaced
by generic visual descriptions, `design` flag instead of the hand-set `keep_name`. Voice casting
runs on the bundle, so it sees descriptions only. The bundle is copied to budgie.

## Current state (verified 17 Dec)

| Decoder input (star_wars_iv_v2) | Made by | Hand part |
|---|---|---|
| `shots.json` | stage 1 + 2 (Aug) | none found; 0021-era prompt invited names (398 "Darth Vader" etc.) |
| `characters.json` | stage 3 + hand merge to 26 + 0030 shot fixes + `regen_identity.py` + 23 hand fixes + 18e2855 + 0045 cast pass | roster, shot fixes, block fixes, `keep_name` |
| `speakers.json` | stage 4 via fal + 23 hand fixes | 23 lines |
| `costumes.json` | 0049: agent scene ranges + agent outfit sentences | all ranges, compaction |
| `scenes.json` | hand | 2 cuts (stitch extras only, `stitch.py:1121`) |
| `voice_map.json` | voice_casting proposal, recast by an agent (0030) | all |
| `speech_overrides.json` | agent rewordings of 26 lines refused by fal | all (found by this audit, not in the task) |
| `--style-prefix` | typed by Will | all |

Decoder facts: `keep_name` drives keyframe routing (`keyframes.py:125`), the costume loader
(`keyframes.py:198`), the name strip (`strategies_video.py:205`) and face swap
(`tools/face_swap.py:219`). Dialog text goes only to TTS, never to video prompts.

## Design options (name-free)

| Option | Catches | Cost | Pick |
|---|---|---|---|
| A. Gemini rewrite of every text field, returns only fields it changed | names, places, ships, coinages ("lightsaber") | ~$1 | **yes** |
| B. Regex strip of registry names (the decoder's current strip, moved to encode) | registry names only; misses "Death Star", "lightsaber" | $0 | used as the post-check |
| C. Re-run stage 2 with a no-name prompt | depends on the model's obedience; design names stay | ~$1.30 + hours | no |

Character ids: neutral `p01..` (person) / `d01..` (design), ordered by shot count. Option of
descriptive ids rejected: an id is not a prompt, and a neutral id cannot leak.

## Steer, 17 Dec (Will, e0e0308a)

The name-free stage and the named vs name-free comparison are **dropped**: one generic, automated
process for any movie or show, its output used as written; a post-hoc name strip is its own kind
of bias. Model familiarity with SW4 is accepted and recorded (grep counts only). The `namefree`
stage built before the steer was removed; the run dir is a copy of the encode dir's outputs and
`voice_casting.py` runs on the encode dir. Everything else stands.

## Assumptions

- Existing `shots.json` kept (automated); stage 2 not re-run (task.md).
- TMDB roster allowed (task.md); names stay encoder-side.
- `speech_overrides.json` and `scenes.json` are dropped, not automated: the decoder works without
  them. Refused lines stay silent (reported as a regression).
- Voice casting becomes an automated encode step (`voice_casting.py` on the name-free bundle,
  unedited). A human recast is a manual tweak under the rule.
- Spend ledger lives in a research runner wrapping the encoder's Gemini client (Vertex Flex),
  capped at $10 including measurement calls.
- check_ready and the dry run run on budgie from a scratch copy of this branch, with `--checkout
  ~/projects/lossy` (pulled to main) for the git checks; budgie must be re-pulled after landing.

---

## Phase 1: Rule

- [x] Write `docs/design/adr/0011-no-manual-tweaks.md`
- [x] Add the rule to `AGENTS.md` Guardrails; fix the "casting is a human call" text

## Phase 2: Decoder reads `design`, not names

- [x] `manifest.is_design(char)` (`design` or legacy `keep_name`); use it in keyframes routing,
      costume loader, name strip, face swap
- [x] `voice_casting.py` tolerates no `display_name`
- [x] Tests: a name-free registry routes designs to text and refuses a design costume

## Phase 3: Encode stages

- [x] `encode_stages.py` (new): `identity` (photographic block + design flag per character, from
      its solo keyframes), `costumes` (scene ranges from shot text, one call per scene from frames,
      outfits split by their shot ranges), `style` (one line from sampled keyframes into
      `shots.json` `style_prefix`); `namefree` built then dropped (steer)
- [x] `encode.py` subcommands for the four; cast pass splits a refused batch instead of crashing
- [x] Unit tests for the pure parts (costume range split, identity shot choice, refused-batch split, design routing)
- [x] Run: `uv run python -m pytest tests/ -q -x` — pass

## Phase 4: Rebuild SW4 (Gemini, cap $10)

- [x] Encode dir: shots.json + manifest.json from the Mac encode, keyframes symlinked (read only)
- [x] stage3 --tmdb-id 11 -> cast -> identity -> stage4 -> costumes -> style -> voice_casting (no namefree, steer)
- [x] Copy bundle to `budgie:~/lossy-runs/star_wars_iv_v3` (v2 untouched); encode dir copied beside it

## Phase 5: Measure

- [x] Bundle size xz -9e; grep counts old vs new; speakers on the 23 hand lines; cast on 0045's
      window (labels.json); costume coverage; identity-block checks vs 0030's hand-fix list
      (named vs name-free probe dropped by the steer)
- [x] Research 0050 written

## Phase 6: Ready

- [x] check_ready.py: new dir, style from shots.json, encode-made registry check, no speech progress tolerated,
      native 1280x704 (no `--ltx-one-stage`)
- [x] 0048 launch command updated
- [x] Run check_ready on budgie: 0 FAIL except speech

## Phase 7: Wrap

- [ ] Commit; envelope
