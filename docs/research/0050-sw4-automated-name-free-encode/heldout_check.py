"""Task 0024: an honest number for the seeded speaker rule. No model calls.

Task 0023 chose its rule (v7: 27/35) by trying a family of rules on the same 35 labelled lines it
was then scored on, so 27 is an upper estimate. This re-runs that choice with each line held out:
for every one of the 35 lines, pick the rule that does best on the other 34 (most right, then
fewest swaps), and score the held-out line with it. Ties are averaged over every tied rule, so the
order of the grid cannot help. The sum is the leave-one-out (LOO) estimate.

The family is what 0023 searched or ablated (its probe2/probe4/seed_check):
  seed pad {0,2} x seed pool {speaking, people} x voice-fit for seeds {on,off} x stage 4 agrees
  {on,off} x scoring {raw cosine, cosine - mean bias (v7), z-scored, 5 nearest seeds} x voice-fit
  in the pick {off,on} x fallback {v6 pick, stage 4 text pick}
On a split encode (task 0024) every rule also gets the distinct-turns step, with its own scores.

Window 1 (21 lines, old stage 4 labels, 7 of 28 hand-fixed: doubtful) is never used to choose and
is reported beside it.

    uv run python docs/research/0050-sw4-automated-name-free-encode/heldout_check.py ENCODE_DIR OLD_RUN_DIR
"""
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import speaker_voices as sv  # noqa: E402
import voice_casting  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402
from speaker_errors import FIXES, SPEAKER_WINDOWS, scored_line  # noqa: E402

E, OLD = sys.argv[1], sys.argv[2]
lab = manifest.load_speakers(OLD)
fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
windows = [i for a, b in SPEAKER_WINDOWS for i in range(a, b + 1)]
rel = [i for i in windows if i in fixed or 959 <= i <= 986]
win1 = [i for i in windows if i not in rel]

shots, dialog = manifest.load_shots(E)
rep = scored_line(dialog)
chars = json.load(open(manifest.characters_path(E)))["characters"]
T = {c["name"]: sv.traits_of(c) for c in chars}
tdata = json.load(open(os.path.join(E, sv.TEXT_PICKS_FILE)))["assignments"]
text = {int(k): v.get("character") for k, v in tdata.items()}
own = {i: p for i, p in text.items() if not tdata[str(i)].get("inherited")}
V = {int(k): sv.VoiceTraits(**v) for k, v in json.load(open(os.path.join(E, sv.TRAITS_FILE)))["lines"].items()}
emb = sv.load_embeddings(E)
vecs = emb.vecs
cuts = sv.calibrate(vecs, V, emb.half_cosines)
cast = _build_shot_character_map(chars)
cands = {p: {i: _candidate_characters_for_line(line, shots, cast, p) for i, line in enumerate(dialog)} for p in (0, 2)}
silent = frozenset(voice_casting.silent_designs(chars, text))
links = sv.turn_links(len(dialog), vecs, cuts)
v6 = sv.pick_speakers(len(dialog), text, cands[2], V, T, silent, links, sv.neighbour_votes(vecs, text, cuts))
split = any("part" in d for d in dialog)
idx = sorted(vecs)
film = np.array([vecs[i] for i in idx])
turn_groups: dict[int, list[int]] = {}
for j, s in enumerate(manifest.subtitle_of(dialog)):
    if "part" in dialog[j]:
        turn_groups.setdefault(s, []).append(j)


def seeds_for(pad, pool, fit, agree):
    out = {}
    for i in vecs:
        v = V.get(i)
        names = [c for c in cands[pad].get(i, []) if c in T and c not in silent
                 and (pool == "speaking" or not T[c].design) and (not fit or v is None or sv.fits(T[c], v))]
        if len(names) == 1 and (not agree or own.get(i) == names[0]):
            out[i] = names[0]
    return out


def scorer(seeds, how):
    """name -> score function of a line vector, for names with >= MIN_SEEDS seeds."""
    by: dict[str, list[int]] = {}
    for i, n in seeds.items():
        by.setdefault(n, []).append(i)
    by = {n: ls for n, ls in by.items() if len(ls) >= sv.MIN_SEEDS}
    if how == "knn5":
        seed_idx = [i for ls in by.values() for i in ls]
        S = np.array([vecs[i] for i in seed_idx]) if seed_idx else np.zeros((0, film.shape[1]))
        names = [seeds[i] for i in seed_idx]

        def rank(i, vec, allowed):
            cos = S @ vec
            order = [k for k in np.argsort(-cos) if names[k] in allowed and seed_idx[k] != i][:5]
            tally: dict[str, list[float]] = {}
            for k in order:
                tally.setdefault(names[k], []).append(float(cos[k]))
            return sorted(((len(v), sum(v), n) for n, v in tally.items()), reverse=True)
        return set(by), rank
    return _centroid_scorer(by, how)


def _centroid_scorer(by, how):
    cents = {}
    for n, ls in by.items():
        c = np.mean([vecs[i] for i in ls], axis=0)
        c = c / np.linalg.norm(c)
        f = film @ c
        cents[n] = (c, float(f.mean()), float(f.std()) or 1.0)

    def rank(i, vec, allowed):
        def s(n):
            c, mu, sd = cents[n]
            x = float(vec @ c)
            return x if how == "raw" else x - mu if how == "mean" else (x - mu) / sd
        return sorted(((s(n), n) for n in allowed), reverse=True)
    return set(cents), rank


