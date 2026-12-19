"""Task 0024 diagnostic: do the split turns of a two-speaker subtitle carry two voices? No model calls.

Compares the cosine between the two turns of each split subtitle (different speakers by the
subtitle convention) with the two halves of one-speaker long lines (same speaker) and with the
run's label-free cuts. If turns were cut at the right moment and long enough to embed, their
cosines should sit well below the halves'.

    uv run python docs/research/0050-sw4-automated-name-free-encode/turns_check.py SPLIT_ENCODE_DIR
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")))

import manifest  # noqa: E402
import speaker_voices as sv  # noqa: E402

E = sys.argv[1]
_, dialog = manifest.load_shots(E)
emb = sv.load_embeddings(E)
V = {int(k): sv.VoiceTraits(**v) for k, v in json.load(open(os.path.join(E, sv.TRAITS_FILE)))["lines"].items()}
cuts = sv.calibrate(emb.vecs, V, emb.half_cosines)
groups: dict[int, list[int]] = {}
for j, s in enumerate(manifest.subtitle_of(dialog)):
    if "part" in dialog[j]:
        groups.setdefault(s, []).append(j)
pairs = [(g[0], g[1]) for g in groups.values() if len(g) == 2]
turn_cos = [float(emb.vecs[a] @ emb.vecs[b]) for a, b in pairs if a in emb.vecs and b in emb.vecs]
durs = [dialog[j]["end_s"] - dialog[j]["start_s"] for g in groups.values() for j in g]
q = lambda xs: " / ".join(f"{np.percentile(xs, p):.2f}" for p in (10, 50, 90))  # noqa: E731
print(f"cuts: same >= {cuts.same:.3f}, different < {cuts.diff:.3f}")
print(f"turn durations (s) p10/p50/p90: {q(durs)}; turns under 0.5 s (no vector): "
      f"{sum(j not in emb.vecs for g in groups.values() for j in g)} of {len(durs)}")
print(f"cosine, two turns of a split subtitle (different speakers), n={len(turn_cos)}: p10/p50/p90 {q(turn_cos)}; "
      f"below the 'different' cut: {sum(c < cuts.diff for c in turn_cos)}/{len(turn_cos)}")
print(f"cosine, two halves of a one-speaker long line (same speaker), n={len(emb.half_cosines)}: "
      f"p10/p50/p90 {q(emb.half_cosines)}")
