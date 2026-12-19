---
id: roadmap
type: note
purpose: "Outline the Now/Next/Later priorities for the project."
scope: ["work"]
non_goals: []
tags: ["roadmap", "planning"]
related: []
---

## Now

- **Full Star Wars IV run (`0725e309`)** — 2,070 shots at native 1280x704 on `runpod-ltx25-keyframe --keyframe-generator pod` with `--costume-file` (`research/0048-sw4-dress-rehearsal/README.md`). Under ADR 0011 (no manual tweaks), encode inputs were rebuilt cleanly into `star_wars_iv_v3` and refined in `research/0050-sw4-automated-name-free-encode/README.md`; `research/0051-speaker-gate-strategy-memo/README.md` recommends freezing speakers at v7 (`voices --seeded`) and retiring the 28/35 gate B. Remaining before launch: run `voice_casting.py` on v7 speakers, resolve the pre-spawn secrets template check (`1c0df348`), and top up RunPod balance. Defects 7 (speaker error floor) and 11/12 (ambience/true-peak mastering) remain accepted v1 limits.

## Done

- ~~**Fix defects 5 + 6**~~ — `aac8ee2` (2026-09-12): `CharacterIdentityMixin._prepend_identity`
  now caps identity blocks to the two most prominent characters per shot (defect 5,
  identity bleed on 196/2069 shots); `IDENTITY_DESCRIPTION_SPEC` now describes
  droids/robots as mechanical rather than "humanoid" (defect 6). Both spot-checked
  against `star_wars_iv_v2/characters.json`.

- ~~**Pick a source film**~~ — Star Wars Episode IV (1080p, ~2h, 1,161 shots at time of pick; 2,069 shots after the July re-encode).
- ~~**Build the encoder**~~ — PySceneDetect shot detection + Gemini Flash-Lite prompt generation. Full pipeline tested.
- ~~**Build the decoder**~~ — Replicate Wan 2.2 Fast (480p, ~$0.05/clip), FFmpeg stitcher with speed-adjustment. 15-clip test batch successful.
- ~~**Fix speed-adjustment issues**~~ — added Seedance strategy with 2-12s duration control. Strategy pattern in decoder supports swappable backends.
- ~~**Audio generation**~~ — per-shot audio from sound descriptions via ElevenLabs/MMAudio (fal.ai). Audio muxed into reconstructed film during stitch.
- ~~**Cost tracking**~~ — per-stage API cost tracking (Gemini tokens, video/audio generation). Pipeline writes unified `costs.json` to output dir.
- ~~**Build the comparator**~~ — side-by-side view via `tools/compare.html` + dev server.
- ~~**Trial Seedance strategy**~~ — Seedance Fast duration control validated; A/B test on shots 10–24 (see experiments/0002, 0003). Wan-optimized prompt formatter confirmed better for subject accuracy.
- ~~**Character continuity pipeline**~~ — encode stage 3 (character registry via Gemini), portrait generation (fal.ai Flux Schnell), VACE strategy (RunPodVaceStrategy with reference conditioning + T2V fallback + prompt identity enrichment). Shot assignment refinement pass added. Superseded as the active continuity path by `CharacterIdentityMixin` + I2V chaining on `runpod-ltx2` (below); the VACE continuity rerun was never picked back up.
- ~~**LTX-2 vs Wan22 trial + dress rehearsal**~~ — `runpod-ltx2` strategy built and live-verified (research 0022); end-to-end dress rehearsal on an 88-shot segment (research 0023) found and fixed real defects (resume dropping split shots, no identity conditioning, no I2V chaining causing internal jump-cuts, narrow GPU fallback chain) and produced the go/no-go numbers above. LTX-2 at matched resolution runs ~2.3x faster than Wan22, not the ~3x an earlier unmatched trial suggested.
- ~~**Pod reliability**~~ — automatic re-provisioning on pod-boot failure (`RunPodSession.with_setup_retry`), cloud fallback (community exhausted before secure), exit-time stray-pod sweep, and a one-retry-per-clip recovery for the "server up but not yet sampleable" failure mode.

- ~~**Video model refresh**~~ — research 0025 (2026-11-07): LTX-2.5 scored 2.7-2.8 vs LTX-2.3 2.1 in blind scoring; `runpod-ltx25` strategy landed (`4b8509d`); RunPodSession now bills the SECURE rate on cloud fallback (`3c348ce`).
- ~~**Seinfeld S01E03 end-to-end run & style-drift fix**~~ — research 0026 (315 shots on `runpod-ltx25`, $9.21 RunPod + $0.75 fal + $0.17 Gemini), research 0028 (`--style-prefix`), research 0033 (`tools/fidelity.py` SigLIP2 yardstick: 34.9% shot-level top-1 at N=10).
- ~~**Keyframe-first continuity & face-swap post-pass**~~ — `runpod-ltx25-keyframe` with pod-hosted FLUX.2 klein (`keyframes.py`, task 0017, research 0029/0030), `faces.py` (`FaceIdentity`, task 0018), multi-person HyperSwap post-pass (`tools/face_swap.py`, research 0035/0039/0044).
- ~~**Pod safety & unattended supervision**~~ — `pod_journal.py` (ADR 0010), `pod_ssh.py`, `runpod_account.py`, `pass_progress.py`, `tools/capped_run.py`, and preflight review/dress rehearsal (research 0046, 0047, 0048).
- ~~**Automated no-manual-tweaks encode pipeline (ADR 0011)**~~ — `encode.py cast` (research 0045), `encode_stages.py` (`identity`, `costumes` via TextTiling, `style`), `voice_casting.py` (`silent_designs`), and speaker attribution passes (`speaker_voices.py`, `speaker_embed.py`, `dialog_turns.py`, `speaker_sight.py`; research 0050, 0051, tasks 0020-0025).

## Next

- **Ship the SW4 full run** (`0725e309`) — run all 2,070 shots with `runpod-ltx25-keyframe` + `--costume-file`, then stitch (`--audio-strategy native`) and evaluate face-swap / fidelity.
- **Screenplay-aligned speaker evaluation labels** — evaluate SW4 v7/v9 speakers film-wide against aligned screenplay labels (evaluation only, ADR 0011) and report accuracy with confidence intervals (research 0051).
- **TI2V-5B evaluation** — kept as a fallback path if LTX-2.5 quality turns out insufficient at full-run scale (see research/0012). Lower priority now that Seinfeld S01E03 and SW4 segments validated LTX-2.5.

## Later

- **Control-title speaker improvements** — centre-channel 5.1 dialogue extraction and cluster-based voice casting on non-SW4 titles where model memory does not help (research 0051).
- **Write the blog post** — walk through the process, show results, reflect on what language preserves and what it loses.
- **Try variations** — different description detail levels, different video gen models, manual vs automated encoding. See how results change.
- **Compression ratio gag** — calculate the "bitrate" of the text manifest vs the original file size. Present it seriously.
- **Seedance 2.0** — fal.ai multimodal reference API (expected mid-2026) will allow character reference images per generation call without VACE or LoRA. Drop-in replacement for continuity once available.
