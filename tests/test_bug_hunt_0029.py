"""Bugs found before the full run in decode, speech, stitching, resume and the spend cap (research 0064).

Every test here failed on ec3e203, except the one that checks the batched speech mix against a
single mix, which guards a fix. Bugs 12, 13 and 14 were fixed later (task 0031); more of their cases
are in ``test_resume_0031.py``. Media is made up (grey frames
and sine tones); no network, no pod, no paid call.
"""

import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import textwrap
import time
from types import SimpleNamespace

import numpy as np
import pytest

import decode
import keyframes
import manifest
import stitch
from clip_types import ClipResult, SpeechClipResult
from strategies_audio import SpeechStrategy
from strategies_video import GenerationStrategy, RunPodLtx25Strategy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def write_film(d, shots=3, dialog=(), seconds=1.0, action="a door opens"):
    (d / "shots.json").write_text(json.dumps({"format": "v2", "dialog": list(dialog), "shots": [
        {"index": i, "start_s": i * seconds, "end_s": (i + 1) * seconds, "duration_s": seconds,
         "description": {"action": action}} for i in range(shots)]}))


def args_for(d, **kw):
    return SimpleNamespace(output_dir=str(d), start_index=None, limit=None, **kw)


def ffmpeg(*argv):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, argv)], check=True)


