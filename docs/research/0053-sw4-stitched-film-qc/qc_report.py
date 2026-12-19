"""QC report for a stitched film (research 0053). $0, ffmpeg/ffprobe only, reads the run dir.

    uv run python docs/research/0053-sw4-stitched-film-qc/qc_report.py RUN_DIR

Run after `decode.py RUN_DIR --stitch`. Writes RUN_DIR/qc/: report.md, findings.json and
contact_NN.jpg (one thumbnail per shot, flagged shots labelled). Findings are things to look
at, not a verdict: a static or dark shot is listed too, and the exit code is 0 either way
(nonzero only when the report could not be made).

Checks: clips missing, short or unreadable against shots.json (the files stitch.py would use);
black, frozen and silent stretches in the film; dialog lines with no speech clip; film length;
integrated loudness and true peak (ebur128, numbers only).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")))

import manifest  # noqa: E402

BLACK_MIN_S = 0.5
FROZEN_MIN_S = 1.0
SILENT_MIN_S = 1.0
NOISE_FLOOR_DB = -60
# LTX-2.5 clip lengths are frames % 8 == 1 at 25 fps, and a shot just over one clip (<= 5.09 s)
# gets a single 4.84 s clip: up to 0.25 s short by design. The stitch slows it to fit.
SHORT_TOLERANCE_S = 0.3
THUMB_W, TILE_COLS, TILE_ROWS = 192, 10, 10


@dataclass
class Finding:
    """One thing to look at. ``start_s``/``end_s`` are film time; None for a missing file."""
    kind: str
    shots: list[int]
    detail: str
    start_s: float | None = None
    end_s: float | None = None


def _ffmpeg(args: list[str]) -> str:
    """Run ffmpeg and return its stderr, where the detection filters report."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-nostats", *args], capture_output=True, text=True,
                       check=False)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-2000:]}")
    return r.stderr


def _probe(path: str, stream: str, entry: str) -> str:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", f"stream={entry}",
                        "-of", "csv=p=0", path], capture_output=True, text=True, check=False)
    return r.stdout.strip()


def _duration(path: str) -> float | None:
    try:
        d = manifest.probe_duration(path)
    except ValueError:
        return None
    return d if d > 0 else None


def _load_clips_meta(run: str, strategy: str) -> dict:
    path = manifest.decode_progress_path(run, strategy)
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f).get("clips", {})


def check_clips(run: str, strategy: str, shots: list[dict]) -> tuple[list[Finding], dict[int, int]]:
    """Each shot's clips, resolved as stitch.py resolves them.

    Returns the findings, and {shot: clip count} for the shots the stitch has at least one clip for.
    """
    clips_dir = manifest.clips_dir(run, strategy)
    if not os.path.isdir(clips_dir):
        sys.exit(f"{clips_dir} not found: wrong run dir or --strategy?")
    meta = _load_clips_meta(run, strategy)

    wanted = {}
    for s in shots:
        listed = meta.get(str(s["index"]))
        wanted[s["index"]] = ([os.path.join(clips_dir, c["path"]) for c in listed] if listed is not None
                              else [manifest.clip_path(clips_dir, s["index"])])
    present = [p for paths in wanted.values() for p in paths if os.path.exists(p)]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        lengths = dict(zip(present, pool.map(_duration, present)))

    findings, stitched = [], {}
    for s in shots:
        idx, paths = s["index"], wanted[s["index"]]
        have = [p for p in paths if p in lengths]
        if have:
            stitched[idx] = len(have)
        if len(have) < len(paths) or not paths:
            gone = ", ".join(os.path.basename(p) for p in paths if p not in lengths) or "no clip recorded"
            findings.append(Finding("missing_clip", [idx], f"{gone} (shot is {s['duration_s']:.2f} s)"))
        bad = [os.path.basename(p) for p in have if lengths[p] is None]
        if bad:
            findings.append(Finding("unreadable_clip", [idx], ", ".join(bad)))
        elif have and len(have) == len(paths):
            total = sum(lengths[p] or 0.0 for p in have)
            if total < s["duration_s"] - SHORT_TOLERANCE_S:
                findings.append(Finding("short_clip", [idx], f"{total:.2f} s of clip for a {s['duration_s']:.2f} s shot"))
    return findings, stitched


