"""Research 0044: swap Han's face in the shots the 0043 pass left alone. Free, Mac CPU.

Imports tools/face_swap.py and changes none of it. Run with screenquote's venv:

    PYTHONDONTWRITEBYTECODE=1 LOSSY_FACE_SWAP_ENGINE=<screenquote>/screenquote_web/face_swap_engine.py \
        <screenquote>/.venv/bin/python swap_wide.py VIDEO RUN START LIMIT MODELS OUT.mp4 \
            --spans SWAP_REPORT.json [--undo SHOT,SHOT] [--cache DIR]

VIDEO is 0043's swapped window; its frames outside SHOTS are copied through. For each shot in SHOTS:

  arm P  faces followed for as long as they are found (gaps up to GAP frames bridged by interpolating
         the landmarks), runs of at least MIN_RUN frames; identity by the tool's own rule on each
         track's frames (MIN_MARGIN 0.05, MIN_SIM 0.10). Han's tracks are swapped on the frames they have.
  arm L  only for a shot arm P gave Han nothing in: the same, with the margin and the sim line off.

Only Han's face is pasted; the other named characters take part in the decision, so Luke's face is
never offered to Han. ``--undo`` leaves a shot raw (the by-eye audit's say). Writes OUT.mp4 (audio
copied) and OUT.mp4.json.
"""
import argparse
import json
import os
import pickle
import subprocess
import sys
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import faces as fid  # noqa: E402
import face_swap as fs  # noqa: E402

HAN = "han_solo"
SHOTS = [1288, 1302, 1304, 1306, 1308, 1313, 1314, 1320]
GAP = 3        # frames a face may go unfound and still be the same track (CUT_SEARCH=5, cuts land within 3)
MIN_RUN = 8    # detections a track needs; shorter ones are a glimpse, not a face to follow
SAME_FACE = 0.5   # box IoU on one frame that makes two tracks one detection


@dataclass
class Track:
    start: int                       # shot frame index of frames[0]
    frames: list = field(default_factory=list)   # one Seen per frame from start, gaps interpolated
    detected: int = 0                # frames that were really found
    last_n: int = 0
    last: object = None              # the last Seen really found

    @property
    def end(self):
        return self.start + len(self.frames)

    def at(self, n):
        return self.frames[n - self.start] if self.start <= n < self.end else None


def _mix(a, b, t):
    sims = {k: a.sims[k] + (b.sims[k] - a.sims[k]) * t for k in a.sims}
    box = tuple(x + (y - x) * t for x, y in zip(a.box, b.box))
    return fs.Seen(box, np.asarray(a.landmarks) + (np.asarray(b.landmarks) - np.asarray(a.landmarks)) * t, sims)


def build_tracks(seen):
    """Faces followed for as long as they are found, in the tool's own overlap test, gaps bridged."""
    active, done = [], []
    for n, faces in enumerate(seen):
        pairs = sorted(((fs._overlap(t.last.box, f.box), ti, fi)
                        for ti, t in enumerate(active) for fi, f in enumerate(faces)), key=lambda p: -p[0])
        used_t, used_f = set(), set()
        for ov, ti, fi in pairs:
            if ov < fs.MIN_OVERLAP or ti in used_t or fi in used_f:
                continue
            t, f = active[ti], faces[fi]
            used_t.add(ti)
            used_f.add(fi)
            for k in range(t.last_n + 1, n):   # bridge the gap
                t.frames.append(_mix(t.last, f, (k - t.last_n) / (n - t.last_n)))
            t.frames.append(f)
            t.last, t.last_n = f, n
            t.detected += 1
        for fi, f in enumerate(faces):
            if fi not in used_f:
                t = Track(start=n, frames=[f], detected=1, last_n=n, last=f)
                active.append(t)
        keep = []
        for t in active:
            (keep if n - t.last_n <= GAP else done).append(t)
        active = keep
    done += active
    return [t for t in done if t.detected >= MIN_RUN]


def _same_face(a, b):
    lo, hi = max(a.start, b.start), min(a.end, b.end)
    return any(fs._overlap(a.at(n).box, b.at(n).box) > SAME_FACE for n in range(lo, hi))


def _in_time(a, b):
    return max(a.start, b.start) < min(a.end, b.end)


def decide(tracks, margin, floor, fallback=False):
    """``({name: [tracks]}, reason)``: the tool's decide_shot on partial tracks.

    A character may take several tracks if they never share a frame (one face on screen at a time).
    """
    claims, ambiguous = [], False
    for t in tracks:
        typical = {n: float(np.median([f.sims[n] for f in t.frames])) for n in t.frames[0].sims}
        name = max(typical, key=lambda n: typical[n])
        if typical[name] - max((v for n, v in typical.items() if n != name), default=-1.0) < margin:
            ambiguous = True
            continue
        claims.append((typical[name], name, t))
    cast, kept = {}, []
    for _, name, t in sorted(claims, key=lambda c: -c[0]):
        if any(_same_face(t, o) for o in kept):
            continue
        kept.append(t)
        # fallback: a face whose best name is taken at that time goes to its next best (arm F)
        typical = {n: float(np.median([f.sims[n] for f in t.frames])) for n in t.frames[0].sims}
        for n in sorted(typical, key=lambda n: -typical[n]) if fallback else [name]:
            if floor is not None and max(f.sims[n] for f in t.frames) < floor:
                continue
            if any(_in_time(t, o) for o in cast.get(n, [])):
                continue
            cast.setdefault(n, []).append(t)
            break
    if cast.get(HAN):
        return cast, "swapped"
    if not tracks:
        return cast, "no face followed for 8 frames"
    return cast, "no face tells its characters apart" if ambiguous else "never reaches the similarity line"


