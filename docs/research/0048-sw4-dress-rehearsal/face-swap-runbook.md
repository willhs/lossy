---
id: 0048-sw4-face-swap-runbook
type: runbook
purpose: "Run and audit the CPU face-swap post-pass after the SW4 stitch, without changing the live run."
scope: ["research", "face-swap", "star-wars", "post-production"]
tags: ["research", "face-swap", "resume", "wall-time"]
related:
  - "research/0048-sw4-dress-rehearsal/README.md"
  - "research/0039-multi-person-face-swap/research.md"
  - "research/0043-combined-window-costume-and-swap/research.md"
---

# SW4 face-swap post-pass

Vision alignment: Have an online presence (complete the Star Wars IV reconstruction).

## Host and inputs

Use the Mac's CPU. This avoids competing with decode/stitch on budgie and uses the same
screenquote HyperSwap engine as the window experiments. No API key or paid service is used.
All writes go to a separate post-production directory; the canonical run remains read-only.
The engine only enables ONNX's CPUExecutionProvider.

The 13 Dec check found the canonical registry and shots on budgie, and the four swap weights
under `~/projects/screenquote/state/face_swap_models` there. The Mac's screenquote venv has
OpenCV, numpy and onnxruntime; its engine is at screenquote commit `12867d7`.
YuNet/SFace in `LOSSY_FACE_MODELS` are not the post-pass's weights: it needs SCRFD, ArcFace,
HyperSwap and BiSeNet. The sheets must be the final run's accepted sheets, not actor portraits
or the Mac's old registry. Currently budgie has portraits but no `*_sheet.png`; keyframe
preparation writes these to `characters/`. Check again after the render. A missing sheet
is printed and that character is not swapped; zero eligible sheets is an error.

Will explicitly authorized read-only copying out of primary checkouts for this task.
Runtime copies and footage for the rehearsal live in this job's `evidence/`, outside git.
No swapped video, model weights, or resolved credential is committed.

## After the real stitch

Run from a checkout containing this change. Provision an isolated runtime once by copying
screenquote's existing venv and engine; no project dependency is added. The following is for
the Mac shell and reads the final film from the real run directory on budgie:

```bash
POST=$HOME/lossy-post/sw4
SQ=$HOME/projects/screenquote
mkdir -p "$POST/runtime" "$POST/run" "$POST/result"
cp -R "$SQ/.venv" "$POST/runtime/venv"
cp "$SQ/screenquote_web/face_swap_engine.py" "$POST/runtime/face_swap_engine.py"
scp -r budgie:projects/screenquote/state/face_swap_models "$POST/runtime/models"
scp budgie:lossy-runs/star_wars_iv_v2/shots.json "$POST/run/"
scp budgie:lossy-runs/star_wars_iv_v2/characters.json "$POST/run/"
scp -r budgie:lossy-runs/star_wars_iv_v2/characters "$POST/run/characters"
scp budgie:lossy-runs/star_wars_iv_v2/star_wars_iv_v2_reconstructed_runpod-ltx25-keyframe+native.mp4 "$POST/run/input.mp4"

export PYTHONDONTWRITEBYTECODE=1
export LOSSY_FACE_SWAP_ENGINE=$POST/runtime/face_swap_engine.py
PY=$POST/runtime/venv/bin/python
N=$($PY -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["shots"]))' "$POST/run/shots.json")

# Inspect sheet names before rendering; ordinary NAME.png portraits do not count.
find "$POST/run/characters" -name '*_sheet.png' -print

# Foreground and bounded. On macOS /usr/bin/time -l reports wall seconds and max RSS bytes.
# timeout is installed on the rehearsal Mac. Keep the log and OUT.mp4.parts/ until QC passes.
/usr/bin/time -l timeout -s TERM -k 30s 21600 \
  "$PY" tools/face_swap.py "$POST/run/input.mp4" "$POST/run" 0 "$N" \
    "$POST/runtime/models" "$POST/result/sw4-swapped.mp4" --jobs 3 \
  > "$POST/result/swap.log" 2>&1
```

The input filename comes from `manifest.reconstructed_path`: film basename, keyframe strategy,
native audio. Use the stitched film, not a scene video. `N` is read from the final encode
(2,070 in the checked copy), not the stale 2,012/2,069 task title.
Copy into empty staging directories once; on resume skip every `cp`/`scp` above. Copying the
source again changes its mtime and deliberately invalidates the plan.

## Stop, resume and wrong-person repair

