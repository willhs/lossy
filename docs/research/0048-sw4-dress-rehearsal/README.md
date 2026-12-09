---
id: 0048-sw4-dress-rehearsal
type: note
purpose: "$0 dress rehearsal of the Star Wars IV full run on budgie: every stage's inputs and dry-run, what would stop it, what it costs and how long it takes, and a go/no-go list for 13 Dec 2026."
scope: ["research", "full-run", "decode", "stitch", "speech", "capped-run", "preflight", "budgie"]
tags: ["research", "dress-rehearsal", "star-wars", "full-run", "go-no-go", "cost", "wall-time"]
related:
  - "research/0030-sw4-full-run-preflight/research.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0046-review-1-8-dec-landings/research.md"
  - "research/0047-review-9-dec-fixes/README.md"
---

# SW4 full run: $0 dress rehearsal on budgie (9 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

Steady task `e184fdd9`. **$0**: no pod, no RunPod/fal/Gemini call. budgie's checkout and run dir
were only read. Every dry run used a copy in a scratch dir on budgie (`/tmp`, deleted afterwards).
Confidence tags: **observed** (run here), **source** (read in code or docs), **inferred**
(arithmetic from those).

## Answer

**Not ready today. It can be ready by 13 Dec with one $0 prep job and Will's three steps.** Every
stage's dry run passes on budgie, and nothing in the code blocks the run. Three things in budgie's
*state* do:

1. budgie's lossy checkout is **11 commits behind main** (`d4a955a`). It has none of the 0047
   fixes that landed today. **[observed]**
2. The run registry still has the **pre-18e2855 Chewbacca and Leia blocks**. **[observed]**
3. **378 of 1,298 dialogue lines (29%) have no speech clip**, about $0.82 of fal. Most are at
   30-40 min and 90-120 min. Nothing in the planned command makes them, so the film would be
   silent there. **[observed]**

Items 1 and 2 are filed as one headless $0 task, `322af4cb`. Item 3 is a step for the run job
(paid, before the stitch). One launch hazard is new and is not in any runbook: **Manager kills a
job's leftover processes when its session ends**, so a detached `capped_run` must carry
`MANAGER_KEEP_PROCESS=1` (below). **[source]**

**Cost: about $23-25 RunPod + $0.82 fal. Wall time: about 37-40 h of pod time, plus 2-3 h for the
stitch** (92 min measured on placeholders). So a run started on 13 Dec finishes around 14-15 Dec. To have the film *on* 13 Dec it
has to start by the morning of 12 Dec.

Premise check: the run is 2,070 shots (index 0-2069), not 2,069. The 0047 tasks this note was
told to check (`79246faa`, `08bbbbc3`, `32e0212d`) all **landed on main during this job**
(`43d2c54`, `365cbd6`, `4586eb0`, plus `c6b5d96`, which fixed a main that did not parse). Every
check below was re-run on `c6b5d96`. Run task `0725e309` still has an open subtask "Land defects
5 + 6", but its blocker `0b8d08c0` is done, so that subtask is stale.

## The run as it will be launched

From task `0725e309` (Will, 22-23 Nov, and the 9 Dec registry note) and 0030's command, with
today's flags. On budgie, from `~/projects/lossy` (never a job worktree), under the job's 1Password
token:

