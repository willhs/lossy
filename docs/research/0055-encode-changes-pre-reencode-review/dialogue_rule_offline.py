"""Research 0055: what stage 3's dialogue rule (task 0026) would add on other films' cached encodes.

Pure functions only (`_dialogue_named_cast`, `_add_dialogue_named`), no model call. The roster
is each encode's cached characters.json (a stage-3 output, so a stand-in for the pre-filter list).

    uv run python docs/research/0055-encode-changes-pre-reencode-review/dialogue_rule_offline.py \\
        TMDB_CASTS.json OUTPUT_ROOT OUT.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from encode import _add_dialogue_named, _dialogue_named_cast  # noqa: E402

casts = json.load(open(sys.argv[1]))
root = sys.argv[2]
report = {}
for film, cast in casts.items():
    raw = json.load(open(os.path.join(root, film, "shots.json")))
    prompts = raw["shots"] if isinstance(raw, dict) else raw
    has_shot_dialogue = any(p.get("dialogue") for p in prompts)
    has_top_dialog = bool(isinstance(raw, dict) and raw.get("dialog"))
    cpath = os.path.join(root, film, "characters.json")
    roster = json.load(open(cpath))["characters"] if os.path.exists(cpath) else []
    roster = [dict(c, shots=list(c.get("shots", []))) for c in roster]
    hits = _dialogue_named_cast(cast, prompts)
    added = _add_dialogue_named([dict(c) for c in roster], cast, prompts)
    report[film] = {
        "per_shot_dialogue": has_shot_dialogue,
        "top_level_dialog_only": has_top_dialog and not has_shot_dialogue,
        "roster": [c.get("display_name") or c["name"] for c in roster],
        "hits": {k: {"shots": v["shots"], "lines": v["lines"][:6]} for k, v in hits.items()},
        "added": added,
    }
    print(f"{film:28} shot-dialogue={has_shot_dialogue!s:5} roster={len(roster):2} "
          f"hits={sorted(hits)} added={added}")
json.dump(report, open(sys.argv[3], "w"), indent=1, ensure_ascii=False)
