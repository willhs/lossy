#!/bin/bash
# Build the sealed home the rehearsal runs in: setup.sh ROOT (an empty folder on a disk with ~4 GB free).
# Nothing here reads a key, and nothing the real run uses is opened.
set -eu
ROOT=$1; TOOLS=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$TOOLS/../../../.." && pwd)
mkdir -p "$ROOT"/{home/.ssh,home/projects,home/lossy-runs/face_models,pods,tmp,film}
[ -e "$ROOT/home/.ssh/id_ed25519" ] || ssh-keygen -q -t ed25519 -N '' -C rehearsal -f "$ROOT/home/.ssh/id_ed25519"
for m in $(cd "$REPO" && grep -ohE '[a-z0-9_]+\.onnx' faces.py | sort -u); do echo made-up > "$ROOT/home/lossy-runs/face_models/$m"; done
gcc -shared -fPIC -o "$ROOT/enospc.so" "$TOOLS/enospc.c" -ldl
[ -d "$ROOT/origin.git" ] || { git clone -q --bare "$REPO" "$ROOT/origin.git"
  git -C "$ROOT/origin.git" symbolic-ref HEAD refs/heads/main
  git -C "$ROOT/origin.git" update-ref refs/heads/main "$(git -C "$REPO" rev-parse HEAD)"; }
[ -d "$ROOT/home/projects/lossy" ] || git clone -q "$ROOT/origin.git" "$ROOT/home/projects/lossy"
"$TOOLS/sealed.sh" "$ROOT" bash -c 'cd ~/projects/lossy && uv sync -q --offline && echo venv ready'
# Part C reads a screenquote checkout: a venv (here a door to lossy's own), the swap engine and its models.
SQ=$ROOT/home/projects/screenquote
mkdir -p "$SQ/.venv/bin" "$SQ/screenquote_web" "$SQ/state/face_swap_models"
printf '#!/bin/bash\nexec "%s" "$@"\n' "$ROOT/home/projects/lossy/.venv/bin/python" > "$SQ/.venv/bin/python"
chmod +x "$SQ/.venv/bin/python"
cp "$TOOLS/fakes/face_swap_engine.py" "$SQ/screenquote_web/"
echo made-up > "$SQ/state/face_swap_models/swap.onnx"
