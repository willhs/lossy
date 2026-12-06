"""Research 0045: score a characters.json shot map against the hand labels.

Per shot: exact (predicted set == truth set), missing (truth not predicted), extra (predicted
not true). The predicted set is what `decode.build_character_shot_map` gives the decoder.

    uv run python docs/research/0045-per-shot-cast-list/score_cast.py CHARACTERS_JSON \
        [--labels labels.json] [--shots SHOTS_JSON] [--must 1313 1315 1320]

With --shots, each row also prints the shot's `subjects` text (for recording why a miss happened).
Exit code 0 always; the pass line is read by a person against the pre-registration.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
from decode import build_character_shot_map  # noqa: E402

HERE = os.path.dirname(__file__)


def score(characters: dict, labels: dict) -> list[dict]:
    shot_map = build_character_shot_map(characters)
    rows = []
    for key, lab in sorted(labels["shots"].items(), key=lambda kv: int(kv[0])):
        idx = int(key)
        truth = set(lab["cast"])
        pred = set(shot_map.get(idx, []))
        rows.append({"shot": idx, "exact": truth == pred,
                     "missing": sorted(truth - pred), "extra": sorted(pred - truth),
                     "pred": sorted(pred), "truth": sorted(truth)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("characters")
    ap.add_argument("--labels", default=os.path.join(HERE, "labels.json"))
    ap.add_argument("--shots")
    ap.add_argument("--must", type=int, nargs="*", default=[1313, 1315, 1320])
    a = ap.parse_args()
    with open(a.characters) as f:
        characters = json.load(f)
    with open(a.labels) as f:
        labels = json.load(f)
    subjects = {}
    if a.shots:
        with open(a.shots) as f:
            raw = json.load(f)
        for e in raw["shots"] if isinstance(raw, dict) else raw:
            subjects[e["index"]] = (e.get("description") or {}).get("subjects", "")
    rows = score(characters, labels)
    short = lambda names: ", ".join(n.split("_")[0] for n in names) or "-"  # noqa: E731
    print("| shot | exact | truth | map | missing | extra |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['shot']} | {'yes' if r['exact'] else '**no**'} | {short(r['truth'])} | "
              f"{short(r['pred'])} | {short(r['missing'])} | {short(r['extra'])} |")
        if a.shots and not r["exact"]:
            print(f"|   | | subjects: {str(subjects.get(r['shot'], ''))[:300]} | | | |")
    n = len(rows)
    exact = sum(r["exact"] for r in rows)
    must = {r["shot"]: r["exact"] for r in rows if r["shot"] in a.must}
    print()
    print(f"exact {exact}/{n} ({exact / n:.0%}); missing names {sum(len(r['missing']) for r in rows)}; "
          f"extra names {sum(len(r['extra']) for r in rows)}")
    print("must-get-right: " + ", ".join(f"{k} {'ok' if v else 'WRONG'}" for k, v in sorted(must.items())))
    passed = exact >= 0.9 * n and all(must.values())
    print(f"pre-registered pass line (>= 90% exact and all must-get-right): {'PASS' if passed else 'not passed'}")


if __name__ == "__main__":
    main()
