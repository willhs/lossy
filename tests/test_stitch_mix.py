"""The stitched film's sound is the mix, whole (research 0053 rehearsal).

Real ffmpeg on tiny synthetic clips. The clips carry a 440 Hz tone, the audio
strategy a 2000 Hz tone, so the output shows which of the two it got.
"""

import json
import shutil
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

import stitch

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

CLIP_HZ = 440
MIX_HZ = 2000
RATE = 44100


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True)


def _tone(hz, seconds):
    return ["-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate={RATE}:duration={seconds}"]


def _pcm(path, stream=0):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", f"0:a:{stream}",
         "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.int16).astype(float) / 32768


def _peak_hz(samples):
    spectrum = np.abs(np.fft.rfft(samples))
    return np.fft.rfftfreq(len(samples), 1 / RATE)[spectrum.argmax()]


def _audio_streams(path):
    return subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
         "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True).stdout.split()


def _write_shots(out, durations):
    shots, start = [], 0.0
    for i, d in enumerate(durations):
        shots.append({"index": i, "start_s": start, "end_s": start + d, "duration_s": d})
        start += d
    (out / "shots.json").write_text(json.dumps({"format": "v2", "shots": shots, "dialog": []}))


def _stitch(out, audio_strategy):
    stitch.stitch_clips(SimpleNamespace(output_dir=str(out), strategy="s",
                                        audio_strategy=audio_strategy))
    return stitch.manifest.reconstructed_path(str(out), "s", audio_strategy)


def test_film_carries_the_mix_when_the_first_clip_is_copied(tmp_path):
    # Each clip is exactly its shot's length, so retiming copies it, sound and all.
    _write_shots(tmp_path, [1.0, 1.0])
    clips = tmp_path / "clips" / "s"
    audio = tmp_path / "audio" / "amb"
    clips.mkdir(parents=True)
    audio.mkdir(parents=True)
    for i in range(2):
        _ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=64x36:r=25:d=1", *_tone(CLIP_HZ, 1),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",  # stereo, as LTX
                str(clips / f"{i:04d}.mp4"))
        _ffmpeg(*_tone(MIX_HZ, 1), str(audio / f"{i:04d}.flac"))

    film = _stitch(tmp_path, "amb")

    assert len(_audio_streams(film)) == 1
    assert _peak_hz(_pcm(film)) == pytest.approx(MIX_HZ, abs=5)


def test_split_shot_parts_play_back_to_back_to_the_end(tmp_path):
    parts = 6
    audio = tmp_path / "audio" / "amb"
    audio.mkdir(parents=True)
    meta = []
    for p in range(1, parts + 1):
        name = f"0000-{p:02d}.flac"
        _ffmpeg(*_tone(MIX_HZ, 1), str(audio / name))
        meta.append({"path": name, "duration_s": 1.0})
    (tmp_path / "audio_progress_amb.json").write_text(json.dumps({"clips": {"0": meta}}))
    shot = {"index": 0, "start_s": 0.0, "end_s": float(parts), "duration_s": float(parts)}

    track = _pcm(stitch._stitch_audio(str(tmp_path), "amb", [shot], None))

    assert len(track) == pytest.approx(parts * RATE, abs=RATE / 24)
    # No silent stretch anywhere: the quietest 100 ms window still has the tone.
    windows = track[: len(track) // 4410 * 4410].reshape(-1, 4410)
    assert np.abs(windows).max(axis=1).min() > 0.05
