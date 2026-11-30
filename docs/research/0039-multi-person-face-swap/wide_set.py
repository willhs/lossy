"""Research 0039's wider label set: every named character's face in every person-holding shot.

0034's scorer takes one character per single-person shot. This builds the same two files it
reads (``candidates.json`` and ``labels.json``) with one entry per (shot, position, character),
so ``score_window.py score`` runs unchanged over shots with two or three people. Free, CPU only.
Run from the repo root.

    wide_set.py find  --video V --run RUN --models M -o DIR
        faces in the first/middle/last frame of every shot whose shot map names a person
        (0034's sampling times and 40 px floor); writes DIR/found.json and DIR/sheets/ to label from

    wide_set.py write DIR --labels WIDE.json [--like LABELLED_DIR] [--keys LABELS.json]
        WIDE.json is {"<shot>/<pos>": {"<character>": k}}, k indexing found.json's faces; writes
        DIR/score/{candidates,labels}.json for score_window.py. With --like, DIR is another
        video: each face labelled in LABELLED_DIR is found again by box (IoU >= 0.5, 0035's
        carry_labels rule). --keys keeps only the keys of another score dir's labels.json.
"""
import argparse
import json
import math
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tools"))
import face_swap  # noqa: E402
import faces as fid  # noqa: E402

START, LIMIT = 1284, 38
MIN_H = 40


def named_people(run):
    chars = json.load(open(os.path.join(run, "characters.json")))["characters"]
    people = {c["name"] for c in chars if not c.get("keep_name")}
    return {i: [c["name"] for c in chars if c["name"] in people and i in c.get("shots", [])]
            for i in range(START, START + LIMIT)}


def sheet_image(img, found, key):
    """The whole frame with numbered boxes, and each face enlarged under it."""
    big = img.copy()
    for k, f in enumerate(found):
        x, y, w, h = f["box"]
        cv2.rectangle(big, (x, y), (x + w, y + h), (0, 255, 255), 2)
        cv2.putText(big, f"k{k} {h}px", (x, max(y - 6, 14)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    cv2.putText(big, key, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
    tiles = []
    for k, f in enumerate(found):
        x, y, w, h = f["box"]
        pad = int(0.4 * h)
        c = img[max(y - pad, 0):y + h + pad, max(x - pad, 0):x + w + pad]
        c = cv2.resize(c, (213, 213), interpolation=cv2.INTER_LANCZOS4)
        cv2.putText(c, f"k{k}", (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        tiles.append(c)
    big = cv2.resize(big, (640, 352), interpolation=cv2.INTER_AREA)
    row = np.zeros((213, 640, 3), np.uint8)
    for i, t in enumerate(tiles[:3]):
        row[:, i * 213:(i + 1) * 213] = t
    return np.vstack([big, row])


def find(a):
    faces = fid.FaceIdentity(a.models)
    shots = {s["index"]: s for s in json.load(open(os.path.join(a.run, "shots.json")))["shots"]}
    spans = face_swap.shot_spans(a.video, a.run, START, LIMIT)
    fps = cv2.VideoCapture(a.video).get(cv2.CAP_PROP_FPS)
    os.makedirs(os.path.join(a.out, "sheets"), exist_ok=True)
    frames = {}
    for i, names in named_people(a.run).items():
        if not names:
            continue
        t0, t1 = (shots[i][k] - shots[START]["start_s"] for k in ("start_s", "end_s"))
        cols = []
        for pos, t in fid.shot_times(t0, t1).items():
            # 0034's time, unless the stitched cut puts that frame in the neighbouring shot.
            n = math.ceil(t * fps - 1e-6)
            if not spans[i][0] <= n < spans[i][1]:
                inside = min(max(n, spans[i][0]), spans[i][1] - 1)
                print(f"note: {i}/{pos} frame {n} is outside the shot's cuts {spans[i]}; using frame {inside}")
                t = inside / fps - 0.01
            img = fid.frame_at(a.video, t)
            found = [{"box": list(f.box), "score": round(f.score, 3), "emb": f.emb.tolist()}
                     for f in faces.find(img, min_h=MIN_H)]
            frames[f"{i}/{pos}"] = {"shot": i, "pos": pos, "named": names, "t": round(t, 3), "faces": found}
            cols.append(sheet_image(img, found, f"{i}/{pos} map:{','.join(n.split('_')[0] for n in names)}"))
        cv2.imwrite(os.path.join(a.out, "sheets", f"{i}.jpg"), np.hstack(cols))
    json.dump({"video": a.video, "frames": frames}, open(os.path.join(a.out, "found.json"), "w"))
    print(f"{len(frames)} frames of {len({f['shot'] for f in frames.values()})} shots, "
          f"{sum(len(f['faces']) for f in frames.values())} faces -> {a.out}")


def overlap(a, b):
    """IoU of two (x, y, w, h) boxes."""
    w = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    h = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    both = w * h
    return both / (a[2] * a[3] + b[2] * b[3] - both)


def write(a):
    data = json.load(open(os.path.join(a.out, "found.json")))
    wide = json.load(open(a.labels))
    like = json.load(open(os.path.join(a.like, "found.json")))["frames"] if a.like else None
    frames, labels, lost = {}, {}, []
    for key, picks in wide.items():
        for name, k in picks.items():
            fr = data["frames"][key]
            assert name in fr["named"], f"{key}: {name} is not named by the shot map"
            if like is not None:
                assert like[key]["t"] == fr["t"], f"{key}: the two videos were sampled at different times"
                box = like[key]["faces"][k]["box"]
                hits = [(overlap(box, f["box"]), i) for i, f in enumerate(fr["faces"])]
                if not hits or max(hits)[0] < 0.5:
                    lost.append(f"{key}/{name}")
                    continue
                k = max(hits)[1]
            frames[f"{key}/{name}"] = {"shot": fr["shot"], "pos": fr["pos"], "character": name, "faces": fr["faces"]}
            labels[f"{key}/{name}"] = k
    if a.keys:   # score only the faces another video also has, so two videos compare like for like
        keep = set(json.load(open(a.keys)))
        frames = {k: v for k, v in frames.items() if k in keep}
        labels = {k: v for k, v in labels.items() if k in keep}
    os.makedirs(os.path.join(a.out, "score"), exist_ok=True)
    out = os.path.join(a.out, "score")
    json.dump({"label": os.path.basename(a.out.rstrip("/")), "video": data["video"], "frames": frames},
              open(os.path.join(out, "candidates.json"), "w"))
    json.dump(labels, open(os.path.join(out, "labels.json"), "w"))
    print(f"{len(labels)} labelled faces -> {out}; not found again: {lost or 'none'}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find")
    f.add_argument("--video", required=True)
    f.add_argument("--run", required=True)
    f.add_argument("--models", required=True)
    f.add_argument("-o", "--out", required=True)
    w = sub.add_parser("write")
    w.add_argument("out")
    w.add_argument("--labels", required=True)
    w.add_argument("--like", default=None)
    w.add_argument("--keys", default=None)
    a = ap.parse_args()
    find(a) if a.cmd == "find" else write(a)


if __name__ == "__main__":
    main()
