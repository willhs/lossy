#!/usr/bin/env bash
# Research 0042: research 0035's window (shots 1284-1321, one-stage 640x352, keyframe-first,
# klein on the pod, native audio, stitched at 1280x704) with each keyframe shot also pinned to a
# DIFFERENT end frame: a second klein frame of the same people "a moment later".
#
#   ARM=end100   --keyframe-end-frame 1.0
#   ARM=end50    --keyframe-end-frame 0.5, with end100's drawn end frames
#
# An arm is a fork of 0035's base run with only the 14 keyframe shots re-rendered (fork_run.py),
# so sheets, first frames, seeds and the 24 text shots are base's. Base is not re-rendered.
#
#   WS=/abs/workspace BASELINE=26.60 ARM=end100 op run --env-file .env.tpl -- bash docs/research/0042-sw4-end-keyframe/window_end_frame.sh
#
# WS holds runs/base and face_models. One spend cap (CAP, default $1.00) for the whole task,
# measured from BASELINE (the balance when the task started). Spend is read off the ACCOUNT
# balance, so it refuses to start while another capped run is billing. $0 fal: the other keys are
# unset. Idempotent: decode and stitch resume from their progress files.
set -euo pipefail

WS=${WS:?absolute workspace path, holding runs/base and face_models}
BASELINE=${BASELINE:?balance the task cap is measured from}
ARM=${ARM:?end100 or end50}
CAP=${CAP:-1.00}
unset FAL_KEY GEMINI_API_KEY REPLICATE_API_TOKEN TMDB_API_KEY
HERE=docs/research/0042-sw4-end-keyframe
START=1284
LIMIT=38
KF=runpod-ltx25-keyframe
STYLE="Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."
WINDOW=(--start-index "$START" --limit "$LIMIT")
PY=(uv run python)
RUN=$WS/runs/$ARM
EV=$WS/evidence/$ARM
export LOSSY_FACE_MODELS=$WS/face_models
mkdir -p "$EV"

case $ARM in
  end100) STRENGTH=1.0; FROM=() ;;
  end50) STRENGTH=0.5; FROM=(--end-frames-from "$WS/runs/end100") ;;
  *) echo "unknown ARM $ARM" >&2; exit 2 ;;
esac

account() {
  "${PY[@]}" -c 'import runpod_account as a; print(f"{a.balance():.4f} {len(a.list_pods())}")'
}

if pgrep -f "tools/capped_run.py" >/dev/null; then
  echo "another capped run is billing this RunPod account: its spend would count against this cap" >&2
  exit 3
fi

# A throwaway pod key: op run's HOME holds no ssh key (research 0035, "How it ran").
if [ ! -f "$WS/pod_key/id_ed25519" ]; then
  mkdir -p "$WS/pod_key"
  ssh-keygen -t ed25519 -N '' -q -f "$WS/pod_key/id_ed25519"
fi
export LOSSY_RUNPOD_SSH_KEY=$WS/pod_key/id_ed25519

"${PY[@]}" "$HERE/fork_run.py" "$WS/runs/base" "$RUN" ${FROM[@]+"${FROM[@]}"}

read -r NOW PODS < <(account)
echo "RunPod balance \$$NOW (task baseline \$$BASELINE), $PODS pod(s) on the account" | tee "$EV/balance_start.txt"

"${PY[@]}" tools/capped_run.py --cap "$CAP" --margin 0.3 --retries 3 --baseline "$BASELINE" --output-dir "$RUN" \
  --progress "$RUN/decode_progress_$KF.json" --total-shots "$LIMIT" --no-project \
  -- "${PY[@]}" decode.py "$RUN" --strategy "$KF" --keyframe-generator pod --ltx-one-stage \
  --keyframe-end-frame "$STRENGTH" --style-prefix "$STYLE" "${WINDOW[@]}" 2>&1 | tee -a "$EV/video.log"

# An arm only counts if every keyframe shot really had its end frame.
DRAWN=$(find "$RUN/keyframes" -name 'kfend_*.png' | wc -l | tr -d ' ')
PINNED=$(grep -o "Shot [0-9]*: end frame pinned" "$EV/video.log" | sort -u | wc -l | tr -d ' ')
echo "end frames drawn: $DRAWN of 14; shots pinned: $PINNED of 14" | tee "$EV/end_frames.txt"

# Stitch with each clip's own LTX audio, Lanczos to 1280x704 ($0, local ffmpeg).
"${PY[@]}" decode.py "$RUN" --strategy "$KF" --stitch "${WINDOW[@]}" --audio-strategy native \
  --scale 1280x704 2>&1 | tee "$EV/stitch.log"

read -r FINAL PODS < <(account)
{
  echo "task baseline \$$BASELINE  before this arm \$$NOW  end \$$FINAL  pods left: $PODS"
  "${PY[@]}" pod_journal.py list "$RUN" || true
} | tee "$EV/hygiene.txt"
[ "$DRAWN" = 14 ] && [ "$PINNED" = 14 ]
