"""HyperSwap face-swap post-pass on a stitched window, decided once per shot. Free, Mac CPU.

Research 0034's trial decided per frame (swap if this frame's best face is MIN_SIM like the
sheet), so a face hovering near the line switched between two people several times a second
(research 0035). Here a shot is swapped on every frame or on none.

Uses screenquote's engine (SCRFD detect, ArcFace identity, HyperSwap 1b, BiSeNet mask), so run
it with screenquote's venv; lossy takes no onnxruntime dependency and nothing is written into
that checkout:

    PYTHONDONTWRITEBYTECODE=1 LOSSY_FACE_SWAP_ENGINE=<screenquote>/screenquote_web/face_swap_engine.py \
        <screenquote>/.venv/bin/python tools/face_swap.py \
        VIDEO RUN_DIR START LIMIT MODELS_DIR OUT.mp4

Shots whose shot map names one to three people (non-design characters) are considered. Each face
followed through the whole shot belongs to the named character whose reference sheet it is most
like; a character gets at most one face and it is swapped on every frame or on none (research
0039). Writes OUT.mp4 (audio copied) and OUT.mp4.json (per shot: frame range, whether it was
swapped and why; under "faces", each swapped face's box on every frame). Weights are
facefusion's research / non-commercial ones (screenquote ADR 0012).
"""
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import faces as fid  # noqa: E402

MIN_SIM = 0.10      # ArcFace cosine to the sheet a face must reach in some frame: strangers and helmets sit below
MIN_MARGIN = 0.05   # a face's median cosine to its character must beat every other named character's by this much
MIN_FACE_H = 40     # px; smaller faces are not followed
MIN_OVERLAP = 0.3   # box IoU between consecutive frames that makes it the same face
CUT_SEARCH = 5      # frames either side of a shot's start time; stitched cuts land within 3
MAX_PEOPLE = 3      # shots naming more people than this are left alone


@dataclass(frozen=True)
class Seen:
    """One face in one frame."""

    box: tuple
    landmarks: object
    sims: dict   # character name -> cosine to that character's sheet, for each one the shot names


def find_cuts(diffs, expected):
    """The real first frame of each shot: the biggest frame-to-frame change near its start time.

    ``diffs[n]`` is the change from frame n-1 to n. The stitch lands cuts a few frames off
    ``shots.json``, and a neighbour's frame inside a shot would be swapped (or break) with it.
    """
    cuts, last = [], 0
    for n in expected:
        window = range(max(last + 1, n - CUT_SEARCH), min(len(diffs), n + CUT_SEARCH + 1))
        last = max(window, key=lambda k: diffs[k], default=n)
        cuts.append(last)
    return cuts


