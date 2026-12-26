"""0067 section 4: does a tiny picture sent with each shot make a rebuilt still look like the film?

60 shots, each drawn three ways by FLUX.2 klein with the same seed and character sheets:
A = sw4_v11's words as they are today, B = short words plus a ~340-byte picture, C = B with a
~5 KB picture. Nothing about any shot is written by hand (ADR 0011). README: the rules, the
pass table and the paid command. Every file goes to --out, never into the repo.

    S=docs/research/0067-where-is-the-step-change/stills.py
    uv run --extra fidelity python $S --dry-run     # everything, with fake stills ($0)
    uv run python $S prepare                        # $0: frames, pictures, prompts
    ... capped_run ... python $S draw --out OUT     # PAID, README
    uv run --extra fidelity python $S score         # $0
    uv run python $S pick                           # $0: the blind picker page
    uv run --extra fidelity python $S verdict       # $0
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import cv2
import numpy as np

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path[:0] = [REPO, os.path.join(REPO, "tools")]

import config  # noqa: E402
import manifest  # noqa: E402
from keyframes import (DiskCache, KeyframeError, PodKleinGenerator, ShotRoute, cache_key,  # noqa: E402
                       keyframe_prompt, make_sheets, plan_route)
from prompt_format import strip_frame_shape  # noqa: E402

ARMS = ("A", "B", "C")
PAIRS = (("A", "B"), ("A", "C"))
EVERY = 34                      # every 34th shot of 2,070: 60 shots
SIZE = (1280, 544)              # the film's own 2.35:1, sides divisible by 16; the same in all arms
STRIP = (256, 108, 50)          # 0067's "340 byte" setting: width, height, AV1 crf, all shots in one stream
STRIP_BYTES_PER_SHOT = (250, 450)
BIG_PICTURE_BYTES = 5120        # arm C's picture, one still AV1 per shot at the source's size
CLEAN_SKIP, CLEAN_WINDOW = 2, 24   # frames after the cut: skipped, then searched
BLACK_LUMA, SHARP_SHARE = 16.0, 0.8
CANDIDATES = 10                 # the shot and its 9 nearest neighbours (0033, 0067)

# Cost: 0067's arithmetic. Seconds an image (0030), start-up, and the A6000/A40 secure rates.
IMAGE_S, SETUP_S, RATE = (7.3, 10.0), 900, (0.59, 0.69)
STOP_USD = 0.75                 # the task's line: above this, stop and say so
CAP_STOP_USD = 0.70             # where the README's capped_run line stops: $1.00 cap less its reserve
WILL_MINUTES = 10

FRAMING = "A single film frame, not a grid."
PICTURE_PROMPT = (
    f"{FRAMING} Image 1 is a small, soft copy of this exact frame. Keep its composition: the same "
    "camera distance and angle, every person and thing in the same place at the same size, and the "
    "same light and colours. Draw it again as a sharp, detailed, photographic film frame, with no "
    "blur and no compression marks. What is in it: ")


# ------------------------------------------------------------------- the rules

def test_shots(n_shots: int) -> list[int]:
    """Every 34th shot: the 34th, the 68th, ... (0-based indices)."""
    return list(range(EVERY - 1, n_shots, EVERY))


def neighbours(shot: int, n_shots: int) -> list[int]:
    """The 9 shots nearest in time, the earlier one first on a tie (tools/fidelity.py)."""
    return sorted((j for j in range(n_shots) if j != shot), key=lambda j: (abs(j - shot), j))[:CANDIDATES - 1]


def clean_window(first: int, end: int) -> range:
    """The frames searched for a shot's first clean frame; ``end`` is one past its last."""
    start = min(first + CLEAN_SKIP, end - 1)
    return range(start, min(start + CLEAN_WINDOW, end))


def pick_clean(frames: list[np.ndarray]) -> int:
    """Which frame of the window is the first clean one: not black, and about as sharp as
    the window usually is (a blend or a smear is softer). A window that is all black (space)
    is judged on sharpness alone."""
    greys = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in frames]
    lit = [i for i, g in enumerate(greys) if g.mean() >= BLACK_LUMA] or list(range(len(frames)))
    sharp = {i: float(cv2.Laplacian(greys[i], cv2.CV_64F).var()) for i in lit}
    floor = SHARP_SHARE * float(np.median(list(sharp.values())))
    return next(i for i in lit if sharp[i] >= floor)


