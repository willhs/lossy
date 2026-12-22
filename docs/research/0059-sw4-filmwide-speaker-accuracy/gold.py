"""Research 0059: write research 0050's 35 hand-checked speaker labels as a speaker_score --gold file.

    uv run python docs/research/0059-sw4-filmwide-speaker-accuracy/gold.py V2_RUN_DIR OUT.json

V2_RUN_DIR is a copy of budgie:~/lossy-runs/star_wars_iv_v2 (only speakers.json is read). The 35
lines are 0030's 23 hand fixes plus the hand-checked window 959-986. Evaluation labels only
(ADR 0011).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
import manifest  # noqa: E402

FIXES = os.path.join(HERE, "..", "0030-sw4-full-run-preflight", "data", "sw4_speaker_fixes.json")

old, out = sys.argv[1], sys.argv[2]
labels = manifest.load_speakers(old)
with open(FIXES) as f:
    reliable = {int(k) for k in json.load(f)["fixes"]} | set(range(959, 987))
manifest.write_json_atomic(out, {str(i): labels[i] for i in sorted(reliable) if labels.get(i)})