```bash
cd ~/projects/lossy                     # must be at main: task 322af4cb
RUN=$HOME/lossy-runs/star_wars_iv_v2
export LOSSY_FACE_MODELS=$HOME/lossy-runs/face_models
STYLE="Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."

# 0. Go/no-go machine checks ($0; expect 0 FAIL once 322af4cb and step 1 are done)
op run --env-file .env.sw4.tpl -- .venv/bin/python docs/research/0048-sw4-dress-rehearsal/check_ready.py $RUN

# 1. Speech for the 378 missing lines (fal, ~$0.82, outside capped_run). Exits nonzero if it stops early (365cbd6)
op run --env-file .env.sw4.tpl -- uv run python decode.py $RUN --speech

# 2. Video, detached so it outlives the job session, then manager_wait
MANAGER_KEEP_PROCESS=1 setsid nohup op run --env-file .env.sw4.tpl -- \
  uv run python tools/capped_run.py --cap 60 --margin 0.5 --no-project --output-dir $RUN \
    --progress $RUN/decode_progress_runpod-ltx25-keyframe.json --total-shots 2070 --shots $RUN/shots.json \
    -- uv run python decode.py $RUN --strategy runpod-ltx25-keyframe --keyframe-generator pod \
       --ltx-one-stage --style-prefix "$STYLE" \
  > $RUN/capped_run.log 2>&1 < /dev/null &

# 3. Stitch (local ffmpeg, $0): native audio + speech, upscaled
uv run python decode.py $RUN --strategy runpod-ltx25-keyframe --stitch --audio-strategy native --scale 1280x704
```

capped_run's exit codes are now 0 (done), 3 (cap), 4 (no progress), 5 (pod not confirmed gone)
and 7 (only shots that failed every try are left; with a pod still up it now says so, 365cbd6).
`--no-project` stays as 0030 had it: the projection would stop the run at $60, not at the real
cost.

## Stage by stage