def shots_in(shots: list[dict], offset: float, start: float, end: float) -> list[int]:
    """Shot numbers a film-time stretch covers.

    A shot counts when the stretch covers 0.2 s of it (or half of a very short shot), so
    stitched cuts that sit a few frames off shots.json do not drag in the neighbours.
    """
    lo, hi = start + offset, end + offset
    overlap = [(min(hi, s["end_s"]) - max(lo, s["start_s"]), s) for s in shots]
    hit = [s["index"] for o, s in overlap if o > 0 and o >= min(0.2, (s["end_s"] - s["start_s"]) / 2)]
    return hit or [max(overlap, key=lambda pair: pair[0])[1]["index"]]


def check_speech(run: str, shots: list[dict], dialog: list[dict]) -> list[Finding]:
    """Dialog lines the stitch has no audio for (every line is voiced, with a fallback voice)."""
    clips = {}
    path = manifest.speech_progress_path(run)
    if os.path.exists(path):
        with open(path) as f:
            clips = json.load(f).get("clips", {})
    findings = []
    for i, line in enumerate(dialog):
        entry = clips.get(str(i))
        clip = os.path.join(manifest.speech_dir(run), entry["path"]) if entry else None
        if clip and os.path.exists(clip) and os.path.getsize(clip) > 0:
            continue
        # A line belongs to the shot it starts in.
        shot = next((s for s in shots if s["end_s"] > line["start_s"]), shots[-1])
        findings.append(Finding("speech_no_clip", [shot["index"]], f"dialog line {i}"))
    return findings


def _stretches(log: str, start_re: str, end_re: str, film_s: float) -> list[tuple[float, float]]:
    """Pair a detector's start and end lines; one still open at the end of the film ends there."""
    starts = [float(x) for x in re.findall(start_re, log)]
    ends = [float(x) for x in re.findall(end_re, log)]
    ends += [film_s] * (len(starts) - len(ends))
    return [(max(0.0, a), b) for a, b in zip(starts, ends)]


@dataclass
class FilmChecks:
    stretches: dict[str, list[tuple[float, float]]]  # kind -> (start, end) in film time
    loudness: dict[str, str]
    sound_s: float | None  # seconds of samples in the audio track; None without one


def check_film(film: str, film_s: float) -> FilmChecks:
    """Black, frozen and silent stretches, and ebur128's summary.

    Picture and sound are decoded by two ffmpeg processes: one process with both filter chains
    stalls for good on an audio track with long timestamp gaps (seen with ffmpeg 7.1.1).
    """
    passes = [["-i", film, "-an", "-vf",
               f"blackdetect=d={BLACK_MIN_S},freezedetect=n={NOISE_FLOOR_DB}dB:d={FROZEN_MIN_S}"]]
    rate = _probe(film, "a", "sample_rate")
    if rate:
        # A track can hold less sound than it spans: its timestamps jump and a player plays
        # silence there, but the detectors only see samples. astats counts what is there, then
        # aresample/apad put the silence in.
        passes.append(["-i", film, "-vn", "-af",
                       "astats=measure_perchannel=none:measure_overall=Number_of_samples,"
                       f"aresample=async=1:first_pts=0,apad=whole_dur={film_s},"
                       f"silencedetect=n={NOISE_FLOOR_DB}dB:d={SILENT_MIN_S},ebur128=peak=true:framelog=verbose"])
    with ThreadPoolExecutor(2) as pool:
        log = "\n".join(pool.map(lambda args: _ffmpeg([*args, "-f", "null", "-"]), passes))
    samples = re.search(r"Number of samples: (\d+)", log)

    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:(-?[\d.]+) black_end:(-?[\d.]+)", log)]
    frozen = _stretches(log, r"freeze_start: (-?[\d.]+)", r"freeze_end: (-?[\d.]+)", film_s)
    # A black picture is also a still one: report it once, as black.
    frozen = [(a, b) for a, b in frozen if not any(a >= x - 0.2 and b <= y + 0.2 for x, y in black)]
    silent = _stretches(log, r"silence_start: (-?[\d.]+)", r"silence_end: (-?[\d.]+)", film_s)

    summary = log.rsplit("Summary:", 1)[1] if "Summary:" in log else ""
    loudness = {}
    for name, pattern in (("integrated_lufs", r"I:\s+(\S+) LUFS"), ("range_lu", r"LRA:\s+(\S+) LU"),
                          ("true_peak_dbtp", r"Peak:\s+(\S+) dBFS")):
        m = re.search(pattern, summary)
        if m:
            loudness[name] = m.group(1)
    sound_s = int(samples.group(1)) / int(rate) if samples else None
    return FilmChecks({"black": black, "frozen": frozen, "silent": silent}, loudness, sound_s)


