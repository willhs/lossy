# Agent Guidelines

This file is `.gent/rules.md`; `AGENTS.md` is a symlink to it, so edit `.gent/rules.md`. Keep it under 8192 bytes (`wc -c < AGENTS.md`): every job session loads all of it. Put module detail in `docs/design/key-files.md`, commands in `docs/ops/running-the-pipeline.md`.

## Project Overview

lossy is a Python CLI pipeline that encodes films into text descriptions and decodes them back into video using AI generation. Three standalone scripts: `encode.py`, `decode.py`, `pipeline.py`. Dependencies are managed with uv (`pyproject.toml` + `uv.lock`); run `uv sync`.

## Architecture

- **Stateless CLI stages** (ADR-002): each stage reads/writes files on disk, no shared state
- **Strategy pattern** for video generation backends in `decode.py`
- **`pipeline.py`** is a thin subprocess orchestrator -- it does NOT import from encode/decode
- Compare tool is browser-based (`tools/compare.html` served by `tools/serve.py`)

## Key Files

One line each; flags, measurements and research pointers are in `docs/design/key-files.md` (read the entry before changing a module).

- `encode.py` -- encoder CLI: stage1 shots+keyframes, stage2 prompts, stage3 character registry (`--tmdb-id` seeds it from TMDB), stage4 speaker attribution, `cast`, `identity`, `costumes`, `style`, `voices`, `sight`, `voice-embed`, `split-dialog`. Order: `stage1 -> stage2 -> stage3 --tmdb-id -> cast -> identity -> costumes -> stage4 -> style -> voice_casting.py` (`stage4` refuses without `costumes.json`)
- `encode_stages.py` -- the `identity`, `costumes` and `style` stages (ADR 0011, research 0050)
- `text_check.py` -- `check-text`: shot texts against their frames, wrong ones described again (research 0069; after `cast` and `identity`)
- `cast_match.py` -- prompts and join of the two-call cast (`cast --describe-first`, off by default, research 0063)
- `voice_casting.py` -- per-character voice map (`voice_map.json`), used as written
- `speaker_scene.py` -- `stage4 --scene`: speakers from shots, lines around and the whole registry; then skip `voices` (research 0070)
- `speaker_voices.py`, `speaker_sight.py`, `dialog_turns.py` -- speaker attribution from voice, sight and split turns (research 0050 addenda)
- `decode.py` -- decoder CLI, run loops, re-exports public symbols; `--dry-run`, `--ab-manifest`, `--costume-file`, `--stitch`
- `clip_records.py` -- what each clip was made from, and the resume check
- `strategies_video.py`, `strategies_audio.py` -- video and audio/speech generation strategies
- `keyframes.py`, `ingredients.py` -- keyframe-first continuity and Ingredients IC-LoRA sheets (opt-in strategies, research 0029)
- `faces.py` -- the one place "which face in this frame is this character" is decided; `tools/face_swap.py` is its post-pass
- `prompt_format.py` -- prompt formatting (CAMERA_TERMS, model variants)
- `runpod_pod.py` -- shared RunPod pod lifecycle (`RunPodSession`). Invariant: every path that abandons a pod terminates it; a timed-out ComfyUI job is cancelled; `_owned_pod_ids` is append-only. Every RunPod strategy builds on it
- `pod_ssh.py`, `runpod_account.py`, `pod_journal.py` -- pod ssh keys, the RunPod account queries (only place that asks; `tools/runpod_door_check.py` enforces it; unknown is never "gone"), the pod ownership journal (ADR 0010)
- `manifest.py` -- on-disk filename conventions, `shots.json` v2 schema, encode fingerprints
- `pass_progress.py` -- resume state for generation passes (`PassProgress`, `FailureStop`)
- `config.py` -- `.env` loading, Gemini model ids, strategy registries. `LOSSY_GEMINI_BACKEND=vertex` routes encode calls through Vertex AI (default `aistudio`). Build Gemini clients only with `config.gemini_client` (the spend cap wraps it)
- `tools/capped_run.py` -- supervisor with a hard spend cap and pod sweep; use it for any long `decode.py` run (`--output-dir <decode output dir>`, which also keeps the cap across relaunches); `decode.py` refuses a RunPod render over 20 clips without it or `--unsupervised`
- `tools/` -- `pgs_to_srt.py` (bitmap subtitles to SRT), `fidelity.py`, `cast_check.py`, `speaker_score.py`, `seam_ratio.py`, `serve.py`, `claude_encode.py` (encode steps on the Claude subscription, $0)
- `tools/rules_check.py` -- fails a saved result reused by name, a half-written file, a swallowed failure or an unlisted paid call; write files with `manifest.writing`. Manager runs it
- `stitch.py` (FFmpeg stitching), `eval.py` (evaluation CLI), `pipeline.py` (orchestrator)

