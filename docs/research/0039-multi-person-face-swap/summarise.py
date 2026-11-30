"""Research 0039's headline numbers from the scored wide label sets. Free.

    summarise.py compose WIDE_DIR
        builds WIDE_DIR/shipped/score: the shipped one-person swap, taken as the new swap's
        faces in one-person shots (byte-identical there, see one_person_identity.py) and the
        base's faces in shots naming two or three people, which it never touched

    summarise.py table WIDE_DIR ARM [ARM ...]
        pooled across-shot similarity (0035's definition) per ARM/score/score.json, the first
        ARM as the baseline, overall and per character
"""
import json
import os
import sys


def load(*path):
    with open(os.path.join(*path)) as f:
        return json.load(f)


def compose(wide):
    named = {key: frame["named"] for key, frame in load(wide, "base", "found.json")["frames"].items()}
    base, new = (load(wide, arm, "score", "candidates.json") for arm in ("base", "swapped"))
    labels = {arm: load(wide, arm, "score", "labels.json") for arm in ("base", "swapped")}
    frames, picked = {}, {}
    for key in base["frames"]:
        one = len(named[key.rsplit("/", 1)[0]]) == 1
        source, arm = (new, "swapped") if one else (base, "base")
        frames[key], picked[key] = source["frames"][key], labels[arm][key]
    out = os.path.join(wide, "shipped", "score")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "candidates.json"), "w") as f:
        json.dump({"label": "shipped", "frames": frames}, f)
    with open(os.path.join(out, "labels.json"), "w") as f:
        json.dump(picked, f)
    print(f"{len(picked)} faces -> {out}")


def table(wide, arms):
    rows = {}
    for arm in arms:
        scored = load(wide, arm, "score", "score.json")["labelled"]
        pooled = {name: by_pos["pooled"] for name, by_pos in scored.items()}
        weighted = [p for p in pooled.values() if p["faces"] > 1]
        rows[arm] = {"all": sum(p["faces"] * p["across"] for p in weighted) / sum(p["faces"] for p in weighted),
                     **{name: p["across"] for name, p in pooled.items()}}
    first = rows[arms[0]]
    print("shots per character:", {name: by_pos["pooled"]["faces"] for name, by_pos in
                                   load(wide, arms[0], "score", "score.json")["labelled"].items()})
    for column in first:
        print(f"{column:<22}" + "".join(f"  {arm} {rows[arm][column]:.3f} ({rows[arm][column] - first[column]:+.3f})"
                                        for arm in arms))


def main():
    command, wide = sys.argv[1:3]
    compose(wide) if command == "compose" else table(wide, sys.argv[3:])


if __name__ == "__main__":
    main()
