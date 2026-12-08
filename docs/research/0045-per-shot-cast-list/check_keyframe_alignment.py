"""Do the encode's keyframes/NNNN-*.jpg show shot NNNN-1? (review 2026-12-09 F8)

For each sampled shot, cut a fresh frame from the source at each keyframe's
own timestamp (encode.extract_keyframes' formula, from shots.json times) and
compare with the file on disk. Also cut the shot's start/end midpoint and find
which nearby shot's keyframes it is closest to; an index offset shows up there.

    uv run python docs/research/0045-per-shot-cast-list/check_keyframe_alignment.py \
        output/star_wars_iv_v2 media/star_wars_iv.mp4 OUT_DIR

Writes side-by-side jpgs (fresh midpoint | index+1 middle keyframe) to OUT_DIR,
which must be outside git (the repo is public).
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
from encode import frames_for_duration  # noqa: E402

SPREAD = [0, 50, 150, 300, 390, 404, 405, 406, 420, 500, 700, 900,
          1100, 1300, 1500, 1700, 1850, 1950, 2030, 2069]
WINDOW = list(range(1284, 1322, 3))


def cut(video: str, ts: float) -> Image.Image:
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{ts:.3f}", "-i", video, "-vframes", "1",
         "-vf", "scale='if(gt(iw,ih),512,-2)':'if(gt(ih,iw),512,-2)'",
         "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=True).stdout
    from io import BytesIO
    return Image.open(BytesIO(out)).convert("RGB")


def vec(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L").resize((64, 36)), dtype=np.float32)


def diff(a: Image.Image, b: Image.Image) -> float:
    return float(np.abs(vec(a) - vec(b)).mean())


def timestamps(shot: dict) -> list[float]:
    s, d = shot["start_s"], shot["duration_s"]
    n = frames_for_duration(d)
    if n == 1:
        return [s + d / 2]
    step = d / (n + 1)
    return [s + step * (j + 1) for j in range(n)]


def keyframes(kdir: str, idx: int) -> list[Image.Image]:
    p = f"{idx + 1:04d}-"
    return [Image.open(os.path.join(kdir, f)).convert("RGB")
            for f in sorted(os.listdir(kdir)) if f.startswith(p)]


def main(run: str, video: str, out: str) -> None:
    os.makedirs(out, exist_ok=True)
    shots = {s["index"]: s for s in json.load(open(os.path.join(run, "shots.json")))["shots"]}
    kdir = os.path.join(run, "keyframes")
    rows = []
    for idx in sorted(set(SPREAD + WINDOW)):
        shot = shots[idx]
        kfs = keyframes(kdir, idx)
        # Same-timestamp check: fresh cut at keyframe j's time vs file j.
        fresh = [cut(video, ts) for ts in timestamps(shot)]
        same = [diff(f, kf) for f, kf in zip(fresh, kfs)]
        # Control: the same fresh cuts against the files an off-by-one would
        # read (shot idx's neighbours). Aligned means same << shifted.
        shifted = [diff(f, kf) for k in (idx - 1, idx + 1) if k in shots
                   for kf in keyframes(kdir, k) for f in fresh]
        # Midpoint check: which of shots idx-3..idx+3 has the closest keyframe?
        mid = cut(video, (shot["start_s"] + shot["end_s"]) / 2)
        near = {}
        for k in range(max(0, idx - 3), min(len(shots), idx + 4)):
            near[k] = min(diff(mid, kf) for kf in keyframes(kdir, k))
        best = min(near, key=lambda k: near[k])
        rows.append({"shot": idx, "n_kf": len(kfs), "same_ts_max_diff": round(max(same), 2),
                     "shifted_min_diff": round(min(shifted), 2),
                     "mid_diff_own": round(near[idx], 2), "mid_best_shot": best,
                     "mid_best_diff": round(near[best], 2)})
        side = Image.new("RGB", (mid.width + kfs[0].width, max(mid.height, kfs[0].height)))
        side.paste(mid, (0, 0))
        side.paste(kfs[len(kfs) // 2], (mid.width, 0))
        side.save(os.path.join(out, f"shot{idx:04d}_fresh-mid_vs_kf{idx + 1:04d}.jpg"), quality=80)
        print(json.dumps(rows[-1]), flush=True)
    json.dump(rows, open(os.path.join(out, "alignment.json"), "w"), indent=1)
    off = [r for r in rows if r["mid_best_shot"] != r["shot"] or r["same_ts_max_diff"] >= r["shifted_min_diff"]]
    print(f"{len(rows)} shots checked; {len(off)} not aligned: {[r['shot'] for r in off]}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
