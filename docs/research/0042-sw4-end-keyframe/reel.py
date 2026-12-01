"""Side-by-side reel of the keyframe shots, from each run's own clips. Free, silent.

    reel.py OUT.mp4 BASE_RUN:LABEL ARM_RUN:LABEL [...] [--slow N]

Left to right in the order given, one keyframe shot after another (the shots with a drawn end
frame in the first arm). ``--slow 2`` plays at half speed: most of these shots are under 2 s.
"""
import argparse
import os
import subprocess

import cv2
import numpy as np

KF = "runpod-ltx25-keyframe"
W, H = 640, 352


def tile(frame, text):
    t = cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA)
    cv2.rectangle(t, (0, 0), (W, 26), (0, 0, 0), -1)
    cv2.putText(t, text, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1, cv2.LINE_AA)
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--slow", type=int, default=1)
    a = ap.parse_args()
    runs = [r.rsplit(":", 1) for r in a.runs]
    end_dir = os.path.join(runs[1][0], "keyframes")
    shots = sorted(int(f[6:10]) for f in os.listdir(end_dir) if f.startswith("kfend_") and f.endswith(".png"))
    enc = None
    written = 0
    for s in shots:
        caps = [cv2.VideoCapture(os.path.join(run, "clips", KF, f"{s:04d}.mp4")) for run, _ in runs]
        if enc is None:
            fps = caps[0].get(cv2.CAP_PROP_FPS)
            enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                                    "-s", f"{W * len(runs)}x{H}", "-r", f"{fps / a.slow}", "-i", "-",
                                    "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", a.out],
                                   stdin=subprocess.PIPE)
        while True:
            got = [c.read() for c in caps]
            if not all(ok for ok, _ in got):
                break
            enc.stdin.write(np.hstack([tile(f, f"{s}  {label}") for (_, f), (_, label) in zip(got, runs)]).tobytes())
            written += 1
    enc.stdin.close()
    if enc.wait() != 0:
        raise SystemExit("ffmpeg failed")
    print(f"{len(shots)} shots, {written} frames -> {a.out}")


if __name__ == "__main__":
    main()
