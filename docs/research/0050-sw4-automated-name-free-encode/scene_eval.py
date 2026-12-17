"""Research 0050 addendum: the costumes step's scene cuts on a saved encode, against old scene labels.

    uv run python docs/research/0050-sw4-automated-name-free-encode/scene_eval.py \\
        --encode ENCODE_DIR [--labels OLD_RUN_DIR/costumes.json]

No model calls. Prints the scene count and length spread of `encode_stages.find_scenes`, and for a
sweep of window / threshold values how many of the label scenes start within 3 shots of a cut.
The labels (an agent's costume scenes, 0049) are an evaluation label only (ADR 0011): they cover
only stretches where people are on screen, so precision against them is meaningless; recall is not.
"""
import argparse
import json
import os
import statistics
import sys
from collections import Counter

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, REPO)

import encode_stages as es  # noqa: E402
import manifest  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--encode", required=True)
    p.add_argument("--labels")
    args = p.parse_args()
    shots, _ = manifest.load_shots(args.encode)
    starts = None
    if args.labels:
        starts = [s["first_shot"] for s in json.load(open(args.labels))["scenes"]]

    def line(window: int, sd: float) -> str:
        cuts = sorted(es.scene_cuts(shots, window, sd))
        scenes = es.scene_ranges(set(cuts), [s["index"] for s in shots], es.MAX_SCENE_SHOTS, es.MIN_SCENE_SHOTS)
        lens = [b - a + 1 for a, b in scenes]
        hit = f"{sum(any(abs(c - s) <= 3 for c in cuts) for s in starts)}/{len(starts)}" if starts else "-"
        return (f"window {window:>2} sd {sd:.1f}: {len(scenes):>3} scenes, median {statistics.median(lens):>4}, "
                f"max {max(lens):>3}, exactly 12: {Counter(lens)[12]:>3}, label scenes within 3 shots of a cut: {hit}")

    print(f"CHOSEN  {line(es.SCENE_WINDOW, es.SCENE_CUT_SD)}")
    for window in (4, 6, 10):
        for sd in (0.0, 0.5, 1.0, 1.5):
            print(f"        {line(window, sd)}")


if __name__ == "__main__":
    main()
