"""Task 0025 diagnostic: what sight says on each labelled line, and face naming vs the probe's eye labels.

    uv run python docs/research/0050-sw4-automated-name-free-encode/sight_lines.py \\
        BASE_DIR ENCODE_DIR OLD_RUN_DIR EYE_JSON
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import speaker_sight as ss  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402
from speaker_errors import FIXES, SPEAKER_WINDOWS, scored_line, trust  # noqa: E402

base, enc, old, eye_path = sys.argv[1:5]
shots, dialog = manifest.load_shots(enc)
chars = json.load(open(manifest.characters_path(enc)))["characters"]
cast = _build_shot_character_map(chars)
cands = {i: _candidate_characters_for_line(line, shots, cast, 2) for i, line in enumerate(dialog)}
tracks, _ = ss.load_tracks(enc)
designs = frozenset(c["name"] for c in chars if manifest.is_design(c))
seeds = ss.face_seeds(tracks, cast, designs)
names = ss.name_tracks(tracks, cands, ss.face_centroids(tracks, seeds))
sight = ss.line_sight(tracks, names)
label, pick = manifest.load_speakers(old), manifest.load_speakers(base)
fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
rep = scored_line(dialog)
eye = json.load(open(eye_path))
stats = {"seen": 0, "speaker_seen": 0, "speaker_top": 0, "speaker_pos": 0}
for a, b in SPEAKER_WINDOWS:
    for i in range(a, b + 1):
        j = rep[i]
        t = trust(i, fixed)
        s = sight.get(j, {})
        top = max(s, key=s.get) if s else None
        if t != "window1" and label.get(i) != "narrator":
            stats["seen"] += bool(s)
            stats["speaker_seen"] += label.get(i) in s
            stats["speaker_top"] += bool(s) and top == label.get(i)
            stats["speaker_pos"] += s.get(label.get(i), -9) > 0
        seen = " ".join(f"{n}:{v:+.2f}" for n, v in sorted(s.items(), key=lambda x: -x[1])) or "-"
        print(f"{i:>4} {t:<7} label={str(label.get(i)):<20} v8={str(pick.get(j)):<20} sight {seen}")
print("\nreliable spoken lines (34):", stats)
ok = tot = 0
for i, who in eye.items():
    j = rep[int(i)]
    ts = [k for k, tr in enumerate(tracks) if tr.line == j]
    if len(ts) == 1:
        tot += 1
        got = names.get(ts[0])
        ok += got == who
        print(f"eye {i}: face {who:<20} named {got}")
print(f"face naming on the probe's single-face tracks: {ok}/{tot} named right")
