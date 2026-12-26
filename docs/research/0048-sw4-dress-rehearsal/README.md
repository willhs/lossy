---
id: 0048-sw4-dress-rehearsal
type: note
purpose: "The one current launch page for the Star Wars IV full run ('Waiting on Will' and 'The run as it will be launched', sw4_v11, 26 Dec 2026), after the record of the $0 dress rehearsal on budgie (9-10 Dec): stage inputs, dry runs, costs and go/no-go."
scope: ["research", "full-run", "decode", "stitch", "speech", "capped-run", "preflight", "budgie"]
tags: ["research", "dress-rehearsal", "star-wars", "full-run", "go-no-go", "cost", "wall-time"]
related:
  - "research/0030-sw4-full-run-preflight/research.md"
  - "research/0045-per-shot-cast-list/research.md"
  - "research/0046-review-1-8-dec-landings/research.md"
  - "research/0047-review-9-dec-fixes/README.md"
  - "research/0065-sw4-v11-claude-cast/README.md"
  - "research/0066-sw4-prompt-length/README.md"
---

# SW4 full run: $0 dress rehearsal on budgie (9 Dec 2026)

Vision alignment: Have an online presence (goal: complete a movie or TV show reconstruction, Star Wars IV)

## Waiting on Will (26 Dec 2026)

**v11 passes every free check. Nothing is launched and nothing is copied to budgie.** What is left
needs Will's yes or money, in this order:

1. **Yes to v11 as the encode**, with General Dodonna (about 27 shots) and most X-wing pilots (about
   124) left unnamed: they may look different from shot to shot.