def truth_frame(first: int, end: int, clean: int) -> int:
    """The DIFFERENT frame a still is scored against: the shot's midpoint, else its last frame."""
    mid = (first + end) // 2
    return mid if mid > clean else end - 1


def short_words(description: dict) -> str:
    """Arm B and C's words for one shot: who (``subjects``) and what happens (``action``),
    exactly as the encode wrote them. No camera, light, colour, mood, setting or sound."""
    who = description.get("subjects") or ""
    if isinstance(who, list):
        who = ", ".join(who)
    parts = [p.strip().rstrip(".") for p in (str(who), description.get("action") or "") if p.strip()]
    return " ".join(p + "." for p in parts)


def compose(shot: dict, arm: str, sheets) -> tuple[str, list[str]]:
    """(prompt, names of the sheets the editor sees) for one shot and arm. ``sheets`` holds the
    names a sheet could be made for; a shot's three arms always see the same ones."""
    names = [n for n in shot["people"] if n in sheets]
    if arm == "A":
        if names:
            return keyframe_prompt(shot["today"], len(names), shot["today_others"]), names
        return f"{FRAMING} {shot['today']}", names
    prompt = PICTURE_PROMPT + shot["short"]
    if len(names) == 1:
        prompt += " Image 2 is a reference sheet of one person in the frame: that person has its face and hair."
    elif names:
        prompt += (" Images 2 and 3 are reference sheets of two people in the frame: each keeps their own "
                   "face and hair, and the two stay distinct.")
    if names:
        prompt += (" From a sheet take ONLY the face, hair, skin, age and build, never its clothing, "
                   "background or layout.")
        if shot["short_others"]:
            prompt += (" Also in the frame, with no reference sheet, drawn only from these descriptions: "
                       + " ".join(shot["short_others"]))
    return prompt, names


def estimate(n_people: int) -> dict:
    """Expected pod time and spend for the 180 stills and their sheets (1 to 3 draws each)."""
    stills = 60 * len(ARMS)
    images = (stills + n_people, stills + 3 * n_people)
    seconds = [images[i] * IMAGE_S[i] + SETUP_S for i in (0, 1)]
    return {"images": images, "minutes": [round(s / 60) for s in seconds],
            "usd": [round(seconds[i] * RATE[i] / 3600, 2) for i in (0, 1)]}


def cost_line(n_people: int) -> str:
    e = estimate(n_people)
    return (f"Expected: {e['images'][0]}-{e['images'][1]} images, {e['minutes'][0]}-{e['minutes'][1]} pod "
            f"minutes, ${e['usd'][0]:.2f}-{e['usd'][1]:.2f} on RunPod (hard cap $1.00, stops at ${CAP_STOP_USD:.2f} "
            f"spent), then about {WILL_MINUTES} minutes of Will's time.")


# --------------------------------------------------------------------- prepare

def write_png(path: str, img: np.ndarray) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with manifest.writing(path) as part:
        if not cv2.imwrite(part, img):
            raise OSError(f"could not write {path}")


def read_image(path: str) -> np.ndarray:
    img = cv2.imread(path)
    if img is None:
        raise FileNotFoundError(f"no image at {path}")
    return img


def png_path(out: str, kind: str, shot: int) -> str:
    return os.path.join(out, kind, f"{shot:04d}.png")