def observe(frames, engine, identities):
    seen = []
    for frame in frames:
        row = []
        for f in engine.detect(frame):
            if f.box[3] - f.box[1] >= fs.MIN_FACE_H:
                emb = engine.embed(frame, f)
                row.append(fs.Seen(tuple(f.box), f.landmarks, {n: float(emb @ i) for n, i in identities.items()}))
        seen.append(row)
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("run")
    ap.add_argument("start", type=int)
    ap.add_argument("limit", type=int)
    ap.add_argument("models")
    ap.add_argument("out")
    ap.add_argument("--spans", required=True, help="0043's swap report; its 'spans' give each shot's real frames")
    ap.add_argument("--undo", default="", help="comma list of shots to leave raw")
    ap.add_argument("--drop", default="", help="SHOT:FROM,... Han tracks to leave raw (the by-eye audit's say)")
    ap.add_argument("--cache", default="/tmp/h44/cache")
    ap.add_argument("--shots", default=",".join(map(str, SHOTS)))
    a = ap.parse_args()
    t0 = time.time()
    shots = [int(s) for s in a.shots.split(",")]
    undo = {int(s) for s in a.undo.split(",") if s}
    drop = {tuple(int(x) for x in d.split(":")) for d in a.drop.split(",") if d}
    spans = {int(k): tuple(v) for k, v in json.load(open(a.spans))["spans"].items()}
    engine = fid.load_swap_engine(a.models)
    named = fs.person_shots(a.run, a.start, a.limit)
    os.makedirs(a.cache, exist_ok=True)

    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    silent = a.out + ".video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                            "-r", f"{fps}", "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", silent],
                           stdin=subprocess.PIPE)
    by_start = {spans[s][0]: s for s in shots}
    report, held, shot = {}, [], None
    identities = {}
    for n, frame in enumerate(fs._read(a.video)):
        if n in by_start:
            shot = by_start[n]
        if shot is None:
            enc.stdin.write(frame.tobytes())
            continue
        held.append(frame)
        if n + 1 != spans[shot][1]:
            continue
        names = named[shot]
        for nm in names:
            identities.setdefault(nm, fs._sheet_identity(engine, a.run, nm))
        ids = {nm: identities[nm] for nm in names if identities[nm] is not None}
        cache = os.path.join(a.cache, f"seen_{shot}.pkl")
        if os.path.exists(cache):
            seen = pickle.load(open(cache, "rb"))
        else:
            seen = observe(held, engine, ids)
            pickle.dump(seen, open(cache, "wb"))
        tracks = build_tracks(seen)
        arm = "P"
        cast, reason = decide(tracks, fs.MIN_MARGIN, fs.MIN_SIM)
        if not cast.get(HAN):
            arm = "L"
            cast, reason = decide(tracks, 0.0, None)
        # arm F: Han also takes any face that is not already followed as him and goes to nobody else
        have = list(cast.get(HAN, []))
        fill = [t for t in decide(tracks, 0.0, None, fallback=True)[0].get(HAN, [])
                if not any(_in_time(t, o) or _same_face(t, o) for o in have)]
        if fill:
            arm += "+F"
            cast.setdefault(HAN, []).extend(fill)
        if cast.get(HAN):
            cast[HAN] = [t for t in cast[HAN] if (shot, t.start) not in drop]
        out = list(held)
        entry = {"names": names, "first_frame": spans[shot][0], "frames": len(held), "tracks": len(tracks),
                 "arm": arm, "reason": reason, "undone": shot in undo,
                 "dropped": sorted(f for s_, f in drop if s_ == shot), "swapped": 0, "han": []}
        if cast.get(HAN) and shot not in undo:
            for t in cast[HAN]:
                sims = [f.sims[HAN] for f in t.frames]
                for k, f in enumerate(t.frames):
                    out[t.start + k] = engine.swap_aligned(out[t.start + k], f.landmarks, ids[HAN])[0]
                entry["swapped"] += len(t.frames)
                entry["han"].append({
                    "arm": "F" if t in fill else arm.split("+")[0],
                    "from": t.start,
                    "to": t.end,
                    "detected": t.detected,
                    "median_sim": round(float(np.median(sims)), 3),
                    "max_sim": round(max(sims), 3),
                    "boxes": [[round(float(v), 1) for v in f.box] for f in t.frames],
                })
        elif cast.get(HAN):
            entry["han_would_be"] = [{"from": t.start, "to": t.end} for t in cast[HAN]]
        entry["other_claims"] = {
            nm: [{"from": t.start, "to": t.end} for t in ts]
            for nm, ts in cast.items()
            if nm != HAN
        }
        report[shot] = entry
        for f in out:
            enc.stdin.write(f.tobytes())
        print(shot, {k: v for k, v in entry.items() if k != "han"}, [
            (x["from"], x["to"], x["median_sim"]) for x in entry["han"]], flush=True)
        shot, held = None, []
    enc.stdin.close()
    if enc.wait() or held:
        raise SystemExit(f"encode failed, or the video ended inside shot {shot}")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", a.video, "-map", "0:v", "-map", "1:a?",
                    "-c:v", "copy", "-c:a", "copy", a.out], check=True)
    os.remove(silent)
    with open(a.out + ".json", "w") as f:
        json.dump({"seconds": round(time.time() - t0, 1), "spans": {str(k): v for k, v in spans.items()},
                   "shots": report}, f, indent=1)
    print(f"{sum(bool(r['swapped']) for r in report.values())} of {len(report)} shots swapped in "
          f"{time.time() - t0:.0f} s -> {a.out}")


if __name__ == "__main__":
    main()