def make_clip(path, seconds=1.0, sound=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tone = ["-f", "lavfi", "-i", f"sine=440:d={seconds}"] if sound else []
    ffmpeg("-f", "lavfi", "-i", f"color=gray:s=64x36:r=25:d={seconds}", *tone, "-pix_fmt", "yuv420p", path)
    return str(path)


# ------------------------------------------------------------------ speech

LINES = [{"text": "One.", "start_s": 0.0, "end_s": 0.5}, {"text": "Two.", "start_s": 1.0, "end_s": 1.5}]


@pytest.fixture
def tts(monkeypatch):
    """The paid TTS call, faked: writes "<voice>:<text>" as the clip and records what was asked for."""
    asked = []

    def generate(self, text, speech_dir, shot_index, line_index, offset_s):
        self.last_rejected_by_policy = False
        asked.append((shot_index, self.voice, text))
        path = manifest.speech_clip_path(speech_dir, shot_index)
        with open(path, "w") as f:
            f.write(f"{self.voice}:{text}")
        return SpeechClipResult(path=path, duration_s=0.4, offset_s=offset_s, cost=0.001)

    monkeypatch.setattr(SpeechStrategy, "generate", generate)
    return asked


def cast(d, speakers, voices):
    (d / "speakers.json").write_text(json.dumps(
        {"assignments": {str(i): {"character": c} for i, c in speakers.items()}}))
    (d / "voice_map.json").write_text(json.dumps(voices))


def speak(d):
    return decode.run_speech(args_for(d), SpeechStrategy(voice="Fallback"))


def heard(d, line):
    with open(manifest.speech_clip_path(manifest.speech_dir(str(d)), line)) as f:
        return f.read()


def test_a_recast_voice_replaces_the_finished_lines_it_changes_and_no_others(tmp_path, tts):
    write_film(tmp_path, dialog=LINES)
    cast(tmp_path, {0: "ann", 1: "bob"}, {"ann": "Old", "bob": "Same"})
    speak(tmp_path)
    cast(tmp_path, {0: "ann", 1: "bob"}, {"ann": "New", "bob": "Same"})
    tts.clear()

    assert speak(tmp_path).exit_code == 0
    assert heard(tmp_path, 0) == "New:One."
    assert tts == [(0, "New", "One.")]   # the unchanged line is not paid for again


def test_a_line_given_to_another_speaker_is_spoken_in_that_ones_voice(tmp_path, tts):
    write_film(tmp_path, dialog=LINES)
    cast(tmp_path, {0: "ann", 1: "bob"}, {"ann": "A", "bob": "B"})
    speak(tmp_path)
    cast(tmp_path, {0: "bob", 1: "bob"}, {"ann": "A", "bob": "B"})
    speak(tmp_path)
    assert heard(tmp_path, 0) == "B:One."


def test_a_finished_line_whose_words_changed_is_spoken_again(tmp_path, tts):
    """The encode fingerprint covers shot times and the number of lines, never the words."""
    write_film(tmp_path, dialog=LINES)
    speak(tmp_path)
    speak(tmp_path)   # on ec3e203 only a second run stamped the file with its encode
    write_film(tmp_path, dialog=[{**LINES[0], "text": "Changed."}, LINES[1]])
    speak(tmp_path)
    assert heard(tmp_path, 0) == "Fallback:Changed."


def test_an_old_voice_is_not_left_marked_done_when_the_new_one_cannot_be_made(tmp_path, tts, monkeypatch):
    write_film(tmp_path, dialog=LINES)
    cast(tmp_path, {0: "ann"}, {"ann": "Old"})
    speak(tmp_path)
    cast(tmp_path, {0: "ann"}, {"ann": "New"})
    monkeypatch.setattr(SpeechStrategy, "generate", lambda self, *a: None)

    assert speak(tmp_path).incomplete == [0]
    with open(manifest.speech_progress_path(str(tmp_path))) as f:
        progress = json.load(f)
    assert progress["completed"] == [1] and "0" not in progress["clips"]


def test_a_speech_file_nothing_vouches_for_is_not_adopted(tmp_path, tts):
    """Deleting only speech_progress.json used to bring every old voice back."""
    write_film(tmp_path, dialog=LINES)
    cast(tmp_path, {0: "ann"}, {"ann": "Old"})
    speak(tmp_path)
    os.remove(manifest.speech_progress_path(str(tmp_path)))
    cast(tmp_path, {0: "ann"}, {"ann": "New"})
    speak(tmp_path)
    assert heard(tmp_path, 0) == "New:One."


# ------------------------------------------------------------------ resume

class Fake(GenerationStrategy):
    """Writes a file per shot and remembers which shots it was asked for."""

    name = "fake"

    def __init__(self):
        self.asked = []

    def generate(self, prompt, clips_dir, idx, *a, **kw):
        self.asked.append(idx)
        path = manifest.clip_path(clips_dir, idx)
        with open(path, "w") as f:
            f.write(prompt)
        return [ClipResult(path=path, actual_duration_s=1.0, cost=0.01)]


@needs_ffmpeg
@pytest.mark.parametrize("cut", ["short but playable", "unreadable"])
def test_a_clip_cut_off_while_it_was_being_written_is_not_adopted(tmp_path, monkeypatch, cut):
    """A stop signals the whole process group, ffmpeg included, which then closes the file early:
    a playable short clip. A hard kill leaves one nothing can read."""
    raw = make_clip(str(tmp_path / "raw.mp4"), 1.0)
    clips = tmp_path / "clips"
    clips.mkdir()
    strategy = object.__new__(RunPodLtx25Strategy)
    strategy._session = SimpleNamespace(
        submit_workflow=lambda *a, **k: {"outputs": {"33": {"images": [{"filename": "x.mp4"}]}}},
        download_output=lambda f: open(raw, "rb").read(), pod_start_time=None, gpu_hourly_rate=0.5,
        free_vram=lambda: None)
    real_run = subprocess.run

    def stopped(cmd, **kw):
        if cmd[0] != "ffmpeg":
            return real_run(cmd, **kw)
        if cut == "unreadable":
            with open(cmd[-1], "wb") as f:
                f.write(b"half a clip")
        else:
            real_run([*cmd[:-1], "-t", "0.2", cmd[-1]], check=True, **kw)
        raise SystemExit(143)

    monkeypatch.setattr("strategies_video.subprocess.run", stopped)
    with pytest.raises(SystemExit):
        strategy._attempt_one_clip("a door", str(clips), "0000.mp4", 25, 0)
    assert manifest.existing_clip_parts(str(clips), 0, 1) == []

    monkeypatch.setattr("strategies_video.subprocess.run", real_run)   # the resume makes it whole
    assert strategy._attempt_one_clip("a door", str(clips), "0000.mp4", 25, 0).actual_duration_s > 0.9
    assert len(manifest.existing_clip_parts(str(clips), 0, 1)) == 1


def test_a_finished_shot_whose_clip_is_gone_is_rendered_again(tmp_path):
    write_film(tmp_path)
    assert decode.run_decode(args_for(tmp_path), Fake()).exit_code == 0
    lost = manifest.clip_path(manifest.clips_dir(str(tmp_path), "fake"), 1)
    os.remove(lost)

    again = Fake()
    assert decode.run_decode(args_for(tmp_path), again).exit_code == 0
    assert again.asked == [1]
    assert os.path.exists(lost)


def test_a_first_runs_progress_is_refused_for_another_encode(tmp_path):
    """A new progress file was not stamped with its encode, so the next run stamped it with whatever
    encode was there by then. Only a newer shots.json gave it away, and a copied one keeps its date."""
    write_film(tmp_path)
    decode.run_decode(args_for(tmp_path), Fake())
    write_film(tmp_path, seconds=2.0)
    os.utime(tmp_path / "shots.json", (1, 1))
    with pytest.raises(SystemExit):
        decode.run_decode(args_for(tmp_path), Fake())


def test_a_second_decode_of_the_same_run_dir_is_refused(tmp_path):
    """Two at once render, and pay for, the same shots, and overwrite each other's progress file."""
    write_film(tmp_path)
    first = subprocess.Popen([sys.executable, "-c", textwrap.dedent(f"""
        import sys, time
        sys.path[:0] = [{REPO!r}, {os.path.join(REPO, 'tests')!r}]
        from test_bug_hunt_0029 import Fake, args_for
        import decode
        class Slow(Fake):
            def generate(self, *a, **kw):
                print("rendering", flush=True)
                time.sleep(60)
        decode.run_decode(args_for({str(tmp_path)!r}), Slow())
        """)], stdout=subprocess.PIPE, text=True)
    try:
        assert any("rendering" == line.strip() for line in first.stdout)
        second = Fake()
        with pytest.raises(SystemExit) as e:
            decode.run_decode(args_for(tmp_path), second)
        assert e.value.code not in (0, None) and second.asked == []
    finally:
        first.kill()
        first.wait()
    assert decode.run_decode(args_for(tmp_path), Fake()).exit_code == 0   # a dead one's lock is free


def test_a_finished_clip_is_rendered_again_when_its_shot_description_changed(tmp_path):
    write_film(tmp_path)
    decode.run_decode(args_for(tmp_path), Fake())
    write_film(tmp_path, action="a window breaks")
    again = Fake()
    with pytest.raises(SystemExit):   # rendering them again is paid, so it waits for the flag
        decode.run_decode(args_for(tmp_path), again)
    assert again.asked == []
    decode.run_decode(args_for(tmp_path, changed_shots="render"), again)
    assert again.asked == [0, 1, 2]


def test_clips_left_by_an_earlier_encode_are_not_adopted(tmp_path):
    clips = manifest.clips_dir(str(tmp_path), "fake")
    make = manifest.clip_path(clips, 0)
    os.makedirs(clips)
    if shutil.which("ffmpeg"):
        make_clip(make)
    os.utime(make, (1, 1))
    write_film(tmp_path)
    strategy = Fake()
    decode.run_decode(args_for(tmp_path), strategy)
    assert 0 in strategy.asked


def test_one_failed_keyframe_draw_does_not_lose_the_characters_face(tmp_path):
    class Flaky:
        id = "flaky"
        calls = 0

        def make_keyframe(self, *a):
            self.calls += 1
            if self.calls == 1:
                raise keyframes.KeyframeError("the pod dropped one request")
            return b"png"

    sheet = keyframes.Sheet("ann", b"sheet", 0, np.ones(1), None)
    jobs = [keyframes.KeyframeJob(i, ("ann",), "a door") for i in range(2)]
    drawn, failed = keyframes.make_keyframes(
        jobs, keyframes.SheetSet({"ann": sheet}, {}), Flaky(), keyframes.DiskCache(str(tmp_path)), (64, 32))
    assert sorted(drawn) == [0, 1] and failed == {}


# ------------------------------------------------------------------- stitch

def rendered(d, shots=3, parts=None, **kw):
    """A run dir with every shot's clip made and recorded. ``parts``: {shot: number of clips}."""
    write_film(d, shots=shots, **kw)
    clips = manifest.clips_dir(str(d), "fake")
    meta = {}
    for i in range(shots):
        n = (parts or {}).get(i, 1)
        names = [manifest.clip_filename(i, None if n == 1 else p + 1) for p in range(n)]
        for name in names:
            make_clip(os.path.join(clips, name), 1.0 / n)
        meta[str(i)] = [{"path": name, "duration_s": 1.0 / n} for name in names]
    save_progress(d, "decode_progress_fake.json", completed=list(range(shots)), clips=meta)
    return clips


def save_progress(d, name, **data):
    (d / name).write_text(json.dumps(
        {"failed": [], "encode_fingerprint": manifest.encode_fingerprint(str(d)), **data}))


def film_of(d, audio=None):
    return manifest.reconstructed_path(str(d), "fake", audio)


def do_stitch(d, **kw):
    stitch.stitch_clips(args_for(d, strategy="fake", **kw))


@needs_ffmpeg
def test_a_shot_with_no_clip_stops_the_stitch_unless_allowed(tmp_path, capsys):
    """It used to be left out, the next shot slowed down to cover it, and the exit code 0."""
    clips = rendered(tmp_path)
    os.remove(manifest.clip_path(clips, 1))
    with pytest.raises(SystemExit) as e:
        do_stitch(tmp_path)
    assert e.value.code not in (0, None)
    assert not os.path.exists(film_of(tmp_path))
    assert "1 of 3 shots" in f"{e.value.code}{capsys.readouterr().out}"

    do_stitch(tmp_path, allow_missing=True)
    assert manifest.probe_duration(film_of(tmp_path)) == pytest.approx(3.0, abs=0.1)


@needs_ffmpeg
def test_a_split_shot_missing_one_part_stops_the_stitch(tmp_path):
    clips = rendered(tmp_path, parts={1: 2})
    os.remove(manifest.clip_path(clips, 1, 2))
    with pytest.raises(SystemExit) as e:
        do_stitch(tmp_path)
    assert e.value.code not in (0, None)


@needs_ffmpeg
@pytest.mark.parametrize("stale", ["decode_progress_fake.json", "speech_progress.json"])
def test_clips_or_speech_of_another_encode_are_not_put_in_the_film(tmp_path, stale):
    rendered(tmp_path, dialog=LINES)
    os.makedirs(manifest.speech_dir(str(tmp_path)))
    ffmpeg("-f", "lavfi", "-i", "sine=880:d=0.4", manifest.speech_clip_path(manifest.speech_dir(str(tmp_path)), 0))
    save_progress(tmp_path, "speech_progress.json", completed=[0], clips={"0": {"path": "0000-00.mp3"}})
    data = json.loads((tmp_path / stale).read_text())
    (tmp_path / stale).write_text(json.dumps({**data, "encode_fingerprint": "another"}))

    with pytest.raises(SystemExit) as e:
        do_stitch(tmp_path, speech_voice="auto")
    assert e.value.code not in (0, None)
    assert not os.path.exists(film_of(tmp_path))


@needs_ffmpeg
def test_more_speech_lines_than_the_open_file_limit_still_mix(tmp_path, monkeypatch):
    """ffmpeg opens every line at once. 1,413 lines do not fit Linux's usual limit of 1,024, and the
    mix comes after the hours-long picture encode."""
    n = 250
    write_film(tmp_path, dialog=[{"text": "x", "start_s": i * 0.01, "end_s": i * 0.01 + 0.1} for i in range(n)])
    speech = tmp_path / "speech"
    speech.mkdir()
    ffmpeg("-f", "lavfi", "-i", "sine=440:d=0.05", speech / "a.mp3")
    shots, dialog = manifest.load_shots(str(tmp_path))
    _, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    real_run = subprocess.run

    def limited_run(*args, **kwargs):
        # Apply the cap in the child process only so pytest's own open fds cannot make this flaky.
        kwargs.setdefault("preexec_fn", lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (200, hard)))
        return real_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", limited_run)
    track = stitch._stitch_speech_global(shots, str(speech), str(tmp_path),
                                         {"clips": {str(i): {"path": "a.mp3"} for i in range(n)}}, dialog)
    assert manifest.probe_duration(track) == pytest.approx(3.0, abs=0.05)