def _overlap(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    both = w * h
    either = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both
    return both / either if either else 0.0


def full_tracks(frames):
    """Faces that can be followed through every frame of a shot, one ``Seen`` per frame each."""
    tracks = [[face] for face in frames[0]] if frames else []
    for faces in frames[1:]:
        followed = []
        for track in tracks:
            near = max(faces, key=lambda f: _overlap(track[-1].box, f.box), default=None)
            if near is not None and _overlap(track[-1].box, near.box) >= MIN_OVERLAP:
                followed.append(track + [near])
        tracks = followed
    return tracks


def decide_shot(frames):
    """Who gets which face, for a whole shot: ``({character: one Seen per frame}, reason)``.

    There is no per-frame answer to give. Each followed face belongs to the character it is most
    like over the shot (median) and only if it beats the runner-up character by MIN_MARGIN: the
    MIN_SIM line is near noise, so a stranger can clear it for two men at once (research 0039,
    the woman in 1320), and a face that cannot tell its characters apart claims nobody. A
    character takes only the face most like them (a face that loses is not offered a second
    choice), and it is swapped if it reaches MIN_SIM at all. A character missing from the answer
    is not swapped. When the shot names one person there is no runner-up character, so the face
    must instead beat every other followed face by MIN_MARGIN; a lone face is decided as before.
    """
    tracks = full_tracks(frames)
    if not tracks:
        return {}, "no face on every frame"
    claims, ambiguous = [], False
    medians = [{name: float(np.median([f.sims[name] for f in track])) for name in track[0].sims}
               for track in tracks]
    for track, typical in zip(tracks, medians):
        name = max(typical, key=lambda n: typical[n])
        if len(typical) == 1:
            # One name has no runner-up character, so the runner-up is the next face: the claiming
            # face must be more like the sheet than every other followed face by MIN_MARGIN
            # (research 0043's shot 1321 gave Leia's face to a bystander). A face sharing a
            # detection with this one is the same face, not a rival.
            rivals = (m[name] for other, m in zip(tracks, medians)
                      if not any(a is b for a, b in zip(track, other)))
        else:
            rivals = (v for n, v in typical.items() if n != name)
        if typical[name] - max(rivals, default=-1.0) < MIN_MARGIN:
            ambiguous = True
            continue
        claims.append((typical[name], name, track))
    cast, kept = {}, []
    for _, name, track in sorted(claims, key=lambda claim: -claim[0]):
        # Two followed faces that ever land on one detection are one face: only the stronger counts.
        if any(a is b for other in kept for a, b in zip(track, other)):
            continue
        kept.append(track)
        cast.setdefault(name, track)
    cast = {name: track for name, track in cast.items() if max(f.sims[name] for f in track) >= MIN_SIM}
    if cast:
        return cast, "swapped"
    return cast, "no face tells its characters apart" if ambiguous else "never reaches the similarity line"


def _figures(name, track, seen):
    """The sheet similarity reported for a character: of their face, else of the best on each frame."""
    sims = [f.sims[name] for f in track] if track else [max(f.sims[name] for f in faces) for faces in seen if faces]
    return {"median_sim": round(float(np.median(sims)), 3) if sims else None,
            "max_sim": round(max(sims), 3) if sims else None}


def swap_shot(frames, engine, identities):
    """The shot's frames, what was decided, and who got which face.

    ``identities`` is ``{character: sheet embedding}`` for the people the shot names. Each
    character's face is swapped on every frame of the shot or on none.
    """
    seen = []
    for frame in frames:
        faces = []
        for f in engine.detect(frame):
            if f.box[3] - f.box[1] >= MIN_FACE_H:
                emb = engine.embed(frame, f)
                sims = {name: float(emb @ identity) for name, identity in identities.items()}
                faces.append(Seen(tuple(f.box), f.landmarks, sims))
        seen.append(faces)
    cast, reason = decide_shot(seen)
    out = list(frames)
    for name, track in cast.items():
        for i, face in enumerate(track):   # in place, so a second face costs no second copy of the shot
            out[i] = engine.swap_aligned(out[i], face.landmarks, identities[name])[0]
    decided = {"frames": len(frames), "swapped": len(frames) if cast else 0, "reason": reason}
    people = {name: _figures(name, cast.get(name), seen) for name in identities}
    if len(people) == 1:
        decided.update(*people.values())   # a one-person entry is flat, as it was before 0039
    else:
        decided["people"] = {name: {"swapped": name in cast, **figures} for name, figures in people.items()}
    return out, decided, cast


def _read(video):
    cap = cv2.VideoCapture(video)
    while True:
        ok, frame = cap.read()
        if not ok:
            return
        yield frame


def frame_diffs(video):
    """Mean change from each frame to the next, on a small grey copy."""
    diffs, last = [], None
    for frame in _read(video):
        small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (160, 88),
                           interpolation=cv2.INTER_AREA).astype(np.float32)
        diffs.append(0.0 if last is None else float(np.abs(small - last).mean()))
        last = small
    return diffs


def shot_spans(video, run, start, limit):
    """``{shot index: (first frame, end frame)}`` for the window as the video really cuts."""
    shots = {s["index"]: s for s in json.load(open(os.path.join(run, "shots.json")))["shots"]}
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    diffs = frame_diffs(video)
    indices = range(start, start + limit)
    expected = [round((shots[i]["start_s"] - shots[start]["start_s"]) * fps) for i in indices[1:]]
    edges = [0, *find_cuts(diffs, expected), len(diffs)]
    return {i: (edges[k], edges[k + 1]) for k, i in enumerate(indices)}