Interrupt with Ctrl-C or let the timeout send TERM. Exit 124 means the timeout stopped work;
it does not mean all parts are done. Run exactly the same timed swap command again. Complete
parts are kept; only unfinished parts are rendered. Each part covers whole shots, nominally
60 seconds; a long shot can make it longer. `--jobs` may be changed between attempts.

The plan fingerprints the source path/size/mtime, shot map, sheet content, engine and
implementation content, ONNX weights, and thresholds. Input changes require a new output
path or deletion of the old `.parts` directory. Cast edits and `--leave` invalidate just
the affected parts. Completed videos are checksummed before reuse. This is a single-operator
command: do not launch two parents against the same output path.

Read `sw4-swapped.mp4.json`: `spans` are input frame ranges; `shots` gives the decision,
similarities and per-character results; `faces` gives the selected face box on every frame.
Whole-shot identity thresholds remain MIN_SIM=0.10 and MIN_MARGIN=0.05, including b664031's
one-name-shot rival-face margin. They reduce wrong swaps but cannot certify a person by name.

```bash
"$PY" docs/research/0039-multi-person-face-swap/audit.py suspects \
  "$POST/run/input.mp4" "$POST/result/sw4-swapped.mp4" -o "$POST/result/suspects"
```

Review the before/after pages, weakest median similarity first. Every swapped face is shown,
including high-scoring mistakes; verify against the character sheet and the scene. The page
tiles are review candidates, not automatic wrong-person labels. Pay special attention to
bystanders and to shots whose named cast is wrong. Research 0043's 1321 assigned Leia to a
bystander: inspect it even if the new guard leaves it alone. For a flagged shot, inspect its
whole track using `audit.py crops`, which includes its first, every sixth, and last frame.

```bash
"$PY" docs/research/0039-multi-person-face-swap/audit.py crops \
  "$POST/run/input.mp4" "$POST/result/sw4-swapped.mp4" \
  -o "$POST/result/flagged-crops" --shots 1319,1321
```

Only swapped tracks have crop pages; a shot the guard left alone has no selected-face track.
Do not request crops for every shot of a full film at once: use the filtered shot list.

Undo an identified wrong-person swap without altering the canonical registry:

```bash
timeout -s TERM -k 30s 21600 "$PY" tools/face_swap.py \
  "$POST/run/input.mp4" "$POST/run" 0 "$N" "$POST/runtime/models" \
  "$POST/result/sw4-swapped.mp4" --jobs 3 --leave 1321
```

Pass the full accumulated comma-separated leave list on every resume, then regenerate audit
pages in a fresh directory. Never apply the permissive experimental 0044 arm L automatically.

## Final checks

Compare encoded frame counts, frame rate, dimensions, video duration, audio streams and audio
duration. Hash copied audio packet payloads to prove it was preserved, rather than merely
checking an audio stream exists:

```bash
for VIDEO in "$POST/run/input.mp4" "$POST/result/sw4-swapped.mp4"; do
  timeout 180 ffprobe -v error -count_packets -show_entries \
    stream=codec_type,codec_name,field_order,width,height,r_frame_rate,duration,nb_frames,nb_read_packets \
    -of json "$VIDEO"
  timeout 180 ffmpeg -v error -i "$VIDEO" -map 0:a -c copy -f hash -hash sha256 -
done
```

For this progressive H264-in-MP4 output, each video packet holds one encoded frame. Require
`nb_frames` and the complete `nb_read_packets` video count to agree in both files, plus identical
audio hashes. Check a few early, middle
and late shots with sound. The tool also refuses to publish an assembled video whose video
packet count differs from the planned input count. Retain the source, final JSON, audit pages,
leave list and logs. Remove `.parts/` only after review; removing it removes resumability.

## Design and blast radius

The core shape is a film plan (fingerprint, ordered shot frame spans, whole-shot parts).
A part is missing, incomplete, or complete: completion requires a report with the current cast
and the video's checksum. Parts partition the source frame range. A character still gets at
most one face, swapped on every frame of the shot or on none.

| Shape | Decision |
|---|---|
| One monolithic video | Rejected: a stop loses the whole run; the original CLI had no resume. |
| Independent whole-shot parts | Chosen: bounds lost work without splitting the face decision; workers own disjoint files. |

