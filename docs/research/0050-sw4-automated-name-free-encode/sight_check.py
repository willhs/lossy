"""Task 0025: choose the sight/voice fusion rule on window 1, score it on the 35. No model calls.

Base picks are the run's own `speakers.json` as `voices --seeded` wrote it WITHOUT sight (v8's rule:
seeds, nearest seeded voice, distinct turns), read from BASE_DIR; tracks from ENCODE_DIR's
visual_tracks.npz (`encode.py sight`). The family (``speaker_sight.FusionRule``):

  speak_at {off, -0.5, 0, 0.5} x protect_seeds {yes, no} x silent_at {off, 0.5, 1.0, 1.5}

Choice: the rule best on window 1's 21 lines (most right, then fewest swaps, then fewest lines
changed film-wide: closest to the base), never looking at the 35. The 35 are only scored. For
comparison with task 0024, a leave-one-out choice over the 35 (ties averaged) is reported too.

    uv run python docs/research/0050-sw4-automated-name-free-encode/sight_check.py \\
        BASE_DIR ENCODE_DIR OLD_RUN_DIR [--json OUT]
"""
import argparse
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import speaker_sight as ss  # noqa: E402
import speaker_voices as sv  # noqa: E402
import voice_casting  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402
from speaker_errors import FIXES, SPEAKER_WINDOWS, classify, scored_line  # noqa: E402

PAD = 2
FAMILY = [ss.FusionRule(sp, ps, si) for sp, ps, si in
          itertools.product((None, -0.5, 0.0, 0.5), (True, False), (None, 0.5, 1.0, 1.5))
          if not (sp is None and si is None and not ps)]   # the base itself once


def base_picks(base: str) -> dict[int, sv.Pick]:
    a = json.load(open(manifest.speakers_path(base)))["assignments"]
    return {int(k): sv.Pick(v["character"], v.get("basis", "")) for k, v in a.items()}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("base")
    p.add_argument("encode")
    p.add_argument("old")
    p.add_argument("--json")
    a = p.parse_args()

    shots, dialog = manifest.load_shots(a.encode)
    chars = json.load(open(manifest.characters_path(a.encode)))["characters"]
    registry = {c["name"] for c in chars}
    cast = _build_shot_character_map(chars)
    cands = {i: _candidate_characters_for_line(line, shots, cast, PAD) for i, line in enumerate(dialog)}
    base = base_picks(a.base)
    mute = set(voice_casting.silent_designs(chars, {i: p.character for i, p in base.items()}))
    seeds = {i: p.character for i, p in base.items() if p.basis == sv.SEED and p.character}
    emb = sv.load_embeddings(a.encode)
    cents = sv.voice_centroids(emb.vecs, seeds)
    text = {int(k): v.get("character") for k, v in
            json.load(open(os.path.join(a.encode, sv.TEXT_PICKS_FILE)))["assignments"].items()}
    silent = frozenset(voice_casting.silent_designs(chars, text))   # as run_voices
    orders = ss.voice_orders(emb.vecs, cands, cents, silent)
    tracks, done = ss.load_tracks(a.encode)
    sight, info = ss.line_sights(tracks, chars, cands)

    label = manifest.load_speakers(a.old)
    fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
    rep = scored_line(dialog)
    windows = [i for x, y in SPEAKER_WINDOWS for i in range(x, y + 1)]
    rel = [i for i in windows if i in fixed or 959 <= i <= 986]
    win1 = [i for i in windows if i not in rel]

    def score(picks, lines):
        cs = [classify(label.get(i), picks[rep[i]].character, cands[rep[i]], registry, mute) for i in lines]
        return [(c == "right", c == "swap", c == "not_cand") for c in cs]

    res = {}
    for r in FAMILY:
        picks = ss.fuse(base, sight, cands, orders, r)
        changed = sum(picks[i].character != base[i].character for i in base)
        res[r] = (score(picks, win1), score(picks, rel), changed, picks)

    def tot(rows):
        return tuple(int(sum(x[k] for x in rows)) for k in range(3))

    print(f"tracks {info['tracks']}, face seeds {info['face_seeds']}, named {info['named_tracks']}, "
          f"faces {info['faces']}, lines seen {info['lines_seen']} of {len(dialog)} (sight done on {len(done)})")
    print(f"{'rule':<40} {'win1 r/s':>9} {'35 r/s/nc':>10} {'changed':>8}")
    for r in FAMILY:
        w, t, ch, _ = res[r]
        print(f"{r.label:<40} {'%d/%d' % tot(w)[:2]:>9} {'%d/%d/%d' % tot(t):>10} {ch:>8}")

    key = {r: (tot(res[r][0])[0], -tot(res[r][0])[1], -res[r][2]) for r in FAMILY}
    chosen = max(FAMILY, key=lambda r: key[r])
    cw, ct = tot(res[chosen][0]), tot(res[chosen][1])
    print(f"\nchosen on window 1: {chosen.label}: window 1 {cw[0]}/{cw[1]}, the 35 {ct[0]} right / {ct[1]} swaps / "
          f"{ct[2]} not_cand, {res[chosen][2]} lines changed film-wide")

    # leave-one-out over the 35 (task 0024's yardstick), ties averaged
    right = swaps = 0.0
    for h in range(len(rel)):
        k = {r: (sum(x[0] for j, x in enumerate(res[r][1]) if j != h),
                 -sum(x[1] for j, x in enumerate(res[r][1]) if j != h)) for r in FAMILY}
        best = max(k.values())
        tied = [r for r in FAMILY if k[r] == best]
        right += np.mean([res[r][1][h][0] for r in tied])
        swaps += np.mean([res[r][1][h][1] for r in tied])
    insample = max(FAMILY, key=lambda r: (tot(res[r][1])[0], -tot(res[r][1])[1]))
    ib = tot(res[insample][1])
    print(f"LOO over the 35: {right:.1f} right / {swaps:.1f} swaps; best in-sample: {insample.label} {ib[0]}/{ib[1]}")
    base_rule = FAMILY[0]
    print(f"base (no sight): the 35 {'%d/%d/%d' % tot(res[base_rule][1])}")
    if a.json:
        manifest.write_json_atomic(a.json, {
            "info": info, "chosen": chosen.label,
            "chosen_rule": [chosen.speak_at, chosen.protect_seeds, chosen.silent_at],
            "chosen_win1": cw, "chosen_35": ct, "loo_35": [round(right, 2), round(swaps, 2)],
            "best_in_sample": [insample.label, ib],
            "rules": [{"rule": r.label, "win1": tot(res[r][0]), "reliable": tot(res[r][1]), "changed": res[r][2]}
                      for r in FAMILY]})


if __name__ == "__main__":
    main()
