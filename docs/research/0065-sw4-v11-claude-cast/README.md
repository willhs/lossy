---
id: 0065-sw4-v11-claude-cast
type: note
purpose: "The whole film's cast list made again by Claude on the subscription ($0, sw4_v11), then every shot checked against v10, 0061's ready bars and the paid Gemini answers of 0063. Rules set first."
scope: ["research", "encode", "cast", "star-wars"]
tags: ["research", "cast", "characters", "opus", "no-manual-tweaks", "star-wars"]
related:
  - "research/0061-sw4-v10-full-cast-check/README.md"
  - "research/0063-describe-first-cast-trial/README.md"
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "design/adr/0011-no-manual-tweaks.md"
---

# The whole film cast again by Claude (sw4_v11)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `adb53645`. Spend **$0** by Will's decision of 26 Dec 2026: Claude on the subscription, no
paid call of any kind, no render.

## Rules (committed before any v11 answer)

- **Cast step:** `encode.py cast --batch 20` (one call, prompt v2, 4 frames a shot) from stage 3's
  registry (`characters.pre_cast.json`, key `5201a8f4dd27`, the one v10 and 0063 used), through
  `tools/claude_encode.py`. `--describe-first` off. Used as written.
- **Later steps** (identity, costumes, stage 4, voices, style, voice casting) run the same way with
  v10's flags, or not at all if one needs audio or a paid model.
- **Check:** `tools/cast_check.py --sample 2070 --seed 0` on v11, unchanged, and 0061's groups and
  flag rules (pilots apart).
- **Ready bars (0061):** (a) under 5% of shots with a confirmed main-character error; (b) Han missing
  from under 10% of the shots he is seen in; (c) no main character with over 10% wrong names.
- **Frame check:** every main-character flag, marked real, false or can't tell. Can't tell never counts
  as real, and the bars are also given on raw flags, where it does.
- **Independent check:** v11 against `gemini-3.8-flash`, one call (0063), on its 260 shots, main names.
  I look at the frames of every shot where they differ, or 40 drawn at random (seed 65) if more.
- **Shots that used to be right:** of the shots where v10 had no main flag in 0061, those whose main
  names changed in v11. I look at all, or 40 drawn at random (seed 65) if more.
- **Unnamed people:** count the shots with General Dodonna or a pilot and no such name in v11.
- **Weakness known in advance:** the cast, the check and my eye are all Claude Opus. Only the
  Gemini comparison is independent, on 260 shots picked where v10 failed.
