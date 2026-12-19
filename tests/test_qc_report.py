"""The stitched-film QC report (research 0053) names planted defects by shot number."""

import json
import os
import subprocess
import sys

import manifest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "docs", "research", "0053-sw4-stitched-film-qc"))

import qc_report  # noqa: E402

STRATEGY = "runpod-ltx25-keyframe"
MOVING, BLACK, STILL = "testsrc2", "color=black", "testsrc2,trim=end_frame=1,loop=loop=-1:size=1"


def _ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", *args], check=True)


def _video(source, path, seconds):
    name, _, chain = source.partition(",")
    spec = f"{name}{':' if '=' in name else '='}size=320x176:rate=25" + (f",{chain}" if chain else "")
    _ff("-f", "lavfi", "-i", spec, "-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", path)


def _run_dir(root, looks, clip_lengths, audio_filter="anull"):
    """A run dir of 2 s shots: one film segment per look, one clip per non-None length, two dialog lines."""
    run = str(root / "film")
    clips_dir = manifest.clips_dir(run, STRATEGY)
    os.makedirs(clips_dir)
    os.makedirs(manifest.speech_dir(run))
    shots = [{"index": i, "start_s": 2.0 * i, "end_s": 2.0 * i + 2, "duration_s": 2.0, "description": {}}
             for i in range(len(looks))]
    manifest.save_shots(run, shots, [{"text": "a", "start_s": 0.5, "end_s": 1.0},
                                     {"text": "b", "start_s": 8.5, "end_s": 9.0}])
    for i, length in enumerate(clip_lengths):
        if length:
            _video(MOVING, manifest.clip_path(clips_dir, i), length)
    with open(os.path.join(manifest.speech_dir(run), "0000-00.mp3"), "wb") as f:
        f.write(b"x")
    with open(manifest.speech_progress_path(run), "w") as f:
        json.dump({"clips": {"0": {"path": "0000-00.mp3"}}}, f)

    parts = []
    for i, look in enumerate(looks):
        parts.append(str(root / f"part{i}.mp4"))
        _video(look, parts[-1], 2)
    listing = root / "parts.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    film = str(root / "film.mp4")
    _ff("-f", "concat", "-safe", "0", "-i", str(listing), "-f", "lavfi", "-i",
        f"sine=frequency=440:sample_rate=44100:duration={2 * len(looks)}", "-af", audio_filter,
        "-c:v", "copy", "-c:a", "aac", film)
    return run, film


def _found(report):
    return {(f["kind"], tuple(f["shots"])) for f in report["findings"]}


def test_clean_film_reports_nothing(tmp_path):
    run, film = _run_dir(tmp_path, [MOVING] * 5, [2] * 5)
    with open(manifest.speech_progress_path(run), "w") as f:
        json.dump({"clips": {str(i): {"path": "0000-00.mp3"} for i in range(2)}}, f)

    report = qc_report.qc(run, STRATEGY, film, str(tmp_path / "qc"))

    assert report["findings"] == []
    assert float(report["loudness"]["true_peak_dbtp"]) < 0
    assert os.path.getsize(report["contact_sheets"][0]) > 0


def test_each_defect_is_reported_at_its_shot(tmp_path):
    # Sound is cut from 4 to 6 s with the timestamps left alone: a gap in the track, not
    # zero samples, which is what the stitch's leaked clip audio looks like.
    run, film = _run_dir(tmp_path, [MOVING, BLACK, MOVING, STILL, MOVING], [2, None, 0.5, 2, 2],
                         audio_filter="aselect='not(between(t,4,6))'")

    report = qc_report.qc(run, STRATEGY, film, str(tmp_path / "qc"))

    assert _found(report) == {
        ("missing_clip", (1,)), ("short_clip", (2,)), ("black", (1,)), ("frozen", (3,)), ("silent", (2,)),
        ("audio_gaps", (0, 1, 2, 3, 4)), ("speech_no_clip", (4,))}
    with open(tmp_path / "qc" / "report.md") as f:
        assert "| 3 | frozen |" in f.read()
