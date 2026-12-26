"""Stage 1's own frames, drawn from the film's far end by three workers while stage 1 draws from the front.

Same ffmpeg call and same times as encode.extract_keyframes, which skips a frame that is already there.
    python frames.py ROOT
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")))
import encode  # noqa: E402

ROOT = sys.argv[1]
OUT = os.path.join(ROOT, "home/lossy-encode/sw4_v11")


class At:
    def __init__(self, s):
        self.s = s

    def get_seconds(self):
        return self.s


with open(os.path.join(ROOT, "film", "film.json")) as f:
    shots = json.load(f)["shots"]


# only the last scene, numbered as in the film (the ones before it are None)
encode.enumerate = lambda xs: [(len(xs) - 1, xs[-1])] if xs[0] is None else enumerate(xs)
encode.print = lambda *_a, **_k: None


def draw(shot):
    scenes = [None] * shot["index"] + [(At(shot["start_s"]), At(shot["end_s"]))]
    encode.extract_keyframes(os.path.join(ROOT, "film", "film.mkv"), scenes, OUT)


with ThreadPoolExecutor(3) as pool:
    list(pool.map(draw, reversed(shots)))
