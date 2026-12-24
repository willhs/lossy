"""HyperSwap face-swap post-pass on a stitched film, decided once per shot. Free, Mac CPU.

Research 0034's trial decided per frame (swap if this frame's best face is MIN_SIM like the
sheet), so a face hovering near the line switched between two people several times a second
(research 0035). Here a shot is swapped on every frame or on none.

Uses screenquote's engine (SCRFD detect, ArcFace identity, HyperSwap 1b, BiSeNet mask), so run
it with screenquote's venv; lossy takes no onnxruntime dependency and nothing is written into
that checkout:

    PYTHONDONTWRITEBYTECODE=1 LOSSY_FACE_SWAP_ENGINE=<screenquote>/screenquote_web/face_swap_engine.py \
        <screenquote>/.venv/bin/python tools/face_swap.py \
        VIDEO RUN_DIR START LIMIT MODELS_DIR OUT.mp4 [--jobs N] [--leave SHOT,SHOT]

Shots whose shot map names one to three people (non-design characters) are considered. Each face
followed through the whole shot belongs to the named character whose reference sheet
(RUN_DIR/characters/NAME_sheet.png) it is most like; a character gets at most one face and it is
swapped on every frame or on none (research 0039). Writes OUT.mp4 (audio copied) and
OUT.mp4.json (per shot: frame range, whether it was swapped and why; under "faces", each swapped
face's box on every frame). Weights are facefusion's research / non-commercial ones (screenquote
ADR 0012).

A film is rendered in parts of about a minute, each a run of whole shots, kept in OUT.mp4.parts/.
Run the same command again after a stop and only the missing parts are rendered. A part is also
re-rendered when the people its shots name change, so ``--leave 1321`` (leave that shot
unswapped, to undo a wrong swap) costs one part. ``--jobs`` renders parts in that many
processes. Delete OUT.mp4.parts/ once the film is checked.
"""
import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import faces as fid  # noqa: E402
import manifest  # noqa: E402

MIN_SIM = 0.10      # ArcFace cosine to the sheet a face must reach in some frame: strangers and helmets sit below
MIN_MARGIN = 0.05   # a face's median cosine to its character must beat every other named character's by this much
MIN_FACE_H = 40     # px; smaller faces are not followed
MIN_OVERLAP = 0.3   # box IoU between consecutive frames that makes it the same face
CUT_SEARCH = 5      # frames either side of a shot's start time; stitched cuts land within 3
MAX_PEOPLE = 3      # shots naming more people than this are left alone
PART_FRAMES = 1500  # a part closes at the first shot edge past this: what a stop can lose, per job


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
    character's face is swapped on every frame of the shot or on none. ``frames`` is changed in
    place and returned: a 66 s shot is 4.5 GB, too much to hold twice.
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
    for name, track in cast.items():
        for i, face in enumerate(track):
            frames[i] = engine.swap_aligned(frames[i], face.landmarks, identities[name])[0]
    decided = {"frames": len(frames), "swapped": len(frames) if cast else 0, "reason": reason}
    people = {name: _figures(name, cast.get(name), seen) for name in identities}
    if len(people) == 1:
        decided.update(*people.values())   # a one-person entry is flat, as it was before 0039
    else:
        decided["people"] = {name: {"swapped": name in cast, **figures} for name, figures in people.items()}
    return frames, decided, cast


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
    seconds = shots[indices[-1]]["end_s"] - shots[start]["start_s"]
    if abs(len(diffs) / fps - seconds) > 1.0:
        raise SystemExit(f"{video} is {len(diffs) / fps:.2f} s, shots {start}-{indices[-1]} of {run} are "
                         f"{seconds:.2f} s: not the same window")
    expected = [round((shots[i]["start_s"] - shots[start]["start_s"]) * fps) for i in indices[1:]]
    edges = [0, *find_cuts(diffs, expected), len(diffs)]
    return {i: (edges[k], edges[k + 1]) for k, i in enumerate(indices)}


