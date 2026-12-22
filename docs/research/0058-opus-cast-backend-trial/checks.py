"""Research 0058: after-the-fact checks on the scored answers (not part of the pass line). No calls.

    uv run python docs/research/0058-opus-cast-backend-trial/checks.py GEMINI_AFTER.json GEMINI_BEFORE.json

The two files are the registry after and before the 13 Dec Gemini pass was applied. A shot whose cast
is the same in both was either refused by Gemini or answered with the cast it already had.
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trial as t  # noqa: E402

after, before = ({s: set(v) for s, v in t.build_character_shot_map(t.read(p)).items()} for p in sys.argv[1:3])
entries, owen, old, fresh = t.eval_sets()
full = old | fresh
arms = {a: {int(s): set(v) for s, v in t.read(t.HERE, "answers", f"{a}.json")["cast"].items()} for a in t.ARMS}
gem = t.exact(after, full)
out = {}
for arm in ("v1_b1", "v2_b40", "v2_b6"):
    hit = t.exact(arms[arm], full)
    same = {s for s in full if after.get(s, set()) == before.get(s, set())}
    drop = {s for s in same if not gem[s]}  # Gemini wrong and maybe refused: leave out, the hardest case for Opus
    keep = [s for s in full if s not in drop]
    out[arm] = {
        "fresh60": t.mcnemar({s: hit[s] for s in fresh}, {s: gem[s] for s in fresh}),
        "window0045": t.mcnemar({s: hit[s] for s in old}, {s: gem[s] for s in old}),
        "maybe_refused_and_wrong_left_out": sorted(drop),
        "without_them": t.mcnemar({s: hit[s] for s in keep}, {s: gem[s] for s in keep})}
asked = sorted(arms["v2_b40"])
count = {k: Counter(n for s in asked for n in m.get(s, ())) for k, m in
         (("opus v2_b40", arms["v2_b40"]), ("opus v2_b40_repeat", arms["v2_b40_repeat"]), ("gemini 13 Dec", after))}
order = sorted(set().union(*count.values()), key=lambda n: -count["gemini 13 Dec"][n])
out["entries_by_character_1520_shots"] = {n: [c[n] for c in count.values()] for n in order}
bad = t.impossible(after, asked)
out["gemini_plot_impossible_by_character"] = Counter(n for _, n in bad).most_common()
out["gemini_plot_impossible_new_from_its_pass"] = sum(n not in before.get(s, ()) for s, n in bad)
out["gemini_plot_impossible_in_shots_it_changed"] = sum(after.get(s) != before.get(s, set()) for s, _ in bad)
out["dodonna_or_tarkin_lost_by_v2_b40_gemini_kept"] = [
    (s, n) for (s, n), w in sorted(entries.items())
    if not w and n not in t.PILOTS and n not in arms["v2_b40"][s] and n in after.get(s, ())]
print(json.dumps(out, indent=1))
