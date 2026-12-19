"""Research 0051: what the 35 labelled lines can and cannot say about gate B. No model calls.

    python3 docs/research/0051-speaker-gate-strategy-memo/gate_stats.py [--runs DIR]

Reads research 0050's saved per-line results (in git). With --runs DIR (copies of the run dirs'
JSON files from budgie:~/lossy-runs/star_wars_iv_vN, as DIR/vN/{speakers,characters,shots,
voice_map}.json) it also prints the film-wide, label-free numbers. Standard library only.
"""
import argparse
import json
import lzma
import os
from collections import Counter
from math import comb, sqrt

HERE = os.path.dirname(os.path.abspath(__file__))
E50 = os.path.join(HERE, "..", "0050-sw4-automated-name-free-encode")
RUNS = {
    "v4": "evidence_0021/speaker_errors_v4.json",
    "v5": "evidence_0021/speaker_errors_step3.json",
    "v6": "evidence_0022/speaker_errors_step2b.json",
    "v7": "evidence_0023/speaker_errors_v7.json",
    "v8": "evidence_0024/speaker_errors_v8.json",
}
FEMALE_VOICES = {"Sarah", "Alice", "Matilda", "Laura", "Charlotte", "Lily", "Jessica"}  # voice_casting.py


def pmf(k, n, p):
    return comb(n, k) * p**k * (1 - p) ** (n - k)


def tail_ge(k, n, p):
    return sum(pmf(i, n, p) for i in range(k, n + 1))


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def clopper_pearson(k, n, a=0.05):
    def solve(f, lo, hi):
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return lo
    low = 0.0 if k == 0 else solve(lambda p: tail_ge(k, n, p) < a / 2, 0, 1)
    high = 1.0 if k == n else solve(lambda p: 1 - tail_ge(k + 1, n, p) > a / 2, 0, 1)
    return low, high


def mcnemar_exact(b, c):
    """Two-sided exact p for b lines gained and c lines lost between two runs on the same lines."""
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(0, min(b, c) + 1)) / 2**n)


def fisher_two_sided(a, b, c, d):
    """2x2 table [[a, b], [c, d]], two-sided exact p."""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    def pr(x):
        return comb(r1, x) * comb(r2, c1 - x) / comb(n, c1)
    p0 = pr(a)
    return sum(pr(x) for x in range(max(0, c1 - r2), min(r1, c1) + 1) if pr(x) <= p0 + 1e-12)


def n_for_power(p0, p1, power_z=0.8416, alpha_z=1.645):
    """Lines needed for a one-sided 5% test of p0 to detect p1 with 80% power (normal approx)."""
    return ((alpha_z * sqrt(p0 * (1 - p0)) + power_z * sqrt(p1 * (1 - p1))) / (p1 - p0)) ** 2


def load_lines():
    rows = {}
    for v, f in RUNS.items():
        for ln in json.load(open(os.path.join(E50, f)))["lines"]:
            if ln["trust"] == "window1":
                continue
            rows.setdefault(ln["line"], {"label": ln["label"], "trust": ln["trust"], "text": ln["text"]})[v] = ln
    return rows


