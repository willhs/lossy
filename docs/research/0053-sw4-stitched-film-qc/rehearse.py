"""Rehearse qc_report.py on generated placeholder clips with planted defects (research 0053). $0.

    uv run python docs/research/0053-sw4-stitched-film-qc/rehearse.py /tmp/qc-rehearsal

Builds two run dirs on one made-up timeline the size of SW4 (2,070 shots, 7,484 s, 1,298 lines):
`clean` and `planted`. Clips are ffmpeg's testsrc2 with a tone, in the lengths the LTX-2.5
strategy would ask for. Both are stitched with the real `decode.py --stitch`, then reported
on. Exits 1 unless the clean film has no findings and every planted defect is reported at its
shot. No footage, no network. The full size took 3.5 hours on budgie and 20 GB of scratch disk.
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import qc_report  # noqa: E402
import strategies_video  # noqa: E402

STRATEGY = "runpod-ltx25-keyframe"
FPS = 25
LINE_LENGTHS = (0.8, 1.2, 1.6, 2.0)


def _ff(*args: str) -> None:
    manifest._run_ffmpeg(["ffmpeg", "-nostdin", "-y", "-v", "error", *args], "rehearsal source")


# At most two clips per shot: stitch.py's split-shot audio ends 0.5 s early per join, so a
# three-clip shot has a real second of silence and could not be part of a clean film
# (research 0053). SW4 itself has longer shots.
MAX_SHOT_S = 9.5


def make_shots(n: int, total_s: float, first_s: float, rng: random.Random) -> list[dict]:
    """n shots summing to total_s: the first is first_s long, the rest a film-like spread (0.5 s to 9.5 s)."""
    raw = [rng.lognormvariate(0, 0.7) for _ in range(n - 1)]
    scale = (total_s - first_s - 0.5 * (n - 1)) / sum(raw)
    lengths = [min(0.5 + r * scale, MAX_SHOT_S) for r in raw]
    # Share what the cap cut off among the other shots, in proportion to their headroom.
    spare = total_s - first_s - sum(lengths)
    headroom = sum(MAX_SHOT_S - x for x in lengths)
    lengths = [x + spare * (MAX_SHOT_S - x) / headroom for x in lengths]
    shots, start = [], 0.0
    for i, length in enumerate([first_s] + lengths):
        end = total_s if i == n - 1 else round(start + length, 3)
        shots.append({"index": i, "start_s": start, "end_s": end, "duration_s": round(end - start, 3),
                      "description": {}})
        start = end
    return shots


def pick_defects(shots: list[dict]) -> dict[str, int]:
    """One ordinary single-clip shot (3 to 4.5 s) per clip defect, spread through the film."""
    fit = [s["index"] for s in shots if 3.0 <= s["duration_s"] <= 4.5]
    names = ("missing_clip", "black", "frozen", "silent", "short_clip")
    chosen: dict[str, int] = {}
    for k, name in enumerate(names):
        at = int((k + 0.5) / len(names) * len(fit))
        chosen[name] = next(i for i in fit[at:] if all(abs(i - j) > 2 for j in chosen.values()))
    return chosen


def make_dialog(n: int, total_s: float, quiet: dict, rng: random.Random) -> list[dict]:
    """n short lines, one per equal slot, keeping clear of the shot that must stay silent."""
    slot = total_s / n
    dialog = []
    for k in range(n):
        length = rng.choice(LINE_LENGTHS)
        length = min(length, max(LINE_LENGTHS[0], slot - 0.1))
        start = round(k * slot + rng.uniform(0, max(0.0, slot - length)), 3)
        if start < quiet["end_s"] + 0.2 and start + 2.0 > quiet["start_s"] - 0.2:
            continue
        dialog.append({"text": f"line {k}", "start_s": start, "end_s": round(start + length, 3)})
    return dialog


class Sources:
    """The few distinct media files every shot and line is a hard link to."""

    def __init__(self, root: str, size: str):
        self.root, self.size = os.path.join(root, "sources"), size
        os.makedirs(self.root, exist_ok=True)

    def clip(self, frames: int, look: str = "moving") -> str:
        path = os.path.join(self.root, f"{look}_{frames}.mp4")
        if os.path.exists(path):
            return path
        secs = frames / FPS
        video = {"black": f"color=black:size={self.size}:rate={FPS}",
                 "frozen": f"testsrc2=size={self.size}:rate={FPS},trim=end_frame=1,loop=loop=-1:size=1"}.get(
                     look, f"testsrc2=size={self.size}:rate={FPS}")
        audio = "anullsrc=r=44100:cl=stereo" if look == "silent" else "sine=frequency=440:sample_rate=44100"
        _ff("-f", "lavfi", "-i", video, "-f", "lavfi", "-i", audio, "-t", f"{secs}", "-c:v", "libx264",
            "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", path)
        return path

    def line(self, length: float) -> str:
        path = os.path.join(self.root, f"line_{int(length * 10)}.mp3")
        if not os.path.exists(path):
            _ff("-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100", "-t", f"{length}", path)
        return path


def build(run: str, shots: list[dict], dialog: list[dict], sources: Sources, defects: dict[str, int],
          silent_line: int | None) -> None:
    """Write a run dir as a finished decode would leave it, with ``defects`` planted."""
    shutil.rmtree(run, ignore_errors=True)
    clips_dir, speech_dir = manifest.clips_dir(run, STRATEGY), manifest.speech_dir(run)
    os.makedirs(clips_dir)
    os.makedirs(speech_dir)
    manifest.save_shots(run, shots, dialog)
    fingerprint = manifest.encode_fingerprint(run)
    splitter = object.__new__(strategies_video.RunPodLtx25KeyframeStrategy)  # no pod, no key
    at = {idx: name for name, idx in defects.items()}

    progress = {}
    for s in shots:
        idx, defect = s["index"], at.get(s["index"])
        if defect == "missing_clip":
            continue
        frames = splitter._target_durations(s["duration_s"])
        if defect == "short_clip":
            frames = [25]
        entries = []
        for part, n in enumerate(frames):
            name = manifest.clip_filename(idx, None if len(frames) == 1 else part + 1)
            look = defect if defect in ("black", "frozen", "silent") else "moving"
            os.link(sources.clip(n, look), os.path.join(clips_dir, name))
            entries.append({"path": name, "duration_s": n / FPS})
        progress[str(idx)] = entries
    manifest.write_json_atomic(manifest.decode_progress_path(run, STRATEGY),
                               {"clips": progress, "completed": [int(i) for i in progress],
                                "encode_fingerprint": fingerprint})

    lines = {}
    for i, d in enumerate(dialog):
        length = min(LINE_LENGTHS, key=lambda x: abs(x - (d["end_s"] - d["start_s"])))
        name = manifest.speech_clip_filename(i)
        if i != silent_line:
            os.link(sources.line(length), os.path.join(speech_dir, name))
        lines[str(i)] = {"path": name, "start_s": d["start_s"], "end_s": d["end_s"]}
    manifest.write_json_atomic(manifest.speech_progress_path(run),
                               {"format": "v2", "clips": lines, "completed": list(range(len(dialog))),
                                "encode_fingerprint": fingerprint})


def stitch(run: str) -> float:
    """The launch page's stitch, on the real decoder. Returns its wall time."""
    start = time.monotonic()
    with open(os.path.join(run, "stitch.log"), "w") as log:
        subprocess.run([sys.executable, os.path.join(REPO, "decode.py"), run, "--strategy", STRATEGY, "--stitch",
                        "--audio-strategy", "native"], stdout=log, stderr=subprocess.STDOUT, check=True, cwd=REPO)
    return time.monotonic() - start


