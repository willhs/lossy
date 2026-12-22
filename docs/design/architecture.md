---
id: architecture
type: spec
purpose: "Describe the end-to-end system shape and on-disk contract."
scope: ["design", "architecture"]
non_goals: []
tags: ["architecture"]
related: ["design/adr/", "design/adr/0010-pod-ownership-journal.md", "design/adr/0011-no-manual-tweaks.md"]
---

## Overview

lossy is a Python CLI pipeline with three top-level stages: **encode**, **decode**, and **compare**. Each stage is an independent CLI that reads and writes files in a per-film output directory. No stage imports runtime state from another — the output directory is the contract (ADR-002).

```
Source Film → [encode + voice_casting] → output/<film>/{shots,characters,speakers,voice_map,costumes}.json, keyframes/
                                           ↓
                                         [decode] → clips/<strategy>/, audio/<strategy>/, speech/, keyframes/
                                           ↓
                                        [stitch] → reconstructed_<strategy>.mp4
                                           ↓
                                      [compare]  → browser-side side-by-side (tools/compare.html)
```

`pipeline.py` is a thin orchestrator that runs the stages as subprocesses; it does not import encode/decode.

## On-Disk Contract

All stage-to-stage communication lives in one output directory per film. `manifest.py` is the single source of truth for the filename conventions and the `shots.json` schema — readers should go through `manifest.load_shots()` rather than reinventing the v2 check.

### Encoder outputs

| Path | Producer | Purpose |
|---|---|---|
| `shot_index.json` | encode stage 1 | Shot boundaries (`index`, `start_s`, `end_s`, `duration_s`, `keyframes[]`) plus `source` metadata. Read by stage 2, eval, and any tool that needs the shot map. |
| `keyframes/NNNN-MM.jpg` | encode stage 1 | Per-shot keyframes (512px, adaptive count) used by stage 2 for vision prompts. |
| `subtitles.srt` | encode stage 2 | Extracted SRT track from the source (when embedded). |
| `camera_motion.json` | encode stage 2 | Per-shot motion label from Farneback optical flow. Cached so stage 2 is re-runnable without re-processing the whole video. |
| `audio_labels.json` | encode stage 2 | Per-shot YAMNet aggregation into 6 buckets (speech, music, effects, ambient, silence, other). |
| `shots.json` | encode stage 2 / `style` / `split-dialog` | The real "compressed" film — v2 format: `{"format": "v2", "shots": [...], "dialog": [...]}` (plus optional `style_prefix` from `encode.py style`). `shots` are per-shot descriptions used by decode; `dialog` is a flat global subtitle timeline (split on two-speaker turns via `dialog_turns.py`) used by stage 4 and speech TTS. |
| `characters.json` | encode stage 3 / `cast` / `identity` | Character registry (`name`, `display_name`, `description`, `shots[]`, `design` flag via `manifest.is_design`). TMDB-seeded when `--tmdb-id` is passed (ADR-006); `cast` re-decides shot lists from keyframes; `identity` writes photographic blocks and `design` flags from keyframes. |
| `characters.pre_cast.json`, `cast_pass.json`, `identity_pass.json` | `encode.py cast` / `identity` | Pre-cast registry backup and resumable pass logs written during cast and identity refinement. |
| `speakers.json` | encode stage 4 / `voices` | Per-dialog-line speaker attribution. `encode.py voices` keeps stage 4's text-only picks in `speakers_text.json` and writes `voice_traits.json` (`voice-embed` writes `voice_embeddings.npz`; `sight` writes `visual_tracks.npz`). |
| `costumes.json` | `encode.py costumes` | Per-scene wardrobe lines (`{"scenes": [{first_shot, last_shot, costumes}]}`) for named non-design characters, read via `decode.py --costume-file`. |
| `voice_map.json` | `voice_casting.py` | Per-character ElevenLabs voice map (`null` for `silent_designs`: `design` characters credited with fewer lines than 10% of their shots). Used as written (ADR-0011). |
| `encode_costs.json` | encode stage 2 | Gemini input/output token costs per stage. |

### Decoder outputs