def explain_silence(findings: list[Finding], order: list[int], stitched: dict[int, int]) -> None:
    """Mark silences the stitch itself makes (stitch.py pads each shot's audio to length).

    * The next shot with a clip is slowed to cover a missing one, and a short clip is slowed
      to fill its own shot. Only the picture is slowed.
    * A split shot's parts have their audio crossfaded but not their picture, so the sound
      ends 0.5 s early per join.
    """
    causes: dict[int, str] = {i: f"{n - 1} audio crossfades in split shot {i}" for i, n in stitched.items() if n > 2}
    for f in findings:
        if f.kind == "short_clip":
            causes[f.shots[0]] = f"short clip in shot {f.shots[0]}"
        elif f.kind == "missing_clip":
            pos = order.index(f.shots[0])
            cover = next((i for i in order[pos:] if i in stitched), None)
            for i in (f.shots[0], cover):
                if i is not None:
                    causes[i] = f"missing clip in shot {f.shots[0]}"
    for f in findings:
        if f.kind == "silent":
            why = sorted({causes[i] for i in f.shots if i in causes})
            if why:
                f.detail += f"; likely the stitch padding audio: {', '.join(why)}"


def contact_sheets(film: str, out: str, shots: list[dict], offset: float, film_s: float,
                   flags: dict[int, list[str]]) -> list[str]:
    """One thumbnail per shot (its middle frame), 100 to a page, labelled with the shot number."""
    for old in os.listdir(out):
        if re.fullmatch(r"contact_\d+\.jpg", old):
            os.remove(os.path.join(out, old))
    num, den = _probe(film, "v", "r_frame_rate").split("/")[:2]
    fps = float(num) / float(den.strip(","))

    labels: dict[int, list[str]] = {}  # film frame -> the shot(s) whose middle it is
    for s in shots:
        mid = (s["start_s"] + s["end_s"]) / 2 - offset
        if 0 <= mid < film_s - 1 / fps:
            words = flags.get(s["index"], [])
            labels.setdefault(round(mid * fps), []).append(" ".join([f"{s['index']:04d}", *words]))
    frames = sorted(labels)
    per_page = TILE_COLS * TILE_ROWS
    pages = [frames[i:i + per_page] for i in range(0, len(frames), per_page)]

    def draw(n_page: int) -> str:
        page = pages[n_page]
        first = page[0]
        picked = "+".join(f"eq(n,{f - first})" for f in page)
        filters = [f"select='{picked}'", f"scale={THUMB_W}:-2"]
        for n, frame in enumerate(page):
            text = " / ".join(labels[frame])
            colour = "fontcolor=yellow:boxcolor=red" if " " in text else "fontcolor=white:boxcolor=black@0.6"
            filters.append(f"drawtext=text='{text}':x=3:y=3:fontsize=14:box=1:{colour}:enable='eq(n,{n})'")
        filters.append(f"tile={TILE_COLS}x{TILE_ROWS}:padding=2")
        path = os.path.join(out, f"contact_{n_page + 1:02d}.jpg")
        _ffmpeg(["-ss", f"{max(0.0, (first - 0.5) / fps):.6f}", "-t", f"{(page[-1] - first + 2) / fps:.6f}",
                 "-i", film, "-an", "-vf", ",".join(filters), "-frames:v", "1", "-q:v", "4", "-update", "1",
                 "-y", path])
        return path

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(draw, range(len(pages))))


def _clock(s: float) -> str:
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def _shot_list(shots: list[int]) -> str:
    if len(shots) > 2 and shots == list(range(shots[0], shots[-1] + 1)):
        return f"{shots[0]}-{shots[-1]}"
    return ", ".join(map(str, shots))


def markdown(report: dict) -> str:
    lines = [f"# QC report: {os.path.basename(report['film'])}", "",
             f"- Film: {report['film_s']:.2f} s; shots.json expects {report['expected_s']:.2f} s",
             f"- Shots: {report['shots']}; dialog lines: {report['dialog_lines']}",
             "- Loudness: " + (", ".join(f"{k} {v}" for k, v in report["loudness"].items()) or "no audio"),
             f"- Thresholds: black {BLACK_MIN_S} s, frozen {FROZEN_MIN_S} s, silent {SILENT_MIN_S} s below "
             f"{NOISE_FLOOR_DB} dB, short clip {SHORT_TOLERANCE_S} s",
             "- Wall time: " + ", ".join(f"{k} {v:.0f} s" for k, v in report["seconds"].items()),
             "", f"## Findings: {len(report['findings'])}", ""]
    if report["findings"]:
        counts: dict[str, int] = {}
        for f in report["findings"]:
            counts[f["kind"]] = counts.get(f["kind"], 0) + 1
        lines += [", ".join(f"{k} {v}" for k, v in sorted(counts.items())), "",
                  "| Shot | Finding | Film time | Detail |", "|---|---|---|---|"]
        for f in report["findings"]:
            when = "" if f["start_s"] is None else f"{_clock(f['start_s'])} to {_clock(f['end_s'])}"
            lines.append(f"| {_shot_list(f['shots'])} | {f['kind']} | {when} | {f['detail']} |")
    else:
        lines.append("None.")
    if report["contact_sheets"]:
        lines += ["", "## Contact sheets", ""] + [f"- {os.path.basename(p)}" for p in report["contact_sheets"]]
    return "\n".join(lines) + "\n"


