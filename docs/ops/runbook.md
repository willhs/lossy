---
id: runbook
type: runbook
purpose: "Document operational procedures and recovery steps."
scope: ["ops"]
non_goals: []
tags: ["runbook", "ops"]
related: []
---

## Purpose
Document how to operate, monitor, and recover the system during incidents.

## RunPod pod failures

RunPod strategies (`runpod-wan`, `runpod-wan22`, `runpod-wan-enriched`, `runpod-vace`,
`runpod-ltx2`, `runpod-ltx25`, `runpod-ltx25-keyframe`, `runpod-ltx25-ingredients`) share
pod lifecycle handling in `runpod_pod.RunPodSession`:

- **Pod dies before ComfyUI is ready** (CUDA init failure, no capacity on a GPU type,
  ComfyUI never comes up) — `RunPodSession.with_setup_retry` re-provisions on a fresh
  pod automatically, up to `POD_SETUP_ATTEMPTS` times with linear backoff. Nothing to
  do manually unless every attempt is exhausted; if so, check RunPod capacity for the
  configured GPU types before retrying by hand.
- **GPU/cloud fallback order** — `LOSSY_RUNPOD_CLOUD` controls the cloud fallback order
  (default `COMMUNITY,SECURE`; community is tried first and fully exhausted across all
  configured GPU types before escalating to secure cloud, which costs more but is
  guaranteed; the cost tracker bills the SECURE rate on fallback, via `runpod_pod.rate_for` — A6000 $0.59/hr vs $0.33 community, other GPUs community x1.8 unless the API reports `costPerHr`). Set `LOSSY_RUNPOD_CLOUD=SECURE` to pin to secure cloud, or reorder to
  change preference.
- **Stray pods left running / pod ownership journal (ADR 0010)** — Active claims and late-create windows live in `<output_dir>/runpod_journal/` (`pod_journal.py`), checked against the RunPod account via `runpod_account.py` before every `create_pod` and on exit. Dead peers' pods are terminated and unconfirmed claims are adopted; if the account cannot be queried or an abandoned pod cannot be confirmed gone, `create_pod` raises `UnsafeToAllocateError` rather than double-renting. Inspect or clear a stalled claim after checking the RunPod console with:
  ```bash
  uv run python -m pod_journal list <output_dir>
  uv run python -m pod_journal forget <output_dir> <pod_id>
  ```
  **After a crash or a reboot** the pod is still billing: `uv run python -m pod_journal end <output_dir>` (with `RUNPOD_API_KEY` set) ends the pods dead sessions left up and clears their claims; it leaves a running session and its pods alone and exits 1 while one is running or anything is unconfirmed. `forget` only drops the claim: the pod goes on billing. A relaunched `decode.py` also ends a dead run's pods before it rents, but it leaves an unexpired `--keep-pod` pod up; `end` terminates that one too.
  Pods without a journal entry are left alone unless `LOSSY_RUNPOD_SWEEP=1` is set (use with care: can kill another active run).
