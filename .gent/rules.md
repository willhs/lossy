# Agent Guidelines

This file is `.gent/rules.md`; `AGENTS.md` is a symlink to it, so edit `.gent/rules.md`.

## Project Overview

lossy is a Python CLI pipeline that encodes films into text descriptions and decodes them back into video using AI generation. Three standalone scripts: `encode.py`, `decode.py`, `pipeline.py`. Dependencies are managed with uv (`pyproject.toml` + `uv.lock`); run `uv sync`.

## Architecture

- **Stateless CLI stages** (ADR-002): each stage reads/writes files on disk, no shared state
- **Strategy pattern** for video generation backends in `decode.py`
- **`pipeline.py`** is a thin subprocess orchestrator -- it does NOT import from encode/decode
- Compare tool is browser-based (`tools/compare.html` served by `tools/serve.py`)

## Key Files

- `encode.py` -- encoder CLI (stage1: shots+keyframes, stage2: prompts via Gemini, stage3: character registry via Gemini, stage4: dialog-line speaker attribution via Gemini -> `speakers.json`, `--candidate-pad N` also offers the characters of the N shots either side of a line (default 0; research 0050 addendum); supports `--tmdb-id` for TMDB-seeded supervised discovery, which also adds a credited character the roster lacks whose full credited name is spoken in the subtitles (task 0026; shots where spoken, never grows an existing entry); `cast`: re-decides each shot's cast in `characters.json` from its keyframes, after stage 3, with registry entries shown to Gemini as anonymous ids (0021), `--start-index/--limit` for a range and `--out DIR` to leave the source encode untouched; the model may answer "none of these" (stranger ids `N1`..., never cast, logged per shot; task 0026). An unfinished `cast_pass.json` resumes only against the same registry (`cast_registry_key`), and stage 3 removes a stale `characters.pre_cast.json`; only a failed TMDB fetch falls back to unsupervised stage 3, never an error in the supervised pass (research 0055). Research 0045: 24 -> 34 of 38 exact on the 0035 window, wrong names 11 -> 0, one shot short of its 90% line. Task 0026 trial on SW4 269-425: labelled wrong entries 38 -> 5, Owen 0 -> 24 of 36, Chief Jawa lost on 10 crowd shots (research 0052 addendum). Not yet run film-wide)
- `voice_casting.py` -- the voice-casting encode step: a per-character voice map (`voice_map.json`) from `characters.json` via Gemini, used as written (ADR 0011: casting is not a human call; re-cast by changing the step). a design character credited with fewer lines than 10% of its shots gets a `null` voice (`silent_designs`; the droids and creatures that never speak). Each character is offered only the voices of its sex (`VOICE_BANK`, `speaker_sex`: the description, else the majority voice heard on its lines in `voice_traits.json`, else the whole bank), one Gemini call per sex; a pick outside that bank is replaced by its least-used voice. `--sample` renders one short clip per voice
- `speaker_voices.py` -- telling speakers apart (task 0021, research 0050's last addendum): `traits_of`/`who_is_who` build stage 4's candidate clause (display name, sex, age, build, hair, the scene's costume) from the description, no model; `encode.py voices OUT --video FILM --candidate-pad N` reads each line's voice (audio of line +/- 1 s: sex, age band, accent, same voice as previous) into `voice_traits.json` and makes the pick in code (`pick_line`), keeping stage 4's text picks in `speakers_text.json`. Measured on SW4: gate B failed (19 of 35 vs 21 text-only). Task 0022: a silent design is never picked by the voice and a design is never the fallback; `--no-ask` re-picks from saved reads with no call; if `voice_embeddings.npz` is present (`encode.py voice-embed OUT --video FILM`, `speaker_embed.py`, local SpeechBrain ECAPA, `uv run --extra speakers`), same/different speaker comes from embedding distances (`calibrate`, `turn_links`, label-free cuts) and a film-wide neighbour vote (`neighbour_votes`) replaces Gemini's same-voice read. SW4 v6: 22 of 35, swaps 9, still fails gate B (research 0050, task 0022 addendum). Task 0023: `voices --seeded` names voices from certain lines (one fitting candidate and stage 4 agrees: `seed_lines`), one bias-corrected voice per name (`voice_centroids`), and gives other lines the nearest seeded voice among their candidates (`pick_seeded`; a text pick with no voice keeps the v6 pick). SW4 v7: 27 of 35, swaps 4, fails gate B by one. Task 0024: `dialog_turns.py` splits a two-speaker subtitle ("- A - B") into one dialog line per turn (`split_turns`, called by stage 2; `part: [k, n]` on each turn, `manifest.subtitle_of` maps back; `encode.py split-dialog OUT` migrates an existing encode, turns inheriting stage 4's pick marked `inherited`, never used to seed); `voices --seeded` also keeps two turns of one subtitle apart (`distinct_turns`, `--no-distinct-turns`). SW4 v8: 26 of 35, swaps 5; held-out (LOO) v7 rule choice 26.0, not 27; gate B no-go (research 0050, task 0024 addendum)
- `speaker_sight.py` -- who on screen moves their lips (task 0025): `encode.py sight OUT --video FILM` tracks YuNet faces per dialog line, scores each track with Light-ASD (MIT; network rewritten in the module, weights at `LOSSY_ASD_MODEL`, `uv run --extra speakers`) and embeds it with SFace -> `visual_tracks.npz`, local, $0. Faces are named from per-shot cast lists (`face_seeds`: one person, one face; designs never), fused with the voice by `FusionRule`/`pick_sighted` (`voices --seeded --sight`, off by default). SW4 v9: 21 of 35, swaps 10 vs v8's 26/5; Light-ASD rarely scores a 640x272 face as speaking and v8's errors are masks, comlinks and off-screen voices. Not recommended (research 0050, task 0025 addendum)
- `encode_stages.py` -- the encode stages that replaced hand-made inputs (ADR 0011, research 0050), as `encode.py` subcommands: `identity` (photographic block + `design` flag per character from its solo keyframes; `design` replaces the hand-set `keep_name`, read via `manifest.is_design`; a refused request is split and each half asked again, a character none of whose frames can be read is logged `no_frames`, written `identity_basis: no_frames` with stage 3's text kept, and asked again on a re-run: never a block written without frames; frames come from shots both cast reads agree on, then shots stage 3 gives to nobody, never a shot stage 3 reads as someone else's unless there is no other; person blocks pass `clean_person_block` (no fixed expression, headgear/clothing, frames talk or caricature words; the log keeps the raw answer) and twin person blocks are logged under `twins` and warned (task 0027, research 0052 addendum)), `costumes` (scenes cut where the stage 2 setting text changes, TextTiling, no model call; one costume line per person per outfit from keyframes -> `costumes.json`), `style` (style line from sampled keyframes -> `shots.json` `style_prefix`). Order: `stage1 -> stage2 -> stage3 --tmdb-id -> cast -> identity -> stage4 -> costumes -> style -> voice_casting.py`; the run dir is a copy of those outputs
- `decode.py` -- decoder CLI entry point, run loops, re-exports all public symbols. `--style-prefix` (or `style_prefix` in `shots.json`) puts a per-film look anchor ahead of the identity blocks (LTX strategies); `--ab-manifest JSON [--dry-run]` renders an A/B manifest's jobs verbatim (research 0028); `--dry-run` with any LTX strategy builds every remaining shot's prompts and graphs and prints the clip count, with no pod (research 0030). `--costume-file JSON` (LTX strategies, off by default) adds one costume sentence per character after their identity block, per scene (`{"scenes": [{first_shot, last_shot, costumes}]}`, or one scene object), in video and keyframe prompts, leaving `characters.json` and sheets untouched; a dry run counts the prompts carrying one. The SW4 full run has it on (Will, 13 Dec) with research 0049's film-wide file (`RUN_DIR/costumes.json`). Evidence is 0041/0043's 38-shot window only: more shots in costume, face scores slipped. `--ltx-one-stage` renders LTX-2.5 at 640x352 with no upsample/refine (0025's cheapest config; use its own output dir) and `--stitch --scale WxH` Lanczos-upscales; `--stitch --audio-strategy native` uses each clip's own LTX soundtrack as the ambience track. Speech generation reads `speakers.json`/`voice_map.json` if present (falls back to the single `--speech-voice` otherwise); a `null` voice marks a non-speaking character (droid, Wookiee), whose misattributed lines use the fallback voice
- `ingredients.py` -- reference sheets for the LTX-2.5 Ingredients IC-LoRA (research 0029 arm I): panel model, the model card's two-part prompt, composite drawing. Pure. Used by `RunPodLtx25IngredientsStrategy` (`--strategy runpod-ltx25-ingredients`, `--ab-manifest` only; needs `HF_TOKEN` and the HF gate accepted, checked before any pod starts)
- `keyframes.py` -- keyframe-first character continuity (research 0029 arm K, with its two sheet fixes): shot routing (keyframe vs text fallback), head-and-shoulders sheet and wardrobe-safe keyframe prompts, the look-alike gate (`make_sheets`), the `KeyframeGenerator` interface with two implementations of FLUX.2 klein 4B (`PodKleinGenerator`: ComfyUI on the LTX pod via `klein_graph`, the default; `FalKleinGenerator`: fal's API), and the face embedder (`faces.FaceIdentity`). Used by `RunPodLtx25KeyframeStrategy` (`--strategy runpod-ltx25-keyframe`, opt-in; `--keyframe-generator pod|fal`. With `pod`, `prepare()` boots the pod, draws the sheets and frames there, then unloads klein (`/free`) before LTX loads, about 10 s of pod time per frame, and 3 pod failures in a row end the run so capped_run restarts it. With `fal`, `prepare()` draws before any pod and `--keyframe-fal-cap` caps the fal spend, which `capped_run` does not see. `--dry-run` prints the plan. `--keyframe-ingredients` also guides keyframed shots with their characters' sheets via the Ingredients IC-LoRA; off by default and not recommended, research 0035's addendum measured no face gain and damaged shots. `--keyframe-end-frame S` draws each single-clip keyframe shot's end frame, the same shot a moment later, from its first frame and sheets (`kfend_NNNN.png`), and pins it as the last frame; off by default and not recommended, research 0042 measured broken or near-copy end frames and 8 of 14 shots damaged). Pod vs fal check: research 0029, "Self-hosted klein on the pod" (task 0017). Verified on a real 27-shot SW4 render (research 0029, "SW4 paid check, finish"): face cosine +0.15 over text; the Gemini judge lines were not run. `--keyframe-mixed-shots` also keyframes shots holding people AND design characters (people from sheets, designs from text; `ShotRoute.designs`); off by default, since research 0034 measured no gain and one merged person in 10 mixed shots. Research 0034 also found SFace "first face" scoring picks helmets and Chewbacca: score faces with its `score_window.py` (eye-labelled), not 0030's `window_faces.py`.
- `faces.py` -- face identity, the one place "which face in this frame is this character" is decided (task 0018): `FaceIdentity` (YuNet + SFace from `LOSSY_FACE_MODELS`; `find` keeps YuNet's detection order because 0034's `labels.json` indexes it), `pick` (research 0034's rule: the by-eye label, else the tallest face; never the first face), `most_like`, `signature`, `sheet_face`, frame sampling for scoring (`shot_times`, `frame_at`), and the swap seam: `load_swap_engine` imports screenquote's `face_swap_engine.py` from `LOSSY_FACE_SWAP_ENGINE` (checked against screenquote 1e09a04; needs onnxruntime, so screenquote's venv). Imports only cv2/numpy/stdlib so it runs in that venv too. Research scripts import it, never each other. Tests: `tests/test_faces.py`
- `prompt_format.py` -- prompt formatting functions (CAMERA_TERMS, format_prompt, model-specific variants)
- `strategies_video.py` -- video generation strategies (GenerationStrategy base + Replicate, fal.ai, RunPod WAN T2V, RunPod VACE, RunPod LTX-2, RunPod LTX-2.5)
- `strategies_audio.py` -- audio/speech generation strategies (AudioStrategy base + ElevenLabs, MMAudio, RunPod, SpeechStrategy)
- `runpod_pod.py` -- shared RunPod pod lifecycle (`RunPodSession`): provisions across a cloud x GPU fallback matrix, `with_setup_retry` re-provisions on boot failure, exit-time stray-pod sweep. Invariant: every path that abandons a pod (`forget_pod`, setup retry, re-create) terminates it, and a timed-out ComfyUI job is cancelled (`cancel_job`; a pod that will not release its worker is flagged `wedged` and replaced), and `_owned_pod_ids` is append-only so the exit sweep still covers a failed terminate. Ownership is also journaled to disk (`pod_journal.py`, `<output>/runpod_journal/`, ADR 0010): claims are written before the create/terminate they protect, and `reconcile_journals()` terminates what a dead earlier run in the same output dir left, before the next create. `create_pod` refuses to rent (`UnsafeToAllocateError`) while a pod this session abandoned is unconfirmed gone, and the exit sweep repeats until the account confirms clean (`cleanup_confirmed`). Every RunPod strategy builds on this.
- `pod_ssh.py` -- how pods are ssh'd: one private key (`LOSSY_RUNPOD_SSH_KEY`, else `~/.ssh/id_ed25519`/`id_rsa`; must be passphrase-less) whose public half is derived from the private file, checked against its `.pub`, and registered as the pod's `PUBLIC_KEY`. Every ssh/scp uses `-F /dev/null -i KEY -o IdentitiesOnly=yes -o IdentityAgent=none` (an agent such as 1Password's offers many keys and the server hangs up with "Too many authentication failures" before ours is tried). `create_pod` checks the key before renting and then `wait_for_ssh` probes sshd: not-ready retries with backoff, a "Permission denied" is `PodSshAuthError` (pod terminated, never retried). Tests: `tests/test_pod_ssh.py` (fake `ssh` on PATH); `tests/conftest.py` stubs both for other tests.
- `runpod_account.py` -- the one place that asks the RunPod account about pods: `list_pods`, `lookup(pod_id)`, `terminate(pod_id)` (-> `Verdict`: `Presence` GONE / RUNNING / UNKNOWN, the API error, whether GONE rests on "not found") and `balance()`. ADR 0010's evidence rules live here once: a claim clears only on a confirmed terminate, "not found" or EXITED; a timeout/5xx is UNKNOWN, never GONE; absence from the listing is no evidence. `RunPodSession`, `pod_journal`'s CLI and `tools/capped_run.py` all use it (tests fake `sys.modules["runpod"]` or monkeypatch `capped_run.account`). Tests: `tests/test_runpod_account.py`
- `pod_journal.py` -- the per-session pod ownership journal (claims, late-create windows, flock liveness). Policy in `docs/design/adr/0010-pod-ownership-journal.md`.
- `manifest.py` -- single source of truth for on-disk filename conventions and the `shots.json` v2 schema; also owns `encode_fingerprint`/`check_encode_fingerprint`, which stamp progress files so a resumed run detects and refuses output from a since-changed encode.
- `pass_progress.py` -- the one home for a generation pass's resume state: `PassProgress` loads a pass's progress file (refusing one from a different encode), records adopted, succeeded and failed units, and saves atomically; `FailureStop` is the stop after `MAX_CONSECUTIVE_FAILURES` units fail in a row. `run_decode`, `run_audio` and `run_speech` all use it and save after every unit (research 0047 G2). Tests: `tests/test_pass_progress.py`
- `config.py` -- `.env` loading, Gemini model-id constants, and the video/audio strategy registries (name -> class + capability flags).
- `tools/capped_run.py` -- supervisor for unattended RunPod runs: hard spend cap measured from the account balance, retries, pod sweep. `--retries` counts attempts in a row that complete no new shot in `--progress` and cache no new keyframe in the `keyframes/` dir beside it (the keyframe strategy's prepare phase, research 0047 G4) (a healthy run that keeps losing its process is never cut off); decode's exit 7 (`config.EXIT_ONLY_EXHAUSTED_SHOTS`: every shot tried, only always-failing ones left) is passed through and never relaunched. Use it for any long `decode.py` run. Fails closed: a balance unreadable for `--max-stale` s (or a dead watcher) stops the child (exit 6), spend meanwhile is estimated at `--burn-per-hr`, and the stop line is cap minus a reserve covering poll + stop time. Sweeps only pods the child's ownership journal claims: pass `--output-dir <the decode output dir>` (or `--sweep-account`, which kills every new pod and is only safe if nothing else uses the RunPod account). Launch and stop share one lock (`Run`), so no child starts after a stop. Tests: `tests/test_capped_run.py`
- `tools/pgs_to_srt.py` -- OCRs a bitmap (PGS) subtitle track to SRT; BluRay rips need it before encode stage 2 (ffmpeg cannot convert them)
- Gemini backend: `LOSSY_GEMINI_BACKEND=vertex` (with `LOSSY_ENCODE_MODEL=gemini-3.1-flash-lite`) routes encode/voice-casting calls through Vertex AI on the same GCP project when the AI Studio key is rate-limited. Default is `aistudio`
- `tools/fidelity.py` -- fidelity yardstick (research 0033): N=10 top-1 of each reconstructed shot against its source shot at shot/scene/film level, with SigLIP2 SO400M on MPS/CPU. Needs the optional extra: `uv run --extra fidelity python tools/fidelity.py SOURCE RECON --others ... -o DIR [--scan]`. SOURCE must be the encoded file (`media/seinfeld_s01e03.mp4` is actually The Stake Out; use the NAS BluRay); a flat `--scan` means a wrong source or time map
- `tools/face_swap.py` -- HyperSwap face-swap post-pass on a stitched window: shots naming one to three people, each face followed through the shot going to the sheet it is most like (one face per character, no second choice, every frame or none), shot edges taken from the video's own cuts (stitched cuts sit up to 3 frames off `shots.json`). Run with screenquote's venv and `LOSSY_FACE_SWAP_ENGINE` set (see its docstring); research / non-commercial weights; swapped footage is not committed (public repo). The 0.10 line is near noise, so a face must also beat the runner-up named character by `MIN_MARGIN` (0.05, median over the shot) or it claims nobody; the margin is unmeasured on real footage (research 0039, "Guard"). Still check low-median swaps in `OUT.mp4.json`. Research 0035, "The flicker fix"; research 0039 (two and three people)
- `tools/cast_check.py` -- blind visual check of an encode's cast lists with Opus 5.6 through `claude -p` (subscription, $0): `ENCODE_DIR --out REPORT_DIR --sample 200` shows the model keyframes and the registry, never the cast list, and reports wrong and missing names. Flags only, never an encode input (ADR 0011). Calibrated in research 0056: 238 of 239 labelled wrong names caught; flags on X-wing pilots are not reliable. Tests: `tests/test_cast_check.py`
- `tools/speaker_score.py` -- film-wide speaker accuracy of encodes against public transcripts that name speakers, aligned by words (evaluation labels only, ADR 0011; runs are only read, no model call): `--sources ... --people ... --transcripts DIR --fetch --run v8=DIR --run v10=DIR`; counts, line ids and person ids out, never text. SW4 (research 0059, 1,220 lines): v4 64%, v7 63%, v8 (the launch dir) 66%, v9 56%; the per-shot cast lists cap a candidate-held pick at 76%. Use this, not research 0050's 35 lines, to judge a speaker step. Tests: `tests/test_speaker_score.py`
- `docs/research/0058-opus-cast-backend-trial/trial.py` -- replays the `cast` step's request on Opus 5.6 through `claude -p`, against stored Gemini answers (not an encode backend; none is built). Same inputs: 93 of 98 shots exact vs Gemini's 84; at batch 40 on prompt v2, 90. On SW4's registry text it drops Dodonna and every rebel pilot. Research 0060 checked it: the lead rests on labels Opus made itself, so keep Gemini and do not build the backend yet
- `tools/seam_ratio.py` -- measures I2V chaining seams (boundary frame delta / normal motion) in a clips dir, the research 0023 method
- `stitch.py` -- FFmpeg stitching (video concat, audio/speech track building, muxing)
- `eval.py` -- evaluation CLI (re-encodes output, compares to original, writes quality reports)
- `pipeline.py` -- orchestrator (chains all stages via subprocess)
- `tools/serve.py` -- dev server for compare tool

## Running the Pipeline

```bash
# Full pipeline
python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance

# Dry run (preview commands)
python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance --dry-run

# Skip encoding (re-run decode+stitch only)
python pipeline.py media/film.mp4 -o output/film --strategy fal-seedance --skip encode1 encode2
```

### Individual stages

```bash
# Encode
python encode.py stage1 media/film.mp4 -o output/film
python encode.py stage2 output/film

# Stage 3: character registry (unsupervised — no TMDB)
python encode.py stage3 output/film

# Stage 3: TMDB-seeded (recommended for movies)
# Requires TMDB_API_KEY (see "Secrets"). Get a free key at themoviedb.org/settings/api.
# Find the TMDB ID on themoviedb.org (e.g. Star Wars IV = 11)
python encode.py stage3 output/film --tmdb-id 11
python encode.py stage3 output/film --tmdb-id 60059 --tmdb-type tv  # TV series

# Stage 4: speaker attribution (dialog line -> character, speakers.json)
python encode.py stage4 output/film

# Per-character voice map + short samples (used as written; re-cast by changing the step, ADR 0011)
python voice_casting.py output/film --sample

# Decode (generate clips)
python decode.py output/film --strategy fal-seedance

# Stitch (combine clips into final video)
python decode.py output/film --strategy fal-seedance --stitch
```

Stages that call an API need keys: see "Secrets".

## Running Tests

```bash
uv run python -m pytest -v
```

Use `uv run` (or an activated `uv sync`'d venv) -- a bare system `python -m pytest`
fails at collection with `ModuleNotFoundError: No module named 'scenedetect'` since
deps live in the uv-managed venv, not system site-packages. Tests use mocks for
external APIs. No real API calls in tests.

## Workflow

- Prefer worktrees or task-specific branches for multi-file edits.
- Run tests and linters before handing work back.

## Documentation

- Preserve doc front matter (`id`, `type`, `purpose`, scope, tags, etc.) and keep sections aligned with the docs guide.
- Validate doc front matter against `docs/front-matter-schema.json` if present.
- For docs-specific workflows and permissions, see `docs/AGENTS.md` (details on when to write to different doc directories).

## Guardrails

- **No manual tweaks (ADR 0011).** Every file the decoder, stitcher or a post-pass reads is made by an automated encode step run on the source film, plus generic film-independent choices (models, voice bank, prompts, flags). No person, and no agent who has looked at the film, its frames or its audio, edits a run's inputs: not a shot list, identity block, speaker, costume line, style line, voice or cut. Hand-made data may be used only as an evaluation label to measure a step. To fix an output, fix the step and re-run it. One generic process for any film or show: its outputs are used as written, names included (no post-hoc name strip of run files; the decoder's own automated person-name strip at prompt time stays, Will 20 Dec 2026; model familiarity with a famous film is a recorded limitation, research 0050, which lists each run file and the command that makes it).
- Respect human-owned files flagged in `docs/philosophy/`.
- Keep generated content ASCII unless the project explicitly opts in.
- Do not add new dependencies without discussion; when agreed, add them via `uv add` so `pyproject.toml` and `uv.lock` stay in sync.

## Secrets

Keys live in the 1Password vault `proj-lossy`, one item per key, value in the `credential`
field: `FAL_KEY`, `GEMINI_API_KEY`, `HF_TOKEN`, `REPLICATE_API_TOKEN`, `RUNPOD_API_KEY`,
`TMDB_API_KEY` (e.g. `op://proj-lossy/FAL_KEY/credential`). `.env.tpl` (committed) holds only
`op://` references. `.env.sw4.tpl` is the SW4 full run's two-key subset (`RUNPOD_API_KEY`, `FAL_KEY`) on
budgie's `lossy-budgie` vault (research 0048, "Secrets for the run"). Run anything that needs a key, in a
Manager job (dispatched with `secrets=true`) or on the Mac (prompts 1Password), with:

- `uv run python tools/with_keys.py <command>`
- `uv run python tools/with_keys.py --check` -- each key `set`/`MISSING` (never a value) and whether Google
  default credentials load. Run it before parking on missing credentials: keys are not in the shell
  until `op run`, so a bare environment check says "no key" when there is one.

In a job, don't call `op run` directly (it swaps `HOME`, hiding `~/.ssh` and the Google credentials) or
`op-scope` (refused inside jobs).

Never write a resolved key to a file or print it. Don't regenerate a secret-bearing `.env`
with `op inject`. The old plaintext `.env` is being retired (Nov 2026).