def qc(run: str, strategy: str, film: str, out: str) -> dict:
    """Build the report and write it to ``out``."""
    shots, dialog = manifest.load_shots(run)
    film_s = _duration(film) if os.path.exists(film) else None
    if film_s is None:
        sys.exit(f"{film} is missing or unreadable: stitch first, or pass --film.")
    os.makedirs(out, exist_ok=True)
    seconds, clock = {}, time.monotonic()

    def lap(name: str) -> None:
        nonlocal clock
        seconds[name] = time.monotonic() - clock
        clock = time.monotonic()

    findings, stitched = check_clips(run, strategy, shots)
    findings += check_speech(run, shots, dialog)
    lap("clips and speech")

    # The stitched film starts at the first shot it has a clip for (stitch.py).
    have = set(stitched)
    offset = next((s["start_s"] for s in shots if s["index"] in have), shots[0]["start_s"])
    checks = check_film(film, film_s)
    for kind, found in checks.stretches.items():
        findings += [Finding(kind, shots_in(shots, offset, a, b), f"{b - a:.2f} s", a, b) for a, b in found]
    expected_s = shots[-1]["end_s"] - offset
    if abs(film_s - expected_s) > 0.5:
        tail = [s["index"] for s in shots if s["end_s"] - offset > film_s + 0.5] or [shots[-1]["index"]]
        findings.append(Finding("film_length", tail, f"film is {film_s - expected_s:+.2f} s against shots.json"))
    every_shot = [s["index"] for s in shots]
    if checks.sound_s is None:
        findings.append(Finding("no_audio", every_shot, "the film has no audio stream"))
    elif film_s - checks.sound_s > 1.0:
        findings.append(Finding(
            "audio_gaps", every_shot, f"the audio track holds {checks.sound_s:.0f} s of sound for a {film_s:.0f} s "
            "film. If the clips have sound, the stitch kept theirs instead of its mix (research 0053)"))
    explain_silence(findings, every_shot, stitched)
    findings.sort(key=lambda f: (f.shots[0], f.kind))
    lap("film detectors")

    flags: dict[int, list[str]] = {}
    for f in findings:
        word = f.kind.split("_")[0].upper()
        if f.kind in ("film_length", "no_audio", "audio_gaps"):
            continue
        for i in f.shots:
            if word not in flags.setdefault(i, []):
                flags[i].append(word)
    sheets = contact_sheets(film, out, shots, offset, film_s, flags)
    lap("contact sheets")

    report = {"film": os.path.abspath(film), "film_s": film_s, "expected_s": expected_s, "shots": len(shots),
              "dialog_lines": len(dialog), "loudness": checks.loudness,"findings": [asdict(f) for f in findings],
              "contact_sheets": sheets, "seconds": seconds}
    manifest.write_json_atomic(os.path.join(out, "findings.json"), report)
    with open(os.path.join(out, "report.md"), "w") as f:
        f.write(markdown(report))
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("run_dir")
    ap.add_argument("--strategy", default="runpod-ltx25-keyframe", help="whose clips the film was stitched from")
    ap.add_argument("--film", help="stitched film (default: what --stitch --audio-strategy native writes)")
    ap.add_argument("--out", help="report directory (default RUN_DIR/qc)")
    a = ap.parse_args()
    run = os.path.abspath(os.path.expanduser(a.run_dir))
    film = a.film or manifest.reconstructed_path(run, a.strategy, "native")
    out = a.out or os.path.join(run, "qc")
    report = qc(run, a.strategy, film, out)
    print(f"{len(report['findings'])} findings in {sum(report['seconds'].values()):.0f} s: "
          f"{os.path.join(out, 'report.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
