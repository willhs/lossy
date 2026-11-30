"""Would a re-render of RUN use the same keyframes and prompts it was first rendered with? Free.

Replays the keyframe pass of runpod-ltx25-keyframe over the window with a generator that
refuses to draw. A sheet's or frame's cache key covers its prompt (the frame's prompt wraps
the shot's part-0 video prompt) and the sheets it was drawn from, so "all cached" means the
next take starts from the same image and the same words. Any miss raises instead of redrawing.

    LOSSY_FACE_MODELS=M uv run python check_same_inputs.py RUN [--style-prefix S]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.getcwd())
import faces  # noqa: E402
import manifest  # noqa: E402
from decode import build_character_shot_map  # noqa: E402
from keyframes import PodKleinGenerator  # noqa: E402
from strategies_video import RunPodLtx25KeyframeStrategy  # noqa: E402

STYLE = "Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."
START, LIMIT, KEYFRAME_SHOTS = 1284, 38, 14


class CacheOnly(PodKleinGenerator):
    def preflight(self):
        pass

    def _ready(self):
        raise SystemExit("CACHE MISS: a sheet or keyframe would be redrawn; inputs are NOT the same")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--style-prefix", default=STYLE)
    a = ap.parse_args()
    entries = [e for e in manifest.load_shots(a.run)[0] if e["index"] >= START][:LIMIT]
    with open(manifest.characters_path(a.run)) as f:
        chars = json.load(f)
    probe = object.__new__(RunPodLtx25KeyframeStrategy)   # skip __init__: it creates a RunPod session
    probe._init_character_identity(build_character_shot_map(chars), chars, a.style_prefix)
    probe._mixed_shots = False
    probe._output_dir = a.run
    probe._generator = CacheOnly(runner=None)
    probe._embedder = faces.FaceIdentity.from_env()
    probe.prepare(entries)
    got = sorted(probe._keyframes)
    if len(got) != KEYFRAME_SHOTS:
        raise SystemExit(f"expected {KEYFRAME_SHOTS} cached keyframes, got {len(got)}: {got}")
    print(f"SAME INPUTS: {len(got)} keyframes served from cache, nothing drawn: {got}")


if __name__ == "__main__":
    main()
