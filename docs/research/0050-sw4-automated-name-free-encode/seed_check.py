"""Task 0023 diagnostic: seeded voice names on SW4. How good the seeds are, what each part of the
rule moves, and what the pick does film-wide. Labels (the old run's speakers.json on the 35 reliable
lines) are an evaluation input only; nothing here feeds the pick. No model calls.

    uv run python docs/research/0050-sw4-automated-name-free-encode/seed_check.py ENCODE_DIR OLD_RUN_DIR
"""
import json
import os
import sys
from collections import Counter
from dataclasses import replace


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import speaker_voices as sv  # noqa: E402
import voice_casting  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402
from speaker_errors import FIXES, SPEAKER_WINDOWS  # noqa: E402

E, OLD = sys.argv[1], sys.argv[2]
lab = manifest.load_speakers(OLD)
fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
rel = [i for a, b in SPEAKER_WINDOWS for i in range(a, b + 1) if i in fixed or 959 <= i <= 986]
emb = sv.load_embeddings(E)
V = {int(k): sv.VoiceTraits(**v) for k, v in json.load(open(f"{E}/voice_traits.json"))["lines"].items()}
cuts = sv.calibrate(emb.vecs, V, emb.half_cosines)
shots, dialog = manifest.load_shots(E)
chars = json.load(open(f"{E}/characters.json"))["characters"]
T = {c["name"]: sv.traits_of(c) for c in chars}
text = {int(k): v["character"] for k, v in json.load(open(f"{E}/speakers_text.json"))["assignments"].items()}
cast = _build_shot_character_map(chars)
cands = {i: _candidate_characters_for_line(line, shots, cast, 2) for i, line in enumerate(dialog)}
silent = frozenset(voice_casting.silent_designs(chars, text))
links = sv.turn_links(len(dialog), emb.vecs, cuts)
v6 = sv.pick_speakers(len(dialog), text, cands, V, T, silent, links, sv.neighbour_votes(emb.vecs, text, cuts))
seeds = sv.seed_lines(emb.vecs, text, cands, V, T, silent)
cents = sv.voice_centroids(emb.vecs, seeds)


def score(p) -> tuple[int, int]:
    right = sum(p[i] == lab[i] for i in rel)
    swaps = sum(p[i] != lab[i] and lab[i] in cands[i] and p[i] in cands[i] for i in rel)
    return right, swaps


def seeded(cents_=cents, seeds_=seeds, fallback=None):
    fb = fallback or {i: p for i, p in v6.items()}
    return {i: sv.pick_seeded(i, emb.vecs.get(i), text.get(i), cands[i], seeds_, cents_, fb[i]).character
            for i in v6}


print(f"seeds: {len(seeds)} lines; voices (seeds per name): "
      + ", ".join(f"{n} {c.seeds}" for n, c in sorted(cents.items(), key=lambda t: -t[1].seeds)))
agree = [i for i in seeds if i in lab]
print(f"seeds that the old run's whole-film speakers.json also names (agreement, not truth): "
      f"{sum(seeds[i] == lab[i] for i in agree)}/{len(agree)}; seeds on the 35 reliable lines: "
      f"{sum(i in seeds for i in rel)} ({sum(seeds[i] == lab[i] for i in rel if i in seeds)} right)")
names = sorted(cents)
print("bias per voice: " + ", ".join(f"{n} {cents[n].bias:.3f}" for n in names))

print("\n(right, swaps) of 35 (gate B: >= 28, <= 3). The run is the first seeded row; the rest are ablations")
print(f"  text only            {score(text)}")
print(f"  v6 (links + votes)   {score({i: p.character for i, p in v6.items()})}")
print(f"  v7 seeded (the run)  {score(seeded())}")
raw = {n: replace(c, bias=0.0) for n, c in cents.items()}
print(f"  seeded, no bias      {score(seeded(raw))}")
text_fb = {i: sv.Pick(text.get(i), "text") for i in v6}
print(f"  seeded, text fallback instead of v6 {score(seeded(fallback=text_fb))}")
pools = {i: [c for c in cands[i] if c in T and c not in silent and (i not in V or sv.fits(T[c], V[i]))] for i in cands}
loose = sv.seed_lines(emb.vecs, {i: p[0] for i, p in pools.items() if len(p) == 1}, cands, V, T, silent)
cents_loose = sv.voice_centroids(emb.vecs, loose)
print(f"  seeds without stage 4 agreeing ({len(loose)} seeds) {score(seeded(cents_loose, loose))}")

p7 = seeded()
basis = Counter(sv.pick_seeded(i, emb.vecs.get(i), text.get(i), cands[i], seeds, cents, v6[i]).basis for i in v6)
print("\nfilm-wide basis:", dict(basis))
c_text, c6, c7 = Counter(text.values()), Counter(p.character for p in v6.values()), Counter(p7.values())
print("film-wide lines per name (text / v6 / v7):")
for n in sorted(set(c7) | set(c6), key=lambda n: -c7.get(n, 0))[:16]:
    print(f"  {n!s:26} {c_text.get(n, 0):4} {c6.get(n, 0):4} {c7.get(n, 0):4}")
for n in sorted(silent):
    print(f"  silent {n}: v7 {c7.get(n, 0)}")
