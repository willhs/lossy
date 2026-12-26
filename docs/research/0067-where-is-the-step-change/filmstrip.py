"""How good a picture fits under 1 MB? One middle frame per shot, packed as one tiny AV1 "film strip" ($0, no model
generates anything). Prints bytes per shot, and how often SigLIP2 (research 0033's yardstick) matches the decoded
thumbnail to its own shot among that shot's 9 nearest neighbours. No frame is written inside the repo.

  python filmstrip.py KEYFRAMES_DIR OUT_DIR
"""
import collections
import concurrent.futures
import json
import os
import subprocess
import sys

import cv2
import numpy as np

SETTINGS = [(192, 80, 58), (256, 108, 58), (256, 108, 50), (384, 160, 50)]
kdir, out = sys.argv[1:3]
frames = collections.defaultdict(list)
for f in sorted(os.listdir(kdir)):
    frames[int(f.split("-")[0])].append(os.path.join(kdir, f))
shots = sorted(frames)
mid = [frames[s][len(frames[s]) // 2] for s in shots]
quarter = [frames[s][len(frames[s]) // 4] for s in shots]
distinct = np.array([m != q for m, q in zip(mid, quarter)])


images = [cv2.imread(m) for m in mid]


def pack(setting):
    w, h, crf = setting
    path = os.path.join(out, f"strip_{w}x{h}_crf{crf}.ivf")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                          "-r", "24", "-i", "-", "-c:v", "libaom-av1", "-crf", str(crf), "-b:v", "0",
                          "-cpu-used", "6", "-row-mt", "1",
                          "-g", "9999", "-lag-in-frames", "35", "-pix_fmt", "yuv420p10le", path], stdin=subprocess.PIPE)
    for m in images:
        p.stdin.write(cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"])
    dec = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    assert len(dec) == len(mid), (len(dec), len(mid))
    return path, dec


def square(img):
    h, w = img.shape[:2]
    s = min(h, w)
    return img[(h - s) // 2:(h + s) // 2, (w - s) // 2:(w + s) // 2]


packed = {}
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    done = list(pool.map(pack, SETTINGS))
for (w, h, crf), (path, dec) in zip(SETTINGS, done):
    packed[f"{w}x{h} crf{crf}"] = (os.path.getsize(path), dec)
    print(w, h, crf, os.path.getsize(path), "bytes", round(os.path.getsize(path) / len(mid)), "per shot", flush=True)

sys.path.insert(0, "tools")
from fidelity import embed, wilson  # noqa: E402

pick = [i for start in np.linspace(0, len(mid) - 100, 3).astype(int) for i in range(start, start + 100)]
S = embed([square(cv2.imread(mid[i])) for i in pick])
C = embed([square(cv2.imread(quarter[i])) for i in pick])


def score(q, truth):
    hit = []
    for i in range(len(pick)):
        block = i // 100 * 100
        near = sorted((j for j in range(block, block + 100) if j != i), key=lambda j: abs(j - i))[:9]
        hit.append(bool(q[i] @ truth[i] > (truth[near] @ q[i]).max()))
    return hit


res = {"shots": len(mid), "scored": len(pick), "shots_with_two_different_frames": int(distinct[pick].sum()), "arms": {}}
d = distinct[pick]
c = np.array(score(S, C))
res["ceiling_sharp_frame_vs_other_frame"] = {"top1": round(float(c[d].mean()), 3),
                                              "ci95": wilson(int(c[d].sum()), int(d.sum()))}
for name, (size, dec) in packed.items():
    q = embed([square(cv2.resize(dec[i], (512, 218), interpolation=cv2.INTER_CUBIC)) for i in pick])
    a, b = np.array(score(q, S)), np.array(score(q, C))
    res["arms"][name] = {"bytes": size, "bytes_per_shot": round(size / len(mid)),
                         "top1_same_frame": round(float(a.mean()), 3), "ci95": wilson(int(a.sum()), len(a)),
                         "top1_other_frame_of_shot": round(float(b[d].mean()), 3)}
    rows = [np.hstack([cv2.resize(cv2.imread(mid[i]), (384, 164)),
                       cv2.resize(dec[i], (384, 164), interpolation=cv2.INTER_CUBIC)])
            for i in [int(x) for x in np.linspace(60, len(mid) - 90, 12)]]
    cv2.imwrite(os.path.join(out, f"sheet_{name.replace(' ', '_')}.jpg"),
                np.vstack([np.hstack(rows[j:j + 2]) for j in range(0, 12, 2)]))
print(json.dumps(res, indent=1))
with open(os.path.join(out, "strip_results.json"), "w") as fh:
    json.dump(res, fh, indent=1)
