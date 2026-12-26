"""Fake swap engine: reads the shot number painted on the frame and answers from film.json."""
import json
import os
from types import SimpleNamespace

import numpy as np

import sys
sys.path.insert(0, os.environ["REHEARSE_TOOLS"])
from picture import SHEET, read_code  # noqa: E402

with open(os.path.join(os.environ["REHEARSE_DIR"], "film", "film.json")) as _f:
    FILM = json.load(_f)
MARK = {c["display"]: c["mark"] for c in FILM["characters"]}


def _vector(mark):
    v = np.random.default_rng(mark).normal(size=512)
    return v / np.linalg.norm(v)


class OnnxEngine:
    def __init__(self, models_dir, threads=6):
        pass

    def detect(self, img):
        code = read_code(img)
        if code >= SHEET:
            marks = [code - SHEET]
        else:
            marks = [MARK[d] for d in FILM["shots"][code]["cast"]] if code < len(FILM["shots"]) else []
        return [SimpleNamespace(box=(10 + 60 * k, 5, 50 + 60 * k, 50), landmarks=k, mark=m) for k, m in enumerate(marks)]

    def embed(self, img, face):
        return _vector(face.mark)

    def swap_aligned(self, img, landmarks, identity):
        out = img.copy()
        out[5:20, 10 + 60 * landmarks:40 + 60 * landmarks] = 250
        return (out,)
