#!/bin/bash
# Run one command inside the sealed home: sealed.sh ROOT cmd... Only what is named here gets in.
ulimit -Sn 1024   # Linux's usual limit on open files (research 0064: 1,413 speech lines were opened at once)
ROOT=$1; shift; TOOLS=$(cd "$(dirname "$0")" && pwd)
exec env -i HOME="$ROOT/home" USER=rehearsal LANG=C.UTF-8 TERM=dumb SHELL=/bin/bash TMPDIR="$ROOT/tmp" \
  PATH="$TOOLS/fakes/bin:$(dirname "$(command -v uv)"):/usr/local/bin:/usr/bin:/bin" PYTHONPATH="$TOOLS/fakes/py" \
  UV_CACHE_DIR="${UV_CACHE_DIR:-/home/$(id -un)/.cache/uv}" UV_PYTHON_INSTALL_DIR="/home/$(id -un)/.local/share/uv/python" \
  UV_OFFLINE=1 REHEARSE_DIR="$ROOT" REHEARSE_TOOLS="$TOOLS" REHEARSE_WORLD="${REHEARSE_WORLD:-http://127.0.0.1:18765}" \
  REHEARSE_UNAME="${REHEARSE_UNAME:-Linux}" REHEARSE_SLEEP="${REHEARSE_SLEEP:-0.01}" \
  GIT_AUTHOR_NAME=r GIT_AUTHOR_EMAIL=r@example.invalid GIT_COMMITTER_NAME=r GIT_COMMITTER_EMAIL=r@example.invalid \
  LD_PRELOAD="$ROOT/enospc.so" REHEARSE_FULL="$ROOT/disk_is_full" REHEARSE_FULL_DIR="$ROOT/home/lossy-runs/" \
  ${CAP:+CAP="$CAP"} ${LOSSY_CHANGED_SHOTS:+LOSSY_CHANGED_SHOTS="$LOSSY_CHANGED_SHOTS"} "$@"
