"""Research 0049, check B: draw 10 scenes with costume lines (seed 20261213)."""
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "costumes.json")) as f:
    scenes = json.load(f)["scenes"]
for s in sorted(random.Random(20261213).sample(scenes, 10), key=lambda s: s["first_shot"]):
    print(f"{s['first_shot']}-{s['last_shot']} {s['label']}")
    for name, line in s["costumes"].items():
        print(f"    {name}: {line}")