## Running the Pipeline

```bash
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance            # full
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance --dry-run  # preview
uv run python encode.py stage3 output/film --tmdb-id 11   # one stage; needs TMDB_API_KEY
uv run python decode.py output/film --strategy fal-seedance --stitch
```

Every stage's command, and `--skip`: `docs/ops/running-the-pipeline.md`. API stages need keys: see "Secrets".

## Running Tests

```bash
uv run python -m pytest -v
```

Use `uv run` (or an activated `uv sync`'d venv): a bare system `python -m pytest` fails at collection (`No module named 'scenedetect'`). Tests use mocks for external APIs; no real API calls.

## Workflow

- Prefer worktrees or task-specific branches for multi-file edits.
- Run tests and linters before handing work back: `python3 tools/check.py` runs them all.

## Documentation

- Preserve doc front matter (`id`, `type`, `purpose`, scope, tags, etc.) and keep sections aligned with the docs guide.
- Validate front matter with `uv run python tools/docs_lint.py` (schema: `docs/front-matter-schema.json`).
- Docs workflows and permissions: `docs/AGENTS.md`.

## Guardrails

- **No manual tweaks (ADR 0011).** Every file the decoder, stitcher or a post-pass reads is made by an automated encode step run on the source film, plus generic film-independent choices (models, voice bank, prompts, flags). No person, and no agent who has looked at the film, its frames or its audio, edits a run's inputs: not a shot list, identity block, speaker, costume line, style line, voice or cut. Hand-made data may be used only as an evaluation label to measure a step. To fix an output, fix the step and re-run it. One generic process for any film or show: its outputs are used as written, names included (no post-hoc name strip of run files; the decoder's own automated person-name strip at prompt time stays, Will 20 Dec 2026; model familiarity with a famous film is a recorded limitation, research 0050, which lists each run file and the command that makes it).
- Respect human-owned files flagged in `docs/philosophy/`.
- Keep generated content ASCII unless the project explicitly opts in.
- Do not add new dependencies without discussion; when agreed, add them via `uv add` so `pyproject.toml` and `uv.lock` stay in sync.
- Public repo: `tools/public_repo_check.py` stops media files and LAN addresses. No library titles: nothing checks that.

## Secrets

Keys live in the 1Password vault `proj-lossy`, one item per key, value in the `credential` field: `FAL_KEY`, `GEMINI_API_KEY`, `HF_TOKEN`, `REPLICATE_API_TOKEN`, `RUNPOD_API_KEY`, `TMDB_API_KEY` (e.g. `op://proj-lossy/FAL_KEY/credential`). `.env.tpl` (committed) holds only `op://` references; `.env.sw4.tpl` is the SW4 run's two-key subset on budgie's `lossy-budgie` vault (research 0048). Run anything that needs a key, in a Manager job (dispatched with `secrets=true`) or on the Mac (prompts 1Password), with:

- `uv run python tools/with_keys.py <command>`
- `uv run python tools/with_keys.py --check` -- each key `set`/`MISSING` (never a value) and whether Google default credentials load. Run it before parking on missing credentials: keys are not in the shell until `op run`.

In a job, don't call `op run` directly (it swaps `HOME`, hiding `~/.ssh` and the Google credentials) or `op-scope` (refused inside jobs). Never write a resolved key to a file or print it. Don't regenerate a secret-bearing `.env` with `op inject`; the old plaintext `.env` is being retired (Nov 2026).
