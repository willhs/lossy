"""Read-only diagnostic: why was each of Han's unswapped shots skipped? Nothing is written but a text report.

    PYTHONDONTWRITEBYTECODE=1 LOSSY_FACE_SWAP_ENGINE=<screenquote>/screenquote_web/face_swap_engine.py \
        <screenquote>/.venv/bin/python diag.py VIDEO RUN SPANS_JSON MODELS SHOT [SHOT ...]

Per shot, per frame: how many faces YuNet-sized (>= MIN_FACE_H) SCRFD finds, and each face's cosine to
every named character's sheet. Then the same tracking as tools/face_swap.py, to say where a track breaks.
"""
import json
import os
import sys

import cv2

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tools"))
import faces as fid  # noqa: E402
import face_swap as fs  # noqa: E402


def main():
    video, run, spans_json, models, *shots = sys.argv[1:]
    shots = [int(s) for s in shots]
    spans = {int(k): v for k, v in json.load(open(spans_json))["spans"].items()}
    engine = fid.load_swap_engine(models)
    named = fs.person_shots(run, min(shots), max(shots) - min(shots) + 1)
    cap = cv2.VideoCapture(video)
    for shot in shots:
        names = named[shot]
        ids = {n: fs._sheet_identity(engine, run, n) for n in names}
        a, b = spans[shot]
        seen = []
        cap.set(cv2.CAP_PROP_POS_FRAMES, a)
        for _ in range(b - a):
            ok, frame = cap.read()
            assert ok
            row = []
            for f in engine.detect(frame):
                h = f.box[3] - f.box[1]
                emb = engine.embed(frame, f)
                sims = {n: round(float(emb @ i), 3) for n, i in ids.items()}
                row.append((tuple(round(float(v)) for v in f.box), h, sims))
            seen.append(row)
        print(f"== shot {shot} names {names} frames {b - a} ({a}-{b})")
        counts = [sum(1 for r in row if r[1] >= fs.MIN_FACE_H) for row in seen]
        print("  faces>=%dpx per frame:" % fs.MIN_FACE_H, "".join(str(min(c, 9)) for c in counts))
        print("  faces (any size) per frame:", "".join(str(min(len(r), 9)) for r in seen))
        for k in range(0, b - a, max(1, (b - a) // 8)):
            print(f"  f{k:>4}:", [(bx, h, s) for bx, h, s in seen[k]])


if __name__ == "__main__":
    main()