def labels_section(rows):
    n = len(rows)
    print(f"== 1. The 35 lines ({n} loaded) ==")
    for k in (22, 26, 27, 28, 31):
        w, cp = wilson(k, n), clopper_pearson(k, n)
        print(
            f"  {k}/{n} = {k / n:.1%}  Wilson 95% {w[0]:.1%}-{w[1]:.1%}  "
            f"exact (Clopper-Pearson) {cp[0]:.1%}-{cp[1]:.1%}"
        )
    print("  chance of scoring >= 28 of 35 (the 'right' half of gate B), by true accuracy, lines independent:")
    print("   " + "  ".join(f"p={p:.2f}: {tail_ge(28, 35, p):.0%}" for p in (0.65, 0.70, 0.74, 0.77, 0.80, 0.85, 0.90)))
    print(f"  26/35 vs 28/35 as two separate samples, Fisher two-sided p = {fisher_two_sided(28, 7, 26, 9):.2f}")
    print(
        "  same 35 lines, paired (exact McNemar, two-sided): "
        + ", ".join(
            f"+{b}/-{c}: p={mcnemar_exact(b, c):.2f}"
            for b, c in ((2, 0), (3, 1), (4, 0), (5, 0), (6, 0), (7, 1))
        )
    )
    print("  paired changes between runs (lines gained / lost, exact McNemar p):")
    vs = list(RUNS)
    for a, b in list(zip(vs, vs[1:])) + [("v4", "v7"), ("v4", "v8"), ("v6", "v7")]:
        gain = sum(1 for r in rows.values() if r[a]["cause"] != "right" and r[b]["cause"] == "right")
        lost = sum(1 for r in rows.values() if r[a]["cause"] == "right" and r[b]["cause"] != "right")
        print(f"   {a}->{b}: +{gain} / -{lost}  p={mcnemar_exact(gain, lost):.3f}")
    print("  lines needed (one-sided 5% test, 80% power, independent lines):")
    for p0, p1 in ((0.743, 0.80), (0.70, 0.80), (0.743, 0.85), (0.60, 0.80)):
        print(f"   to tell {p0:.1%} from {p1:.0%}: {n_for_power(p0, p1):.0f}")
    for half in (0.05, 0.075, 0.10):
        print(f"   95% CI half-width {half:.1%} at 80%: {1.96**2 * 0.8 * 0.2 / half**2:.0f} lines")
    print(
        "  design effect if lines in one scene share their fate (2 scenes, ~17.5 lines each): "
        + ", ".join(
            f"ICC {r}: x{1 + 16.5 * r:.2f} -> effective n {n / (1 + 16.5 * r):.0f}"
            for r in (0.02, 0.05, 0.10)
        )
    )
    by_scene = Counter()
    for i, r in rows.items():
        s = "lines 797-824" if i < 900 else "lines 959-986"
        by_scene[s, "n"] += 1
        for v in ("v4", "v7", "v8"):
            by_scene[s, v] += r[v]["cause"] == "right"
    for s in ("lines 797-824", "lines 959-986"):
        print(
            f"   {s}: n={by_scene[s, 'n']}  right v4 {by_scene[s, 'v4']}, "
            f"v7 {by_scene[s, 'v7']}, v8 {by_scene[s, 'v8']}"
        )
    fixed = sum(1 for r in rows.values() if r["trust"] == "fixed")
    print(f"  labels that are hand FIXES (lines the old stage 4 got wrong, so hard by selection): {fixed}/{n}")
    print("  label mix:", dict(Counter(r["label"] for r in rows.values()).most_common()))
    never_right = sorted(i for i, r in rows.items() if all(r[v]["cause"] != "right" for v in RUNS))
    print("  never right in any of v4-v8:", never_right)
    v7_errs = [
        (i, r["label"], r["v7"]["pick"], r["v7"]["cause"])
        for i, r in sorted(rows.items())
        if r["v7"]["cause"] != "right"
    ]
    print("  v7 errors:", v7_errs)
    v8_errs = [
        (i, r["label"], r["v8"]["pick"], r["v8"]["cause"])
        for i, r in sorted(rows.items())
        if r["v8"]["cause"] != "right"
    ]
    print("  v8 errors:", v8_errs)
    cand = {v: sum(1 for r in rows.values() if r[v]["label"] in r[v]["candidates"]) for v in ("v7", "v8")}
    print(f"  ceiling with these candidate lists (label is a candidate): {cand}")


def sex_of(name, chars, voice_map):
    v = voice_map.get(name)
    if v:
        return "f" if v in FEMALE_VOICES else "m"
    d = chars.get(name, {}).get("description", "").lower()[:40]
    return "f" if "woman" in d else "m" if "man" in d else "?"


