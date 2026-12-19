"""Task 0025 probe: can Light-ASD pick the speaker on single-face lines? Saved outputs only.

    uv run python docs/research/0050-sw4-automated-name-free-encode/asd_probe.py \\
        --old V2_RUN --encode V9_RUN [--crops DIR --montage OUT.png] [--eye EYE.json]

Lists every labelled line (research 0050's two windows, scored on the subtitle's longest turn as
``speaker_errors.py`` does) with its face tracks and Light-ASD scores (``visual_tracks.npz``).
A single-face line is one whose scored turn has exactly one face track. ``--montage`` writes the
tracks' crops (``encode.py sight --crops``) in one image, captioned, so the face can be named by
eye (an evaluation label, ADR 0011; the montage stays outside git, it is film frames).
``--eye`` reads those names ({"<line>": "<name or other>"}) and scores the probe: ASD is right on a
single-face line when its verdict (mean score > 0) equals "this face is the labelled speaker".
"""
import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import speaker_sight  # noqa: E402
from speaker_errors import SPEAKER_WINDOWS, FIXES, scored_line, trust  # noqa: E402


def rows(old: str, encode: str) -> list[dict]:
    _, dialog = manifest.load_shots(encode)
    tracks, done = speaker_sight.load_tracks(encode)
    label = manifest.load_speakers(old)
    fixed = {int(k) for k in json.load(open(FIXES))["fixes"]}
    rep = scored_line(dialog)
    out = []
    for a, b in SPEAKER_WINDOWS:
        for i in range(a, b + 1):
            j = rep[i]
            ts = [(k, t) for k, t in enumerate(tracks) if t.line == j]
            out.append({
                "line": i, "dialog_line": j, "trust": trust(i, fixed), "label": label.get(i),
                "text": dialog[j]["text"].strip()[:50],
                "dur": round(dialog[j]["end_s"] - dialog[j]["start_s"], 2),
                "scored": j in done,
                "tracks": [{"id": k, "score": round(t.score, 2), "height": round(t.height), "frames": t.frames}
                           for k, t in ts],
            })
    return out


def montage(rs: list[dict], crops: str, path: str) -> None:
    import cv2
    import numpy as np

    tiles = []
    for r in rs:
        if len(r["tracks"]) != 1:
            continue
        t = r["tracks"][0]
        f = glob.glob(os.path.join(crops, f"{r['dialog_line']:04d}_{t['id']}.png"))
        if not f:
            continue
        img = cv2.imread(f[0])
        tile = np.full((200, 160, 3), 255, np.uint8)
        h = min(img.shape[0], 160)
        tile[:h, 16:144] = img[:h, :128]
        cv2.putText(tile, f"{r['line']}", (4, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
        tiles.append(tile)
    cols = 8
    while len(tiles) % cols:
        tiles.append(np.full((200, 160, 3), 255, np.uint8))
    grid = np.vstack([np.hstack(tiles[k:k + cols]) for k in range(0, len(tiles), cols)])
    cv2.imwrite(path, grid)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--old", required=True)
    p.add_argument("--encode", required=True)
    p.add_argument("--crops")
    p.add_argument("--montage")
    p.add_argument("--eye")
    p.add_argument("--json")
    a = p.parse_args()
    rs = rows(a.old, a.encode)
    for r in rs:
        tr = " ".join(f"#{t['id']}:{t['score']:+.2f}/h{t['height']}" for t in r["tracks"]) or "-"
        print(f"{r['line']:>4} {r['trust']:<7} {str(r['label']):<20} {r['dur']:>5}s  {tr:<40} | {r['text']}")
    n = {k: sum(len(r["tracks"]) == k for r in rs) for k in (0, 1)}
    print(f"\nlines {len(rs)}: no face {n[0]}, one face {n[1]}, more {len(rs) - n[0] - n[1]}")
    if a.montage and a.crops:
        montage(rs, a.crops, a.montage)
    out = {"lines": rs}
    if a.eye:
        eye = json.load(open(a.eye))
        res = []
        for r in rs:
            if len(r["tracks"]) != 1 or str(r["line"]) not in eye or r["label"] == "narrator":
                continue
            is_speaker = eye[str(r["line"])] == r["label"]
            says = r["tracks"][0]["score"] > 0
            res.append({"line": r["line"], "trust": r["trust"], "face": eye[str(r["line"])], "label": r["label"],
                        "asd_speaking": says, "face_is_speaker": is_speaker, "right": says == is_speaker})
        for x in res:
            print(f"{x['line']:>4} {x['trust']:<7} face={x['face']:<20} label={x['label']:<20} "
                  f"asd={'speaking' if x['asd_speaking'] else 'silent':<9} {'RIGHT' if x['right'] else 'wrong'}")
        right = sum(x["right"] for x in res)
        masked = [x for x in res if x["face"] in ("c_3po", "stormtrooper", "darth_vader")]
        print(f"\nprobe: ASD right on {right}/{len(res)} single-face lines "
              f"({100 * right / max(len(res), 1):.0f}%); wrong {len(res) - right} "
              f"({100 * (len(res) - right) / max(len(res), 1):.0f}%, stop line > 60%); "
              f"masked faces {len(masked)}")
        out["probe"] = {"single_face": len(res), "right": right, "rows": res}
    if a.json:
        manifest.write_json_atomic(a.json, out)


if __name__ == "__main__":
    main()
