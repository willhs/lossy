"""Research 0041: middle frames of the 14 keyframe shots, for counting costumes by eye. Free.

    costume_sheet.py OUT_PREFIX RUN_DIR [RUN_DIR ...]

Each tile is "#n shot". With more than one run the tiles are shuffled (fixed seed) and the arm
is not drawn; OUT_PREFIX_key.json says which run each number came from. Open it only after
counting. Writes OUT_PREFIX_1.jpg, _2.jpg, ... (six tiles each, with the shot map's names).
"""
import glob
import json
import os
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, os.getcwd())
import faces  # noqa: E402
from decode import build_character_shot_map  # noqa: E402

SHOTS = [1285, 1286, 1287, 1290, 1292, 1296, 1297, 1305, 1307, 1315, 1318, 1319, 1320, 1321]
START = 1284
VIDEO = "*_reconstructed_runpod-ltx25-keyframe+native.mp4"
TILE = (640, 352)
PER_SHEET = 6
SHORT = {"luke_skywalker": "Luke", "han_solo": "Han", "obi_wan_ben_kenobi": "Obi-Wan",
         "princess_leia_organa": "Leia"}


def tiles_for(run):
    with open(os.path.join(run, "shots.json")) as f:
        shots = {s["index"]: s for s in json.load(f)["shots"]}
    with open(os.path.join(run, "characters.json")) as f:
        names = build_character_shot_map(json.load(f))
    origin = shots[START]["start_s"]
    for idx in SHOTS:
        if not glob.glob(os.path.join(run, "clips", "runpod-ltx25-keyframe", f"{idx:04d}*.mp4")):
            print(f"{os.path.basename(run.rstrip('/'))}: shot {idx} has no clip, left out")
            continue
        s = shots[idx]
        t = faces.shot_times(s["start_s"] - origin, s["end_s"] - origin)["middle"]
        (video,) = glob.glob(os.path.join(run, VIDEO))   # named after the run dir
        img = faces.frame_at(video, t)
        who = ", ".join(SHORT[n] for n in names.get(idx, []) if n in SHORT)
        yield run, idx, who, cv2.resize(img, TILE)


def main():
    prefix, runs = sys.argv[1], sys.argv[2:]
    tiles = [t for run in runs for t in tiles_for(run)]
    if len(runs) > 1:
        random.Random(41).shuffle(tiles)
    key, drawn = {}, []
    for n, (run, idx, who, img) in enumerate(tiles, 1):
        key[n] = {"shot": idx, "run": os.path.basename(run.rstrip("/"))}
        cv2.rectangle(img, (0, 0), (TILE[0], 22), (0, 0, 0), -1)
        cv2.putText(img, f"#{n} shot {idx}: {who}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        drawn.append(cv2.copyMakeBorder(img, 2, 2, 2, 2, cv2.BORDER_CONSTANT))
    for page, i in enumerate(range(0, len(drawn), PER_SHEET), 1):
        part = drawn[i:i + PER_SHEET]
        part += [np.zeros_like(drawn[0])] * (len(part) % 2)
        sheet = np.vstack([np.hstack(part[j:j + 2]) for j in range(0, len(part), 2)])
        cv2.imwrite(f"{prefix}_{page}.jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
    with open(f"{prefix}_key.json", "w") as f:
        json.dump(key, f, indent=1)
    print(f"{len(drawn)} tiles -> {prefix}_*.jpg")


if __name__ == "__main__":
    main()