@needs_ffmpeg
def test_lines_mixed_in_batches_land_where_one_mix_puts_them(tmp_path, monkeypatch):
    n, film = 23, 12.0
    write_film(tmp_path, shots=1, seconds=film, dialog=[
        {"text": "x", "start_s": 0.137 + i * 0.5, "end_s": i * 0.5 + 0.8} for i in range(n)])
    speech = tmp_path / "speech"
    speech.mkdir()
    clips = {}
    for i in range(n):   # each line longer than its gap, so lines overlap across a batch's edge too
        ffmpeg("-f", "lavfi", "-i", f"sine={300 + 40 * i}:d=0.7", speech / f"{i}.mp3")
        clips[str(i)] = {"path": f"{i}.mp3"}
    shots, dialog = manifest.load_shots(str(tmp_path))

    def mix(batch):
        monkeypatch.setattr(stitch, "SPEECH_MIX_BATCH", batch, raising=False)
        track = stitch._stitch_speech_global(shots, str(speech), str(tmp_path), {"clips": clips}, dialog)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(track), "-f", "s16le", "-"],
                             check=True, capture_output=True).stdout
        return np.frombuffer(raw, np.int16).astype(int)

    whole, batched = mix(1000), mix(5)
    assert whole.size == batched.size and np.abs(whole).max() > 1000
    assert np.abs(whole - batched).max() <= 2   # rounding to 16 bits