| Path | Producer | Purpose |
|---|---|---|
| `clips/<strategy>/NNNN.mp4` | decode (video) | Single-shot clip. Strategies name files via `manifest.clip_filename(idx)`. |
| `clips/<strategy>/NNNN-MM.mp4` | decode (video) | Split-shot parts (shots longer than the strategy's max clip duration). Part `MM` starts at `01`. |
| `decode_progress_<strategy>.json` | decode (video) | Resume state: `completed[]`, `failed[]`, `clips{}` map with per-clip duration and cost. Read back by stitch. |
| `audio/<strategy>/NNNN.flac\|mp3` | decode (audio) | Per-shot SFX/music generated from the shot's `description.sound`. |
| `audio_progress_<strategy>.json` | decode (audio) | Resume state for audio. |
| `speech/NNNN-00.mp3` | decode (speech) | Per-dialog-line TTS, one file per entry in `shots.json:dialog`. Indexed by global dialog position, not shot index. |
| `speech_progress.json` | decode (speech) | Resume state for speech, always `{"format": "v2", ...}`. |
| `characters/<name>.png` | decode (portraits) | Canonical portrait generated from `characters.json`. Used by VACE (`SPEC-210`, `SPEC-220`). |
| `keyframes/` | decode (`runpod-ltx25-keyframe`) | Head-and-shoulders character sheets and per-shot keyframes generated by `keyframes.py` (FLUX.2 klein 4B, pod or fal) with `faces.FaceIdentity` look-alike checking. |
| `runpod_pod.json` | decode (RunPod strategies) | Active pod connection state managed by `runpod_pod.RunPodSession`. |
| `runpod_journal/` | decode (RunPod strategies) | Per-session pod ownership journal (`pod_journal.py`, ADR-0010) tracking `owned`, `abandoned`, `kept` claims and late-create windows across crashes. |
| `reconstructed_<strategy>[+<audio>].mp4` | stitch | Final muxed output. Speed-adjusted clips concatenated with optional SFX/native audio and speech tracks. |
| `scene_<name>_<strategy>.mp4` | stitch | Scene-scoped reconstructions when a `scenes.json` file is present. |
| `costs.json` | pipeline | Aggregated cost report across all stages. |
| `eval/<strategy>/eval_results.json` | eval | Re-encoded vs original description comparison. |

## Pipeline Stages

### Encode

Under ADR-0011 (no manual tweaks), every decoder input is produced by an automated encode step run on the source film in order:

`stage1 -> stage2 -> stage3 --tmdb-id -> cast -> identity -> costumes -> stage4 -> style -> voice_casting.py`

- **Stage 1 (`encode.py stage1`)** — PySceneDetect AdaptiveDetector (ADR-003) splits the source into shots; FFmpeg extracts 2-8 keyframes per shot at 512px. Writes `shot_index.json` and `keyframes/`.
- **Stage 2 (`encode.py stage2`)** — Enriches each shot with metadata (subtitles, camera motion, audio buckets) and calls Gemini to produce structured descriptions (`shot_type`, `camera_movement`, `subjects`, `action`, `lighting`, `color_palette`, `mood`, `setting`, `sound`) plus `temporal_segments` for long shots (ADR-007). Splits two-speaker subtitles (`" - "`) into one turn per dialog entry (`dialog_turns.py`; `encode.py split-dialog` migrates existing encodes). Writes `shots.json` (v2), `camera_motion.json`, `audio_labels.json`, `subtitles.srt`.
- **Stage 3 (`encode.py stage3`)** — Builds `characters.json` from `subjects`. With `--tmdb-id` uses TMDB cast as ground truth for text-match + supervised Gemini (ADR-006); without, falls back to unsupervised Gemini.
- **Cast (`encode.py cast`)** — Re-decides each shot's cast in `characters.json` from its keyframes with registry entries presented as anonymous ids (`characters.pre_cast.json`, `cast_pass.json`). Refused batches split recursively down to single shots.
- **Identity (`encode.py identity`, `encode_stages.py`)** — Writes a photographic identity block and frame-majority `design` flag per character from solo keyframes where `cast` and `stage3` agree. Refused requests split via `ask_surviving` and never write a frameless text-only block (`identity_basis: "no_frames"`).
- **Stage 4 & Speaker Passes (`encode.py stage4`, `voice-embed`, `voices`, `sight`)** — Attributes dialog lines to characters (`speakers.json`), optionally padded by `--candidate-pad N` neighbouring shots and enriched with `speaker_voices.who_is_who` clauses. Optional local/audio passes explored in research 0050: `voice-embed` (`speaker_embed.py`, SpeechBrain ECAPA-TDNN -> `voice_embeddings.npz`), `voices` (`speaker_voices.py`, Gemini audio traits + `--seeded` centroid propagation), and `sight` (`speaker_sight.py`, Light-ASD active-speaker detection -> `visual_tracks.npz`, not recommended). Research 0051 froze SW4 speaker attribution at `voices --seeded` (v7).
- **Costumes (`encode.py costumes`, `encode_stages.py`)** — Cuts scenes deterministically from `setting` text via TextTiling (`scene_cuts`), then reads one costume sentence per person per outfit from keyframes into `costumes.json`.
- **Style (`encode.py style`, `encode_stages.py`)** — Generates a film-wide `style_prefix` from 16 sampled keyframes and writes it into `shots.json`.
- **Voice Casting (`voice_casting.py`)** — Assigns each speaking character an ElevenLabs voice in `voice_map.json`; `silent_designs` sets `null` for `design` characters with fewer lines than 10% of their shots.

### Decode

Reads `shots.json` via `manifest.load_shots`. Dispatches each shot to a selected **video strategy**, and optionally to an **audio strategy** and the **speech strategy**. Video and audio have per-strategy progress files so runs are resumable and multiple backends can coexist in the same output directory.

**Video strategies** (`strategies_video.py`):

| Name | Provider | Clip length | Notes |
|---|---|---|---|
| `replicate-wan` | Replicate (hosted) | ~5s fixed | Legacy: Wan 2.2 Fast, cheapest hosted (ADR-004). |
| `fal-seedance` | fal.ai (hosted) | 2-12s | Seedance 1.0 Pro Fast, duration control. |
| `fal-seedance-pro` | fal.ai (hosted) | 2-12s | Full Pro tier variant. |
| `runpod-wan` | RunPod (self-hosted ComfyUI) | ~5s | Wan 2.1 1.3B fp16 via ComfyUI HTTP API (ADR-008). Manages pod lifecycle automatically. |
| `runpod-wan22` | RunPod (self-hosted ComfyUI) | ~5s | Same infra with Wan 2.2 TI2V-5B. |
| `runpod-wan-enriched` | RunPod (self-hosted ComfyUI) | ~5s | Character-name injection from the registry, no reference image. |
| `runpod-vace` | RunPod (self-hosted ComfyUI) | ~5s | VACE conditioning with character portraits as reference images. Requires encode stage 3 (SPEC-220). |
| `runpod-ltx2` | RunPod (self-hosted ComfyUI) | Variable | LTX-2 (distilled FP8, joint audio-video architecture used video-only). Character-identity conditioning + I2V chaining of split-shot parts. Previous recommended strategy (LTX-2.3); superseded for new runs by `runpod-ltx25` — see `docs/research/0023-ltx2-dress-rehearsal/research.md`. |
| `runpod-ltx25` | RunPod (self-hosted ComfyUI) | Variable (8k+1 frames) | LTX-2.5 distilled int8, two-stage (or `--ltx-one-stage` 640x352) + conv VAE + native audio. Pod setup upgrades ComfyUI to >= v0.32 and downloads weights pinned by revision and sha256. Base LTX-2.5 strategy — validated on Seinfeld S01E03 (`docs/research/0026-seinfeld-s01e03-first-end-to-end-run/research.md`). |
| `runpod-ltx25-keyframe` | RunPod (self-hosted ComfyUI) | Variable (8k+1 frames) | Current continuity path (`keyframes.py`, `faces.py`): generates character sheets and per-shot first frames via FLUX.2 klein 4B (`--keyframe-generator pod\|fal`, default `pod` unloaded via `/free` before LTX loads), with `FaceIdentity` look-alike checking; design-only and empty shots decode from text. Supports `--costume-file` and `--dry-run`. |
| `runpod-ltx25-ingredients` | RunPod (self-hosted ComfyUI) | Variable (8k+1 frames) | `--ab-manifest`-only research arm (`ingredients.py`): guides shots with LTX-2.5 Ingredients IC-LoRA (`HF_TOKEN` required). Not recommended (research 0035 addendum). |

Long shots that exceed the strategy's max clip duration are split into multiple parts (`NNNN-01.mp4`, `NNNN-02.mp4`, ...) and mapped to distinct prompt segments via the `temporal_segments` produced in encode stage 2.

**Audio strategies** (`strategies_audio.py`) generate per-shot SFX/ambient/score tracks from `description.sound`:

| Name | Provider | Max clip | Notes |
|---|---|---|---|
| `elevenlabs` | ElevenLabs Sound Effects v2 via fal.ai | 22s | Per-second pricing. |
| `mmaudio` | MMAudio V2 via fal.ai | 30s | Cheapest hosted. |
| `runpod-mmaudio` | RunPod (self-hosted ComfyUI) | 30s | Self-hosted MMAudio; can be co-pipelined with compatible RunPod video strategies via `--concurrent-audio` to share a pod. |
| `musicgen` | Replicate MusicGen | 30s | Hosted score track (`--music-strategy`). |
| `runpod-musicgen` | RunPod (self-hosted ComfyUI) | 30s | Self-hosted score track (`--music-strategy`). |

At stitch time, `--audio-strategy native` extracts each LTX-2.5 clip's own generated soundtrack as the ambience layer.

The speech filter (SPEC-100) strips speech/dialogue/voice keywords from the `sound` description before passing to MMAudio variants, since those backends produce garbled dialogue when asked for speech.

**Speech strategy** (ElevenLabs TTS) generates one clip per entry in `shots.json:dialog` at its original SRT timestamp, so lines that span shot boundaries are spoken exactly once.

### Stitch (`python decode.py ... --stitch` or implicit after decode)

FFmpeg-driven concatenation (`stitch.py`):

1. Load `shots.json` via `manifest.load_shots` and the per-strategy `decode_progress_<strategy>.json`.
2. Speed-adjust each clip to match the original shot duration. Targets are boundary-locked, not just per-shot-duration-locked: each shot is retimed to close the gap between the running actual output position and that shot's true absolute `end_s`, so small per-shot rounding residuals don't silently accumulate across a scene. Split-shot parts (filenames carrying a `-NN` suffix) are chained via I2V and left untouched except for the last part, which absorbs the group's retiming so earlier parts' generated motion isn't disturbed.
3. Concatenate via FFmpeg concat demuxer.
4. Auto-discover all audio strategies under `audio/` (or use `--audio-strategy`) and mix their per-shot tracks, duration-adjusted to match the stitched video.
5. Mix the global speech track at SRT timestamps using `adelay`, ducking SFX (-8 dB) and boosting speech (+6 dB).
6. Mux all audio back into the final `reconstructed_<strategy>[+<audio>].mp4`. Optionally produce scene-scoped videos from `scenes.json`.

### Compare & Post-Processing Tools

- **Compare (`tools/serve.py`, `tools/compare.html`)** — Browser-based side-by-side viewer; not part of the CLI pipeline.
- **Unattended Supervision (`tools/capped_run.py`)** — Balance-measured spend cap, journal-scoped pod sweep, progress-aware retry budget (`--retries` checks both `progress` and `keyframes/`), and pass-through of `decode.py` exit `7` (`EXIT_ONLY_EXHAUSTED_SHOTS`).
- **Face Swap Post-Pass (`tools/face_swap.py`)** — HyperSwap on stitched windows for shots naming 1-3 people (`faces.load_swap_engine`, shot cuts detected from video, `MIN_MARGIN = 0.05` guard).
- **Evaluation & Helpers** — `tools/fidelity.py` (SigLIP2 SO400M N=10 shot/scene/film retrieval, `--extra fidelity`), `tools/seam_ratio.py`, `tools/rd_curve.py`, `tools/pgs_to_srt.py` (BluRay PGS subtitle OCR).

## Eval

`eval.py` re-encodes the reconstructed video through the *same* encoder prompt (it reuses `SYSTEM_PROMPT`, `extract_audio`, `run_yamnet`, etc. from `encode.py`) and compares field-by-field to the original. This is library reuse, not a stage boundary violation — eval is read-only and produces a report under `eval/<strategy>/`.

## Key Constraints

- **Cost first.** Every external API call costs money; pipeline defaults aim for the cheapest viable options (480p, short clips, fewest frames sampled). See `docs/philosophy/principles.md`.
- **Stateless stages (ADR-002).** Stages communicate by files in the output directory. No shared database, no long-running server, no in-memory state that survives a CLI invocation.
- **Single source of truth for the on-disk contract.** `manifest.py` owns filename conventions and the `shots.json` v2 schema; other modules import it rather than reinventing the check. It also owns `encode_fingerprint`/`check_encode_fingerprint`, which hash the shot boundaries and stamp progress files so a resumed video/audio/speech run detects and refuses to reuse output from a since-changed encode (with an mtime fallback for progress files that predate stamping).
- **One home for a pass's resume state.** `pass_progress.py` owns reading, recording and atomically saving a pass's progress file and the consecutive-failure stop, so the video, audio and speech loops share one save-after-every-unit policy rather than three hand-built copies.
- **No manual tweaks (ADR-0011).** Every decoder, stitcher, and post-pass input is produced by the automated encode pipeline run on the source film plus film-independent choices (models, voice bank, prompts, flags). Hand-made data may only serve as evaluation labels.
- **RunPod pod lifecycle & ownership journal (ADR-0010).** `runpod_pod.RunPodSession` provisions across a configurable cloud x GPU fallback matrix (community exhausted before secure), re-provisions up to `POD_SETUP_ATTEMPTS` times on boot failure, verifies SSH via `pod_ssh.py` (`IdentitiesOnly=yes`, `IdentityAgent=none`), routes account state checks through `runpod_account.py`, and records pod claims/windows in `<output>/runpod_journal/` (`pod_journal.py`) so crashed runs never leak or double-rent.
- **Single configuration surface.** `config.py` owns `.env` loading, Gemini model-id constants (`ENCODE_MODEL`, `EVAL_MODEL`, `GEMINI_BACKEND`), and the video/audio strategy registries (name → class + capability flags like `supports_concurrent_audio`); `encode.py`/`decode.py`/`eval.py`/`pipeline.py` import from it rather than reimplementing. `load_env()` is called once per CLI's `main()`, never from library functions, so tests exercising those functions directly stay isolated from the real `.env`.
- **Strategy pattern for backends.** New video or audio backends plug in as subclasses of `GenerationStrategy` / `AudioStrategy` in `strategies_video.py` / `strategies_audio.py`.
- **uv-managed dependencies.** `pyproject.toml` + `uv.lock` are the single install source (`uv sync`). New dependencies require discussion (see `AGENTS.md`).

## Tech Stack

- **Language:** Python 3.11 (flat scripts, no package layout)
- **Video processing:** FFmpeg via subprocess
- **Shot detection:** PySceneDetect 0.6.7 AdaptiveDetector (ADR-003)
- **Vision model:** Two Gemini models, pinned as constants in `config.py` — `ENCODE_MODEL` (default `gemini-2.5-flash-lite`, overridable via `LOSSY_ENCODE_MODEL`, e.g. `gemini-3.1-flash-lite` with `LOSSY_GEMINI_BACKEND=vertex` when AI Studio is rate-limited) and `EVAL_MODEL` (`gemini-3.1-flash-lite-preview`, offline eval harness).
- **Audio classification:** YAMNet via TensorFlow Hub (ADR-005)
- **Character enrichment:** TMDB API + Gemini (ADR-006) + keyframe `cast` / `identity` passes
- **Face & Speaker extras:** YuNet + SFace (`faces.py`, `LOSSY_FACE_MODELS`); optional `--extra speakers` for SpeechBrain ECAPA-TDNN (`speaker_embed.py`) + Light-ASD (`speaker_sight.py`); optional `--extra fidelity` for SigLIP2 (`tools/fidelity.py`)
- **Video generation:** 11 swappable strategies (10 general + 1 `--ab-manifest`-only; hosted + self-hosted ComfyUI)
- **Audio generation:** 3 SFX/ambient strategies + 2 MusicGen strategies (+ `--audio-strategy native` at stitch)
- **Speech generation:** ElevenLabs TTS
- **Orchestration:** `pipeline.py` (subprocess chainer)