def extract_frames(source: str, shots: list[dict], wanted_truth: set[int], out: str,
                   keep_clean: set[int]) -> list[np.ndarray]:
    """One pass over the film: every shot's first clean frame (returned at the strip's size),
    the full frame of the test shots, and the truth frames of the test shots and their
    neighbours."""
    cap = cv2.VideoCapture(source)
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or not fps:
        raise SystemExit(f"cannot read the source film at {source}")
    at = 0          # index of the frame the next grab() returns
    small = []

    def frames_at(wanted: list[int]) -> dict[int, np.ndarray]:
        nonlocal at
        got = {}
        for i in sorted(set(wanted)):
            while at <= i:
                if not cap.grab():
                    return got
                at += 1
            got[i] = cap.retrieve()[1]
        return got

    for n, shot in enumerate(shots):
        first = round(shot["start_s"] * fps)
        end = max(first + 1, round(shot["end_s"] * fps))
        window = list(clean_window(first, end))
        wanted = window + ([(first + end) // 2, end - 1] if shot["index"] in wanted_truth else [])
        got = frames_at(wanted)
        seen = [got[i] for i in window if i in got]
        if not seen:
            raise SystemExit(f"the film ends before shot {shot['index']}: is this the encoded source?")
        k = pick_clean(seen)
        clean = seen[k]
        small.append(cv2.resize(clean, STRIP[:2], interpolation=cv2.INTER_AREA))
        if shot["index"] in keep_clean:
            write_png(png_path(out, "clean", shot["index"]), clean)
        if shot["index"] in wanted_truth:
            t = truth_frame(first, end, window[k])
            write_png(png_path(out, "truth", shot["index"]), got[t if t in got else max(got)])
        if n % 200 == 0:
            print(f"  frames: shot {n}/{len(shots)}", flush=True)
    cap.release()
    return small


def av1(frames: list[np.ndarray], crf: int, path: str, extra: list[str]) -> int:
    """Pack frames into one AV1 stream at ``path``; returns its size in bytes."""
    h, w = frames[0].shape[:2]
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", "24",
           "-i", "-", "-c:v", "libaom-av1", "-crf", str(crf), "-b:v", "0", "-threads", "2", *extra,
           "-pix_fmt", "yuv420p10le"]
    with manifest.writing(path) as part:
        subprocess.run([*cmd, part], input=b"".join(f.tobytes() for f in frames), check=True)
    return os.path.getsize(path)


def decode_av1(path: str, w: int, h: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "2", "-i", path, "-f", "rawvideo",
                          "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def big_picture(frame: np.ndarray, path: str) -> int:
    """The sharpest still AV1 of ``frame`` that fits in BIG_PICTURE_BYTES, written to ``path``."""
    low, high, best = 0, 63, 63
    while low <= high:
        crf = (low + high) // 2
        if av1([frame], crf, path, ["-cpu-used", "8", "-still-picture", "1"]) <= BIG_PICTURE_BYTES:
            best, high = crf, crf - 1
        else:
            low = crf + 1
    return av1([frame], best, path, ["-cpu-used", "8", "-still-picture", "1"])


def shot_words(run: str, shots: list[dict]) -> tuple[dict[int, dict], dict]:
    """Each test shot's cast and words, built by the decoder's own code (nothing written to ``run``)."""
    import decode
    from strategies_video import RunPodLtx25KeyframeStrategy as Keyframes

    args = SimpleNamespace(output_dir=run, start_index=None, limit=None, style_prefix=None,
                           costume_file=os.path.join(run, "costumes.json"), ltx_one_stage=False,
                           describe_left_out=False)
    _, characters, style = decode._dry_run_inputs(args)
    today = decode._dry_run_probe(args, Keyframes, characters, style)
    short = decode._dry_run_probe(args, Keyframes, characters, None)   # no style line (0067 section 2)
    by_name = today._characters_by_name
    out, people_used = {}, set()
    for entry in shots:
        i = entry["index"]
        route = plan_route(i, today._character_shot_map.get(i, []), by_name, today._cap_to_most_prominent, True)
        n_parts = len(today._target_durations(entry["duration_s"]))
        words: dict = {"today": today._part_prompt(today.format_prompt(entry), entry, 0, n_parts),
                       "short": short._prepend_identity(entry, short_words(entry["description"]))}
        for kind in ("today", "short"):
            others = []
            for name in route.designs if route.keyframe else ():
                label = by_name[name].get("display_name") or name
                desc = (by_name[name].get("description") or "").strip()
                others.append(f"{label}: {desc}" if desc and desc not in words[kind]
                              else f"{label}, as described in the scene.")
            words[f"{kind}_others"] = [strip_frame_shape(o) for o in others]
        shot = {"shot": i, "people": list(route.characters), **words}
        if route.keyframe:   # arm A must be the run's own editor prompt, word for word
            own = today._editor_prompt(entry, ShotRoute(i, route.characters, None, route.designs))
            if compose(shot, "A", set(route.characters))[0] != own:
                raise SystemExit(f"shot {i}: arm A is no longer the run's editor prompt; fix compose()")
        out[i] = shot
        people_used |= set(route.characters)
    cast = {n: {"description": by_name[n]["description"], "shots": len(by_name[n].get("shots", []))}
            for n in people_used}
    return out, cast


def load_plan(out: str, dry_run: bool | None = None) -> dict:
    try:
        with open(os.path.join(out, "plan.json")) as f:
            plan = json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"no plan in {out}: run `prepare` first")
    if dry_run is not None and plan["dry_run"] != dry_run:
        kind = "a dry run's (fake stills)" if plan["dry_run"] else "the real test's"
        raise SystemExit(f"{out} is {kind} folder; use another --out")
    return plan


def prepare(out: str, run: str, source: str | None, dry_run: bool) -> dict:
    """Everything that costs nothing, rebuilt from the run and the film each time."""
    if os.path.exists(os.path.join(out, "plan.json")):
        load_plan(out, dry_run)
    os.makedirs(out, exist_ok=True)
    os.nice(10)          # someone is using this machine
    cv2.setNumThreads(2)
    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "threads;2")
    if not source:
        with open(os.path.join(run, "manifest.json")) as f:
            source = str(json.load(f)["source"]["path"])
    shots, _ = manifest.load_shots(run)
    if [s["index"] for s in shots] != list(range(len(shots))):
        raise SystemExit("shots are not numbered 0..n-1")
    chosen = test_shots(len(shots))
    near = {i: neighbours(i, len(shots)) for i in chosen}
    wanted = set(chosen).union(*near.values())
    print(f"{len(shots)} shots, {len(chosen)} to test; reading {source} (a few minutes)", flush=True)
    small = extract_frames(source, shots, wanted, out, set(chosen))

    w, h, crf = STRIP
    strip = os.path.join(out, "strip.ivf")
    size = av1(small, crf, strip, ["-cpu-used", "6", "-row-mt", "1", "-g", "9999", "-lag-in-frames", "35"])
    per_shot = size / len(shots)
    if not STRIP_BYTES_PER_SHOT[0] <= per_shot <= STRIP_BYTES_PER_SHOT[1]:
        raise SystemExit(f"STOP: the strip is {per_shot:.0f} bytes a shot, not the ~340 the test is about. "
                         "Say so in the README; do not change the pass rules.")
    decoded = decode_av1(strip, w, h)
    if len(decoded) != len(shots):
        raise SystemExit(f"the strip decodes to {len(decoded)} frames, not {len(shots)}")

    big = []
    os.makedirs(os.path.join(out, "av1"), exist_ok=True)
    for i in chosen:
        path = os.path.join(out, "av1", f"{i:04d}.ivf")
        clean = read_image(png_path(out, "clean", i))
        big.append(big_picture(clean, path))
        for arm, picture in (("B", decoded[i]), ("C", decode_av1(path, clean.shape[1], clean.shape[0])[0])):
            write_png(png_path(out, f"picture_{arm}", i), cv2.resize(picture, SIZE, interpolation=cv2.INTER_CUBIC))

    words, cast = shot_words(run, [shots[i] for i in chosen])
    plan = {
        "dry_run": dry_run, "size": list(SIZE),
        "bytes_per_shot": {"B": round(per_shot), "C": round(float(np.mean(big)))},
        "cast": cast,
        "shots": [{**words[i], "neighbours": near[i]} for i in chosen],
    }
    manifest.write_json_atomic(os.path.join(out, "plan.json"), plan)
    print(f"Pictures: B {plan['bytes_per_shot']['B']} bytes a shot ({size / 1e3:.0f} KB for the film), "
          f"C {plan['bytes_per_shot']['C']} bytes a shot. {len(cast)} people need a sheet.")
    for arm in ARMS:
        lengths = [len(compose(s, arm, set(cast))[0]) for s in plan["shots"]]
        print(f"Arm {arm} prompts: median {int(np.median(lengths))} characters, max {max(lengths)}.")
    print(cost_line(len(cast)))
    if estimate(len(cast))["usd"][1] > STOP_USD:
        raise SystemExit(f"STOP: the upper estimate is over ${STOP_USD}. Say so in the README.")
    return plan