def person_shots(run, start, limit):
    """``{shot index: [character names]}`` for the window's shots naming one to MAX_PEOPLE people."""
    chars = json.load(open(os.path.join(run, "characters.json")))["characters"]
    people = {c["name"] for c in chars if not manifest.is_design(c)}
    shot_map: dict = {}
    for c in chars:
        for s in c.get("shots", []):
            shot_map.setdefault(s, []).append(c["name"])
    named = {i: [n for n in shot_map.get(i, []) if n in people] for i in range(start, start + limit)}
    return {i: names for i, names in named.items() if 1 <= len(names) <= MAX_PEOPLE}


def _sheet_path(run, name):
    return os.path.join(run, "characters", f"{name}_sheet.png")


def _sheet_identity(engine, run, name):
    sheet = cv2.imread(_sheet_path(run, name))
    faces = engine.detect(sheet) if sheet is not None else []
    if not faces:
        return None
    return engine.embed(sheet, max(faces, key=lambda f: (f.box[2] - f.box[0]) * (f.box[3] - f.box[1])))


def shot_casts(run, start, limit, leave=()):
    """``{shot index: [names]}`` to try to swap: the shot map's people who have a sheet."""
    named = person_shots(run, start, limit)
    casts = {i: [n for n in names if os.path.isfile(_sheet_path(run, n))]
             for i, names in named.items() if i not in leave}
    return {i: names for i, names in casts.items() if names}


def plan_parts(spans):
    """The film as parts: runs of whole shots, ``{"shots", "first", "end"}``, covering every frame."""
    parts, shots, first = [], [], 0
    for shot, (_, end) in spans.items():
        shots.append(shot)
        if end - first >= PART_FRAMES:
            parts.append({"shots": shots, "first": first, "end": end})
            shots, first = [], end
    if shots:
        parts.append({"shots": shots, "first": first, "end": list(spans.values())[-1][1]})
    return parts


def _digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _inputs_key(video, run, start, limit, models):
    """What every part depends on. Who each shot names is not here: it is checked part by part."""
    stat = os.stat(video)
    sheets = os.path.join(run, "characters")
    return {"video": [os.path.abspath(video), stat.st_size, stat.st_mtime_ns], "window": [start, limit],
            "shots": _digest(os.path.join(run, "shots.json")),
            "sheets": {f: _digest(os.path.join(sheets, f)) for f in sorted(os.listdir(sheets))
                       if f.endswith("_sheet.png")},
            "models": {f: _digest(os.path.join(models, f)) for f in sorted(os.listdir(models))
                       if f.endswith(".onnx")},
            "engine": _digest(os.environ[fid.SWAP_ENGINE_ENV]),
            "implementation": _digest(__file__),
            "settings": [MIN_SIM, MIN_MARGIN, MIN_FACE_H, MIN_OVERLAP, CUT_SEARCH]}


def _write_json(path, data):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def load_plan(work, video, run, start, limit, models):
    """The film's shot spans and parts: found once, then read back by every later run and job."""
    key = _inputs_key(video, run, start, limit, models)
    path = os.path.join(work, "plan.json")
    if os.path.exists(path):
        with open(path) as f:
            plan = json.load(f)
        if plan["key"] != key:
            changed = ", ".join(k for k in key if plan["key"].get(k) != key[k])
            raise SystemExit(f"{work} was rendered from other inputs ({changed} changed): delete it to start again")
        plan["spans"] = {int(i): tuple(span) for i, span in plan["spans"].items()}
        return plan
    spans = shot_spans(video, run, start, limit)
    cap = cv2.VideoCapture(video)
    plan = {"key": key, "fps": cap.get(cv2.CAP_PROP_FPS),
            "size": [int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))],
            "spans": spans, "parts": plan_parts(spans)}
    os.makedirs(work, exist_ok=True)
    _write_json(path, plan)
    return plan


def _part_files(work, k):
    return os.path.join(work, f"{k:04d}.mp4"), os.path.join(work, f"{k:04d}.json")


