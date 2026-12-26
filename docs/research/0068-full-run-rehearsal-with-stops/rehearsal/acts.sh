#!/bin/bash
# The full-length render with every stop on the way: acts.sh ROOT EVIDENCE_DIR (after block 0).
# Each relaunch is part A pasted again, and nothing else unless the launch page says so.
ROOT=$1; EV=$2; HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../../../.." && pwd); PY=$REPO/.venv/bin/python
RUN=$ROOT/home/lossy-runs/star_wars_iv_v11; ENC=$ROOT/home/lossy-encode/sw4_v11
r() { "$PY" "$HERE/rehearse.py" "$ROOT" "$@"; }
act() { echo; echo "##### $(date +%T) $*"; }
A() { r block A "$@" > "$EV/last-A.txt" 2>&1; cat "$EV/last-A.txt" >> "$EV/full-A-all.txt"
      grep "^FAIL\|[0-9] FAIL, \|exit [0-9]\|^  pod \|^[0-9a-f]*\.json: " "$EV/last-A.txt" | cut -c1-260; }
now() { r status | head -1 | cut -c1-150; tail -1 "$RUN/capped_run.log" | cut -c1-200; }
repaid() { r audit | grep "more than once" | grep -v "gemini\|: 0 \[\]" | cut -c1-200; }

# Acts are functions so that a harness mistake costs one act: acts.sh ROOT EVIDENCE_DIR [first act]
act1() {
act "speech was killed half way: paste A. The first three pods cannot fetch their models"
r control bad_pods=3; A CAP=50
r until images=150; act "three images in a row fail"; r control fail_images=3
r until clips=250; act "the pod vanishes in the middle of a clip"; r control die_in_clips=1
}
act2() {
r until shots=${KILL_AT:-500}; act "decode is killed in the middle of a shot"; r kill "python3 decode.py" | cut -c1-120; now
}
act3() {
r until shots=700; act "reboot: everything is killed, the pod is still up"; r kill "" | wc -l; now; A CAP=50; repaid
r until shots=900; act "only capped_run is killed"; r kill "tools/capped_run.py" | wc -l; r until gone:decode.py 60; now; A CAP=50; repaid
r until shots=1050; act "the disk is full for 3 seconds"; touch "$ROOT/disk_is_full"; sleep 3; rm "$ROOT/disk_is_full"; sleep 5; now
r until gone:tools/capped_run.py 1 || echo "(still running)"
r until shots=1200; act "the disk fills up and stays full"; touch "$ROOT/disk_is_full"; r until gone:tools/capped_run.py 200; now
rm "$ROOT/disk_is_full"; act "space freed: paste A, with a cap of \$30"; A CAP=30; repaid
r until final; act "the cap was reached"; now; A CAP=30; r until gone:tools/capped_run.py 60; now
act "a higher cap"; A CAP=50
r until shots=1900; act "reboot, and the encode changed under three finished shots"; r kill "" | wc -l
"$PY" - "$ENC/shots.json" <<'PYEOF'
import json, sys
with open(sys.argv[1]) as f:
    d = json.load(f)
for i in (10, 500, 1000):
    d["shots"][i]["description"]["action"] = "A lamp falls"
with open(sys.argv[1], "w") as f:
    json.dump(d, f, indent=2)
PYEOF
r publish; r block 0; A CAP=50; echo "(the page's row for rc 8)"; A CAP=50 LOSSY_CHANGED_SHOTS=render
r until final; act "finished"; grep "FINAL" "$RUN/capped_run.log" | cut -c1-200; r status
r audit | tee "$EV/bill-2-render.txt"
}
for n in 1 2 3; do [ "$n" -lt "${3:-1}" ] || act$n; done
