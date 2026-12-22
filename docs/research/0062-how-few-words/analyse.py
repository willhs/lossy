"""Score research 0062 from data/ alone: python3 docs/research/0062-how-few-words/analyse.py

Writes data/scores.json and prints the tables in README.md. Rules are fixed in protocol.md.
"""
import json
import os
import random
import re

from squeeze import CONDITIONS, FIELD, LEVELS, NAME_RE, TITLES, cond

HERE = os.path.dirname(os.path.abspath(__file__))
BOOTS = 10000
BLANK = ("blank", "none", "0")
MEASURES = ("title", "scene", "picked", "named", "seen", "seen_left", "plot", "plot_left", "added", "match")


def load(name):
    with open(f"{HERE}/data/{name}.json") as f:
        return json.load(f)


texts, key, answers, matches, grades, survived, bytes_of = map(
    load, ("texts", "key", "answers", "matches", "grades", "survived", "sizes"))
SCENES = sorted(key)


def row(k, c):
    """Every score for one scene under one condition; a measure that was not taken is absent."""
    answer, grade, title = answers.get(f"{k}|{c}"), grades.get(f"{k}|{c}"), k[:-2]
    out = {"match": matches.get(f"{k}|{c}")}
    if answer and grade:
        knows = int(bool(re.search(TITLES[title][1], answer["title"], re.IGNORECASE)))
        people = len(key[k]["people"])
        out |= {"title": knows, "scene": knows * grade["scene"],
                "named": len(set(grade["named"])) / people, "picked": len(set(grade["picked"])) / people,
                "seen": len(set(grade["events"]) - {"e4"}) / 3, "plot": int("e4" in grade["events"])}
        left = survived.get(f"{k}|{c.replace('told', 'anon')}")
        if left:
            out |= {"seen_left": len(set(left["events"]) - {"e4"}) / 3, "plot_left": int("e4" in left["events"]),
                    "added": len(set(grade["events"]) - set(left["events"])) / 4}
    return out


rows = {(k, cond(c)): row(k, cond(c)) for k in SCENES for c in [*CONDITIONS, BLANK]}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def interval(values):
    """95% bootstrap over scenes, drawn within each title. values: {scene: number}."""
    rnd, groups = random.Random(62), {}
    for k, v in values.items():
        if v is not None:
            groups.setdefault(k[:-2], []).append(v)
    means = sorted(mean([x for g in groups.values() for x in rnd.choices(g, k=len(g))]) for _ in range(BOOTS))
    return [round(means[int(BOOTS * q)], 3) for q in (.025, .975)]


def stat(c, measure, title=None):
    values = {k: rows[k, c].get(measure) for k in SCENES if title in (None, k[:-2])}
    m = mean(values.values())
    return None if m is None else {"mean": round(m, 3), "ci": interval(values)}


def gap(a, b, measure):
    """Mean of a minus b on the same scenes."""
    pairs = {k: rows[k, a][measure] - rows[k, b][measure] for k in SCENES
             if rows[k, a].get(measure) is not None and rows[k, b].get(measure) is not None}
    return {"diff": round(mean(pairs.values()), 3), "ci": interval(pairs), "n": len(pairs)} if pairs else None


def show(s, ci=False):
    return "-" if s is None else f"{s['mean']:.0%}" + (f" [{s['ci'][0]:.0%}-{s['ci'][1]:.0%}]" if ci else "")


scores = {"conditions": {}, "titles": {}, "gaps": {}, "falls_off": {}}

leaks = [(k, c, m[0]) for k, v in texts.items() for c, t in v.items() for rx, _ in NAME_RE for m in [rx.search(t)] if m]
print("names left in the no-name texts:", leaks or "none")
print("unscored answers:", [kc for kc, r in rows.items() if kc[1] != cond(BLANK) and "scene" not in r] or "none")

