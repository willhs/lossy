#!/usr/bin/env bash
# Research 0041: 0035's base window (shots 1284-1321, same setup) with the costume file on.
# A fork of the saved base: only the shots whose prompt the file changes are redrawn and
# re-rendered; sheets are klein cache hits and every other clip is base's, byte for byte.
# Base is never rendered or written.
#
#   WS=/abs/workspace bash docs/research/0041-costume-lock-on-the-0035-window/window_costume.sh
#
# Run from the repo root with RUNPOD_API_KEY available: in a secrets job,
# `op run --env-file .env.tpl -- env WS=... bash ...`; from a terminal,
# `op-scope lossy -- env WS=... bash ...`. FORK_ONLY=1 stops after the fork
# ($0, no keys). WS holds runs/base and face_models; missing ones are copied from SRC (read
# only). Spend cap CAP ($1.00) is measured from the balance in evidence/costume/baseline.txt,
# written when there is none, so a re-run cannot take the total past it. The balance is
# account-wide: after other jobs have spent, delete that file and set CAP to what is left.
# Idempotent: finished shots and cached keyframes are not redone.
set -euo pipefail

WS=${WS:?absolute workspace path, holding runs/base and face_models}
SRC=${SRC:-$HOME/projects/lossy/output/sw4-consistency-20261125}
CAP=${CAP:-1.00}
DOC=docs/research/0041-costume-lock-on-the-0035-window
KF=runpod-ltx25-keyframe
STYLE="Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."
WINDOW=(--start-index 1284 --limit 38)
PY=(uv run python)
export PYTHONUNBUFFERED=1   # so a killed run's log still says where it got to
BASE=$WS/runs/base
RUN=$WS/runs/costume
EV=$WS/evidence/costume
export LOSSY_FACE_MODELS=$WS/face_models
mkdir -p "$EV" "$WS/runs"
[ -d "$BASE" ] || rsync -a "$SRC/base/" "$BASE/"
[ -d "$WS/face_models" ] || rsync -a "$SRC/face_models/" "$WS/face_models/"

if [ ! -d "$RUN" ]; then
  read -r -a SHOTS < <("${PY[@]}" "$DOC/changed_prompts.py" "$BASE" "$DOC/costumes.json" "$STYLE" | tail -1)
  rsync -a --exclude runpod_journal --exclude '*.mp4' "$BASE/" "$RUN.partial/"
  rsync -a "$BASE/clips/" "$RUN.partial/clips/"
  "${PY[@]}" - "$RUN.partial" "$KF" "${SHOTS[@]}" <<'EOF'
import glob, json, os, sys
run, kf, shots = sys.argv[1], sys.argv[2], [int(s) for s in sys.argv[3:]]
path = os.path.join(run, f"decode_progress_{kf}.json")
with open(path) as f:
    p = json.load(f)
p["completed"] = [s for s in p["completed"] if s not in shots]
p["failed"] = [s for s in p.get("failed", []) if s not in shots]
for s in shots:
    p.get("clips", {}).pop(str(s), None)
with open(path, "w") as f:
    json.dump(p, f, indent=1)
gone = [f for s in shots for f in glob.glob(os.path.join(run, "clips", kf, f"{s:04d}*.mp4"))]
# Base's frames for these shots go too: a failed redraw must not leave one behind to be scored.
frames = [f for s in shots for f in glob.glob(os.path.join(run, "keyframes", f"kf_{s:04d}.*"))]
for f in gone + frames:
    os.remove(f)
print(f"forked base: {len(shots)} shots to re-render; removed {len(gone)} clips, {len(frames)} keyframe files")
EOF
  mv "$RUN.partial" "$RUN"
fi
[ -z "${FORK_ONLY:-}" ] || exit 0

# Pods are ssh'd with a throwaway key kept in the workspace: under `op run` HOME is Manager's
# op-home, which has none (0035's window_ingredients.sh does the same).
export LOSSY_RUNPOD_SSH_KEY=${LOSSY_RUNPOD_SSH_KEY:-$WS/runs/pod_key}
[ -f "$LOSSY_RUNPOD_SSH_KEY" ] || ssh-keygen -q -t ed25519 -N '' -C lossy-job -f "$LOSSY_RUNPOD_SSH_KEY"

balance() {   # "<balance> <running pods on the account>"
  "${PY[@]}" -c 'import config; config.load_env()
import runpod_account as account
print(f"{account.balance():.3f} {sum(p.running for p in account.list_pods())}")'
}

# capped_run measures spend as the account's balance drop, so another run's pod would count
# against this cap, and this one against theirs. Before taking a new baseline, wait until the
# account has had no pod and this machine no capped_run for three checks, two minutes apart.
# The wait counts against any timeout on this command. A re-run with a baseline does not wait.
if [ ! -f "$EV/baseline.txt" ]; then
  idle=0
  while [ "$idle" -lt 3 ]; do
    if read -r _ PODS < <(balance) && [ "$PODS" = 0 ] && ! pgrep -f "tools/capped_run.py" >/dev/null; then
      idle=$((idle + 1))
    else
      idle=0
      echo "$(date +%H:%M) waiting: another RunPod run is active"
    fi
    [ "$idle" -ge 3 ] || sleep 120
  done
fi

read -r NOW PODS < <(balance)
[ -f "$EV/baseline.txt" ] || echo "$NOW" > "$EV/baseline.txt"
BASELINE=$(cat "$EV/baseline.txt")
echo "RunPod balance \$$NOW (task baseline \$$BASELINE), $PODS pod(s) on the account" | tee "$EV/balance_start.txt"

hygiene() {
  read -r FINAL PODS < <(balance)
  {
    echo "task baseline \$$BASELINE  before this run \$$NOW  end \$$FINAL  pods left: $PODS"
    "${PY[@]}" pod_journal.py list "$RUN" || true
  } | tee "$EV/hygiene.txt"
}
trap hygiene EXIT   # report pods and spend even when the render stops at the cap

# Stop line = cap - reserve (~$0.70). Estimate for 14 klein frames and 32 clips: ~$0.45.
"${PY[@]}" tools/capped_run.py --cap "$CAP" --margin 0.3 --baseline "$BASELINE" --output-dir "$RUN" \
  --progress "$RUN/decode_progress_$KF.json" --total-shots 38 --no-project \
  -- "${PY[@]}" decode.py "$RUN" --strategy "$KF" --keyframe-generator pod --ltx-one-stage \
  --style-prefix "$STYLE" --costume-file "$DOC/costumes.json" "${WINDOW[@]}" 2>&1 | tee "$EV/video.log"

# Stitch with each clip's own LTX audio, Lanczos to 1280x704 ($0, local ffmpeg).
"${PY[@]}" decode.py "$RUN" --strategy "$KF" --stitch "${WINDOW[@]}" --audio-strategy native \
  --scale 1280x704 2>&1 | tee "$EV/stitch.log"