# ------------------------------------------------------------------------ draw

def still_path(out: str, arm: str, shot: int) -> str:
    return os.path.join(out, "stills", f"{arm}_{shot:04d}.png")


def draw(out: str, generator, embedder) -> tuple[int, list[str]]:
    """Every still not yet on disk, a shot's three arms together so a stopped run leaves whole
    triples. Returns (drawn now, the ones that failed). A still is kept only while its prompt,
    images, seed, size and generator are unchanged."""
    plan = load_plan(out)
    cast = plan["cast"]
    order = sorted(cast, key=lambda n: (-cast[n]["shots"], n))
    sheets = make_sheets(order, {n: cast[n]["description"] for n in order}, generator, embedder,
                         DiskCache(manifest.character_sheets_dir(out))).sheets
    cache = DiskCache(os.path.join(out, "stills"))
    size = tuple(plan["size"])
    done, drawn, missing = [], 0, []
    for shot in plan["shots"]:
        for arm in ARMS:
            i = shot["shot"]
            prompt, names = compose(shot, arm, sheets)
            refs = [sheets[n].png for n in names]
            if arm != "A":
                with open(png_path(out, f"picture_{arm}", i), "rb") as f:
                    refs.insert(0, f.read())
            stem = f"{arm}_{i:04d}"
            key = cache_key(generator.id, prompt, str(i), f"{size[0]}x{size[1]}",
                            *(hashlib.sha1(r).hexdigest() for r in refs))
            if not cache.load(stem, key):
                try:
                    png = generator.make_keyframe(prompt, refs, i, size)   # seed = the shot, all arms
                except KeyframeError as e:
                    missing.append(stem)
                    print(f"  {stem}: {e}; not drawn", flush=True)
                    continue
                cache.save(stem, key, png, shot=i, arm=arm, prompt=prompt, sheets=names)
                drawn += 1
                print(f"  {stem} drawn ({len(done) + 1}/{len(plan['shots']) * len(ARMS)})", flush=True)
            done.append(stem)
            manifest.write_json_atomic(os.path.join(out, "draw_progress.json"), {"completed": done})
    return drawn, missing


