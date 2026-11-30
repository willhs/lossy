"""Research 0040: keep the best of three seeds per keyframe shot, with no human. Free, CPU only.

    pick_takes.py RUN1 RUN2 RUN3 --models FACE_MODELS -o OUT_DIR [--picked PICKED_RUN]

RUN1 is the base run (take 1); its keyframes/ names the shots and each shot's characters.
Writes OUT_DIR/picks.json and prints the table. --picked also writes a copy of RUN1 whose
keyframe-shot clips are the chosen takes, ready to stitch and score.

The rule (pre-registered in research.md):
  * 5 frames per clip, evenly spaced from first to last, at 1280x704;
  * a frame's score is the cosine of its tallest face (faces.pick) to the character's sheet
    (the sheet's FIRST face, research 0037); with two characters in the keyframe, the better
    of the two; a frame with no face of at least 40 px has no score;
  * a take's score is its lowest frame score; a take with no scored frame ranks last;
  * takes whose mean frame-to-frame change is under half of take 1's are dropped;
  * the highest score wins, ties to the lower take number.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import dataclass

import cv2
import numpy as np

sys.path.insert(0, os.getcwd())
import faces as fid  # noqa: E402

KF = "runpod-ltx25-keyframe"
SAMPLES = 5
MIN_H = 40             # px at 1280x704, as research 0034's candidates
MIN_MOTION = 0.5       # share of take 1's motion a take needs to stay eligible
ALIKE = 0.10           # takes "drift alike" on a shot when their scores differ by less than this


@dataclass(frozen=True)
class Take:
    """One seed's clip of one shot."""

    n: int                                # 1 = base's clip
    motion: float                         # mean frame-to-frame difference, 0-255
    frames: tuple[float | None, ...]      # sheet cosine per sampled frame; None = no face

    @property
    def score(self) -> float | None:
        scored = [s for s in self.frames if s is not None]
        return min(scored) if scored else None


def eligible(takes: list[Take]) -> list[Take]:
    """Takes that still move. Take 1 sets the bar, so it is always among them."""
    base = next(t for t in takes if t.n == 1)
    return [t for t in takes if t.n == 1 or t.motion >= MIN_MOTION * base.motion]


def choose(takes: list[Take]) -> Take:
    return max(eligible(takes), key=lambda t: (float("-inf") if t.score is None else t.score, -t.n))


def read_clip(path: str) -> list[np.ndarray]:
    cap = cv2.VideoCapture(path)
    out = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        out.append(frame)
    if len(out) < 2:
        raise SystemExit(f"{path}: missing or unreadable clip")
    return out


def motion(frames: list[np.ndarray]) -> float:
    """The same number as research 0035's anchor_eye_check.py prints."""
    g = [cv2.cvtColor(cv2.resize(f, (320, 176)), cv2.COLOR_BGR2GRAY).astype(np.float32) for f in frames]
    return float(np.mean([np.abs(a - b).mean() for a, b in zip(g, g[1:])]))


def sample(frames: list[np.ndarray]) -> list[np.ndarray]:
    return [frames[round(i * (len(frames) - 1) / (SAMPLES - 1))] for i in range(SAMPLES)]


def frame_score(identity: fid.FaceIdentity, frame: np.ndarray, sheets: list[np.ndarray]) -> float | None:
    img = cv2.resize(frame, fid.WINDOW_SIZE, interpolation=cv2.INTER_LANCZOS4)
    face = fid.pick(identity.find(img, min_h=MIN_H), {}, "")
    return None if face is None else round(max(float(face.emb @ s) for s in sheets), 3)


def keyframe_shots(run: str) -> dict[int, list[str]]:
    kf = os.path.join(run, "keyframes")
    out = {}
    for name in sorted(os.listdir(kf)):
        if name.startswith("kf_") and name.endswith(".json"):
            with open(os.path.join(kf, name)) as f:
                meta = json.load(f)
            out[meta["shot"]] = meta["characters"]
    return out


def clip_path(run: str, shot: int) -> str:
    return os.path.join(run, "clips", KF, f"{shot:04d}.mp4")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs=3)
    ap.add_argument("--models", required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--picked")
    a = ap.parse_args()
    identity = fid.FaceIdentity(a.models)
    identity.preflight()
    shots = keyframe_shots(a.runs[0])
    sheets = {}
    for name in sorted({c for cs in shots.values() for c in cs}):
        path = os.path.join(a.runs[0], "characters", f"{name}_sheet.png")
        found = identity.find(cv2.imread(path), min_h=MIN_H)
        if not found:
            raise SystemExit(f"no face on {path}")
        sheets[name] = found[0].emb

    result = {}
    for shot, names in shots.items():
        takes = []
        for n, run in enumerate(a.runs, 1):
            frames = read_clip(clip_path(run, shot))
            scores = tuple(frame_score(identity, f, [sheets[c] for c in names]) for f in sample(frames))
            takes.append(Take(n, round(motion(frames), 3), scores))
        best, ok = choose(takes), {t.n for t in eligible(takes)}
        scored = [t.score for t in takes if t.score is not None]
        result[shot] = {
            "characters": names,
            "picked": best.n,
            "spread": round(max(scored) - min(scored), 3) if len(scored) == len(takes) else None,
            "takes": [{"n": t.n, "motion": t.motion, "frames": t.frames, "score": t.score,
                       "eligible": t.n in ok} for t in takes],
        }

    print(f"{'shot':<6}{'characters':<40}" + "".join(f"{f'take {n} score/motion':>22}" for n in (1, 2, 3))
          + f"{'spread':>8}{'pick':>6}")
    for shot, r in result.items():
        cells = "".join(
            f"{('  none' if t['score'] is None else format(t['score'], '6.2f'))} / {t['motion']:5.2f}"
            f"{' ' if t['eligible'] else 'x'}".rjust(22) for t in r["takes"])
        spread = "-" if r["spread"] is None else format(r["spread"], ".2f")
        print(f"{shot:<6}{'+'.join(r['characters']):<40}{cells}{spread:>8}{r['picked']:>6}")

    single = [r for r in result.values() if len(r["characters"]) == 1]
    alike = sum(r["spread"] is not None and r["spread"] < ALIKE for r in single)
    wins = {n: sum(r["picked"] == n for r in result.values()) for n in (1, 2, 3)}
    summary = {"shots": len(result), "wins": wins, "single_person_shots": len(single),
               "single_person_alike": alike}
    print(f"\nwins by take: {wins} of {len(result)} shots (x = dropped for lack of motion)")
    print(f"takes within {ALIKE:.2f} of each other on {alike} of {len(single)} single-person shots")

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "picks.json"), "w") as f:
        json.dump({"summary": summary, "shots": result}, f, indent=1)

    if a.picked:
        # Everything stitching and scoring read, minus the pod journal and old stitches.
        shutil.copytree(a.runs[0], a.picked, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("runpod_journal", "*_reconstructed_*.mp4"))
        for shot, r in result.items():
            shutil.copyfile(clip_path(a.runs[r["picked"] - 1], shot), clip_path(a.picked, shot))
        print(f"picked run -> {a.picked}")


if __name__ == "__main__":
    main()
