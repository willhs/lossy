"""Task 0022 diagnostic: how good are the ECAPA voice embeddings on SW4, and which part of the rule
moved the score. Labels (the old run's speakers.json on the 35 reliable lines) are an evaluation
input only; nothing here feeds the pick. No model calls.

    uv run python docs/research/0050-sw4-automated-name-free-encode/embed_check.py ENCODE_DIR OLD_RUN_DIR
"""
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
from speaker_errors import FIXES, SPEAKER_WINDOWS  # noqa: E402

E, OLD = sys.argv[1], sys.argv[2]
lab = manifest.load_speakers(OLD)
fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
rel = [i for a, b in SPEAKER_WINDOWS for i in range(a, b + 1) if i in fixed or 959 <= i <= 986]
emb = sv.load_embeddings(E)
V = {int(k): sv.VoiceTraits(**v) for k, v in json.load(open(f"{E}/voice_traits.json"))["lines"].items()}
cuts = sv.calibrate(emb.vecs, V, emb.half_cosines)
q = lambda xs, ps: " ".join(f"p{int(p * 100)}={np.quantile(xs, p):.3f}" for p in ps)  # noqa: E731
male = np.array([emb.vecs[i] for i, v in V.items() if v.sex == "male"])
female = np.array([emb.vecs[i] for i, v in V.items() if v.sex == "female"])
print(f"cuts: same >= {cuts.same:.3f}, different < {cuts.diff:.3f}")
print(f"cross-sex cosines (different speakers): {q((male @ female.T).ravel(), (0.5, 0.9, 0.95, 0.99))}")
print(f"two halves of one line (same speaker):  {q(emb.half_cosines, (0.1, 0.25, 0.5, 0.75))}")

spoken = [i for i in rel if lab.get(i) not in (None, "narrator")]
X = np.array([emb.vecs[i] for i in spoken])
S = X @ X.T
same = [S[a, b] for a in range(len(spoken)) for b in range(a + 1, len(spoken)) if lab[spoken[a]] == lab[spoken[b]]]
diff = [S[a, b] for a in range(len(spoken)) for b in range(a + 1, len(spoken)) if lab[spoken[a]] != lab[spoken[b]]]
auc = np.mean([x > y for x in same for y in diff])
print(f"labelled pairs ({len(spoken)} lines): same-speaker mean {np.mean(same):.3f}, different {np.mean(diff):.3f}, "
      f"AUC {auc:.3f}; share of same-speaker pairs >= same_cut {np.mean(np.array(same) >= cuts.same):.2f}, "
      f"of different-speaker pairs {np.mean(np.array(diff) >= cuts.same):.2f}")

links = sv.turn_links(max(emb.vecs) + 1, emb.vecs, cuts)
ok = n = 0
for i in rel:
    if i - 1 in lab and links.get(i) is not None and "narrator" not in (lab[i], lab[i - 1]):
        n += 1
        ok += links[i] == (lab[i] == lab[i - 1])
gem = sum(1 for i in rel if i - 1 in lab and V.get(i) and V[i].same_as_previous is not None
          and "narrator" not in (lab[i], lab[i - 1]) and V[i].same_as_previous == (lab[i] == lab[i - 1]))
print(f"turn link matches the labels' turn: embeddings {ok}/{n} (Gemini's yes/no on the same lines: {gem})")

shots, dialog = manifest.load_shots(E)
chars = json.load(open(f"{E}/characters.json"))["characters"]
T = {c["name"]: sv.traits_of(c) for c in chars}
text = {int(k): v["character"] for k, v in json.load(open(f"{E}/speakers_text.json"))["assignments"].items()}
cast = _build_shot_character_map(chars)
cands = {i: _candidate_characters_for_line(line, shots, cast, 2) for i, line in enumerate(dialog)}
silent = frozenset(voice_casting.silent_designs(chars, text))
votes = sv.neighbour_votes(emb.vecs, text, cuts)
no_turn = {i: sv.VoiceTraits(v.sex, v.age_band, v.accent, None) for i, v in V.items()}


def score(**kw) -> int:
    p = sv.pick_speakers(len(dialog), text, cands, kw.pop("voices", V), T, silent, **kw)
    return sum(p[i].character == lab[i] for i in rel)


print("right/35 (diagnostic, not used for the gate):")
print(f"  text only {sum(text[i] == lab[i] for i in rel)}")
print(f"  step 1 (design guard, Gemini turn read) {score()}")
print(f"  design guard, no turn read at all {score(voices=no_turn)}")
print(f"  + embedding links {score(links=links)}")
print(f"  + embedding links + neighbour votes (the run) {score(links=links, votes=votes)}")
print(f"  neighbour votes, no turn read {score(voices=no_turn, votes=votes)}")