The final report retains `spans`, `shots` and `faces` for the 0039/0044 consumers; the new
`frames` field is additive. `seconds` is the sum of completed parts' elapsed times, not total
wall time across concurrent workers. Use `/usr/bin/time` and attempt logs for wall time.
`swap_shot` now mutates its frame list to avoid retaining two copies of a long shot; its
callers use the returned list. No pipeline stage, library file, dependency or live run changed.
There is no concurrent-parent lock: use one parent per output path.

The safety facts are exercised through the real CLI and ffmpeg: a stopped render keeps only
completed parts; all 115 parts assemble with every input frame; every source audio payload
is copied unchanged. Regression tests cover interruption, resume, damaged parts, sheet changes,
selective `--leave` re-rendering and two workers sharing a plan. The existing identity and
one-name-rival tests protect the guard. The real audit CLI consumes the resulting JSON.

## Rehearsal evidence

On 13 Dec, the Mac (18 physical cores, 24 GiB RAM) ran a 1280x704, 25 fps stand-in made by
repeating existing 0043 window footage on the canonical film's 2,070 shot timings. A shot's
synthetic cast comes from the reused window shot of the same person count, where available;
this exercises face detection and swapping, unlike a blank film. It is not a quality score for
the eventual film or proof its cast is correct. `swap_standin.py` records the construction.

| Measurement | Observed result |
|---|---|
| Film duration | 7,483.96 s = 124.733 min; 187,099 frames |
| Forced stop | TERM timeout after 240.07 s, exit 124; 11 complete parts retained |
| Resume | 8,863.19 s, exit 0; 115/115 parts, all 11 prior parts' bytes and mtimes unchanged |
| Total wall time, including stop/repeated work | 9,103.26 s = 151.72 min |
| Wall time per film minute | 1.216 min/min |
| Projection for 126 minutes | 153.26 min (about 2 h 33 min) on this Mac with three workers |
| Peak observed aggregate resident memory | 8,566,571,008 bytes = 7.98 GiB |
| Eligible/swapped shots | 1,008 / 688 |
| Frame/length check | Both files: 187,099 frames and video packets, 25 fps, 1280x704, 7,483.96 s |
| Audio check | Both files: 321,680 AAC packets, identical stream duration and SHA256 payload hash |
| Full-film audit | 783 swapped faces, 27 pages; pages 1 and 27 inspected (33 static tiles) |

The projection is arithmetic on a synthetic film, not a deadline: real faces, cast coverage,
shot lengths and competing load change the cost. Allow at least three hours and use the
six-hour bound in the command; a timeout is resumable. The separate first stitch took 2,348 s
and is excluded from swap timing. This is a full-length rehearsal, not a real-film render.

Memory is a one-second macOS `libproc` sample of the harness and all descendants, including
encoders. Sampling began about 133 seconds into the resumed attempt and covers the remaining
8,730 seconds; initialization and the first attempt are outside that sample. It is an observed
RSS peak, not an exhaustive allocator peak or unique physical memory (shared pages can count
in multiple processes). `/usr/bin/time -l` reported 3.22 GiB but misses the aggregate worker
peak, so do not use it alone to size a multi-worker run.

Evidence is kept outside git under this job workspace's `evidence/`: `rehearse.py`,
`stop.result.json`, `resume.result.json`, `stop.log`, `resume.log`, `resume-proof.json`,
`memory.py`, `memory.json`, and `full/` (input, output, parts and audit pages).
The short-window audit produced 17 before/after tiles; 1321 is correctly left alone by the
one-name guard (`median_sim=0.070`, `max_sim=0.162`, ambiguous rival face).

`verify_film.py` independently counts every packet in both progressive H264 MP4s, checks the
container frame totals, compares stream metadata and hashes copied audio payloads. Results are in
`film-verification.log` and `film-verification.json`. The input audio is 7,469.355011 seconds,
about 14.605 seconds shorter than its video; this is a stand-in construction limitation, not a
new audio-synchronization claim. The post-pass must preserve the source stream, including that
existing limitation. No stitch or library fix is included here.

An additional all-stream `ffprobe -count_frames` decode did not finish within 15 minutes;
its interrupted/default-thread and timeout logs are retained. The independent encoded-frame
check above passed using MP4 sample totals and complete progressive H264 packet counts.
No independent full-decoder pass is claimed. The post-pass itself decoded the input, and
the full-film audit subsequently read both videos to completion.

The full-film suspect pages and filtered window crops exercise the real report consumer.
Visual review of the short-window tiles is a static identity check, not a motion-quality
verdict. Review the actual film again after swapping; this rehearsal cannot certify it.
