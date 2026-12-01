"""Fork research 0035's base window so only its keyframe shots are re-rendered.

    fork_run.py BASE_RUN NEW_RUN [--end-frames-from OTHER_RUN]

The fork keeps base's text-shot clips, speech, sheets and first frames, and drops the clips and
progress entries of the shots that have a first frame (``keyframes/kf_NNNN.png``): 0035's
window_anchor.sh recipe. ``--end-frames-from`` also copies another arm's drawn end frames, so
two arms differ in guide strength alone. Does nothing if NEW_RUN already exists.
"""
import argparse
import glob
import json
import os
import shutil

KF = "runpod-ltx25-keyframe"


def keyframe_shots(run):
    return sorted(int(os.path.basename(p)[3:7]) for p in glob.glob(os.path.join(run, "keyframes", "kf_*.png")))


def fork(base, new, end_frames_from=None):
    if os.path.exists(new):
        print(f"{new} exists; leaving it as it is")
        return
    shutil.copytree(base, new, ignore=shutil.ignore_patterns("runpod_journal", "*.mp4"))
    shutil.copytree(os.path.join(base, "clips"), os.path.join(new, "clips"), dirs_exist_ok=True)
    shots = keyframe_shots(new)
    progress = os.path.join(new, f"decode_progress_{KF}.json")
    with open(progress) as f:
        p = json.load(f)
    p["completed"] = [s for s in p["completed"] if s not in shots]
    with open(progress, "w") as f:
        json.dump(p, f, indent=1)
    gone = [c for c in glob.glob(os.path.join(new, "clips", KF, "*.mp4")) if int(os.path.basename(c)[:4]) in shots]
    for clip in gone:
        os.remove(clip)
    if end_frames_from:
        for path in glob.glob(os.path.join(end_frames_from, "keyframes", "kfend_*")):
            shutil.copy(path, os.path.join(new, "keyframes"))
    print(f"forked {base} -> {new}: {len(shots)} keyframe shots to re-render ({shots}); removed {len(gone)} clips")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("new")
    ap.add_argument("--end-frames-from")
    a = ap.parse_args()
    fork(a.base, a.new, a.end_frames_from)
