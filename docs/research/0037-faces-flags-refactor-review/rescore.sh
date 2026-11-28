#!/usr/bin/env bash
# Re-score research 0035's window with score_window.py before (65c3db5^) and after (this tree)
# the faces.py refactor, and compare with 0035's recorded score.json / candidates.json.
# Free, CPU only. Run from the lossy repo root:
#
#   docs/research/0037-faces-flags-refactor-review/rescore.sh R
#
# R holds a copy of 0035's evidence:
#   R/models/{yunet,sface}.onnx
#   R/recorded/<arm>/{candidates,labels,score}.json        (arms: base end100 mid50end50 swapped)
#   R/runs/<arm>/{characters.json,shots.json,characters/,keyframes/,<arm>_reconstructed_*.mp4}
#   R/runs/base_swapped.mp4
# Writes R/out/{old,new,full}/<arm>/ and prints one verdict line per comparison.
set -euo pipefail
R=$(cd "$1" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
SW=docs/research/0034-sw4-mixed-shot-keyframes/score_window.py
OLD="$R/out/score_window_65c3db5_parent.py"
mkdir -p "$R/out"
git show 65c3db5^:"$SW" > "$OLD"
SHEETS="$R/runs/base/characters"   # every arm shares base's sheets (0035 research.md)
ARMS=(base end100 mid50end50 swapped)

video() { if [ "$1" = swapped ]; then echo "$R/runs/base_swapped.mp4"; else ls "$R"/runs/"$1"/"$1"_reconstructed_*.mp4; fi; }
run_of() { if [ "$1" = swapped ]; then echo "$R/runs/base"; else echo "$R/runs/$1"; fi; }

for arm in "${ARMS[@]}"; do
  # 1. score only, from the recorded candidates + labels: old scorer and new scorer
  for side in old new; do
    d="$R/out/$side/$arm"; mkdir -p "$d"
    cp "$R/recorded/$arm/candidates.json" "$R/recorded/$arm/labels.json" "$d/"
    script=$([ $side = old ] && echo "$OLD" || echo "$SW")
    uv run python "$script" score "$d" --sheets "$SHEETS" --models "$R/models" > "$d/score.log"
  done
  # 2. full re-detect from the video with the new module, then score with the recorded labels
  d="$R/out/full/$arm"; mkdir -p "$d"
  uv run python "$SW" candidates --video "$(video "$arm")" --run "$(run_of "$arm")" --start 1284 \
    --limit 38 --models "$R/models" --label "$arm" --keyframes "$R/runs/base/keyframes" -o "$d" \
    > "$d/candidates.log"
  cp "$R/recorded/$arm/labels.json" "$d/"
  uv run python "$SW" score "$d" --sheets "$SHEETS" --models "$R/models" > "$d/score.log"
done

uv run python "$HERE/compare_scores.py" "$R"