def interrupt(monkeypatch, marker):
    """Stop the stitch half way through the first ffmpeg call whose context has ``marker``."""
    real = stitch._run_ffmpeg

    def run(cmd, context):
        if marker not in context:
            return real(cmd, context)
        with open(cmd[-1], "wb") as f:
            f.write(b"half")
        raise KeyboardInterrupt

    monkeypatch.setattr(stitch, "_run_ffmpeg", run)
    return lambda: monkeypatch.setattr(stitch, "_run_ffmpeg", real)


@needs_ffmpeg
@pytest.mark.parametrize("step", ["trim adjust", "native audio extract", "single-clip audio adjust"])
def test_a_stitch_stopped_half_way_can_be_run_again(tmp_path, monkeypatch, step):
    clips = rendered(tmp_path)
    for i in range(3):
        make_clip(manifest.clip_path(clips, i), 1.4)   # longer than its shot, so it is trimmed
    undo = interrupt(monkeypatch, step)
    with pytest.raises(KeyboardInterrupt):
        do_stitch(tmp_path, audio_strategy="native")
    undo()
    do_stitch(tmp_path, audio_strategy="native")
    assert manifest.probe_duration(film_of(tmp_path, "native")) == pytest.approx(3.0, abs=0.1)


@needs_ffmpeg
def test_half_extracted_sound_is_not_taken_for_the_whole_of_it(tmp_path, monkeypatch):
    clips = rendered(tmp_path)
    real = stitch._run_ffmpeg

    def cut_short(cmd, context):
        if "native audio extract" not in context:
            return real(cmd, context)
        real([*cmd[:-1], "-t", "0.2", cmd[-1]], context)
        raise KeyboardInterrupt

    monkeypatch.setattr(stitch, "_run_ffmpeg", cut_short)
    groups = [({"index": 0}, [manifest.clip_path(clips, 0)])]
    with pytest.raises(KeyboardInterrupt):
        stitch.extract_native_audio(str(tmp_path), groups)
    monkeypatch.setattr(stitch, "_run_ffmpeg", real)
    stitch.extract_native_audio(str(tmp_path), groups)
    assert manifest.probe_duration(str(tmp_path / "audio" / "native" / "0000.flac")) == pytest.approx(1.0, abs=0.05)