def _done(work, k, part, casts):
    """The part's report, if it was rendered to the end with the casts wanted now."""
    video, report = _part_files(work, k)
    if not (os.path.isfile(video) and os.path.isfile(report)):
        return None
    try:
        with open(report) as f:
            done = json.load(f)
    except (ValueError, OSError):
        return None
    expected = {str(i): casts[i] for i in part["shots"] if i in casts}
    return done if done.get("casts") == expected and done.get("sha256") == _digest(video) else None


def _render_part(work, k, plan, cap, casts, engine, sheets):
    """One part's frames from ``cap`` (already at its first frame), swapped, to its own files."""
    part, spans = plan["parts"][k], plan["spans"]
    t0 = time.time()
    w, h = plan["size"]
    out, report_path = _part_files(work, k)
    tmp = f"{out}.{os.getpid()}.tmp.mp4"
    if os.path.exists(report_path):
        os.remove(report_path)   # the old report must not vouch for the new video
    wanted = {spans[i][0]: i for i in part["shots"] if i in casts and spans[i][1] > spans[i][0]}
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                            "-r", f"{plan['fps']}", "-i", "-", "-c:v", "libx264", "-crf", "16",
                            "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    report, boxes = {}, {}
    shot, held = None, []   # a shot naming people is held back until all of it has been seen
    for n in range(part["first"], part["end"]):
        ok, frame = cap.read()
        if not ok:
            raise SystemExit(f"the video ended at frame {n}, inside part {k}")
        if n in wanted:
            shot = wanted[n]
        if shot is None:
            enc.stdin.write(frame.tobytes())
            continue
        held.append(frame)
        if n + 1 == spans[shot][1]:
            identities = {name: sheets[name] for name in casts[shot] if sheets[name] is not None}
            cast = {}
            if identities:
                _, decided, cast = swap_shot(held, engine, identities)
                names = list(identities)
                who = {"character": names[0]} if len(names) == 1 else {"characters": names}
                report[shot] = {**who, "first_frame": spans[shot][0], **decided}
            for f in held:
                enc.stdin.write(f.tobytes())
            if cast:
                boxes[shot] = {name: [[round(float(v), 1) for v in f.box] for f in track]
                               for name, track in cast.items()}
            shot, held = None, []
    enc.stdin.close()
    if enc.wait():
        raise SystemExit(f"encode of part {k} failed")
    os.replace(tmp, out)
    _write_json(report_path, {"sha256": _digest(out),
                              "casts": {str(i): casts[i] for i in part["shots"] if i in casts},
                              "seconds": round(time.time() - t0, 1), "shots": report, "faces": boxes})


def render_parts(work, video, run, plan, casts, models, todo):
    """Render the parts in ``todo`` (ascending), reading the video forwards once."""
    engine = fid.load_swap_engine(models)
    sheets = {n: _sheet_identity(engine, run, n) for n in sorted({n for names in casts.values() for n in names})}
    for name, identity in sheets.items():
        if identity is None:
            print(f"warning: no face found on {_sheet_path(run, name)}; {name} is not swapped", flush=True)
    cap, at = cv2.VideoCapture(video), 0
    for k in todo:
        part = plan["parts"][k]
        while at < part["first"]:
            cap.grab()
            at += 1
        t0 = time.time()
        _render_part(work, k, plan, cap, casts, engine, sheets)
        at = part["end"]
        print(f"part {k + 1}/{len(plan['parts'])}: frames {part['first']}-{part['end'] - 1} "
              f"in {time.time() - t0:.0f} s", flush=True)


def _packets(video):
    """How many video frames a file holds."""
    got = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", video],
                         capture_output=True, text=True, check=True)
    return int(got.stdout.strip().strip(","))