def draw_on_pod(out: str) -> int:
    """PAID. Only under tools/capped_run.py, which stops at the cap and terminates the pod."""
    import faces
    from strategies_video import RunPodLtx25KeyframeStrategy, _PodComfyRunner

    plan = load_plan(out, dry_run=False)
    if not os.environ.get(config.SUPERVISED_ENV):
        raise SystemExit("draw rents a pod: run it under tools/capped_run.py (the command is in the README)")
    if estimate(len(plan["cast"]))["usd"][1] > STOP_USD:
        raise SystemExit(f"STOP: the upper estimate is over ${STOP_USD}")
    os.environ.setdefault(faces.MODELS_ENV, os.path.expanduser("~/lossy-runs/face_models"))
    embedder = faces.FaceIdentity.from_env()
    embedder.preflight()                                  # before any money

    class KleinPod(RunPodLtx25KeyframeStrategy):
        """The keyframe strategy's pod with klein alone: no LTX weights to download or bill."""

        def __init__(self):
            super().__init__(out, keyframe_generator="pod")
            self.PINNED_MODELS = self.KLEIN_MODELS

    generator = PodKleinGenerator(_PodComfyRunner(KleinPod()), timing_log=os.path.join(out, "timing.jsonl"))
    generator.preflight()
    print(cost_line(len(plan["cast"])), flush=True)
    t0 = time.time()
    drawn, missing = draw(out, generator, embedder)
    print(f"Drew {drawn} stills in {(time.time() - t0) / 60:.0f} min; {len(missing)} missing.")
    return 1 if missing else 0


# ----------------------------------------------------------------------- score

