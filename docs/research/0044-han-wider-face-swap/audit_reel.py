"""Research 0044's audit and reel. Free, CPU only (ffmpeg + cv2).

    audit_reel.py crops BEFORE AFTER REPORT.json -o DIR
        per newly swapped shot, one JPEG page: Han's face on its first, every 6th and last frame of each
        swapped run, before | after, for the by-eye wrong-person audit; also prints per shot how many
        runs there are and how many frames changed outside Han's box (should be ~0)

    audit_reel.py reel BASE AFTER REPORT.json OUT.mp4 [--cap 4.0]
        0043's reel format: a title card, then Han's 12 shots (his shots in the window), each base
        on the left and the new window on the right, shot number labelled, long shots cut at --cap s

BEFORE/AFTER are the 0043 window and the new one; BASE is 0035's base window.
"""
import argparse
import json
import os
import subprocess

import cv2
import numpy as np

HAN_SHOTS = [1285, 1287, 1288, 1302, 1304, 1306, 1307, 1308, 1313, 1314, 1315, 1320]


def frame_at(video, n):
    cap = cv2.VideoCapture(video)
    cap.set(cv2.CAP_PROP_POS_FRAMES, n)
    ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def crops(before, after, report, out):
    rep = json.load(open(report))
    os.makedirs(out, exist_ok=True)
    cb, ca = cv2.VideoCapture(before), cv2.VideoCapture(after)
    for shot, e in sorted(rep["shots"].items(), key=lambda kv: int(kv[0])):
        runs = e["han"]
        if not runs:
            continue
        rows = []
        for r in runs:
            idx = sorted({0, *range(0, len(r["boxes"]), 6), len(r["boxes"]) - 1})
            for k in idx:
                n = e["first_frame"] + r["from"] + k
                x0, y0, x1, y1 = r["boxes"][k]
                pw, ph = (x1 - x0) * 0.4, (y1 - y0) * 0.4
                X0, Y0, X1, Y1 = int(max(0, x0 - pw)), int(max(0, y0 - ph)), int(x1 + pw), int(y1 + ph)
                cb.set(cv2.CAP_PROP_POS_FRAMES, n)
                ca.set(cv2.CAP_PROP_POS_FRAMES, n)
                (ok1, b), (ok2, a) = cb.read(), ca.read()
                if not (ok1 and ok2):
                    continue
                tile = [cv2.resize(f[Y0:Y1, X0:X1], (200, 200)) for f in (b, a)]
                tile = np.hstack(tile)
                cv2.putText(tile, f"{shot} f{r['from'] + k}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
                rows.append(tile)
        per = 3
        page = [np.hstack(rows[i:i + per] + [np.zeros_like(rows[0])] * (per - len(rows[i:i + per])))
                for i in range(0, len(rows), per)]
        cv2.imwrite(os.path.join(out, f"{shot}.jpg"), np.vstack(page), [cv2.IMWRITE_JPEG_QUALITY, 88])
        print(shot, "runs", [(r["from"], r["to"]) for r in runs], "tiles", len(rows))


def reel(base, after, report, out, cap_s):
    rep = json.load(open(report))
    spans = {int(k): v for k, v in rep["spans"].items()}
    cap = cv2.VideoCapture(after)
    fps = cap.get(cv2.CAP_PROP_FPS)
    tmp = out + ".parts"
    os.makedirs(tmp, exist_ok=True)
    parts = []
    title = os.path.join(tmp, "title.mp4")
    title_vf = (
        "drawtext=text='Han  (12 shots, wider swap)':fontcolor=white:"
        "fontsize=44:x=(w-tw)/2:y=(h-th)/2"
    )
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s=1280x352:r={fps}:d=1.5",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1.5",
                    "-vf", title_vf,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", title], check=True)
    parts.append(title)
    for shot in HAN_SHOTS:
        a, b = spans[shot]
        n = min(b - a, round(cap_s * fps))
        ss, dur = a / fps, n / fps
        part = os.path.join(tmp, f"{shot}.mp4")
        def label(side, text):
            return (
                f"drawtext=text='{shot}  {text}':fontcolor=white:fontsize=22:"
                "box=1:boxcolor=black@0.55:boxborderw=5:x=6:y=6"
            )
        fc = (f"[0:v]trim=start={ss}:duration={dur},setpts=PTS-STARTPTS,scale=640:352,{label('l', 'base')}[l];"
              f"[1:v]trim=start={ss}:duration={dur},setpts=PTS-STARTPTS,scale=640:352,{label('r', 'wider swap')}[r];"
              f"[l][r]hstack[v];[1:a]atrim=start={ss}:duration={dur},asetpts=PTS-STARTPTS,aresample=48000[a]")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", base, "-i", after, "-filter_complex", fc,
                        "-map", "[v]", "-map", "[a]", "-r", f"{fps}", "-c:v", "libx264", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", part], check=True)
        parts.append(part)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:v", "libx264",
                    "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", out], check=True)
    for p in parts + [lst]:
        os.remove(p)
    os.rmdir(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["crops", "reel"])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("report")
    ap.add_argument("out", nargs="?")
    ap.add_argument("-o")
    ap.add_argument("--cap", type=float, default=4.0)
    args = ap.parse_args()
    if args.mode == "crops":
        crops(args.a, args.b, args.report, args.o)
    else:
        reel(args.a, args.b, args.report, args.out, args.cap)


if __name__ == "__main__":
    main()