def verify(clean: dict, planted: dict, defects: dict[str, int], line_at: tuple[int, int]) -> list[str]:
    """What the two reports got wrong; empty when the rehearsal passes."""
    problems = [f"clean film reports {f['kind']} at {f['shots']} ({f['detail']})" for f in clean["findings"]]
    line, line_shot = line_at
    expected = {(kind, idx) for kind, idx in defects.items()} | {("speech_no_clip", line_shot)}
    for kind, idx in sorted(expected):
        if not any(f["kind"] == kind and idx in f["shots"] for f in planted["findings"]):
            problems.append(f"planted {kind} at shot {idx} not reported")
    for f in planted["findings"]:
        is_planted = any((f["kind"], i) in expected for i in f["shots"])
        padding = f["kind"] == "silent" and "padding audio" in f["detail"]
        if not is_planted and not padding:
            problems.append(f"unplanted finding {f['kind']} at {f['shots']} ({f['detail']})")
        if is_planted and f["kind"] in ("black", "frozen", "silent") and not padding and f["shots"] != [defects[f["kind"]]]:
            problems.append(f"{f['kind']} spread over shots {f['shots']}, planted only at {defects[f['kind']]}")
    if not any(f["detail"] == f"dialog line {line}" for f in planted["findings"]):
        problems.append(f"dialog line {line} not named")
    return problems