def square(img: np.ndarray) -> np.ndarray:
    """The centre square, as tools/fidelity.py scores."""
    h, w = img.shape[:2]
    s = min(h, w)
    return img[(h - s) // 2:(h + s) // 2, (w - s) // 2:(w + s) // 2]


def hit(query: np.ndarray, shot: int, near: list[int], truth: dict[int, np.ndarray]) -> bool:
    """Is the shot's own other frame nearer the still than every neighbour's? A tie is a miss."""
    own = float(query @ truth[shot])
    return all(own > float(query @ truth[j]) for j in near)


def score(out: str, embed=None) -> dict:
    from fidelity import wilson

    if embed is None:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")      # SigLIP2 is 0033's model, already cached
        from fidelity import embed
    plan = load_plan(out)
    shots = plan["shots"]
    missing = [(a, s["shot"]) for s in shots for a in ARMS if not os.path.exists(still_path(out, a, s["shot"]))]
    if missing:
        raise SystemExit(f"{len(missing)} stills are not drawn yet (first: {missing[0]})")
    wanted = sorted({j for s in shots for j in [s["shot"], *s["neighbours"]]})
    truth = dict(zip(wanted, embed([square(read_image(png_path(out, "truth", j))) for j in wanted])))
    # The first three are the test; the rest only say what the numbers can reach.
    rows = {a: [still_path(out, a, s["shot"]) for s in shots] for a in ARMS}
    for name, kind in (("picture B as sent", "picture_B"), ("picture C as sent", "picture_C"),
                       ("a real frame (ceiling)", "clean")):
        rows[name] = [png_path(out, kind, s["shot"]) for s in shots]
    result = {}
    for name, paths in rows.items():
        queries = embed([square(read_image(p)) for p in paths])
        hits = [hit(q, s["shot"], s["neighbours"], truth) for q, s in zip(queries, shots)]
        result[name] = {"hits": sum(hits), "n": len(hits), "top1": round(sum(hits) / len(hits), 3),
                        "ci95": wilson(sum(hits), len(hits))}
        print(f"  {name:<24} {sum(hits):>2}/{len(hits)}  {result[name]['top1']:.0%}  "
              f"[{result[name]['ci95'][0]:.0%}-{result[name]['ci95'][1]:.0%}]   (chance 10%)")
    manifest.write_json_atomic(os.path.join(out, "scores.json"), result)
    return result


# ------------------------------------------------------------------------ pick

def make_pairs(shots: list[int], seed: str = "0067") -> list[dict]:
    """A-B and A-C for every shot, in random order, sides shuffled. The same every launch."""
    rng = random.Random(seed)
    pairs = []
    for i in shots:
        for arms in PAIRS:
            left, right = rng.sample(arms, 2)
            pairs.append({"shot": i, "arms": list(arms), "left": left, "right": right})
    rng.shuffle(pairs)
    return pairs


def load_picks(out: str) -> list[dict]:
    try:
        with open(os.path.join(out, "picks.json")) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


PAGE = """<!doctype html><meta charset="utf-8"><title>Which is closer?</title>
<style>
 body{font:16px system-ui,sans-serif;background:#111;color:#eee;margin:0;padding:12px;text-align:center}
 img{width:100%;display:block;border:3px solid transparent}
 #real{display:flex;gap:12px;max-width:900px;margin:0 auto 10px} #real>img{flex:1;min-width:0}
 #two{display:flex;gap:12px;max-width:1500px;margin:0 auto} #two>div{flex:1}
 button{font:inherit;padding:8px 18px;margin:6px;border-radius:6px;border:1px solid #666;background:#222;color:#eee}
 button.on{background:#a33;border-color:#f66}
</style>
<p><b>Top: the real shot (its start and its middle). Which rebuild looks more like it?</b> Keys: &larr; / &rarr; to choose.
If a rebuild has a <b>wrong or merged person</b>, mark it first: Q (left) or P (right). Backspace: undo.</p>
<div id="count"></div>
<div id="task">
 <div id="real"><img id="start" alt="the real shot, start"><img id="middle" alt="the real shot, middle"></div>
 <div id="two">
  <div><img id="left" alt="left"><button id="fl">Q: wrong or merged person</button><button id="pl">&larr; Left</button></div>
  <div><img id="right" alt="right"><button id="fr">P: wrong or merged person</button><button id="pr">Right &rarr;</button></div>
 </div>
</div>
<button id="undo">Undo last</button>
<script>
let pair = null, flags = {left: false, right: false}, busy = false;
const $ = id => document.getElementById(id);
function show(s) {
  pair = s.pair; flags = {left: false, right: false};
  $('fl').className = $('fr').className = '';
  $('count').textContent = s.pair === null ? 'All ' + s.total + ' done. You can close this page.'
                                           : s.done + ' of ' + s.total + ' done';
  $('task').hidden = s.pair === null;
  if (s.pair !== null) for (const k of ['start', 'middle', 'left', 'right']) $(k).src = '/img/' + s.pair + '/' + k;
}
async function call(url, body) {
  if (busy) return;
  busy = true;
  const r = await fetch(url, body && {method: 'POST', body: JSON.stringify(body)});
  if (r.ok) show(await r.json()); else $('count').textContent = 'Not saved: ' + r.status + '. Reload the page.';
  busy = false;
}
const choose = side => pair === null || call('/api/choice', {pair, pick: side, flags});
function flag(side, id) { flags[side] = !flags[side]; $(id).className = flags[side] ? 'on' : ''; }
$('pl').onclick = () => choose('left'); $('pr').onclick = () => choose('right');
$('fl').onclick = () => flag('left', 'fl'); $('fr').onclick = () => flag('right', 'fr');
$('undo').onclick = () => call('/api/undo', {});
onkeydown = e => {
  if (e.repeat) return;
  const act = {ArrowLeft: 'pl', ArrowRight: 'pr', q: 'fl', p: 'fr', Backspace: 'undo'}[e.key];
  if (act) { e.preventDefault(); $(act).click(); }
};
call('/api/next');
</script>"""


def picker(out: str, port: int) -> ThreadingHTTPServer:
    """The blind page. Image addresses carry a pair number and a side, never an arm; every choice
    is saved as it is made, so closing the page or the server loses nothing."""
    plan = load_plan(out)
    pairs = make_pairs([s["shot"] for s in plan["shots"]])
    lock = threading.Lock()

    def state() -> dict:
        answered = {p["pair"] for p in load_picks(out)}
        left = [k for k in range(len(pairs)) if k not in answered]
        return {"pair": left[0] if left else None, "done": len(answered), "total": len(pairs)}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def reply(self, body: bytes, kind: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self.reply(PAGE.encode(), "text/html; charset=utf-8")
            if self.path == "/api/next":
                return self.reply(json.dumps(state()).encode(), "application/json")
            parts = self.path.strip("/").split("/")
            if len(parts) != 3 or parts[0] != "img" or parts[2] not in ("start", "middle", "left", "right"):
                return self.send_error(404)
            if not parts[1].isdigit() or int(parts[1]) >= len(pairs):
                return self.send_error(404)
            pair = pairs[int(parts[1])]
            real = {"start": "clean", "middle": "truth"}.get(parts[2])
            path = (png_path(out, real, pair["shot"]) if real
                    else still_path(out, pair[parts[2]], pair["shot"]))
            with open(path, "rb") as f:
                return self.reply(f.read(), "image/png")

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
            with lock:
                picks = load_picks(out)
                if self.path == "/api/undo":
                    picks = picks[:-1]
                elif self.path == "/api/choice" and body.get("pick") in ("left", "right"):
                    k = body.get("pair")
                    if not isinstance(k, int) or not 0 <= k < len(pairs):
                        return self.send_error(400)
                    if all(p["pair"] != k for p in picks):
                        pair = pairs[k]
                        picks.append({"pair": k, "shot": pair["shot"], "arms": pair["arms"],
                                      "picked": pair[body["pick"]],
                                      "flagged": [pair[s] for s in ("left", "right") if body.get("flags", {}).get(s)]})
                else:
                    return self.send_error(400)
                manifest.write_json_atomic(os.path.join(out, "picks.json"), picks)
                return self.reply(json.dumps(state()).encode(), "application/json")

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


# --------------------------------------------------------------------- verdict

def verdict(scores: dict, picks: list[dict]) -> dict:
    """0067 section 4's table, unchanged. Whole numbers, so a result on a line reads the same
    every time."""
    n = scores["A"]["n"]
    chosen, flagged_b = {"B": 0, "C": 0}, set()
    answered = {(p["shot"], p["arms"][1]) for p in picks}
    if len(answered) != 2 * n:
        raise SystemExit(f"{len(answered)} of {2 * n} pairs are answered: finish the picker first")
    for p in picks:
        arm = p["arms"][1]
        chosen[arm] += p["picked"] == arm
        if "B" in p["flagged"]:
            flagged_b.add(p["shot"])
    gain = {a: scores[a]["hits"] - scores["A"]["hits"] for a in ("B", "C")}
    outcomes = []
    if gain["C"] * 100 < 20 * n or chosen["C"] * 100 < 65 * n:
        outcomes.append("Dead with this image model")
    elif gain["B"] * 100 < 15 * n or chosen["B"] * 100 < 65 * n:
        outcomes.append("340 bytes is too few; try fewer, bigger pictures")
    if len(flagged_b) > 6:
        outcomes.append("Dead as designed")
    return {
        "C beats A by (points)": round(100 * gain["C"] / n, 1), "Will picks C (%)": round(100 * chosen["C"] / n, 1),
        "B beats A by (points)": round(100 * gain["B"] / n, 1), "Will picks B (%)": round(100 * chosen["B"] / n, 1),
        "B wrong or merged person (shots)": len(flagged_b),
        "outcome": outcomes or ["B passes all: render 0035's 38-shot window as video, about $1"],
    }


def report_verdict(out: str) -> dict:
    with open(os.path.join(out, "scores.json")) as f:
        scores = json.load(f)
    result = verdict(scores, load_picks(out))
    manifest.write_json_atomic(os.path.join(out, "verdict.json"), result)
    print(json.dumps(result, indent=1))
    return result


# --------------------------------------------------------------------- dry run

class FakeKlein:
    """Stands in for the pod: B and C stills are the picture they were sent plus noise, A and
    the sheets are noise. Exercises the plumbing; its scores say nothing about klein."""

    id = "fake-klein"

    def _png(self, prompt: str, seed: int, size, base: np.ndarray | None) -> bytes:
        rng = np.random.default_rng([seed, int(hashlib.sha1(prompt.encode()).hexdigest()[:8], 16)])
        noise = rng.integers(0, 256, (size[1] // 16, size[0] // 16, 3), np.uint8)
        noise = cv2.resize(noise, size, interpolation=cv2.INTER_CUBIC)
        img = noise if base is None else cv2.addWeighted(cv2.resize(base, size), 0.85, noise, 0.15, 0)
        return cv2.imencode(".png", img)[1].tobytes()

    def make_sheet(self, prompt, seed, size):
        return self._png(prompt, seed, size, None)

    def make_keyframe(self, prompt, refs, seed, size):
        base = None
        if prompt.startswith(PICTURE_PROMPT):
            base = cv2.imdecode(np.frombuffer(refs[0], np.uint8), cv2.IMREAD_COLOR)
        return self._png(prompt, seed, size, base)


class FakeFaces:
    """One face in every sheet, unlike every other (the look-alike gate then passes)."""

    def faces(self, png: bytes) -> list[np.ndarray]:
        v = np.random.default_rng(list(hashlib.sha256(png).digest())).standard_normal(128)
        return [v / np.linalg.norm(v)]


def scripted_picks(out: str) -> int:
    """Drive the picker over HTTP as the page does, choosing at random."""
    server = picker(out, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get(path: str, body: dict | None = None) -> bytes:
        data = None if body is None else json.dumps(body).encode()
        with opener.open(base + path, data=data, timeout=30) as r:
            return r.read()

    try:
        rng = random.Random(1)
        assert b"Which is closer?" in get("/")
        state = json.loads(get("/api/next"))
        for side in ("start", "middle", "left", "right"):
            assert cv2.imdecode(np.frombuffer(get(f"/img/{state['pair']}/{side}"), np.uint8), 1) is not None
        while state["pair"] is not None:
            state = json.loads(get("/api/choice", {"pair": state["pair"], "pick": rng.choice(["left", "right"]),
                                                   "flags": {}}))
        return state["done"]
    finally:
        server.shutdown()
        server.server_close()


def dry_run(out: str, run: str, source: str | None) -> None:
    """The whole test with fake stills, a real scorer and a scripted picker. $0, no network."""
    t0 = time.time()
    plan = prepare(out, run, source, dry_run=True)
    picks = os.path.join(out, "picks.json")
    if os.path.exists(picks):
        os.remove(picks)
    drawn, missing = draw(out, FakeKlein(), FakeFaces())
    again, _ = draw(out, FakeKlein(), FakeFaces())
    if missing or again:
        raise SystemExit(f"dry run FAILED: {len(missing)} stills missing, {again} redrawn on resume")
    print(f"Fake stills: {drawn} drawn now, 0 redrawn on resume.\nScores (fake stills):")
    score(out)
    print(f"Picker: {scripted_picks(out)} pairs answered and saved. Verdict (fake, means nothing):")
    report_verdict(out)
    print(f"\nDRY RUN OK in {(time.time() - t0) / 60:.1f} min, $0. The real run:")
    print(cost_line(len(plan["cast"])))


# ------------------------------------------------------------------------ main

def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("command", nargs="?", choices=["prepare", "draw", "score", "pick", "verdict"])
    ap.add_argument("--dry-run", action="store_true", help="every step with fake stills, $0")
    ap.add_argument("--out", help="default ~/lossy-test/0067 (0067-dry with --dry-run)")
    ap.add_argument("--run-dir", default="~/lossy-encode/sw4_v11", help="the encode, only read")
    ap.add_argument("--source", help="the film (default: the one the encode's manifest.json names)")
    ap.add_argument("--port", type=int, default=8067)
    args = ap.parse_args()
    if bool(args.command) == args.dry_run:
        ap.error("give one command, or --dry-run")
    out = os.path.abspath(os.path.expanduser(args.out or f"~/lossy-test/0067{'-dry' if args.dry_run else ''}"))
    if os.path.commonpath([out, REPO]) == REPO:
        ap.error("--out is inside the repo, which is public: film frames must stay out of it")
    run = os.path.expanduser(args.run_dir)
    if args.dry_run:
        dry_run(out, run, args.source)
    elif args.command == "prepare":
        prepare(out, run, args.source, dry_run=False)
    elif args.command == "draw":
        return draw_on_pod(out)
    elif args.command == "score":
        score(out)
    elif args.command == "pick":
        server = picker(out, args.port)
        print(f"Open http://127.0.0.1:{server.server_address[1]}/  (Ctrl-C when the page says done)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print(f"\n{len(load_picks(out))} choices are in {os.path.join(out, 'picks.json')}")
    else:
        report_verdict(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