def picks_for(cfg):
    pad, pool, fit, agree, how, fit_pick, fb = cfg
    seeds = seeds_for(pad, pool, fit, agree)
    named, rank = scorer(seeds, how)
    out, ranks = {}, {}
    for i in range(len(dialog)):
        fallback = (v6[i].character if i in v6 else text.get(i)) if fb == "v6" else text.get(i)
        if i in seeds:
            out[i] = (seeds[i], "seed")
            continue
        vec, tp, cs = vecs.get(i), text.get(i), cands[2].get(i, [])
        if vec is None or tp not in cs or tp not in named:
            out[i] = (fallback, "fallback")
            continue
        allowed = [c for c in cs if c in named and (not fit_pick or i not in V or sv.fits(T[c], V[i]))]
        if len(allowed) < 2:
            out[i] = (fallback, "fallback")
            continue
        r = rank(i, vec, set(allowed))
        out[i], ranks[i] = (r[0][-1], "voice"), r
    if split:      # distinct turns, as sv.distinct_turns, with this rule's own ranking
        for group in turn_groups.values():
            for _ in range(len(group)):
                names = [out[j][0] for j in group]
                dup = next((n for n in names if n is not None and names.count(n) > 1), None)
                if dup is None:
                    break
                movable = []
                for j in group:
                    if out[j][0] != dup or out[j][1] != "voice":
                        continue
                    held = {out[k][0] for k in group if k != j}
                    alt = next((t for t in ranks[j] if t[-1] not in held), None)
                    if alt is not None:
                        margin = tuple(a - b for a, b in zip(ranks[j][0][:-1], alt[:-1]))
                        movable.append((margin, j, alt[-1]))
                if not movable:
                    break
                _, j, n = min(movable)
                out[j] = (n, "turn")
    return {i: p for i, (p, _) in out.items()}


def outcome(p, lines):
    """per line: (right, swap) on the labelled subtitle's scored line"""
    res = {}
    for i in lines:
        j = rep[i]
        pick, true, cs = p.get(j), lab.get(i), cands[2].get(j, [])
        res[i] = (pick == true, pick != true and true in cs and pick in cs)
    return res


GRID = list(itertools.product((0, 2), ("speaking", "people"), (True, False), (True, False),
                              ("raw", "mean", "z", "knn5"), (False, True), ("v6", "text")))
V7 = (2, "speaking", True, True, "mean", False, "v6")
OLD_FAMILY = [c for c in GRID if c[-1] == "v6"]      # what 0023 chose from (text fallback was an ablation)
res = {}
for cfg in GRID:
    p = picks_for(cfg)
    res[cfg] = (outcome(p, rel), outcome(p, win1))


def tot(cfg, lines, w=0):
    return sum(res[cfg][w][i][0] for i in lines), sum(res[cfg][w][i][1] for i in lines)


def loo(family):
    right = swaps = 0.0
    chose_v7 = 0
    chosen: dict = {}
    for h in rel:
        rest = [i for i in rel if i != h]
        key = {c: (tot(c, rest)[0], -tot(c, rest)[1]) for c in family}
        best = max(key.values())
        tied = [c for c in family if key[c] == best]
        right += np.mean([res[c][0][h][0] for c in tied])
        swaps += np.mean([res[c][0][h][1] for c in tied])
        chose_v7 += V7 in tied
        for c in tied:
            chosen[c] = chosen.get(c, 0) + 1
    return right, swaps, chose_v7, chosen


def name(c):
    return f"seedpad{c[0]}/{c[1]}/{'fit' if c[2] else 'nofit'}/{'agree' if c[3] else 'noagree'}/{c[4]}/" \
           f"{'pickfit' if c[5] else 'nopickfit'}/fb-{c[6]}"


print(f"encode {E}: {'split' if split else 'unsplit'} dialog, {len(dialog)} lines, {len(GRID)} rules")
v7r = tot(V7, rel)
print(f"v7's rule ({name(V7)}): in-sample (right, swaps) {v7r}; window 1 {tot(V7, win1, 1)}")
if os.path.exists(manifest.speakers_path(E)):
    run = manifest.load_speakers(E)
    p = picks_for(V7)
    ok = sum(p[i] == run.get(i) for i in p)
    print(f"  check: this script's v7 rule vs the run's speakers.json: {ok}/{len(p)} lines agree")
for label, fam in (("0023's family (fallback v6)", OLD_FAMILY), ("wider family (+ text fallback)", GRID)):
    best = max((tot(c, rel)[0], -tot(c, rel)[1]) for c in fam)
    tops = [c for c in fam if (tot(c, rel)[0], -tot(c, rel)[1]) == best]
    r, s, n7, chosen = loo(fam)
    print(f"\n{label}: {len(fam)} rules")
    print(f"  in-sample best: right {best[0]}, swaps {-best[1]} ({len(tops)} rules tie), e.g. {name(tops[0])}")
    print(
        f"  window 1 of the in-sample best (mean over ties): right "
        f"{np.mean([tot(c, win1, 1)[0] for c in tops]):.1f}/21, "
        f"swaps {np.mean([tot(c, win1, 1)[1] for c in tops]):.1f}"
    )
    print(
        f"  LOO held-out over the 35: right {r:.1f}, swaps {s:.1f}  "
        f"(v7's rule among the chosen in {n7}/35 folds)"
    )
    for c, n in sorted(chosen.items(), key=lambda t: -t[1])[:4]:
        print(f"    chosen in {n}/35 folds: {name(c)} (all 35: {tot(c, rel)})")
print("\nall rules, in-sample (right, swaps) on the 35, best first:")
for c in sorted(GRID, key=lambda c: (-tot(c, rel)[0], tot(c, rel)[1]))[:12]:
    print(f"  {tot(c, rel)}  {name(c)}")
