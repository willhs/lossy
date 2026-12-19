"""Task 0021 diagnostic: how good were the voice reads on the 35 reliable lines, and which part of
the rule moved the score. Labels are an evaluation input only; nothing here feeds the pick.

    uv run python docs/research/0050-sw4-automated-name-free-encode/voice_read_check.py \\
        ENCODE_DIR EVIDENCE_DIR REPO     # EVIDENCE_DIR holds speaker_errors.py --json output
"""
import json
import sys

sys.path.insert(0, sys.argv[3])
import manifest  # noqa: E402
import speaker_voices as sv  # noqa: E402
from encode import _build_shot_character_map, _candidate_characters_for_line  # noqa: E402

E, W = sys.argv[1], sys.argv[2]
rows = json.load(open(f"{W}/speaker_errors_step3.json"))["lines"]
rel = [r for r in rows if r["trust"] != "window1"]
chars = json.load(open(f"{E}/characters.json"))["characters"]
T = {c["name"]: sv.traits_of(c) for c in chars}
V = {int(k): sv.VoiceTraits(**v) for k, v in json.load(open(f"{E}/voice_traits.json"))["lines"].items()}
lab = {r["line"]: r["label"] for r in rows}
sex_ok = sex_n = 0
for r in rel:
    t = T.get(r["label"])
    v = V.get(r["line"])
    if t and t.sex and v and v.sex != "unclear":
        sex_n += 1
        sex_ok += t.sex == v.sex
same_ok = same_n = 0
for r in rows:
    i = r["line"]
    if (
        i - 1 in lab
        and r["trust"] != "window1"
        and V.get(i)
        and V[i].same_as_previous is not None
        and lab[i - 1] != "narrator"
    ):
        same_n += 1
        same_ok += V[i].same_as_previous == (lab[i] == lab[i - 1])
print(f"sex read matches the label's sex: {sex_ok}/{sex_n}")
print(f"same-voice read matches the labels' turn (both lines labelled): {same_ok}/{same_n}")
truth_same = sum(
    lab[r["line"]] == lab.get(r["line"] - 1)
    for r in rows
    if r["trust"] != "window1" and r["line"] - 1 in lab
)
said_same = sum(1 for r in rel if V.get(r["line"]) and V[r["line"]].same_as_previous)
print(f"label says same speaker as previous line: {truth_same}/35; voice read said same: {said_same}/35")
# ablations (diagnostic only, not used to pass the gate)
shots, dialog = manifest.load_shots(E)
cast = _build_shot_character_map(chars)
text = {int(k): v["text_pick"] for k, v in json.load(open(f"{E}/speakers.json"))["assignments"].items()}
cands = {i: _candidate_characters_for_line(line, shots, cast, 2) for i, line in enumerate(dialog)}
def score(voices):
    p = sv.pick_speakers(len(dialog), text, cands, voices, T)
    return sum(p[r["line"]].character == r["label"] for r in rel)
no_turn = {i: sv.VoiceTraits(v.sex, v.age_band, v.accent, None) for i, v in V.items()}
print(f"right/35: text only {sum(text[r['line']] == r['label'] for r in rel)}, full rule {score(V)}, "
      f"sex+age filter without turn-taking {score(no_turn)}")
