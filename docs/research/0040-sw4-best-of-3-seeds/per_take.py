"""Each seed on its own, by-eye labels: how far do they spread, and what could any picker get? Free.

    per_take.py BASE_SCORES TAKE2_SCORES TAKE3_SCORES       (each holds score_window.py's score.json)

POST HOC (not in research 0040's pre-registration). For the 9 single-person keyframe shots,
middle-frame cosine to the sheet and drift (keyframe - last) per take. The "oracle" rows choose
per shot using the very number they report, so they are upper bounds that no picker working
from the same three clips can beat, not results.
"""
import json
import os
import sys

SHOTS = {"han_solo": [1285, 1287, 1307], "obi_wan_ben_kenobi": [1290, 1292, 1296],
         "princess_leia_organa": [1286, 1297, 1321]}


def per_shot(path):
    with open(os.path.join(path, "score.json")) as f:
        lab = json.load(f)["labelled"]
    out = {}
    for name, shots in SHOTS.items():
        for s in shots:
            got = {p: lab[name].get(p, {}).get("per_shot_to_sheet", {}).get(str(s))
                   for p in ("keyframe", "middle", "last")}
            drift = None if got["last"] is None or got["keyframe"] is None else got["keyframe"] - got["last"]
            out[s] = {"middle": got["middle"], "drift": drift}
    return out


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs)


def main():
    takes = [per_shot(p) for p in sys.argv[1:4]]
    shots = sorted(takes[0])
    for key, title in (("middle", "middle frame to sheet (higher is better)"),
                       ("drift", "drift keyframe -> last (lower is better)")):
        print(f"\n{title}\n{'shot':<6}{'take 1':>8}{'take 2':>8}{'take 3':>8}{'spread':>8}")
        for s in shots:
            v = [t[s][key] for t in takes]
            got = [x for x in v if x is not None]
            print(f"{s:<6}" + "".join("      - " if x is None else f"{x:8.2f}" for x in v)
                  + f"{max(got) - min(got):8.2f}")
        print(f"{'mean':<6}" + "".join(f"{mean([t[s][key] for s in shots]):8.3f}" for t in takes))
    best_mid = mean([max(t[s]["middle"] for t in takes if t[s]["middle"] is not None) for s in shots])
    best_drift = mean([min(t[s]["drift"] for t in takes if t[s]["drift"] is not None) for s in shots])
    base_mid = mean([takes[0][s]["middle"] for s in shots])
    base_drift = mean([takes[0][s]["drift"] for s in shots])
    print(f"\noracle upper bounds, 3 takes: K-mid {best_mid:.3f} ({best_mid - base_mid:+.3f} on take 1; "
          f"rule needs +0.050); drift {best_drift:.3f} ({best_drift - base_drift:+.3f}; rule needs -0.100)")


if __name__ == "__main__":
    main()