# The first shot gets a 73-frame (2.92 s) clip. stitch.py copies a clip within 1/24 s of its shot,
# sound and all, and a copied *first* clip makes its final mux keep the clips' audio instead of the
# mix (research 0053). 2.8 s is trimmed, which strips the sound; 2.92 s is copied.
FIRST_SHOT_TRIMMED_S, FIRST_SHOT_COPIED_S = 2.8, 2.92


def rehearse(root: str, n_shots: int = 2070, total_s: float = 7484.02, n_lines: int = 1298,
             size: str = "1280x704", seed: int = 4, leak: bool = False) -> dict:
    rng = random.Random(seed)
    os.makedirs(root, exist_ok=True)
    shots = make_shots(n_shots, total_s, FIRST_SHOT_COPIED_S if leak else FIRST_SHOT_TRIMMED_S, rng)
    defects = pick_defects(shots)
    dialog = make_dialog(n_lines, total_s, shots[defects["silent"]], rng)
    silent_line = 2 * len(dialog) // 5
    line_shot = next(s["index"] for s in shots if s["end_s"] > dialog[silent_line]["start_s"])
    sources = Sources(root, size)

    runs = {name: os.path.join(root, name) for name in (("leak",) if leak else ("clean", "planted"))}
    for name, run in runs.items():
        planted = name == "planted"
        build(run, shots, dialog, sources, defects if planted else {}, silent_line if planted else None)
    with ThreadPoolExecutor(2) as pool:
        stitch_s = dict(zip(runs, pool.map(stitch, runs.values())))

    reports = {}
    for name, run in runs.items():  # one at a time, so the report's wall time is its own
        reports[name] = qc_report.qc(run, STRATEGY, manifest.reconstructed_path(run, STRATEGY, "native"),
                                     os.path.join(run, "qc"))
    if leak:
        caught = any(f["kind"] == "audio_gaps" for f in reports["leak"]["findings"])
        problems = [] if caught else ["no audio_gaps finding: has stitch.py stopped leaking clip audio?"]
    else:
        problems = verify(reports["clean"], reports["planted"], defects, (silent_line, line_shot))
    return {"shots": n_shots, "film_s": total_s, "lines": len(dialog), "defects": {} if leak else defects,
            "silent_line": None if leak else [silent_line, line_shot], "stitch_s": stitch_s,
            "qc_s": {name: r["seconds"] for name, r in reports.items()},
            "findings": {name: r["findings"] for name, r in reports.items()}, "problems": problems}


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("work_dir")
    ap.add_argument("--shots", type=int, default=2070)
    ap.add_argument("--seconds", type=float, default=7484.02)
    ap.add_argument("--lines", type=int, default=1298)
    ap.add_argument("--leak", action="store_true",
                    help="only the clean film, with a first clip the stitch copies untrimmed: today's "
                         "stitch.py then drops its audio mix, and the report must say so")
    a = ap.parse_args()
    root = os.path.abspath(a.work_dir)
    result = rehearse(root, a.shots, a.seconds, a.lines, leak=a.leak)
    with open(os.path.join(root, "result.json"), "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != "findings"}, indent=2))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