@needs_ffmpeg
def test_a_film_that_could_not_be_given_its_sound_is_not_a_success(tmp_path, monkeypatch):
    rendered(tmp_path)
    real = stitch._run_ffmpeg

    def run(cmd, context):
        if "final audio/video mux" in context:
            raise RuntimeError("disk full")
        return real(cmd, context)

    monkeypatch.setattr(stitch, "_run_ffmpeg", run)
    with pytest.raises((RuntimeError, SystemExit)):
        do_stitch(tmp_path, audio_strategy="native")
    assert os.path.exists(film_of(tmp_path, "native"))   # the hours-long picture encode is kept


# -------------------------------------------------------------- the spend cap

def test_a_decode_does_not_outlive_the_supervisor_that_caps_it(tmp_path):
    """capped_run runs decode in its own session. Killed outright (out of memory, kill -9), it left
    decode rendering with nobody counting the money."""
    write_film(tmp_path, shots=1)
    child = textwrap.dedent(f"""
        import os, sys, time
        sys.path.insert(0, {REPO!r})
        import decode
        decode.load_env = lambda: None
        decode.SUPERVISOR_POLL_S = 0.2
        def render(*a):
            print("child", os.getpid(), flush=True)
            time.sleep(120)
        decode.run_decode = render
        decode.VIDEO_STRATEGIES  # the strategy itself is never built for real
        decode.FalSeedanceStrategy = lambda: None
        sys.argv = ["decode.py", {str(tmp_path)!r}, "--strategy", "fal-seedance"]
        decode.main()
        """)
    supervisor = textwrap.dedent(f"""
        import sys
        sys.path[:0] = [{REPO!r}, {os.path.join(REPO, 'tools')!r}]
        import capped_run
        capped_run.account.balance = lambda: 50.0
        capped_run.account.list_pods = lambda: []
        sys.argv = ["capped_run", "--cap", "5", "--output-dir", {str(tmp_path)!r}, "--",
                    sys.executable, "-c", {child!r}]
        capped_run.main()
        """)
    p = subprocess.Popen([sys.executable, "-c", supervisor], stdout=subprocess.PIPE, text=True)
    pid = None
    try:
        pid = next(int(line.split()[1]) for line in p.stdout if line.startswith("child "))
        p.send_signal(signal.SIGKILL)
        p.wait()
        deadline = time.time() + 15
        while time.time() < deadline and _alive(pid):
            time.sleep(0.1)
        assert not _alive(pid)
    finally:
        if pid and _alive(pid):
            os.kill(pid, signal.SIGKILL)


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
