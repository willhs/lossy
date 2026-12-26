#!/bin/bash
# Every encode step after stage 1, in AGENTS.md's order, by the commands in docs/ops/running-the-pipeline.md.
# Run inside sealed.sh. Stage 2 is killed once, 905 paid calls in, and run again, as a reboot would.
set -u
cd ~/projects/lossy; OUT=$HOME/lossy-encode/sw4_v11; K="uv run python tools/with_keys.py uv run python"
calls() { wc -l < "$REHEARSE_DIR/ledger.jsonl"; }
step() { local t=$SECONDS; echo "=== $*"; $K "$@" > "$REHEARSE_DIR/step.log" 2>&1; local rc=$?
         tail -c 600 "$REHEARSE_DIR/step.log"; echo "--- rc=$rc, $((SECONDS - t)) s"; [ $rc = 0 ] || exit $rc; }
touch "$REHEARSE_DIR/ledger.jsonl"
if [ ! -e "$REHEARSE_DIR/stage2_killed" ]; then
  setsid $K encode.py stage2 "$OUT" > "$REHEARSE_DIR/step.log" 2>&1 & pid=$!
  until [ "$(calls)" -ge 905 ] || ! kill -0 $pid 2>/dev/null; do sleep .05; done
  kill -9 -- -$pid; touch "$REHEARSE_DIR/stage2_killed"
  echo "=== stage2 killed after $(calls) paid calls"
fi
step encode.py stage2 "$OUT"
step encode.py stage3 "$OUT" --tmdb-id 11
for s in cast identity costumes stage4 style; do step encode.py $s "$OUT"; done
step voice_casting.py "$OUT"
