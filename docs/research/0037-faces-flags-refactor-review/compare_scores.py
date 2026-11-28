"""Compare rescore.sh's outputs with research 0035's recorded files. Prints one line per check.

    compare_scores.py R

score.json: byte-identical, else every numeric leaf that differs (path, recorded, new).
candidates.json: same frames, same face count per frame, boxes equal, YuNet score equal,
max |embedding difference| per arm.
"""
import json
import os
import sys

import numpy as np

ARMS = ("base", "end100", "mid50end50", "swapped")


def leaves(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, f"{path}/{k}")
    else:
        yield path, x


def diff_scores(rec_path, new_path):
    if open(rec_path, "rb").read() == open(new_path, "rb").read():
        return "byte-identical", []
    a, b = dict(leaves(json.load(open(rec_path)))), dict(leaves(json.load(open(new_path))))
    out = []
    for k in sorted(set(a) | set(b)):
        va, vb = a.get(k), b.get(k)
        same = va == vb or (isinstance(va, float) and isinstance(vb, float)
                            and (np.isnan(va) and np.isnan(vb) or abs(va - vb) < 1e-12))
        if not same:
            out.append((k, va, vb))
    return ("equal values, bytes differ" if not out else f"{len(out)} values differ"), out


def diff_candidates(rec_path, new_path):
    a, b = json.load(open(rec_path))["frames"], json.load(open(new_path))["frames"]
    notes, max_emb = [], 0.0
    if set(a) != set(b):
        notes.append(f"frame keys differ: only recorded {sorted(set(a) - set(b))}, "
                     f"only new {sorted(set(b) - set(a))}")
    for k in sorted(set(a) & set(b)):
        fa, fb = a[k]["faces"], b[k]["faces"]
        if len(fa) != len(fb):
            notes.append(f"{k}: {len(fa)} faces recorded, {len(fb)} new")
            continue
        for i, (x, y) in enumerate(zip(fa, fb)):
            if x["box"] != y["box"] or x["score"] != y["score"]:
                notes.append(f"{k}#{i}: box/score {x['box']}/{x['score']} -> {y['box']}/{y['score']}")
            max_emb = max(max_emb, float(np.max(np.abs(np.array(x["emb"]) - np.array(y["emb"])))))
    return max_emb, notes


def main():
    r = sys.argv[1]
    for arm in ARMS:
        rec = os.path.join(r, "recorded", arm, "score.json")
        for side in ("old", "new", "full"):
            p = os.path.join(r, "out", side, arm, "score.json")
            if not os.path.exists(p):
                print(f"{arm:<11} {side:<4} score.json: MISSING")
                continue
            verdict, rows = diff_scores(rec, p)
            print(f"{arm:<11} {side:<4} score.json vs recorded: {verdict}")
            for k, va, vb in rows[:40]:
                print(f"    {k}: {va} -> {vb}")
        p = os.path.join(r, "out", "full", arm, "candidates.json")
        if os.path.exists(p):
            m, notes = diff_candidates(os.path.join(r, "recorded", arm, "candidates.json"), p)
            print(f"{arm:<11} full candidates.json vs recorded: {len(notes)} box/count diffs, "
                  f"max |emb diff| {m:.2e}")
            for n in notes[:20]:
                print(f"    {n}")


if __name__ == "__main__":
    main()