def person_shots(run, start, limit):
    """``{shot index: [character names]}`` for the window's shots naming one to MAX_PEOPLE people."""
    chars = json.load(open(os.path.join(run, "characters.json")))["characters"]
    people = {c["name"] for c in chars if not c.get("keep_name")}
    shot_map: dict = {}
    for c in chars:
        for s in c.get("shots", []):
            shot_map.setdefault(s, []).append(c["name"])
    named = {i: [n for n in shot_map.get(i, []) if n in people] for i in range(start, start + limit)}
    return {i: names for i, names in named.items() if 1 <= len(names) <= MAX_PEOPLE}


def _sheet_identity(engine, run, name):
    sheet = cv2.imread(os.path.join(run, "characters", f"{name}_sheet.png"))
    faces = engine.detect(sheet) if sheet is not None else []
    if not faces:
        return None
    return engine.embed(sheet, max(faces, key=lambda f: (f.box[2] - f.box[0]) * (f.box[3] - f.box[1])))


def main():
    video, run, start, limit, models, out = sys.argv[1:7]
    start, limit = int(start), int(limit)
    t0 = time.time()
    engine = fid.load_swap_engine(models)
    spans = shot_spans(video, run, start, limit)
    named = person_shots(run, start, limit)
    sheets = {n: _sheet_identity(engine, run, n) for names in named.values() for n in names}
    # A named character without a usable sheet cannot be matched, so is not a candidate.
    casts = {i: {n: sheets[n] for n in names if sheets[n] is not None} for i, names in named.items()}
    wanted = {spans[i][0]: i for i, identities in casts.items() if identities}

    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    silent = out + ".video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                            "-r", f"{fps}", "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", silent],
                           stdin=subprocess.PIPE)
    report, boxes = {}, {}
    shot, held = None, []   # a shot naming people is held back until all of it has been seen
    for n, frame in enumerate(_read(video)):
        if n in wanted:
            shot = wanted[n]
        if shot is None:
            enc.stdin.write(frame.tobytes())
            continue
        held.append(frame)
        if n + 1 == spans[shot][1]:
            done, decided, cast = swap_shot(held, engine, casts[shot])
            for f in done:
                enc.stdin.write(f.tobytes())
            names = list(casts[shot])
            who = {"character": names[0]} if len(names) == 1 else {"characters": names}
            report[shot] = {**who, "first_frame": spans[shot][0], **decided}
            if cast:
                boxes[shot] = {name: [[round(float(v), 1) for v in f.box] for f in track]
                               for name, track in cast.items()}
            shot, held = None, []
    enc.stdin.close()
    if enc.wait() or held:
        raise SystemExit(f"encode failed, or the video ended inside shot {shot}")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-i", video, "-map", "0:v", "-map", "1:a?",
                    "-c:v", "copy", "-c:a", "copy", out], check=True)
    os.remove(silent)
    with open(out + ".json", "w") as f:
        json.dump({"seconds": round(time.time() - t0, 1), "spans": spans, "shots": report, "faces": boxes}, f,
                  indent=1)
    for index, r in report.items():
        for name, p in r.get("people", {r.get("character"): {**r, "swapped": r["swapped"] > 0}}).items():
            why = "left alone" if r["swapped"] and not p["swapped"] else r["reason"]
            print(f"{index} {name:<22} frames {r['frames']:>4}  swapped {r['frames'] if p['swapped'] else 0:>4}  "
                  f"sim med {p['median_sim']} max {p['max_sim']}  {why}")
    print(f"{sum(r['swapped'] > 0 for r in report.values())} of {len(report)} person shots swapped "
          f"({limit} in the window) in {time.time() - t0:.0f} s -> {out}")


if __name__ == "__main__":
    main()
