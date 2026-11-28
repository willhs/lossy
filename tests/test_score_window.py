"""Research 0034's score_window.py: the sheet identity its recorded numbers were scored against.

0034 and 0035 measured "to sheet" against YuNet's first face on the reference sheet. The
faces.py refactor (65c3db5) switched it to the tallest face, which on multi-panel sheets is a
different panel and moved every to_sheet value (research 0037). Faces are faked; no models.
"""

import importlib.util
import json
import os
from types import SimpleNamespace

import cv2
import numpy as np

import faces

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "docs", "research", "0034-sw4-mixed-shot-keyframes", "score_window.py")


def _load():
    spec = importlib.util.spec_from_file_location("score_window_0034", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _unit(k):
    e = np.zeros(4)
    e[k] = 1.0
    return e


class _FakeIdentity:
    """The sheet holds two faces in detection order: a short one (emb e0), then a tall one (e1)."""

    def __init__(self, models):
        pass

    def find(self, img, min_h=0):
        return [faces.Face((0, 0, 60, 60), 0.9, _unit(0)), faces.Face((0, 0, 200, 200), 0.9, _unit(1))]


def test_to_sheet_uses_the_first_sheet_face_not_the_tallest(tmp_path, monkeypatch):
    sw = _load()
    monkeypatch.setattr(sw.fid, "FaceIdentity", _FakeIdentity)
    sheets = tmp_path / "sheets"
    sheets.mkdir()
    cv2.imwrite(str(sheets / "han_solo_sheet.png"), np.zeros((8, 8, 3), np.uint8))
    # one frame whose only face is the sheet's first face
    frame = {"shot": 1285, "pos": "middle", "character": "han_solo",
             "faces": [{"box": [0, 0, 80, 80], "score": 0.9, "emb": _unit(0).tolist()}]}
    (tmp_path / "candidates.json").write_text(json.dumps({"label": "t", "frames": {"1285/middle": frame}}))

    sw.score(SimpleNamespace(out=str(tmp_path), sheets=str(sheets), models="unused"))

    got = json.loads((tmp_path / "score.json").read_text())["auto"]["han_solo"]["middle"]
    assert got["to_sheet"] == 1.0
    assert got["per_shot_to_sheet"] == {"1285": 1.0}
