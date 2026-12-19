"""Research 0052 addendum (task 0026): score a cast pass on a shot window against cast_labels.json.

    uv run python docs/research/0052-sw4-v7-pre-render-defects/score_cast_trial.py \\
        --before V7/characters.json --after TRIAL/characters.json --first 269 --last 425 \\
        [--extra-labels extra_labels.json] --out trial_score.json

Both inputs are registries (characters.json); only shots first..last are scored. The labels are
evaluation only (ADR 0011). A labelled entry is (shot, character): "wrong" means the role cannot be
in that shot; the rest of "checked" is "possible". Owen's stand-in shots are shots where Uncle Owen
is on screen. `--extra-labels` adds by-eye labels of entries only the after-run has
({"wrong": {name: [shots]}, "possible": {name: [shots]}}). No model, no network, $0.
"""
import argparse
import json
import os
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def shot_map(path: str, first: int, last: int) -> dict[int, set[str]]:
    with open(path) as f:
        chars = json.load(f)["characters"]
    out = {s: set() for s in range(first, last + 1)}
    for c in chars:
        for s in c.get("shots", []):
            if first <= s <= last:
                out[s].add(c["name"])
    return out


def score(cast: dict[int, set[str]], labels: dict, extra: dict) -> dict:
    tally = Counter()
    for name, checked in labels["checked"].items():
        bad = set(labels["wrong"].get(name, []))
        for s in checked:
            if s not in cast:
                continue
            kind = "wrong" if s in bad else "possible"
            tally[f"{kind}_labelled"] += 1
            tally[f"{kind}_kept"] += name in cast[s]
    owen = [s for s in labels["stand_ins"]["uncle_owen"] if s in cast]
    labelled = {(s, n) for n, shots in labels["checked"].items() for s in shots}
    unlabelled = Counter(n for s, names in cast.items() for n in names if (s, n) not in labelled)
    out = {
        "labelled_wrong_entries": tally["wrong_labelled"],
        "labelled_wrong_kept": tally["wrong_kept"],
        "labelled_possible_entries": tally["possible_labelled"],
        "labelled_possible_kept": tally["possible_kept"],
        "owen_shots": len(owen),
        "owen_shots_cast_as_uncle_owen": sum("uncle_owen" in cast[s] for s in owen),
        "owen_shots_with_a_labelled_wrong_stand_in": sum(
            any(s in labels["wrong"].get(n, []) for n in cast[s]) for s in owen),
        "uncle_owen_entries_outside_his_labelled_shots": sorted(
            s for s, names in cast.items() if "uncle_owen" in names and s not in owen),
        "cast_entries": sum(len(v) for v in cast.values()),
        "shots_with_no_cast": sum(not v for v in cast.values()),
        "entries_by_character": dict(Counter(n for v in cast.values() for n in v).most_common()),
        "unlabelled_entries_by_character": dict(unlabelled.most_common()),
    }
    if extra:
        for kind in ("wrong", "possible"):
            pairs = {(s, n) for n, shots in extra.get(kind, {}).items() for s in shots}
            out[f"extra_{kind}_entries"] = len(pairs)
            out[f"extra_{kind}_kept"] = sum(n in cast.get(s, ()) for s, n in pairs)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--first", type=int, required=True)
    ap.add_argument("--last", type=int, required=True)
    ap.add_argument("--extra-labels")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(os.path.join(HERE, "cast_labels.json")) as f:
        labels = json.load(f)
    extra = {}
    if a.extra_labels:
        with open(a.extra_labels) as f:
            extra = json.load(f)
    before, after = shot_map(a.before, a.first, a.last), shot_map(a.after, a.first, a.last)
    report = {"window": [a.first, a.last],
              "before": score(before, labels, extra), "after": score(after, labels, extra),
              "added_entries": sorted([s, n] for s in after for n in after[s] - before[s]),
              "removed_entries": sorted([s, n] for s in before for n in before[s] - after[s])}
    with open(a.out, "w") as f:
        json.dump(report, f, indent=1)
        f.write("\n")
    print(json.dumps({k: report[k] for k in ("before", "after")}, indent=1))
    print(f"added {len(report['added_entries'])}, removed {len(report['removed_entries'])}")


if __name__ == "__main__":
    main()