print("\ncondition | bytes | " + " | ".join(MEASURES))
for c in map(cond, [*CONDITIONS, BLANK]):
    size = mean([bytes_of[k].get(c.replace("told", "anon")) for k in SCENES])
    got = {m: stat(c, m) for m in MEASURES}
    scores["conditions"][c] = {"bytes": size and round(size), **got}
    print(c, "|", size and round(size), "|", " | ".join(show(got[m], m in ("scene", "match")) for m in MEASURES))

print("\nby title: title / scene / named / match")
for c in map(cond, CONDITIONS):
    scores["titles"][c] = {t: {m: stat(c, m, t) for m in ("title", "scene", "named", "match")} for t in TITLES}
    print(c, "|", " | ".join(f"{t[:8]} " + " / ".join(show(x) for x in s.values())
                             for t, s in scores["titles"][c].items()))

print("\nfame: the six squeezed no-name texts at 5% and one line, pooled over methods")
LOW = [f"anon-{m}-{b}" for m in ("cut", "rewrite", "unusual") for b in ("5", "line")]
scores["fame"] = {}
for t in TITLES:
    per_scene = {m: {k: mean([rows[k, c][m] for c in LOW]) for k in SCENES if k[:-2] == t} for m in ("title", "scene")}
    plot = mean([rows[k, cond(c)]["plot"] for k in SCENES if k[:-2] == t for c in CONDITIONS if c[0] == "anon"])
    scores["fame"][t] = {m: {"mean": round(mean(v.values()), 3), "ci": interval(v)} for m, v in per_scene.items()}
    scores["fame"][t]["plot_from_memory"] = round(plot, 3)
    print(t, "| title", show(scores["fame"][t]["title"], True), "| scene", show(scores["fame"][t]["scene"], True),
          f"| plot point given, all 16 no-name conditions, never in the text: {plot:.0%}")

print("\nfalls off: first budget under half the full-text rate (matching: half way from chance)")
for m, floor in (("scene", 0), ("match", .25)):
    full = scores["conditions"]["anon-full-100"][m]["mean"]
    for method in ("cut", "rewrite", "unusual"):
        half = floor + (full - floor) / 2
        under = [b for b in LEVELS if scores["conditions"][f"anon-{method}-{b}"][m]["mean"] < half]
        scores["falls_off"][f"{m} {method}"] = under[0] if under else None
        print(m, method, f"| half-way line {half:.0%} |", under[0] if under else "never")

print("\npaired gaps")
PAIRS = [("anon-rewrite-5", "anon-cut-5"), ("anon-unusual-5", "anon-rewrite-5"), ("anon-unusual-5", "anon-cut-5"),
         ("anon-rewrite-line", "anon-cut-line"), ("anon-unusual-line", "anon-rewrite-line"),
         ("anon-unusual-line", "anon-cut-line"),
         ("named-full-100", "anon-full-100"), ("named-rewrite-25", "anon-rewrite-25"),
         ("named-rewrite-5", "anon-rewrite-5"), ("named-rewrite-line", "anon-rewrite-line"),
         ("told-rewrite-5", "anon-rewrite-5"), ("told-rewrite-line", "anon-rewrite-line"),
         *((cond(f), "anon-cut-10") for f in FIELD)]
for a, b in PAIRS:
    for m in ("scene", "match", "seen"):
        g = gap(a, b, m)
        if g:
            scores["gaps"][f"{a} minus {b}: {m}"] = g
            print(f"{a} minus {b} | {m} | {g['diff']:+.0%} [{g['ci'][0]:+.0%}, {g['ci'][1]:+.0%}]")

with open(f"{HERE}/data/scores.json", "w") as f:
    json.dump(scores, f, indent=1)

hand, again = load("hand_check"), load("matches_recheck")
print(f"\njudge agrees with the hand check on {sum(h['mine'] == h['judge'] for h in hand.values())} of {len(hand)}")
print(f"matching again, one scene a title per session: {sum(again.values())} of {len(again)}")
