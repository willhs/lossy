# lossy

A "lossy codec" for films: encode a video into text descriptions, then decode those descriptions back into video using AI generation models. The result is a reconstructed film that has been "compressed" through natural language.

[![Original vs reconstruction — Moria, The Fellowship of the Ring](https://willhs.me/lossy/demos/lotr-moria-compare-poster.jpg)](https://willhs.me/posts/1mb-movie/)

A feature film becomes ~2,000 shot descriptions (~320KB xz'd — under 1MB of text), then regenerates for ~$30 of rented GPU time: Wan 2.2 (now superseded by LTX-2.5 as the recommended model, see `docs/research/0025-video-model-refresh-nov-2026/`) self-hosted on a RunPod A6000 at ~$0.33/hr, with MMAudio (SFX) and MusicGen (score) co-hosted on the same pod. The describe pass (Gemini Flash-Lite over ~10,000 sampled frames) costs about $1 per film.

Write-up with results and example reconstructions: [1mb movie](https://willhs.me/posts/1mb-movie/).

## Pipeline

```
Source Film -> [Encode] -> Scene Manifest (JSON) -> [Decode] -> Reconstructed Film
                                                        |
                                                   [Compare] -> Side-by-side view
```

### Stages

1. **Encode Stage 1** -- Shot detection + keyframe extraction (PySceneDetect, FFmpeg)
2. **Encode Stage 2** -- Metadata enrichment + prompt generation (optical flow, YAMNet audio classification, Gemini vision)
3. **Decode** -- Generate video clips from prompts (swappable strategy)
4. **Audio** -- Generate per-shot audio from sound descriptions (optional, swappable strategy)
5. **Stitch** -- Speed-adjust and concatenate clips into final output, mux audio if available

### Strategies

| Strategy | Backend | Duration control | Cost |
|---|---|---|---|
| `runpod-ltx25` | RunPod LTX-2.5 (self-hosted, distilled int8, two-stage, conv VAE) — character identity + I2V chaining + native audio in the clip | Variable, 25fps | Hourly GPU rate, ~$15/film on a community A6000 (research 0025) |
| `runpod-ltx25-keyframe` | Current continuity path (`keyframes.py`). As `runpod-ltx25`, but each human-character shot starts from a first frame drawn by FLUX.2 klein 4B from the character's sheet (`--keyframe-generator pod\|fal`, default `pod` unloaded before LTX loads; research 0029, 0030); other shots decode from text. `--dry-run` prints the plan | `runpod-ltx25` cost (+ ~10 s/frame on pod, or `--keyframe-fal-cap` on fal) |
| `runpod-ltx25-ingredients` | Research arm (`--ab-manifest` only, `ingredients.py`): guides shots with LTX-2.5 Ingredients IC-LoRA (`HF_TOKEN` required). Not recommended (research 0035 addendum) | Variable, 25fps | Hourly GPU rate |
| `runpod-ltx2` | RunPod LTX-2 (self-hosted, distilled FP8) — character identity + I2V long-shot chaining (superseded by `runpod-ltx25`) | Variable, 25fps | Hourly GPU rate, ~$0.006/shot marginal at 1280x704 |
| `runpod-wan22` | RunPod Wan 2.2 TI2V-5B (self-hosted) — character identity + I2V long-shot chaining | Variable, 24fps | Hourly GPU rate |
| `runpod-wan` | RunPod Wan 2.1 (self-hosted) | Fixed ~5s | Hourly GPU rate |
| `runpod-wan-enriched` | As `runpod-wan`, with character descriptions injected into prompts | Fixed ~5s | Hourly GPU rate |
| `runpod-vace` | RunPod Wan VACE (self-hosted) — reference-portrait conditioning | Fixed ~5s | Hourly GPU rate |
| `replicate-wan` | Replicate Wan 2.2 | Fixed ~5s | ~$0.05/clip |
| `fal-seedance` | fal.ai Seedance 1.0 | 2-12s | ~$0.02/s |
| `fal-seedance-pro` | fal.ai Seedance Pro | 2-12s | ~$0.05/s |

`runpod-ltx25` (and `runpod-ltx25-keyframe` for character-heavy films) is the current recommended strategy — see `docs/research/0025-video-model-refresh-nov-2026/research.md`, `docs/research/0026-seinfeld-s01e03-first-end-to-end-run/research.md`, and `docs/research/0029-character-reference-continuity/research.md` (`runpod-ltx2` is superseded). RunPod strategies share pod lifecycle management (`runpod_pod.py`, `pod_journal.py`, `pod_ssh.py`, `runpod_account.py`): automatic cloud/GPU fallback, re-provisioning on boot failure, durable crash-safe ownership journals (ADR 0010), and a stray-pod sweep on exit.

### Audio Strategies

| Strategy | Backend | Max duration | Cost |
|---|---|---|---|
| `elevenlabs` | ElevenLabs SFX v2 (fal.ai) | 22s | ~$0.002/s |
| `mmaudio` | MMAudio V2 (fal.ai) | 30s | ~$0.001/s |
| `runpod-mmaudio` | MMAudio V2 (self-hosted RunPod) | 30s | ~$0 marginal |
| `musicgen` | MusicGen score (Replicate) | 30s | per-run |
| `runpod-musicgen` | MusicGen score (self-hosted RunPod) | 30s | ~$0 marginal |

Dialogue is spoken from the film's subtitles at original timestamps via ElevenLabs TTS (see `SpeechStrategy` in `strategies_audio.py`).

`runpod-mmaudio` reuses the same RunPod pod as `runpod-wan` for near-zero marginal audio cost. First run downloads ~5 GB of MMAudio models.

## Usage

### Full pipeline (single command)

```bash
# Video only
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance

# Video + audio
uv run python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance --audio-strategy elevenlabs

# Video + audio on one RunPod pod (cheapest)
uv run python pipeline.py media/film.mp4 -o output/film --strategy runpod-wan --audio-strategy runpod-mmaudio
```

A RunPod render of more than 20 clips needs a spend cap: run the command under it, or pass `--unsupervised` to render with no limit.

```bash
uv run python tools/capped_run.py --cap 10 --output-dir output/film -- \
    uv run python pipeline.py media/film.mp4 -o output/film --strategy runpod-wan
```

`media/film.mp4` is your own video (see [Setup](#setup) first). Before the first stage the pipeline checks that the keys and tools this run needs are there, and stops with what is missing and roughly what it costs.

Options:
- `--skip encode1 encode2` -- skip stages (e.g. re-run decode+stitch only)
- `--dry-run` -- print commands without executing
- `--limit N` -- process only first N shots
- `--start-index N` -- skip shots before index N
- `--detector adaptive|content` -- shot detection method
- `--threshold N` -- shot detection threshold

### Individual stages

```bash
# Encode (full ADR-0011 automated order)
uv run python encode.py stage1 media/film.mp4 -o output/film
uv run python encode.py stage2 output/film
uv run python encode.py stage3 output/film --tmdb-id 11   # your film's TMDB id (11 is Star Wars IV); or omit for unsupervised
uv run python encode.py cast output/film
uv run python encode.py identity output/film
uv run python encode.py costumes output/film
uv run python encode.py stage4 output/film --candidate-pad 2   # refuses to run before costumes
uv run python encode.py style output/film
uv run python voice_casting.py output/film

# Decode (video)
uv run python decode.py output/film --strategy fal-seedance

# Audio generation (optional)
uv run python decode.py output/film --audio --audio-strategy elevenlabs

# Stitch (muxes audio if --audio-strategy provided; use native for LTX-2.5 clip audio)
uv run python decode.py output/film --strategy fal-seedance --stitch
uv run python decode.py output/film --strategy fal-seedance --stitch --audio-strategy elevenlabs
```

### Compare

```bash
uv run python tools/serve.py   # optional port argument, default 8000
# Open http://localhost:8000/tools/compare.html
```

### Authored manifests (no source film)

Decode + stitch don't require an `encode.py` run at all -- they only need a
`shots.json` (v2 format) and, optionally, a `characters.json` sitting in the
output directory. This is a first-class mode, used for original films
written from a screenplay rather than reconstructed from a source video (see
`docs/research/0024-authored-manifest-verification/research.md` and
[ADR-009](docs/design/adr/009-authored-manifest-retiming.md)).

```bash
mkdir -p output/my-film
cp shots.json characters.json output/my-film/   # hand-authored, v2 format

uv run python decode.py output/my-film --strategy fal-seedance
uv run python decode.py output/my-film --strategy fal-seedance --stitch
```

Minimum required per shot in `shots.json`: `index`, `start_s`, `end_s`,
`duration_s`, and a `description` object (can be `{}`, but video generation
reads it unconditionally, so an empty dict yields an empty prompt --
populate at least `action`). `characters.json` is optional; if present it's
only consulted by the `runpod-wan-enriched`, `runpod-wan22`, and
`runpod-vace` strategies for prompt enrichment. `duration_s` is honoured
exactly -- stitch speed-adjusts each generated clip to match it, whether
that duration was originally observed from a source film or chosen by an
author.

`eval.py video` requires the original encode artifacts (`shot_index.json`,
`shots.json`) to compare against and has nothing to do for an authored
manifest -- it detects their absence and skips cleanly rather than erroring.

A worked example lives at `tests/fixtures/authored_example/`.

## Setup

Requires Python 3.11+, FFmpeg, and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/willhs/lossy.git
cd lossy
uv sync          # install dependencies from pyproject.toml / uv.lock
uv run python pipeline.py --help
```

Prefix commands with `uv run` (or activate the venv it creates: `source .venv/bin/activate`).

Set the variables you need in your shell, or as `KEY=value` lines in a `.env` file at the repo root (gitignored). The author keeps theirs in 1Password (`proj-lossy`, referenced from `.env.tpl` and run via `op run --env-file .env.tpl -- ...`).
- `GEMINI_API_KEY` -- Gemini API key (encode stages, `aistudio` default; or use Vertex AI: run `gcloud auth application-default login` and export `LOSSY_GEMINI_BACKEND=vertex`, `LOSSY_VERTEX_PROJECT=<your GCP project>` and `LOSSY_ENCODE_MODEL=gemini-3.1-flash-lite` in the shell; `encode.py` reads these three before it loads `.env`)
- `TMDB_API_KEY` -- TMDB API key (encode stage 3 with `--tmdb-id`; free at themoviedb.org/settings/api)
- `REPLICATE_API_TOKEN` -- Replicate API token (`replicate-wan`, `musicgen`)
- `FAL_KEY` -- fal.ai API key (`fal-seedance*`, `elevenlabs`, `mmaudio`, and `--keyframe-generator fal`)
- `LOSSY_FACE_MODELS` -- directory with OpenCV-zoo `yunet.onnx` and `sface.onnx` (default `models/face`); `runpod-ltx25-keyframe`, `faces.py`, and `encode.py sight` use them. To fetch them:
  ```bash
  mkdir -p models/face
  zoo=https://github.com/opencv/opencv_zoo/raw/main/models
  curl -L -o models/face/yunet.onnx $zoo/face_detection_yunet/face_detection_yunet_2023mar.onnx
  curl -L -o models/face/sface.onnx $zoo/face_recognition_sface/face_recognition_sface_2021dec.onnx
  ```
- `LOSSY_FACE_SWAP_ENGINE` -- path to screenquote's `screenquote_web/face_swap_engine.py`, for `tools/face_swap.py` (run with screenquote's venv, which has onnxruntime)
- `RUNPOD_API_KEY` -- RunPod API key (`runpod-*` strategies). These also need a passphrase-less SSH key for the pod: `~/.ssh/id_ed25519` or `id_rsa` (`ssh-keygen -t ed25519`), or name one in `LOSSY_RUNPOD_SSH_KEY`
- `HF_TOKEN` -- Hugging Face Read token (only `runpod-ltx25-ingredients`, whose adapter is gated; see research 0029)

## Tests

```bash
uv run python -m pytest -v
```

## License

[MIT](LICENSE)
