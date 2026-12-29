---
id: running-the-pipeline
type: runbook
purpose: "Commands for running the whole pipeline and each stage by hand."
scope: ["ops", "cli"]
non_goals: []
tags: ["cli", "pipeline", "runbook"]
related: ["../design/key-files.md", "runbook.md"]
---

## Purpose

The command reference moved out of `AGENTS.md` to keep it under its 8 KB budget. Stages that call an API need keys: see "Secrets" in `AGENTS.md`.

## Full pipeline and stages

```bash
# Full pipeline (checks keys, FFmpeg and the RunPod SSH key before the first stage)
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance

# Dry run (preview commands)
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance --dry-run

# Skip encoding (re-run decode+stitch only)
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance --skip encode1 encode2
```

### Individual stages

```bash
# Encode
uv run python encode.py stage1 media/film.mp4 -o output/film
uv run python encode.py stage2 output/film

# Stage 3: character registry (unsupervised — no TMDB)
uv run python encode.py stage3 output/film

# Stage 3: TMDB-seeded (recommended for movies)
# Requires TMDB_API_KEY (see "Secrets"). Get a free key at themoviedb.org/settings/api.
# Find the TMDB ID on themoviedb.org (e.g. Star Wars IV = 11)
uv run python encode.py stage3 output/film --tmdb-id 11
uv run python encode.py stage3 output/film --tmdb-id 60059 --tmdb-type tv  # TV series

# After stage 3, before stage 4 (ADR 0011): per-shot cast, identity blocks, costume lines
uv run python encode.py cast output/film
# Did not help on Gemini or Claude (research 0063), leave off: describe people first, then match them to the registry
uv run python encode.py cast output/film --describe-first
uv run python encode.py identity output/film
uv run python encode.py costumes output/film

# Stage 4: speaker attribution (dialog line -> character, speakers.json); refuses to run before costumes
uv run python encode.py stage4 output/film
# Better, on Claude: show it the shots and let it name anyone in the registry (research 0070; not measured on Gemini).
# Do not run `voices` after it: that step overturned right picks.
uv run python tools/claude_encode.py encode.py stage4 output/film --scene
# Stopped part-way? Run it again: paid batches are kept in speakers_pass.json until all are answered.

# Any encode step under a Gemini spend cap (holds each call's estimate, then books the real cost)
uv run python docs/research/0050-sw4-automated-name-free-encode/run_encode.py \
    --ledger output/film/ledger.jsonl --cap 10 -- encode.py stage4 output/film

# Any encode step on the Claude subscription instead of Gemini ($0; not `voices` without --no-ask, which needs audio)
uv run python tools/claude_encode.py encode.py cast output/film --batch 20 --workers 4
uv run python tools/claude_encode.py encode.py check-text output/film --workers 4   # shot texts against frames

# Per-character voice map + short samples (used as written; re-cast by changing the step, ADR 0011)
uv run python voice_casting.py output/film --sample

# Decode (generate clips)
uv run python decode.py output/film --strategy fal-seedance

# A RunPod decode of more than 20 clips needs the spend cap (or --unsupervised)
uv run python tools/capped_run.py --cap 5 --output-dir output/film -- \
    uv run python decode.py output/film --strategy runpod-ltx25

# Resumed after the encode files or flags changed? It lists the finished shots that differ and stops.
# render: make them again (paid; old clips move to set_aside/). keep: leave them, render only the rest
# LOSSY_CHANGED_SHOTS=render|keep says the same to a decode something else starts
uv run python decode.py output/film --strategy fal-seedance --changed-shots render

# Stitch (combine clips into final video). Stops if a shot has no clip; --allow-missing makes the film anyway
uv run python decode.py output/film --strategy fal-seedance --stitch
```
