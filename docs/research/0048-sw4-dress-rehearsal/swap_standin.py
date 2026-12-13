"""A full-length stand-in for the face-swap rehearsal: the real run's shot timings and casts,
filled with real faces from a rendered window. Free; writes only OUT.

    uv run python docs/research/0048-sw4-dress-rehearsal/swap_standin.py \
        --real REAL_RUN --window-video base_window.mp4 --window-report SWAP.mp4.json \
        --window-run WINDOW_RUN -o OUT
    uv run python decode.py OUT --strategy runpod-ltx25-keyframe --stitch --audio-strategy native \
        --scale 1280x704

REAL_RUN needs shots.json, characters.json and scenes.json. SWAP.mp4.json is any
tools/face_swap.py report on the window (for where each window shot starts and ends).

A shot naming n people gets the footage of a window shot naming n people, and is renamed to that
window shot's cast, so its faces match the sheets and the swap has real work to do. The window
has sheets for four people, so this puts a sheet behind every name: the real run has more shots
with no sheet than this, and swaps no more than it.
"""
import argparse
import json
import os
import shutil
import subprocess
from itertools import cycle

STRATEGY = "runpod-ltx25-keyframe"


def casts(run):
    """``{shot index: [names]}`` of the people (not design characters) each shot names."""
    with open(os.path.join(run, "characters.json")) as f:
        chars = json.load(f)["characters"]
    named: dict = {}
    for c in chars:
        if not c.get("keep_name"):
            for shot in c.get("shots", []):
                named.setdefault(shot, []).append(c["name"])
    return named


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("real", "window-video", "window-report", "window-run"):
        ap.add_argument(f"--{name}", required=True)
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()

    sources = os.path.join(a.out, "sources")
    clips = os.path.join(a.out, "clips", STRATEGY)
    sheets = os.path.join(a.out, "characters")
    for d in (sources, clips, sheets):
        os.makedirs(d, exist_ok=True)
    for name in ("shots.json", "scenes.json"):
        shutil.copy(os.path.join(a.real, name), a.out)

    with open(a.window_report) as f:
        spans = {int(i): span for i, span in json.load(f)["spans"].items()}
    window = casts(a.window_run)
    for shot, (first, end) in spans.items():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{first / 25:.3f}", "-i", a.window_video,
                        "-frames:v", str(end - first), "-t", f"{(end - first) / 25:.3f}", "-c:v", "libx264",
                        "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        os.path.join(sources, f"{shot}.mp4")], check=True)

    have = {f[:-len("_sheet.png")] for f in os.listdir(os.path.join(a.window_run, "characters"))
            if f.endswith("_sheet.png")}
    for name in have:
        shutil.copy(os.path.join(a.window_run, "characters", f"{name}_sheet.png"), sheets)

    # Window shots by how many people they name (0: none; 4 and up never happens in this window).
    by_count: dict = {}
    for shot in spans:
        by_count.setdefault(len(window.get(shot, [])), []).append(shot)
    pools = {n: cycle(shots) for n, shots in by_count.items()}

    with open(os.path.join(a.real, "shots.json")) as f:
        indices = [s["index"] for s in json.load(f)["shots"]]
    real = casts(a.real)
    shot_map: dict = {name: [] for name in sorted(have)}
    crowd = sorted(have)   # four names: over MAX_PEOPLE, so left alone as in the real run
    for i in indices:
        n = len(real.get(i, []))
        source = next(pools[n if n in pools else 0])
        for name in crowd if n > 3 else window.get(source, []):
            shot_map[name].append(i)
        link = os.path.join(clips, f"{i:04d}.mp4")
        if not os.path.lexists(link):
            os.symlink(os.path.abspath(os.path.join(sources, f"{source}.mp4")), link)

    with open(os.path.join(a.out, "characters.json"), "w") as f:
        json.dump({"characters": [{"name": n, "shots": s} for n, s in shot_map.items()]}, f, indent=1)
    print(f"{len(indices)} shots, {sum(1 <= len(real.get(i, [])) <= 3 for i in indices)} naming one to three "
          f"people -> {a.out}")


if __name__ == "__main__":
    main()