def film_section(rows, runs):
    def load(v, f):
        return json.load(open(os.path.join(runs, v, f)))
    sp = {v: load(v, "speakers.json")["assignments"] for v in ("v2", "v4", "v5", "v6", "v7")}
    dialog = load("v7", "shots.json")["dialog"]
    chars = {c["name"]: c for c in load("v7", "characters.json")["characters"]}
    vmap = load("v4", "voice_map.json")  # the last casting made from guard-clean picks; v6-v8 have none
    n = len(dialog)
    dur = [d["end_s"] - d["start_s"] for d in dialog]
    pick = {v: [sp[v].get(str(i), {}).get("character") for i in range(n)] for v in sp}
    print(f"\n== 2. Film-wide, no labels ({n} lines, {sum(dur):.0f} s of subtitle time) ==")
    for a, b in (("v4", "v7"), ("v6", "v7"), ("v5", "v7"), ("v2", "v7"), ("v2", "v4")):
        same = sum(1 for i in range(n) if pick[a][i] == pick[b][i])
        print(f"  {a} and {b} name the same speaker on {same}/{n} = {same / n:.1%} of lines")
    basis = Counter(sp["v7"][str(i)].get("basis", "?") for i in range(n))
    print("  v7 basis film-wide:", dict(basis.most_common()))
    lab_basis = Counter(sp["v7"][str(i)].get("basis", "?") for i in rows)
    print("  v7 basis on the 35:", dict(lab_basis.most_common()))
    seeds = basis["seed: certain line"]
    print(
        f"  certain (seed) lines: film {seeds}/{n} = {seeds / n:.1%}; "
        f"on the 35: {lab_basis['seed: certain line']}/35"
    )
    # agreement of the text pick (v4) and the voice pick (v7) as a stratum: accuracy on the labels per stratum
    strata = Counter()
    for i, r in rows.items():
        k = "agree" if pick["v4"][i] == pick["v7"][i] else "differ"
        strata[k, "n"] += 1
        strata[k, "right"] += r["v7"]["cause"] == "right"
    film_agree = sum(1 for i in range(n) if pick["v4"][i] == pick["v7"][i]) / n
    est = 0.0
    for k, share in (("agree", film_agree), ("differ", 1 - film_agree)):
        acc = strata[k, "right"] / strata[k, "n"]
        est += acc * share
        print(
            f"  v4 and v7 {k}: {strata[k, 'n']} of the 35 labelled lines, "
            f"v7 right on {strata[k, 'right']} ({acc:.0%}); film share {share:.1%}"
        )
    print(f"  post-stratified film-wide estimate for v7 (rough; strata of 35 lines): {est:.0%}")
    # how bad is a wrong line: does the wrong name carry a voice of the other sex, or the same voice?
    print("  what v7's wrong lines sound like (v4's voice_map):")
    secs_right = secs_all = 0.0
    for i, r in sorted(rows.items()):
        secs_all += dur[i]
        if r["v7"]["cause"] == "right":
            secs_right += dur[i]
            continue
        t, p = r["label"], r["v7"]["pick"]
        print(
            f"   {i} {dur[i]:.1f}s  {t} ({vmap.get(t)}, {sex_of(t, chars, vmap)}) "
            f"-> {p} ({vmap.get(p)}, {sex_of(p, chars, vmap)})"
        )
    print(f"  v7 by time on the 35: {secs_right:.1f} of {secs_all:.1f} s right = {secs_right / secs_all:.1%}")
    cross = sum(1 for i in range(n) if pick["v4"][i] != pick["v7"][i]
                and "?" not in (sex_of(pick["v4"][i], chars, vmap), sex_of(pick["v7"][i], chars, vmap))
                and sex_of(pick["v4"][i], chars, vmap) != sex_of(pick["v7"][i], chars, vmap))
    diff = sum(1 for i in range(n) if pick["v4"][i] != pick["v7"][i])
    print(f"  lines where v4 and v7 differ: {diff}; of those the two names have voices of different sex: {cross}")
    print("  v7 lines per name:", dict(Counter(pick["v7"]).most_common()))
    short = sum(1 for d in dur if d < 1.0)
    print(f"  lines under 1 s: {short}/{n}; median line {sorted(dur)[n // 2]:.1f} s")
    raw = json.dumps({k: v["character"] for k, v in sp["v7"].items()}, separators=(",", ":")).encode()
    full = open(os.path.join(runs, "v7", "speakers.json"), "rb").read()
    print(
        f"  speakers.json size: as written {len(full)} B raw, "
        f"{len(lzma.compress(full, preset=9 | lzma.PRESET_EXTREME))} B xz; "
        f"names only {len(raw)} B raw, "
        f"{len(lzma.compress(raw, preset=9 | lzma.PRESET_EXTREME))} B xz"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", help="dir holding vN/ copies of the run dirs' JSON files")
    args = ap.parse_args()
    rows = load_lines()
    labels_section(rows)
    if args.runs:
        film_section(rows, args.runs)
