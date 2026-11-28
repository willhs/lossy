#!/usr/bin/env bash
# Research 0035 addendum: the same window and base run, with the 14 keyframe shots re-rendered
# under the LTX-2.5 Ingredients IC-LoRA (--keyframe-ingredients). Text shots, sheets and
# keyframes are base's, so the arm differs in the reference guide (and its prompt form) alone.
#
#   WS=/abs/workspace BASE=/abs/0035-copy/base MODELS=/abs/face_models BASELINE=27.68 \
#       op run --env-file .env.tpl -- bash docs/research/0035-.../window_ingredients.sh
#
# BASE is read, never written. CAP (default $1) is measured from BASELINE, the balance when
# the task started. Idempotent: the fork is made once and decode resumes from its progress file.
set -euo pipefail

WS=${WS:?absolute workspace path}
BASE=${BASE:?the 0035 base run dir}
MODELS=${MODELS:?face models dir}
BASELINE=${BASELINE:?balance the task cap is measured from}
CAP=${CAP:-1.00}
START=1284
LIMIT=38
KF=runpod-ltx25-keyframe
STYLE="Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."
WINDOW=(--start-index "$START" --limit "$LIMIT")
PY=(uv run python)
RUN=$WS/runs/ingredients
EV=$WS/evidence/ingredients
export LOSSY_FACE_MODELS=$MODELS
mkdir -p "$EV" "$WS/runs"

# The pod gets a job-only key: op run's HOME holds no ssh key.
export LOSSY_RUNPOD_SSH_KEY=$WS/runs/pod_key
[ -f "$LOSSY_RUNPOD_SSH_KEY" ] || ssh-keygen -q -t ed25519 -N '' -C lossy-job -f "$LOSSY_RUNPOD_SSH_KEY"

if [ ! -d "$RUN" ]; then
  rsync -a --exclude runpod_journal "$BASE/" "$RUN/"
  "${PY[@]}" - "$RUN" "$KF" <<'EOF'
import json, os, sys
run, kf = sys.argv[1:]
shots = sorted(int(f[3:7]) for f in os.listdir(os.path.join(run, "keyframes")) if f.startswith("kf_") and f.endswith(".png"))
path = os.path.join(run, f"decode_progress_{kf}.json")
p = json.load(open(path))
p["completed"] = [s for s in p["completed"] if s not in shots]
json.dump(p, open(path, "w"), indent=1)
clips = os.path.join(run, "clips", kf)
gone = [f for f in os.listdir(clips) if f.endswith(".mp4") and int(f[:4]) in shots]
for f in gone:
    os.remove(os.path.join(clips, f))
print(f"forked base: {len(shots)} keyframe shots to re-render ({shots}); removed {len(gone)} clips")
EOF
fi

balance() {
  "${PY[@]}" -c 'import sys; sys.path.insert(0, "tools"); sys.path.insert(0, "."); import config; config.load_env()
from capped_run import balance_and_pods as b
bal, pods = b(); print(f"{bal:.4f} {len(pods)}")'
}

read -r NOW PODS < <(balance)
echo "RunPod balance \$$NOW (task baseline \$$BASELINE), $PODS pod(s) on the account" | tee "$EV/balance_start.txt"

"${PY[@]}" tools/capped_run.py --cap "$CAP" --margin 0.05 --baseline "$BASELINE" --output-dir "$RUN" \
  --progress "$RUN/decode_progress_$KF.json" --total-shots "$LIMIT" --no-project \
  -- "${PY[@]}" decode.py "$RUN" --strategy "$KF" --keyframe-generator pod --ltx-one-stage \
  --keyframe-ingredients --style-prefix "$STYLE" "${WINDOW[@]}" 2>&1 | tee -a "$EV/video.log"

"${PY[@]}" decode.py "$RUN" --strategy "$KF" --stitch "${WINDOW[@]}" --audio-strategy native \
  --scale 1280x704 2>&1 | tee "$EV/stitch.log"

read -r FINAL PODS < <(balance)
{
  echo "task baseline \$$BASELINE  before this run \$$NOW  end \$$FINAL  pods left: $PODS"
  "${PY[@]}" pod_journal.py list "$RUN" || true
} | tee "$EV/hygiene.txt"
