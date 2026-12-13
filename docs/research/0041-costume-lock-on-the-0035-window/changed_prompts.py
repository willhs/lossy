"""Research 0041: which window shots' prompts the costume file changes. Free, no network.

    changed_prompts.py RUN_DIR COSTUMES_JSON STYLE_PREFIX [--lines]

Builds each shot's video prompt (and keyframe prompt, where it has one) with and without the
file, exactly as the keyframe strategy does. Last line: the changed shots, space separated.
"""
import json
import os
import sys

sys.path.insert(0, os.getcwd())
import manifest  # noqa: E402
from decode import build_character_shot_map  # noqa: E402
from keyframes import load_costumes  # noqa: E402
from strategies_video import RunPodLtx25KeyframeStrategy  # noqa: E402

run, costume_file, style = sys.argv[1:4]
shots = [s for s in manifest.load_shots(run)[0] if 1284 <= s["index"] <= 1321]
with open(manifest.characters_path(run)) as f:
    chars = json.load(f)
by_name = {c["name"]: c for c in chars["characters"]}


def probe(costumes):
    s = object.__new__(RunPodLtx25KeyframeStrategy)   # no RunPod session
    s._init_character_identity(build_character_shot_map(chars), chars, style, costumes)
    s.one_stage = True
    return s


costumes = load_costumes(costume_file, by_name)
plain, dressed = probe(None), probe(costumes)
changed = []
for entry in shots:
    (route,) = dressed.plan([entry])
    a, b = plain.format_prompt(entry), dressed.format_prompt(entry)
    if route.keyframe:
        assert (plain._editor_prompt(entry, route) != dressed._editor_prompt(entry, route)) == (a != b)
    if a == b:
        continue
    changed.append(entry["index"])
    worn = [n for n in by_name
            if (line := costumes.line(entry["index"], n)) and line in b and line not in a]
    if "--lines" in sys.argv:
        print(f"{entry['index']}  {'keyframe' if route.keyframe else 'text    '}  {'+'.join(worn)}")
print(" ".join(map(str, changed)))
