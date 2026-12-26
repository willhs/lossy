"""Which of sw4_v11's shots name a cast member the prompts never describe? $0, read-only.

    uv run python docs/research/0066-sw4-prompt-length/count_undescribed.py [--describe-left-out]
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import measure

run = os.path.expanduser("~/lossy-encode/sw4_v11")
probe, shots, routes = measure.build(run, "--describe-left-out" in sys.argv[1:])
characters = probe._characters_by_name
start = {name: c["description"][:45] for name, c in characters.items()}   # how a prompt is searched

missed: collections.Counter = collections.Counter()
crowded = incomplete = 0
designs_missed = []
for entry in shots:
    i = entry["index"]
    cast = probe._character_shot_map.get(i, [])
    prompts = " ".join(p for p, _ in measure.clip_prompts(probe, entry))
    absent = [n for n in cast if start[n] not in prompts]
    crowded += len(cast) > 2
    incomplete += bool(absent)
    missed.update(characters[n]["display_name"] for n in absent)
    if any(characters[n].get("design") for n in absent):
        designs_missed.append(i)

print(f"shots {len(shots)}, with 3+ cast {crowded}, a cast member undescribed {incomplete}, "
      f"a creature, robot or masked one undescribed {len(designs_missed)}")
for name, n in missed.most_common():
    print(f"  {name}: {n}")


def named(name: str, text: str) -> bool:
    """The action says this character's name, or a part of it that is not an ordinary word."""
    full = characters[name]["display_name"]
    parts = [full] + [p for p in full.split() if len(p) > 2 and p.lower() not in probe._ordinary_words]
    return any(re.search(rf"\b{re.escape(p)}\b", text) for p in parts)


# Is ranking by film-wide shot count wrong where the shot's own text says who acts?
design_dropped = person_dropped = only_dropped_people = 0
for entry in shots:
    cast = probe._character_shot_map.get(entry["index"], [])
    kept = probe._cap_to_most_prominent(cast)
    action = (entry.get("description") or {}).get("action", "")
    dropped = [n for n in cast if n not in kept and named(n, action)]
    people = [n for n in dropped if not characters[n].get("design")]
    design_dropped += len(dropped) > len(people)
    person_dropped += bool(people)
    only_dropped_people += bool(people) and not any(named(n, action) for n in kept)
print(f"action names a character the cap drops: design {design_dropped} shots, person {person_dropped} "
      f"(no kept character named in {only_dropped_people})")