- **Pod SSH failures (`pod_ssh.py`)** — Pods authenticate with a single passphrase-less key (`LOSSY_RUNPOD_SSH_KEY`, else `~/.ssh/id_ed25519` or `id_rsa`) using `-F /dev/null -o IdentitiesOnly=yes -o IdentityAgent=none` so SSH agents (e.g. 1Password) do not trigger "Too many authentication failures". Not-ready sshd retries with backoff; persistent `Permission denied` raises `PodSshAuthError`, terminates the pod, and stops without retrying.
- **An unknown answer keeps the pod** — every pod question goes through `runpod_account.py` (`tools/runpod_door_check.py` fails code that goes around it). An error, time-out or half answer is never read as "gone": a resume keeps the pod in `runpod_pod.json` (`Could not confirm pod ... is serving`; if it really is dead, setup fails and replaces it), `pipeline.py`'s safety net keeps the state file and says so, and `capped_run` reports the pod as not confirmed (exit 5 after a successful command). Check the RunPod console when you see these.
- **`decode.py` needs a supervisor** — it refuses a RunPod render of more than 20 clips still to do (`config.UNSUPERVISED_MAX_CLIPS`), video, A/B manifest or `--audio`, before anything is rented. Run it under `capped_run` (which sets `LOSSY_CAPPED_RUN` for its command; `pipeline.py` can be the command too), or pass `--unsupervised` (`decode.py` or `pipeline.py`) to run with no spend cap. Dry runs are exempt; `--dry-run` with `--audio`/`--speech` is refused because it would really run. `--speech`, fal and Replicate rent no pod and are not gated.
- **Unattended long runs (`tools/capped_run.py`)** — Always supervise long RunPod decodes with `tools/capped_run.py --output-dir <dir> --progress <progress.json> --cap <USD>`. To resume, relaunch the same command: the cap carries over (`<dir>/capped_run_budget.json`; delete it for a new budget). Exit codes: `0` done, `3` spend cap reached, `4` no progress for `--retries` attempts (checks both `progress` and cached `keyframes/`), `5` pod not confirmed gone, `6` stale balance / dead watcher (fails closed), `7` `EXIT_ONLY_EXHAUSTED_SHOTS` (every shot tried, only always-failing shots left; not relaunched), `8` `EXIT_CHANGED_SHOTS` (finished shots no longer match the encode files or flags: relaunch with `--changed-shots render` or `keep`, or `LOSSY_CHANGED_SHOTS` set to it). If it is killed outright, its command ends the pod and stops by itself within 10 s. A log it cannot write (full disk) does not stop it enforcing the cap.
- **Full SW4 run** — the launch blocks, stop lines and "If it stops early" are one page: `docs/research/0048-sw4-dress-rehearsal/README.md`. When launching detached from a Manager job, set `MANAGER_KEEP_PROCESS=1` so session cleanup does not kill the background run.
- **First clip after a fresh pod boot fails** even though `/system_stats` returned 200
  — that endpoint proves the server process is up, not that the model is sampleable
  yet. This is retried once automatically at the same seed; if it fails twice in a row
  something is actually wrong with the pod.
- **`--keep-pod` idle cost** — pass a duration (default 30 min); the pod arms its own
  `runpodctl remove pod $RUNPOD_POD_ID` before the local process exits, so an
  unattended gap between pipeline stages doesn't bill an idle GPU indefinitely. Never
  run a RunPod strategy expecting to come back to it much later without this.

## Stitch / join quality knobs

- `LOSSY_CROSSFADE` — seconds of dissolve at chained-part joins in `stitch.py`.
  Defaults to `0` (off) as of 2026-08-02: fixing the I2V conditioning-frame bug
  (chained parts now condition on the true last frame, not ~4 frames early) removed
  the rewind the crossfade was masking, and the dissolve costs a visible doubled edge
  on moving subjects. Set `LOSSY_CROSSFADE=0.24` to re-enable if a future join
  genuinely needs masking.
- Concat always re-encodes rather than stream-copying (fixed 2026-08-02) — retimed
  clips carry per-clip effective frame rates, and stream-copying that mixture produced
  non-monotonic timestamps and black flashes at shot boundaries.

## Resume safety

- A resumed video/audio/speech run is managed by `pass_progress.PassProgress` (`pass_progress.py`), which saves after every unit and checks `manifest.encode_fingerprint` of the current `shots.json`. If the shot boundaries or split dialogue turns (`dialog_turns.py`, `encode.py split-dialog`) have changed since the progress file was written, the resume is refused rather than silently mixing artifacts from two different encodes. Legacy progress files that predate this check are caught by an mtime fallback (a `shots.json` newer than the progress file implies the encode moved on). If a resume is unexpectedly refused, check whether the output dir's `shots.json` was regenerated by a later encode run — archive or delete the stale progress/artifacts rather than bypassing the check.

## Gemini rate limits & 1Password secrets

- **AI Studio 429s** — If the AI Studio key hits project-wide per-minute/region limits, route encode/voice-casting calls through Vertex AI on the same GCP project:
  `LOSSY_GEMINI_BACKEND=vertex LOSSY_ENCODE_MODEL=gemini-3.1-flash-lite`
- **1Password secrets** — Plaintext `.env` is retired in favour of `.env.tpl` (`op://proj-lossy/...`). Run CLI commands with `uv run python tools/with_keys.py <cmd>`, and check availability (no values printed) with `uv run python tools/with_keys.py --check`. A `config.load_env()` check prints "no key" in a `secrets=true` job even when the keys are available. Details: "Secrets" in `.gent/rules.md`.
