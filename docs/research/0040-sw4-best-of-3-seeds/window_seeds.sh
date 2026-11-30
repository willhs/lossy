#!/usr/bin/env bash
# Research 0040: two more seeds of the 14 keyframe shots of research 0035's base window, then
# pick the best of three per shot, stitch the picked set and find its face candidates.
#
#   WS=/abs/workspace bash docs/research/0040-sw4-best-of-3-seeds/window_seeds.sh
#   PREPARE_ONLY=1 WS=... bash ...    only the free input check and fork (no key needed)
#
# Run from the repo root with RUNPOD_API_KEY in the environment (a Manager job dispatched with
# secrets=true). WS must hold copies of research 0035's runs/base and face_models.
# PAID: RunPod only (no fal call: no speech step, sheets and keyframes are cache hits). One cap
# (CAP, default $1.00) for both takes, measured from the balance recorded on the first run.
# Idempotent: decode and stitch resume from their progress files.
set -euo pipefail

WS=${WS:?absolute workspace path, holding runs/base and face_models}
CAP=${CAP:-1.00}
START=1284
LIMIT=38
KF=runpod-ltx25-keyframe
STYLE="Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."
WINDOW=(--start-index "$START" --limit "$LIMIT")
PY=(uv run python)
HERE=docs/research/0040-sw4-best-of-3-seeds
EV=$WS/evidence/seeds
export LOSSY_FACE_MODELS=$WS/face_models
mkdir -p "$EV"

# Free first: the re-render would use base's images and words, then fork base per take.
"${PY[@]}" "$HERE/check_same_inputs.py" "$WS/runs/base" --style-prefix "$STYLE" | tee "$EV/same_inputs.txt"

for TAKE in 2 3; do
  RUN=$WS/runs/take$TAKE
  [ -f "$RUN/.forked" ] && continue
  # Everything but the keyframe shots' clips, and those shots out of the progress file.
  rsync -a --exclude runpod_journal --exclude '*_reconstructed_*.mp4' "$WS/runs/base/" "$RUN/"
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
  touch "$RUN/.forked"
done
if [ -n "${PREPARE_ONLY:-}" ]; then
  echo "PREPARE_ONLY: inputs checked and takes forked; nothing rented or spent"
  exit 0
fi

"${PY[@]}" -c 'import os, sys; import config; config.load_env()
sys.exit(0 if os.environ.get("RUNPOD_API_KEY") else "RUNPOD_API_KEY is not set")'

# Some secret-injecting runners give a HOME with no ssh key (research 0035): make a throwaway one.
if [ -z "${LOSSY_RUNPOD_SSH_KEY:-}" ] && [ ! -f "$HOME/.ssh/id_ed25519" ] && [ ! -f "$HOME/.ssh/id_rsa" ]; then
  [ -f "$WS/pod_key" ] || ssh-keygen -q -t ed25519 -N '' -f "$WS/pod_key"
  export LOSSY_RUNPOD_SSH_KEY=$WS/pod_key
fi

account() {
  "${PY[@]}" -c 'import config, runpod_account as a; config.load_env()
print(f"{a.balance():.4f} {len(a.list_pods())}")'
}

if [ ! -f "$EV/baseline.txt" ]; then
  read -r NOW PODS < <(account)
  echo "$NOW" > "$EV/baseline.txt"
  echo "start: balance \$$NOW, $PODS pod(s) on the account" | tee "$EV/balance_start.txt"
fi
BASELINE=$(cat "$EV/baseline.txt")

for TAKE in 2 3; do
  RUN=$WS/runs/take$TAKE
  # seed = shot index + 1000 (take 2) or + 2000 (take 3); base used the shot index itself.
  "${PY[@]}" tools/capped_run.py --cap "$CAP" --margin 0.3 --baseline "$BASELINE" --output-dir "$RUN" \
    --progress "$RUN/decode_progress_$KF.json" --total-shots "$LIMIT" --no-project \
    -- "${PY[@]}" decode.py "$RUN" --strategy "$KF" --keyframe-generator pod --ltx-one-stage \
    --style-prefix "$STYLE" "${WINDOW[@]}" --seed-offset $(((TAKE - 1) * 1000)) 2>&1 | tee -a "$EV/take$TAKE.log"
done

# Pod hygiene: no pods, journals clean.
{
  read -r FINAL PODS < <(account)
  echo "baseline \$$BASELINE  end \$$FINAL  pods left: $PODS"
  for TAKE in 2 3; do "${PY[@]}" pod_journal.py list "$WS/runs/take$TAKE" || true; done
} | tee "$EV/hygiene.txt"

# Free from here: pick, stitch the picked set with each clip's own audio, find face candidates.
"${PY[@]}" "$HERE/pick_takes.py" "$WS/runs/base" "$WS/runs/take2" "$WS/runs/take3" \
  --models "$LOSSY_FACE_MODELS" -o "$EV" --picked "$WS/runs/picked" | tee "$EV/picks.txt"
"${PY[@]}" decode.py "$WS/runs/picked" --strategy "$KF" --stitch "${WINDOW[@]}" --audio-strategy native \
  --scale 1280x704 2>&1 | tee "$EV/stitch.log"
"${PY[@]}" docs/research/0034-sw4-mixed-shot-keyframes/score_window.py candidates \
  --video "$WS/runs/picked/picked_reconstructed_$KF+native.mp4" --run "$WS/runs/picked" \
  --start "$START" --limit "$LIMIT" --models "$LOSSY_FACE_MODELS" --label picked \
  --keyframes "$WS/runs/picked/keyframes" -o "$WS/scores_0040/picked"
"${PY[@]}" docs/research/0035-sw4-first-pass-face-consistency/carry_labels.py \
  "$WS/scores_0035/base" "$WS/scores_0040/picked"
echo "next: check every re-picked frame in $WS/scores_0040/picked/crops.jpg by eye (research.md, 'After the render')"