| # | Stage | Inputs on budgie | Dry run / check | What would stop it | Cost |
|---|---|---|---|---|---|
| 0 | Code | `~/projects/lossy` at `d4a955a`, clean, **11 behind main** | `check_ready`: **FAIL** **[observed]** | Without the pull, 0047's G1-G6 fixes are missing (a cluster of 8 bad shots walls off the film; exit 7 never retries) | $0 (`322af4cb`) |
| 1 | Encode inputs | `shots.json` 2,070 shots, 1,298 dialogue lines, fingerprint `8855b97c449f` (as 0030); `characters.json` 26 characters; `scenes.json` (crawl, hologram) | PASS **[observed]** | - | $0 |
| 1b | Identity blocks | Leia and Chewbacca differ from `data/sw4_characters_photographic.json` (18e2855) | **FAIL** **[observed]** | Not a crash: Chewbacca renders as an ape and Leia bare-shouldered, as 0030's window saw | $0 (`322af4cb`) |
| 1c | Cast list | No film-wide `cast_pass.json` anywhere (Mac or budgie). The run uses stage 3's lists with 0030's Owen/Beru/Tarkin fixes: 27/38 exact on 0045's window, 4 wrong names | not a check | Not a crash. 0045 calls a film-wide pass (~$2 Gemini) "the follow-up if Will wants it" | Will's call |
| 2 | Speech | `speech/` 920 clips, `speech_progress.json` 920 done / 22 failed, same fingerprint; `voice_map.json` is the recast one (Obi-Wan key renamed to the registry's) | **FAIL**: 378 lines missing, 16,367 chars **[observed]** | Not a crash: the stitch mixes what exists. The film is silent on 29% of its lines | **~$0.82 fal** **[inferred]** |
| 2b | Voices | 11 lines are attributed to `commander_1`, `general_motti`, `general_taggi`, `gold_leader`, who have no voice; they get the fallback (Roger, also the narrator) | WARN **[observed]** | - | - |
| 3 | Keyframe phase | Face models in `~/lossy-runs/face_models` load (YuNet + SFace); pod ssh key `~/.ssh/id_ed25519` resolves, passphrase-less; `characters/` holds 7 portraits and no sheets yet | PASS **[observed]** | Missing face models or key stop `prepare()` before any pod | in video |
| 3b | Keyframe plan | - | `decode.py --dry-run` (808aee4 builds every clip graph): **793 keyframe shots, 1,277 text (1,047 design, 230 empty), 12 sheets, <= 829 klein images (~138 min of pod time)** **[observed]** | - | ~$1.1-1.5 |
| 4 | Video | - | same dry run: **2,070 shots, 0 done, 2,687 clips, 126.3 min of video, every graph builds**, rc 0 **[observed]** | Out of balance (Will's top-up); a second paid job on the account; the session-end reap (below) | **~$22-24** |
| 4b | Supervision | `capped_run` + journal, `--output-dir $RUN`; no journal yet; no other capped_run on budgie | 360 tests pass on budgie's venv (`test_capped_run`, `test_review_0047`, `test_review_2026_12_09`, `test_ltx25`, `test_decode`) **[observed]** | - | - |
| 5 | Stitch | 2,070 placeholder clips | **PASS: full-length stitch, rc 0, 7,484.04 s vs 7,484.02 s source, 92 min wall** (below) **[observed]** | - | $0 |
| 6 | Machine | 83 GB free on `/`; 6 cores, 15 GB RAM; ffmpeg, uv, venv present | PASS **[observed]** | - | - |
| 7 | Secrets | budgie has `op` but no token in a plain ssh shell; as of 9 Dec it has none for lossy at all, so a job parks with missing-credentials. The run needs two keys, not six (see "Secrets for the run") | WARN until run under `op run --env-file .env.sw4.tpl` **[observed]** | A job with no token; a job dispatched without secrets (memory: needs cancel + retry) | - |

### The session-end reap (new)

Manager's daemon calls `reapJobLeftovers(jobID)` when a job's session ends
(`manager/daemon/job_body.go:163`). It kills every process whose environment carries that job's
`MANAGER_JOB_ID`, whatever its process group, so `setsid nohup` does not escape it. The opt-out is
`MANAGER_KEEP_PROCESS=1` in the process's environment (`leftover_procs.go:58-60`, `:200`). A process
whose cwd is under a removed job worktree is killed too (`workspace.go:2167`), so launch from
`~/projects/lossy`. **[source]**

A 37-40 h run cannot sit under a Bash background task (2 h max), so the run job has to detach and
call `manager_wait`. That ends the session, and without the opt-out the reap SIGTERMs
`capped_run`. capped_run handles SIGTERM cleanly (stops decode, sweeps the pod), so nothing is
lost. The run just stops at the first wait. Seinfeld's 11 h run predates the reaper (2026-10-30).
Not observed here: it needs a live job. **[inferred from source]**

### Stitch at full length (placeholders)

A film-length stitch had never been run (the longest was 0026's 23 min). Here it ran on 2,070
blank placeholder clips: grey 640x352 frames with a sine track, one clip per shot at the shot's
length + 0.1 s. They were made with ffmpeg in 136 s, 80 MB in all, with no footage. The stitch
used the run's real `shots.json`, `speech/` and `scenes.json` and the planned stitch flags
(`--audio-strategy native --scale 1280x704`), at `nice 15` on budgie:

| Measure | Result |
|---|---|
| Exit | rc 0, every clip used (2,070 of 2,070), native audio 2,070 of 2,070, speech track muxed |
| Length | **7,484.04 s** against the source's 7,484.02 s (last shot's `end_s`). Drift is 0.02 s over 124.7 min |
| Output | 1280x704 h264 + aac, 193 MB; scene cuts `crawl` and `hologram` were also written |
| Wall time | **92 min** (5,525 s), peak RSS 249 MB |
| Disk | `adjusted/` 13 MB, `audio/` 380 MB (the native wavs). budgie went from 78 to 76 GB free |

**[observed]** Limits: flat grey encodes far faster than real footage, so 92 min is a floor for the
upscale encode. Allow about 2-3 h. Placeholders are single clips, so the 360 split shots' joins
were not exercised here (0030 tested those on 120 shots). Real 640x352 clips are larger than these.
0030's window is the only size evidence, and 76 GB is far more than the run can use. **[inferred]**

## Cost and wall time

| Item | Basis | Pod-hours | Cost |
|---|---|---|---|
| Video, one-stage 640x352 | 2,687 clips x 47.0 s (0030, measured on secure A40) | 35.1 | $22.1 |
| klein sheets + keyframes | <= 829 images x 7.3-10 s (0030 measured / dry-run estimate) | 1.7-2.3 | $1.1-1.5 |
| Boots | 40 GB LTX + 12.5 GB klein, ~15 min per pod, 1-4 pods | 0.3-1.0 | $0.2-0.6 |
| **RunPod total** | secure A40 $0.63/h | **37-38.5** | **$23.4-24.2** |
| Same on community A40 ($0.35/h, never free in 0030) | | | $13 |
| Speech fill | 16,367 chars x $0.05/1k (fal ElevenLabs) | - | $0.82 |
| Stitch | local | - | $0 |

Cross-check: 0030's "low res + native audio" line is $0.011/shot, **$23 for the film**. The $60
cap leaves 2.5x headroom. **[inferred]**

Wall time is mostly pod time: one pod, clips in sequence, ~37-38 h. Add speech (~10-20 min,
before) and the stitch (2-3 h after; 92 min measured on placeholders). That is about 40-41 h end to
end. 0030 measured 0.97 GPU-min per shot at low res: 2,070 x 0.97 = 33.5 h for video alone.
**[inferred]**

## Secrets for the run (10 Dec 2026, task `b8761072`)

budgie has no 1Password token for lossy, so a job that needs keys parks with missing-credentials.
The run needs **two** keys, not the six `.env.tpl` lists. Read from the code at `main` (no key
was read or printed). **[source]**

| Key | SW4 needs it? | Where it is read | What it is used for |
|---|---|---|---|
| `RUNPOD_API_KEY` | **Yes** | `runpod_account.py:105-107` (every account query), `runpod_pod.py:719`, `:872` (pod create/connect), `keyframes.py:591` (`--keyframe-generator pod` preflight), `tools/capped_run.py:409` (balance read before the child starts) | Pod lifecycle via the RunPod GraphQL API: `create_pod` (`runpod_pod.py:773`, secure/community A40-class, port 22 + ComfyUI), `get_pod`, `get_pods` (`runpod_account.py:115,121`), `terminate_pod` (`:148`), and `myself{clientBalance}` (`:163`) for capped_run's spend cap. No serverless endpoints, templates or network volumes. LTX and klein both run on the pod, so the video step is a RunPod job |
| `FAL_KEY` | **Yes, speech only** | `fal_client` reads it from the env: `strategies_audio.py:893-900`, reached by `decode.py:944-951` (`--speech`) | One model: `fal-ai/elevenlabs/tts/turbo-v2.5` (`strategies_audio.py:878`), ~$0.05 per 1k characters, **$0.82** for the 378 missing lines. The video step does not use it: `keyframes.py:445` is `FalKleinGenerator.preflight`, built only for `--keyframe-generator fal` (`strategies_video.py:2013-2016`), and the run uses `pod` |
| `HF_TOKEN` | No | `runpod_pod.py:200`, `:1508`, `decode.py:446`, `strategies_video.py:1860`, `:1978` | Only for a `PinnedModel` with a `gate_url`. The one in the tree is the Ingredients IC-LoRA (`strategies_video.py:1854`), reached only by `--keyframe-ingredients` or `--strategy runpod-ltx25-ingredients`. The LTX-2.5 files (`strategies_video.py:1685`) and klein's (`:1998`) are pinned mirrors with no `gate_url`, so the pod fetches them without a token. Off in the planned command |
| `GEMINI_API_KEY` | No | `config.py:101`; callers `encode.py`, `voice_casting.py:128`, `eval.py` | Encode and voice casting, both finished. Nothing in check_ready, `--speech`, capped_run/decode video or the stitch reads it (`decode.py`, `stitch.py` and `tools/capped_run.py` have no reference) |
| `TMDB_API_KEY` | No | `encode.py:1479` | Encode stage 3 only |
| `REPLICATE_API_TOKEN` | No | `strategies_video.py:236-250` (`replicate-wan`; the SDK reads the env itself) | Replicate strategies only |

Not secrets from the vault: the pod ssh key is a passphrase-less file on budgie (`pod_ssh.py`), and
`LOSSY_FACE_MODELS` is a directory. The stitch (`decode.py --stitch`) reads no key at all.

Vault `lossy-budgie` holds only those two items, and [`.env.sw4.tpl`](../../../.env.sw4.tpl) is the
whole template:

```
RUNPOD_API_KEY=op://lossy-budgie/RUNPOD_API_KEY/credential
FAL_KEY=op://lossy-budgie/FAL_KEY/credential
```

`check_ready.py` reads the keys to check from that template (`--env-template` picks another), warns
if it lists a key SW4 does not read, and fails if it lacks one. It never fails on `GEMINI_API_KEY`,
`HF_TOKEN` and the others.

### Checklist for Will (before the morning of 12 Dec)

- [ ] **Vault.** Create `lossy-budgie` in 1Password.
- [ ] **Items.** Two items, each with the key in the field `credential`, named exactly:
      `RUNPOD_API_KEY` and `FAL_KEY` (so the refs above resolve).
- [ ] **RunPod key scope.** Make a *restricted* key, not a full-access one. What the code calls:
      create, list, read and terminate pods, and read the account balance (`myself`). Nothing else.
      If the console offers per-area toggles, give Pods read/write and the account/billing read;
      leave Serverless, endpoints and storage off. If a restricted key cannot read the balance,
      `capped_run` stops at its first balance read (`tools/capped_run.py:409`), before any pod
      exists, so a too-narrow scope costs nothing: widen it and retry. (I could not confirm the
      console's toggle names from here.)
- [ ] **fal key scope.** An API-scope key (not admin) limited to the one model
      `fal-ai/elevenlabs/tts/turbo-v2.5`, if the allowed-models list is available.
- [ ] **Service account.** Read-only on `lossy-budgie` alone, expiry 2 weeks.
- [ ] **Broker line.** On budgie, add this to `/etc/manager-broker/secrets.toml` (owned by
      `mgrbroker`, mode 0600, so it needs sudo; the broker re-reads it on every request, no
      restart): under `[projects]`, `lossy = "<the service-account token>"`.
- [ ] **Top-ups** (prepaid, auto-reload off; figures from "Cost and wall time"):
      - RunPod: **$30**. The run costs $23.4-24.2 on secure A40, and capped_run wants about $30 at
        start for its projection plus 20%. $60 only if you want the whole `--cap 60` as headroom.
        Nothing else may draw on this account for ~40 h.
      - fal: **$2** or the platform's minimum. Speech is $0.82; the keyframes are drawn on the pod,
        not on fal.
- [ ] **Then** on job `52a0929a`: "Grant secrets and restart".

## Go/no-go for 13 Dec

**Machine checks** (rerun `check_ready.py` on launch day; GO when it prints 0 FAIL):

- [x] budgie checkout at main (`322af4cb`, done 9 Dec: see addendum)
- [x] Leia/Chewbacca blocks match 18e2855 (`322af4cb`, done 9 Dec: see addendum)
- [ ] speech covers all 1,298 lines (run step 1, $0.82 fal)
- [x] shots.json 2,070 shots, fingerprint `8855b97c449f`
- [x] face models, pod ssh key
- [x] keyframe dry run: 2,070 shots, 2,687 clips, 793 keyframed, 12 sheets
- [x] run-path tests on budgie's venv (360 pass)
- [x] stitch rehearsal at full length (above)
- [x] disk (83 GB free), no other capped_run, no journal claims

**Will's steps:**

- [ ] **GO on the run.** Job `08db840b` is on hold: "no full run until character continuity is
      ready... re-schedule only on Will's explicit GO" (28 Nov), and it is scheduled far out. Its
      task `0725e309` still carries the 23 Nov HOLD.
- [ ] **Top up RunPod** (task `d3f1ef86`). It needs about $30 at start for the projection plus
      20%, or $60+ to cover the whole cap. Not read here (no RunPod call).
- [ ] Keep the RunPod account free of other paid jobs for ~40 h. capped_run reads the
      account-wide balance.
- [ ] Decide on the film-wide cast pass (~$2 Gemini, 0045) and the costume lock (`1fb1b209`,
      idea). Both are off in the command above. Neither blocks the run.
- [ ] Start by the morning of 12 Dec if the film must exist on 13 Dec.

**Run job's steps** (append to `0725e309`): `check_ready` → speech → detached capped_run with
`MANAGER_KEEP_PROCESS=1` → `manager_wait` → stitch → report (0030's list: FINAL line, $/shot,
min/shot, `pods []`, empty journal, resume command).

## Addendum, 9 Dec 2026: budgie prepped (task 322af4cb)

$0, no pod, no paid call. Two writes on budgie, nothing else:

1. `~/projects/lossy` fast-forwarded `d4a955a` → `011a418` (`git pull --ff-only`; it was clean and
   12 behind). `pyproject.toml` and `uv.lock` did not change, so no `uv sync`.
2. `~/lossy-runs/star_wars_iv_v2/characters.json`: backed up to
   `characters.pre-18e2855-2026-12-09.json`, then only the `description` of
   `princess_leia_organa` and `chewbacca` copied from
   `0030-sw4-full-run-preflight/data/sw4_characters_photographic.json`. Checked after: the raw
   diff is those 2 lines; field-by-field, all 26 characters match the backup except those two
   descriptions; every `shots` list is identical (0030's Owen/Beru/Tarkin fixes kept).

`check_ready.py` re-run (LOSSY_FACE_MODELS set, from `~/projects/lossy`), exit 1:

```
PASS  checkout at origin/main                                   011a418, 0 behind origin/main, clean
PASS  checkout is not a job worktree
PASS  shots.json                                                2070 shots, 1298 dialog lines, fingerprint 8855b97c449f
PASS  identity blocks match 0030's photographic file (18e2855)  26 characters; differ: none
FAIL  speech covers every dialog line                           920/1298 done; 378 left, 16367 chars (~$0.82 fal ElevenLabs)
WARN  every attributed speaker has a voice                      18 voices; 11 lines by ['commander_1', 'general_motti', 'general_taggi', 'gold_leader'] use the fallback voice
PASS  face models (LOSSY_FACE_MODELS)
PASS  pod ssh key
WARN  RUNPOD_API_KEY in env                                     unset here; run under `op run --env-file .env.tpl --`
WARN  FAL_KEY in env                                            unset here; run under `op run --env-file .env.tpl --`
PASS  keyframe dry-run                                          rc 0; 793 keyframe shots, 1277 text shots; 2070 shots as 2687 clips (126.3 min)
PASS  disk free                                                 82 GB free (need ~30)
PASS  no other capped_run (balance is account-wide)             none
PASS  no pod journal claims left                                no journal yet

1 FAIL, 3 WARN, 10 PASS
```

As predicted: the only FAIL left is speech (run step 1, which the run job does). The WARNs are the
env keys (gone under `op run`) and the known fallback-voice lines (row 2b).

## Not done

- No pod or paid call, so pod boot, real clip sizes and the balance are not measured. Real clips are
  larger than the placeholders: 0030's window is the only size evidence.
- The reap was read in Manager's source, not seen on a live job.
- Face swap (`tools/face_swap.py`) is a post-pass on the stitched film. It is not part of the
  launch and was not rehearsed (screenquote is on budgie).

## Files

- [`check_ready.py`](check_ready.py): the go/no-go machine checks. $0, read-only.
- [`decisions.tsv`](decisions.tsv): the decision trail.
- Captured output (plan, stitch log, check runs) is in the job workspace's `evidence/`, not
  committed (counts only; no frames).