def assemble(work, video, out, plan, casts):
    """The parts joined, with the input's audio copied, and the report beside it."""
    done = [_done(work, k, part, casts) for k, part in enumerate(plan["parts"])]
    if None in done:
        raise SystemExit(f"{done.count(None)} parts are not rendered; run the same command again")
    listing = os.path.join(work, "parts.txt")
    with manifest.writing(listing) as part, open(part, "w") as f:
        f.writelines(f"file '{os.path.abspath(_part_files(work, k)[0])}'\n" for k in range(len(done)))
    tmp = out + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-i", video,
                    "-map", "0:v", "-map", "1:a?", "-c:v", "copy", "-c:a", "copy", tmp], check=True)
    total = list(plan["spans"].values())[-1][1]
    frames = _packets(tmp)
    if frames != total:
        raise SystemExit(f"{tmp} holds {frames} frames, {video} holds {total}: not keeping it")
    report = {"seconds": round(sum(d["seconds"] for d in done), 1), "frames": frames, "spans": plan["spans"],
              "shots": {i: r for d in done for i, r in d["shots"].items()},
              "faces": {i: r for d in done for i, r in d["faces"].items()}}
    _write_json(out + ".json", report)
    os.replace(tmp, out)
    return report


def _print_report(report, limit, out):
    for index, r in report["shots"].items():
        for name, p in r.get("people", {r.get("character"): {**r, "swapped": r["swapped"] > 0}}).items():
            why = "left alone" if r["swapped"] and not p["swapped"] else r["reason"]
            print(f"{index} {name:<22} frames {r['frames']:>4}  swapped {r['frames'] if p['swapped'] else 0:>4}  "
                  f"sim med {p['median_sim']} max {p['max_sim']}  {why}")
    print(f"{sum(r['swapped'] > 0 for r in report['shots'].values())} of {len(report['shots'])} person shots swapped "
          f"({limit} in the window), {report['frames']} frames -> {out}")


def _run_jobs(argv, jobs):
    """``jobs`` copies of this command, each rendering every ``jobs``-th missing part."""
    workers = [subprocess.Popen([sys.executable, os.path.abspath(__file__), *argv, "--worker", str(k)])
               for k in range(jobs)]
    try:
        failed = [w.wait() for w in workers]
    finally:
        for w in workers:
            if w.poll() is None:
                w.terminate()
    if any(failed):
        raise SystemExit(f"a job failed (exit codes {failed}); finished parts are kept, run the command again")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("video", "run", "start", "limit", "models", "out"):
        ap.add_argument(name, type=int if name in ("start", "limit") else str)
    ap.add_argument("--jobs", type=int, default=1, help="processes to render with (about 4 cores each)")
    ap.add_argument("--leave", default="", help="shot indexes to leave unswapped, comma-separated")
    ap.add_argument("--worker", type=int, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.jobs < 1:
        ap.error("--jobs must be at least 1")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))   # so a stop also stops the jobs
    t0 = time.time()
    work = a.out + ".parts"
    casts = shot_casts(a.run, a.start, a.limit, {int(i) for i in a.leave.split(",") if i})
    if not casts and person_shots(a.run, a.start, a.limit) and not a.leave:
        raise SystemExit(f"no NAME_sheet.png in {a.run}/characters for anyone these shots name")
    plan = load_plan(work, a.video, a.run, a.start, a.limit, a.models)
    todo = [k for k, part in enumerate(plan["parts"]) if _done(work, k, part, casts) is None]
    if a.worker is not None:
        # Every job sees the same plan; a part another job has already finished drops out of
        # ``todo``, so the share is by part number, not by position in the list.
        render_parts(work, a.video, a.run, plan, casts, a.models, [k for k in todo if k % a.jobs == a.worker])
        return
    missing = sorted({n for names in person_shots(a.run, a.start, a.limit).values() for n in names
                      if not os.path.isfile(_sheet_path(a.run, n))})
    if missing:
        print(f"no sheet, so not swapped: {', '.join(missing)}")
    print(f"{len(plan['parts'])} parts, {len(plan['parts']) - len(todo)} already rendered, "
          f"{len(todo)} to render with {a.jobs} job(s)", flush=True)
    if todo and a.jobs > 1:
        _run_jobs(argv, a.jobs)
    elif todo:
        render_parts(work, a.video, a.run, plan, casts, a.models, todo)
    report = assemble(work, a.video, a.out, plan, casts)
    _print_report(report, a.limit, a.out)
    print(f"this run took {time.time() - t0:.0f} s; parts kept in {work}")


if __name__ == "__main__":
    main()
