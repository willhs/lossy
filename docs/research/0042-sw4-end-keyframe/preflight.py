"""What would a forked arm draw on the pod? Free: no pod, no network.

    LOSSY_FACE_MODELS=DIR uv run python docs/research/0042-sw4-end-keyframe/preflight.py FORKED_RUN

Runs the real strategy's ``prepare()`` over the shots the fork has left to render, with an editor
that only records what it is asked for (same id as the pod's klein, so the cache keys match). On
a scratch copy of the run, so nothing is written to FORKED_RUN. Passes only if base's sheets and
first frames are all cache hits and exactly the end frames would be drawn.
"""
import json
import os
import shutil
import sys
import tempfile
from argparse import Namespace

sys.path.insert(0, os.getcwd())
import decode  # noqa: E402
import manifest  # noqa: E402
from keyframes import END_SEED_OFFSET, PodKleinGenerator  # noqa: E402

STYLE = "Live-action 1977 science-fiction film footage of real actors and practical sets, photographed on 35mm film."
START, LIMIT = 1284, 38


class Recorder:
    id = PodKleinGenerator.id

    def __init__(self):
        self.sheets, self.frames = [], []

    def preflight(self):
        pass

    def make_sheet(self, prompt, seed, size):
        self.sheets.append(seed)
        raise AssertionError("a sheet would be redrawn: base's sheet is not a cache hit")

    def make_keyframe(self, prompt, refs, seed, size):
        self.frames.append((seed, len(refs), prompt))
        return b"not-a-png"


def main():
    run = sys.argv[1]
    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "run")
        shutil.copytree(run, copy, ignore=shutil.ignore_patterns("*.mp4", "*.wav", "speech", "audio*", "clips",
                                                                 "kfend_*"))
        args = Namespace(output_dir=copy, style_prefix=STYLE, ltx_one_stage=True, keyframe_fal_cap=0.0,
                         keyframe_generator="pod", keyframe_end_frame=1.0)
        strategy = decode._create_keyframe_strategy(args)
        recorder = strategy._generator = Recorder()
        with open(os.path.join(copy, "decode_progress_runpod-ltx25-keyframe.json")) as f:
            done = set(json.load(f)["completed"])
        prompts, _ = manifest.load_shots(copy)
        todo = [p for p in prompts if START <= p["index"] < START + LIMIT and p["index"] not in done]
        strategy.prepare(todo)
    starts = [s for s, _, _ in recorder.frames if s < END_SEED_OFFSET]
    ends = [(s - END_SEED_OFFSET, n) for s, n, _ in recorder.frames if s >= END_SEED_OFFSET]
    print(f"shots left to render: {len(todo)}")
    print(f"sheets drawn: {len(recorder.sheets)}  first frames drawn: {len(starts)}  end frames drawn: {len(ends)}")
    print(f"end frames (shot, reference images): {ends}")
    print(f"first end-frame prompt:\n{recorder.frames[0][2] if recorder.frames else '-'}")
    ok = not recorder.sheets and not starts and len(ends) == len(todo) == 14
    print("PREFLIGHT OK" if ok else "PREFLIGHT FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
