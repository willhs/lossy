---
id: task-0024
type: spec
purpose: "Split two-speaker subtitles into per-turn dialog lines and run held-out evaluation of the v7 speaker rule."
status: done
created: 2026-12-19
steady_task: 02498409-a994-42ce-9ab8-564c34fc1056
---

# 0024: SW4 speakers: split two-speaker subtitles, held-out check of the v7 rule, gate B

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV).

## Goal

Say honestly whether speaker attribution for SW4 passes research 0050's gate B (right >= 28 of 35
reliable lines, swaps <= 3), with held-out numbers next to in-sample ones.

## Context

Task 0023 (v7): 27/35, swaps 4. The seeding rule was chosen on a probe that saw the same 35 labels,
so 27 is an upper estimate. One remaining swap (977) is a subtitle holding two speakers
("- Are you safe? - For the moment."); 115 of SW4's 1,298 subtitles are like it, and one name per
line cannot be right for both halves (nor can one speech voice).

## Scope

### Must do

1. Held-out check: re-score the v7 rule family with leave-one-out over the 35 labels (rule params
   chosen without the held-out line); also report the 21 window-1 lines (doubtful labels, never
   used to choose). Held-out number next to 27.
2. Split two-speaker subtitles into two dialog lines before stage 4 (stage 2 for new encodes; a
   migration subcommand for an existing encode), embed each half separately (local, $0). Tests.
3. Run as `sw4_v8` (a copy of v7), rsync to `budgie:~/lossy-runs/star_wars_iv_v8`,
   `speaker_errors.py --pad 2` vs v2 labels; right/swaps/not_cand vs v6/v7, in-sample and held-out.
4. Research 0050 addendum with go/no-go for gate B, saying whether a pass is held-out or in-sample.

### Won't do

- No paid calls (no Gemini, no `voice_casting.py`). No manual tweaks, no name stripping, no
  per-film rules. No footage/audio/LAN addresses in git. v2-v7 untouched. Job 08db840b not launched.

## Acceptance

- [x] Tests for the split and the migration remap (`tests/`)
- [x] Held-out (LOO) number for v7 and v8 in research 0050
- [x] `sw4_v8` on budgie, numbers in research 0050 with a go/no-go stating held-out vs in-sample
