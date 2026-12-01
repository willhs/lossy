"""By-eye material for research 0042, and its end-frame diagnostics. Free, CPU only.

    strips.py OUT_DIR BASE_RUN ARM_RUN [ARM_RUN ...] --models FACE_MODELS

Per keyframe shot, ``OUT_DIR/strip_NNNN.jpg``: the first frame and the drawn end frame on top,
then 12 evenly spaced frames of each run's clip (base first). Prints, per shot:
  first->end  mean absolute pixel difference (0-255) between the drawn first and end frames;
  end->clip   the same between the drawn end frame and each arm clip's last frame (was it reached?);
  sheet       cosine of the end frame's most sheet-like face to each of the shot's sheets
              (diagnostic only: it picks a face by similarity, not by eye).
"""
import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.getcwd())
import faces as fid  # noqa: E402

KF = "runpod-ltx25-keyframe"
N, TILE = 12, (256, 141)


def frames(path):
    cap = cv2.VideoCapture(path)
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            return out
        out.append(f)


def diff(a, b):
    g = [cv2.cvtColor(cv2.resize(x, (320, 176)), cv2.COLOR_BGR2GRAY).astype(np.float32) for x in (a, b)]
    return float(np.abs(g[0] - g[1]).mean())


def label(img, text):
    cv2.rectangle(img, (0, 0), (8 * len(text) + 6, 18), (0, 0, 0), -1)
    cv2.putText(img, text, (3, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("base")
    ap.add_argument("arms", nargs="+")
    ap.add_argument("--models", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    identity = fid.FaceIdentity(a.models)
    end_dir = os.path.join(a.arms[0], "keyframes")
    shots = sorted(int(f[6:10]) for f in os.listdir(end_dir) if f.startswith("kfend_") and f.endswith(".png"))
    for s in shots:
        first = cv2.imread(os.path.join(end_dir, f"kf_{s:04d}.png"))
        end = cv2.imread(os.path.join(end_dir, f"kfend_{s:04d}.png"))
        with open(os.path.join(end_dir, f"kfend_{s:04d}.json")) as f:
            names = json.load(f)["characters"]
        found = identity.find(end)
        sheets = []
        for name in names:
            sheet = identity.find(cv2.imread(os.path.join(a.base, "characters", f"{name}_sheet.png")))
            best = max((float(f.emb @ sheet[0].emb) for f in found), default=None) if sheet else None
            sheets.append(f"{name.split('_')[0]} {'-' if best is None else f'{best:.2f}'}")
        top = [label(cv2.resize(first, (TILE[0] * 2, TILE[1] * 2)), f"{s} first frame"),
               label(cv2.resize(end, (TILE[0] * 2, TILE[1] * 2)), f"{s} end frame")]
        head = np.hstack(top + [np.zeros((TILE[1] * 2, TILE[0] * (N - 4), 3), np.uint8)])
        rows, reached = [head], []
        for run in [a.base] + a.arms:
            name = os.path.basename(run.rstrip("/"))
            fs = frames(os.path.join(run, "clips", KF, f"{s:04d}.mp4"))
            if run != a.base:
                reached.append(f"{name} {diff(end, fs[-1]):5.1f}")
            picks = [cv2.resize(fs[round(i * (len(fs) - 1) / (N - 1))], TILE) for i in range(N)]
            rows.append(label(np.hstack(picks), f"{s} {name}"))
            rows.append(np.zeros((4, TILE[0] * N, 3), np.uint8))
        cv2.imwrite(os.path.join(a.out, f"strip_{s:04d}.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
        print(f"{s}  first->end {diff(first, end):5.1f}   end->clip last: {'  '.join(reached)}   "
              f"sheet: {', '.join(sheets)}")


if __name__ == "__main__":
    main()