2. **A 1Password token for lossy on budgie.** Job `08db840b` shows it as the reason it is queued.
   Steps: the [vault, items, service account and broker line](#checklist-for-will-before-the-morning-of-12-dec)
   (ignore that list's date, sums and job number).
3. **Nothing to decide on the left-out creatures.** The rerun with a face sentence
   [ran on 26 Dec and failed](../0066-sw4-prompt-length/README.md#the-face-sentence-result-26-dec): it
   gave Chewbacca the right face and lost or blended someone else in four of eight shots. The option
   stays off, so some creatures and robots will be drawn as people or left out. (The long-prompt test
   [ran](../0066-sw4-prompt-length/README.md#result-26-dec-2026-run-after-this-note-keep-the-long-texts):
   keep the long texts.)
4. **A render budget:** a **$50 RunPod cap**. The [money sheet](../0054-sw4-money-sheet/research.md#recommendations)
   finds the $50-60 total ceiling too low.
5. **Top up** RunPod to $52 and fal to $3, auto-reload off, and run no other paid RunPod job.
6. **GO**, then move job `08db840b`. Publishing the film is also Will's.

**What will be launched.**

| | |
|---|---|
| Encode | `sw4_v11` ([0065](../0065-sw4-v11-claude-cast/README.md)): 10 of 2,070 shots with a confirmed main-character error (v10: 369), speakers 79.1% right (v10: 62.7%); style line made again on 26 Dec |
| Source | the Mac, `~/lossy-encode/sw4_v11`: `characters.json`, `costumes.json`, `shots.json`, `speakers.json`, `voice_map.json` |
| Checksum of those five | `412d79a1dafcf6a3f2d81aa6f0c7e73e80418079e6c537a0e8350c7f56ff8681` (`sha256sum <the five, by name> \| sha256sum`) |
| Run dir | `budgie:~/lossy-runs/star_wars_iv_v11` (step 0 makes it) |
| Stitched film | `star_wars_iv_v11_reconstructed_runpod-ltx25-keyframe+native.mp4`, in the run dir |
| Final film | the Mac, `~/lossy-post/sw4-v11/result/sw4-v11-swapped.mp4` |
| Spend | $37-45 RunPod (secure A6000/A40, [forecast](../0054-sw4-money-sheet/research.md#native-render-forecast)) + about $2.66 fal speech |
| Stop lines | [below](#stop-lines) |

`check_ready.py` pins the five files by sha256, so it fails on v7, v10, the old v11 copy or any later
re-encode. A change to any of them means new pins in that script and a new checksum here.

## Dress rehearsal record

Steady task `e184fdd9`. **$0**: no pod, no RunPod/fal/Gemini call. budgie's checkout and run dir
were only read. Every dry run used a copy in a scratch dir on budgie (`/tmp`, deleted afterwards).
Confidence tags: **observed** (run here), **source** (read in code or docs), **inferred**
(arithmetic from those).

## Answer

> **Do not launch without Will: see [Waiting on Will](#waiting-on-will-26-dec-2026) at the top.** The
> only command block to use is [The run as it will be launched](#the-run-as-it-will-be-launched)
> (26 Dec, v11). Everything else below is the dated record of 9-13 Dec: its run dirs, flags, costs,
> dates and unticked boxes are out of date.

> **Update, 10 Dec:** see "Go/no-go, 10 Dec 2026" near the end. It is NO-GO until the pre-spawn
> secrets template is settled (G1, task `1c0df348`). Everything else checks out.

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

**This is the one launch page (26 Dec 2026).** It replaces every earlier command: the older
sections of this note, research 0030 and the notes on task `0725e309` are a dated record. The run
reads `budgie:~/lossy-runs/star_wars_iv_v11`, a copy of
[0065](../0065-sw4-v11-claude-cast/README.md)'s automated encode (ADR 0011, no manual tweaks): 2,070
shots, 1,413 dialog lines, 22 voices. It renders at **native 1280x704**, with the style line from
`shots.json` and the film-wide costume file
([0049](../0049-film-wide-costume-lines/research.md)).

**Do not start without Will's GO** and the rest of [Waiting on Will](#waiting-on-will-26-dec-2026).
Task `0725e309` is on hold, and job `08db840b` stays unscheduled until Will moves it. Then:

- Set `CAP`. It is the total for the whole run, counted from the first launch.
  - **First launch** (no `capped_run_budget.json` in the run dir): the smaller of the approved RunPod cap and
    (RunPod balance - 2).
  - **Relaunch** (that file is there): the same `CAP` as last time, not worked out again. The balance has gone
    down by what was spent, so the first rule would stop a run that still has budget. To see it:
    `grep -o '(cap [^ ]*' ~/lossy-runs/star_wars_iv_v11/capped_run.log | tail -1`
- Run it in `bash` on both machines (budgie's zsh chokes on pasted `#` comments), **one part at a
  time**: 0, then A, B after A's run has ended, C after B. Each part is a subshell that stops at its
  first failure, so a part pasted too early does nothing. An agent saves the part to a file and runs
  `bash FILE`. The check "no other capped_run" FAILs on any process whose command line has that name in
  it, so a part given to `bash -c` finds itself, and so does one beside a shell or editor that names it.

```bash
# ---- 0. the Mac, once: copy v11's five files to its own run dir on budgie ($0) --------------
(
set -eu
FILES="characters.json costumes.json shots.json speakers.json voice_map.json"
cd $HOME/lossy-encode/sw4_v11
ssh budgie 'mkdir -p lossy-runs/star_wars_iv_v11'      # its own dir: never v7's
rsync -a $FILES budgie:lossy-runs/star_wars_iv_v11/    # safe to paste again
ssh budgie "cd lossy-runs/star_wars_iv_v11 && sha256sum $FILES | sha256sum" | grep 412d79a1dafcf6a3
)

# ---- A. budgie: check, speech, check, launch the video --------------------------------------
(
set -eu
: "${CAP:?first launch: the smaller of the approved RunPod cap and (RunPod balance - 2). Relaunch: the same CAP as last time}"
cd ~/projects/lossy                                   # never a job worktree
git pull --ff-only
RUN=$HOME/lossy-runs/star_wars_iv_v11
export LOSSY_FACE_MODELS=$HOME/lossy-runs/face_models
CHECK=docs/research/0048-sw4-dress-rehearsal/check_ready.py

# 0. After a crash or reboot: end the pod a dead run left billing, and clear its claim. Else nothing.
op run --env-file .env.sw4.tpl -- uv run python -m pod_journal end $RUN
# 1. Machine checks before any money. Stops on any FAIL.
op run --env-file .env.sw4.tpl -- uv run python $CHECK $RUN --before-speech
# 2. Speech (fal, ~$2.7). Exit 7 = only refused or failed lines are left; step 3 says which.
op run --env-file .env.sw4.tpl -- uv run python decode.py $RUN --speech || [ $? -eq 7 ]
# 3. The same checks, speech now required. A line that failed (not refused): paste A again.
op run --env-file .env.sw4.tpl -- uv run python $CHECK $RUN
# 4. Video, detached so it outlives the shell or the job session
PYTHONUNBUFFERED=1 MANAGER_KEEP_PROCESS=1 setsid nohup op run --env-file .env.sw4.tpl -- \
  uv run python tools/capped_run.py --cap "$CAP" ${BASELINE:+--baseline $BASELINE} --margin 0.5 --no-project \
    --output-dir $RUN --progress $RUN/decode_progress_runpod-ltx25-keyframe.json \
    --total-shots 2070 --shots $RUN/shots.json \
    -- uv run python decode.py $RUN --strategy runpod-ltx25-keyframe --keyframe-generator pod \
       --costume-file $RUN/costumes.json \
  >> $RUN/capped_run.log 2>&1 < /dev/null &
)

# ---- B. budgie, once the log ends "FINAL rc=0": stitch ($0, native audio + speech) ----------
(
set -eu
cd ~/projects/lossy
RUN=$HOME/lossy-runs/star_wars_iv_v11
grep 'FINAL rc=' $RUN/capped_run.log | tail -1 | grep 'FINAL rc=0[ ;]'

# Stitch (local ffmpeg, $0): native audio + speech, clips already 1280x704. Allow over 3 h
# (research 0053), past a Bash background task's 2 h: detach it like A's render.
uv run python decode.py $RUN --strategy runpod-ltx25-keyframe --stitch --audio-strategy native

# QC report (ffmpeg only, $0, ~6 min): read $RUN/qc/report.md and the contact sheets before uploading
uv run python docs/research/0053-sw4-stitched-film-qc/qc_report.py $RUN
)

# ---- C. the Mac, after B: face swap on the CPU ($0); paste again to resume ------------------
(
set -eu
[ "$(uname)" = Darwin ]
cd ~/projects/lossy                                   # a checkout at main; nothing is written in it
SRC=budgie:lossy-runs/star_wars_iv_v11
SQ=$HOME/projects/screenquote
POST=$HOME/lossy-post/sw4-v11
mkdir -p $POST/runtime $POST/run $POST/result
rsync -a $SQ/.venv/ $POST/runtime/venv/
rsync -a $SQ/screenquote_web/face_swap_engine.py $POST/runtime/
rsync -a budgie:projects/screenquote/state/face_swap_models/ $POST/runtime/models/
rsync -a $SRC/shots.json $POST/run/
rsync -a $SRC/characters.json $POST/run/
rsync -a $SRC/characters/ $POST/run/characters/        # the sheets the render drew
rsync -a $SRC/star_wars_iv_v11_reconstructed_runpod-ltx25-keyframe+native.mp4 $POST/run/input.mp4
export PYTHONDONTWRITEBYTECODE=1 LOSSY_FACE_SWAP_ENGINE=$POST/runtime/face_swap_engine.py
PY=$POST/runtime/venv/bin/python
N=$($PY -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["shots"]))' $POST/run/shots.json)
timeout -s TERM -k 30s 21600 $PY tools/face_swap.py $POST/run/input.mp4 $POST/run 0 $N \
  $POST/runtime/models $POST/result/sw4-v11-swapped.mp4 --jobs 3 >> $POST/result/swap.log 2>&1
)
```

### Stop lines

| When | Stop if | How |
|---|---|---|
| Before any money (part A step 1) | `check_ready.py` prints a FAIL, which includes any of the five files not being v11's | part A stops by itself |
| All run | spend reaches `CAP` - $0.50 | `capped_run` stops by itself, exit 3 |
| First 50 video shots | over **$0.023/shot** or **2.3 min/shot** ($1.15 or 115 min for 50), [as measured here](../0054-sw4-money-sheet/research.md#how-the-run-job-checks-the-first-50) | TERM the `capped_run` supervisor |
| Same time, by eye: clips | black bars inside the frame, or written text, on any lit clip in `clips/runpod-ltx25-keyframe/` | the same |
| Same time, by eye: keyframes | in `keyframes/kf_NNNN.png` for shots 379, 398, 703, 1205, 1221, 1320, 1335, 1693, 2053, 2065 (all drawn before the first clip): a grid or sheet layout, or a person missing or merged | the same |

Those ten shots have the longest keyframe editor prompts (675 to 727 tokens, past the 512 klein's own
pipeline reads; nothing on the pod cuts them, [0066](../0066-sw4-prompt-length/README.md)).

**While A's run is going.** After the first-50 checks pass, a Manager job waits with `manager_wait`
(`timer`, `rewake_in_seconds` 14400, `max_rewakes` 30 **on every call**; the job needs
`secrets=true`), then checks `pgrep -af tools/capped_run.py` and `tail $RUN/capped_run.log`.

**If it stops early.** capped_run's exit codes: 0 done, 3 cap, 4 no progress, 5 pod not confirmed
gone (check the RunPod console first), 6 balance unreadable, 7 only shots that failed every try
are left, 8 finished shots have changed. No `FINAL` line and no `capped_run` running: it was killed (a
reboot). **After fixing the cause, set the same `CAP` as last time and paste A again**, whichever it was
(pasting A cannot get past two stops, the cap and a changed run file: see the table). `capped_run` keeps
the cap's baseline in `$RUN` (leave `BASELINE` unset), and finished clips and speech are skipped. All of
this was rehearsed at full length ([0068](../0068-full-run-rehearsal-with-stops/README.md)). In detail:

| What you see | Do |
|---|---|
| exit 3 (cap) | The same `CAP` stops again at once and rents nothing. Going on needs Will to approve a higher `CAP`: it is the total for the whole run, not an extra amount. (If `CAP` was below the approved cap because the balance was short: top up RunPod, then use the approved cap) |
| part A stops at `pod_journal end` | It says why and what is left. A rental in flight: wait the seconds it names, paste A again. RunPod not answering: the console, then A again |
| `No space left on device`, or `disk free` FAILs | Free space until 30 GB are free, paste A again |
| `cast, prompts and speakers are the launch run's inputs` FAILs | One of the five run files changed. **Stop: this is for Will.** `LOSSY_CHANGED_SHOTS` does not get past this check, and nobody edits the run files or the check to make it pass |
| `keyframe dry-run` FAILs with `rc 8`, or exit 8, and the check above PASSes | The run files are the same, but the code or flags now make something else from them (for example after `git pull`). To render those shots again (paid): `export LOSSY_CHANGED_SHOTS=render`; to leave them as they are: `=keep`. Paste A, then `unset LOSSY_CHANGED_SHOTS`. Which shots: part A's step 4 decode with `--dry-run`. If the run had finished (exit 0), this counts as a new run: set `CAP` by the first-launch rule |
| B stops part-way (killed, disk full) | Paste B again ($0). Clips it had already retimed are kept; the joining and the sound start over |
| C stops part-way | Paste C again ($0). Finished pieces are kept |

**After C.** QC and wrong-person repair are in the [face-swap runbook](face-swap-runbook.md). The
film is `~/lossy-post/sw4-v11/result/sw4-v11-swapped.mp4`. Publishing is Will's.

**Expected.** Dry run of v11, 26 Dec: 2,070 shots as 2,687 clips (126.3 min), 616 keyframe shots, at
most 643 klein images, costume lines on 1,069 shots, 1,413 lines to speak (~$2.66). The
[money sheet](../0054-sw4-money-sheet/research.md#native-render-forecast) projects
**62-72 pod-hours and $37-45 RunPod on secure A6000/A40 [inferred]** from v7's counts, based in part
on 0030's measured SW4 native window. A dearer fallback GPU can reach the cap first; it then stops
with exit 3 and resumes.

**Checked on the Mac, 26 Dec** (`check_ready.py --before-speech` on a dir holding only step 0's five
files, face models from `~/lossy-runs/face_models`, git checks on a scratch clone of main):
**0 FAIL, 3 WARN, 16 PASS**. The WARNs are speech not yet made and the two keys unset outside
`op run`. The same command FAILs on v10 and on the old v11 copy. **Not run on budgie**: part A step 1
is that run.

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
      - RunPod: **$30** at least. The run costs $23.4-24.2 on secure A40. (Correction, 10 Dec: with
        `--no-project` capped_run checks no projection at start. Also, `--cap 60` only works if the
        balance is above $60. With $30, launch with `--cap 28`. See "Go/no-go, 10 Dec".)
        Nothing else may draw on this account for ~40 h.
      - fal: **$2** or the platform's minimum. Speech is $0.82; the keyframes are drawn on the pod,
        not on fal.
- [ ] **Then** on job `52a0929a`: "Grant secrets and restart". **Blocked as written (10 Dec):**
      Manager's pre-spawn check resolves `.env.tpl`, not `.env.sw4.tpl`, so a token that reads only
      `lossy-budgie` parks the job. See "Go/no-go, 10 Dec", G1.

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
- [x] Film-wide cast pass (0045) applied to budgie's `characters.json`, and the costume lock
      (0049) is on in the command above (13 Dec).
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

## Go/no-go, 10 Dec 2026 (sceptical review, task `1e6bb784`)

Run on budgie from a job worktree at `1818214` (= main = budgie's `~/projects/lossy`). $0: no
secret was read, no pod was started and nothing was paid for. The run dir was not written: `find -newer` after
check_ready returned nothing. Tags are as above.

**Verdict: NO-GO as the checklist stands, GO once G1 is settled.** The code, the commands, the
model pulls and the disk all hold. One step in Will's secrets plan would park the run job before it
starts (G1). Two runbook gaps would cost money or a day mid-run (G2, G3), and the run job's notes
now cover both.

### Findings

| # | Finding | Severity | Status |
|---|---|---|---|
| G1 | **The pre-spawn secrets check reads `.env.tpl`, not `.env.sw4.tpl`.** Before Manager spawns any secrets=true job, it runs `op run --env-file <checkout>/.env.tpl -- true`. The file name is hard-coded in Manager's `daemon/secrets.go` (`envTplFileName`), and the call is at `daemon/job_body.go:356-385`. On budgie the checkout resolves to `~/projects/lossy`, and its `.env.tpl` names six refs in vault `proj-lossy`. A service account that can read only `lossy-budgie` cannot resolve them, so job `08db840b` (and `52a0929a` after "Grant secrets and restart") parks with `missing-credentials` before any session starts. **[source]** It costs no money, but if it is found on the morning of 12 Dec the launch day is lost | **Blocker** | Filed `1c0df348` (bet). Will picks one: (a) Manager learns a per-project template (option 1 in the task), or (b) the budgie token also reads `proj-lossy`. Under (b), keep `.env.sw4.tpl` in the commands only if `lossy-budgie` stays readable too |
| G2 | **`--cap 60` does not bind at a $30 balance.** capped_run measures spend as the starting balance minus the balance now (`tools/capped_run.py`, `SpendGuard`), and the stop line is cap minus reserve, which is **$59.50** here (reserve = max(0.5, $3/h x (90 + 240 + 25) s) = $0.50) **[observed, computed with the code]**. With $30 in the account the balance runs out first. The GPU matrix tries community first and falls back to secure up to an L40S at ~$1.42/h (`runpod_pod.py` `rate_for`, `SECURE_MARKUP` 1.8), so a long stretch on secure L40S could pass $30 **[inferred]** | Money / a stalled night | Runbook: **launch with `--cap` = balance at launch - $2** (for example `--cap 28` with $30), or top up past $62 to keep `--cap 60`. Then the run stops cleanly with exit 3, sweeps the pod, and resumes after a top-up |
| G3 | **A relaunch resets the cap and has no runbook.** If budgie reboots or capped_run dies, a new capped_run takes *today's* balance as its baseline, so the cap starts again from zero. `--baseline` exists for exactly this case **[source]** | Money | Resume command below; also in `0725e309`'s notes |
| G4 | **manager_wait limits.** One wait is at most 24 h (`HardMaxWaitSeconds`). Each call's `max_rewakes` defaults to 10 (ceiling 50) and is checked against the job's total number of waits. Job `08db840b` already has one. A 40-43 h run with 4 h timers needs about 11 waits, so the 11th would be refused **[source: manager `server/waits.go:270`, `shared/types.go:3859-3862`]** | A run left unwatched | Runbook: `timer`, `rewake_in_seconds` 14400, **`max_rewakes` 30 on every call** |
| G5 | **A stale subtask on `0725e309`.** "Land defects 5 + 6" was unticked although its blocker `0b8d08c0` is done. This job's last implement phase ended with `needs-human:remaining-subtasks` | A park | **Fixed**: ticked in Steady |
| G6 | `MANAGER_KEEP_PROCESS=1` is read from each process's own environment (`leftover_procs.go:60`). `setsid nohup op run -- uv run ... capped_run ... decode` passes it down to every child (op run, uv, `subprocess.Popen` and ssh all inherit the env) **[source]**. The reap was still not seen on a live job | - | OK, still inferred |

### Verified

- **Key trace (1818214) holds.** Every `os.environ`/`getenv` in the non-test, non-research code was
  listed. On the SW4 path (check_ready, `--speech`, capped_run + `decode.py --strategy
  runpod-ltx25-keyframe --keyframe-generator pod --ltx-one-stage`, `--stitch`), the only keys read
  are `RUNPOD_API_KEY` and `FAL_KEY`. Gemini appears only in encode, voice casting, eval and
  tools. The "Gemma" on the pod is the LTX text-encoder weights file, not an API. Enrichment
  (`LOSSY_NO_ENRICH`) is local string work. The pod is created with one env var, `PUBLIC_KEY`
  (`runpod_pod.py` `create_pod`). `config.load_env()` would read `~/projects/lossy/.env`, but there
  is none on budgie (only `.env.tpl` and `.env.sw4.tpl`). **[source, observed]**
- **HF_TOKEN is not needed for the pod's pulls.** The planned strategy pulls 8 pinned files: 5 LTX-2.5
  files from the `comfyicu` mirror, the klein UNet from `black-forest-labs/FLUX.2-klein-4b-fp8`, and
  2 files from `Comfy-Org/Flux-2-Klein-4B`. None has a `gate_url`. With no token, each answered a HEAD
  with 302 (a gated repo answers 401) and a 16-byte Range GET with 206. Total 52.2 GB. **[observed]**
  Apart from those, the pod uses only public GitHub (the ComfyUI version bump) and the public
  `runpod/comfyui:latest` image. `latest` is unpinned, but `ensure_comfyui_version` corrects the
  ComfyUI version.
- **The commands match main.** Every flag in the launch block exists (`decode.py --help`,
  `capped_run.py --help`). The progress file name matches `manifest.decode_progress_path`.
  `--output-dir $RUN` is an argument of the child, so the journal sweep covers it. budgie's
  checkout has a `.venv`. `uv lock --check` passes, so `uv run` will not touch `uv.lock`. The run's
  writes in the checkout (`__pycache__`) are gitignored, so Manager's main-checkout write guard
  (`git status`) will not trip. **[observed]**
- **check_ready**, no secrets, `--no-fetch --checkout ~/projects/lossy --env-template .env.sw4.tpl`:
  **1 FAIL, 3 WARN, 11 PASS**, exactly as expected. The FAIL is speech: 920/1,298 lines, 378 left,
  ~$0.82, and the run job's step 1 fixes it. The WARNs are the 11 fallback-voice lines and the
  two keys being unset in a plain shell. The checkout is at origin/main and clean. The identity
  blocks differ: none. The keyframe dry run gives rc 0 and 2,687 clips. Disk: 77 GB free.
  There is no other capped_run and no journal. **[observed]**
- **Job wiring.** `08db840b`: `target_machine` budgie, size L, headless, secrets project-default
  (secrets on), dependency `48e1ee36` completed. It is still **scheduled for 1 Jun 2027** under the
  28 Nov hold, so it starts only when Will reschedules it. **[observed via Manager]**
- **Crash and pod loss.** A lost pod is handled inside decode, and capped_run relaunches it. Only
  attempts that make no progress count against `--retries 6`. Pod creation is bounded, with one
  pass over the cloud x GPU matrix. At $0, creation fails, so capped_run gives up with exit 4
  within minutes, and clips on disk are kept. **[source]** The journal reconciles a dead run's
  pod before the next create (ADR 0010).
- **Disk.** 77 GB free (70 GiB) on `/`, down from 83 GB on 9 Dec. The run needs about 10 GB:
  clips ~2-3 GB (0030: 0.66 MB/shot at full res), keyframes <1 GB, adjusted + audio ~3 GB, final
  ~2-4 GB. There is 7x headroom. **[observed, inferred]**

### Assumed (not verifiable at $0)

- RunPod stops a pod when the balance reaches $0, and auto-reload is off. If auto-reload were on,
  each reload would raise the balance, lower the measured spend, and so widen the cap by the
  reload amount. Will should confirm it is off.
- The restricted RunPod key can read `myself{clientBalance}`. If it cannot, capped_run stops at its
  first balance read, before any pod exists.
- An A40-class pod boots at the 0030 speeds. Real clip sizes are larger than the placeholders.
- `runpod/comfyui:latest` has not changed in a way that `ensure_comfyui_version` cannot fix.

### Resume and watch (for the run job)

> Superseded 20 Dec: see "If it stops early" under
> [The run as it will be launched](#the-run-as-it-will-be-launched).

```bash
# after manager_wait(condition_type=timer, rewake_in_seconds=14400, max_rewakes=30), every time:
pgrep -af tools/capped_run.py; tail -5 $RUN/capped_run.log
# capped_run gone without a FINAL line (reboot), or exit 3/4/6 after a fix or top-up: relaunch the
# same detached command with the ORIGINAL baseline from the log's first line:
#   ... tools/capped_run.py --cap <cap> --baseline <baseline $> --margin 0.5 --no-project ...
```

### What remains for Will

1. **Settle G1 before the morning of 12 Dec**: land `1c0df348`, or let the budgie token read `proj-lossy`.
2. The secrets checklist above: vault, items, scopes and the broker line. Confirm RunPod auto-reload is off.
3. Top up RunPod, then launch with `--cap` = balance - $2 (G2).
4. GO: reschedule job `08db840b` from 1 Jun 2027 to the launch time, and lift the hold on `0725e309`.

## Not done

- No pod or paid call, so pod boot, real clip sizes and the balance are not measured. Real clips are
  larger than the placeholders: 0030's window is the only size evidence.
- The reap was read in Manager's source, not seen on a live job.
- Face swap (`tools/face_swap.py`) is a post-pass on the stitched film. It is not part of the
  launch. The 13 Dec follow-up is in the [CPU post-pass runbook](face-swap-runbook.md), including
  the full-length rehearsal, resume procedure and wrong-person audit.

## Files

- [`check_ready.py`](check_ready.py): the go/no-go machine checks. $0, read-only.
- [`decisions.tsv`](decisions.tsv): the decision trail.
- Captured output (plan, stitch log, check runs) is in the job workspace's `evidence/`, not
  committed (counts only; no frames).
