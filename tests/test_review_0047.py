"""Research 0047: sceptical review of the 9 Dec fixes (F2-F5, F8 of research 0046) against the
Star Wars IV full run's paths.

Every test here is an OPEN finding, marked ``xfail(strict=True)``: it states the behaviour the
full run needs and fails on today's code. When a fix lands, its test starts passing, strict
xfail turns that into a failure, and the fix removes the marker. No network, no pod, no paid
API: the video/audio strategies and the RunPod account are faked.
"""

import os
import sys
from types import SimpleNamespace

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import capped_run  # noqa: E402
import config  # noqa: E402
import decode  # noqa: E402
from clip_types import ClipResult  # noqa: E402
from strategies_video import GenerationStrategy  # noqa: E402

REVIEW = "research 0047"


def _shots(monkeypatch, n):
    entries = [{"index": i, "duration_s": 2.0, "description": {"action": "A door opens.", "sound": "wind"}}
               for i in range(n)]
    monkeypatch.setattr(decode.manifest, "load_shots", lambda _: (entries, {}))
    monkeypatch.setattr(decode.manifest, "check_encode_fingerprint", lambda *a: True)
    monkeypatch.setattr(decode.time, "sleep", lambda _: None)


def _args(tmp_path):
    return SimpleNamespace(output_dir=str(tmp_path), start_index=0, limit=None)


def _clip(tmp_path, idx):
    return [ClipResult(path=str(tmp_path / f"shot_{idx:04d}.mp4"), actual_duration_s=2.0, cost=0.0)]


# --------------------------------------------------------------------------- G1: F4 x F5

@pytest.mark.xfail(strict=True, reason=f"{REVIEW} G1: a run of MAX_CONSECUTIVE_FAILURES shots that always "
                   "fail stops every resume at the same place, so the shots after it are never tried")
def test_a_cluster_of_always_failing_shots_does_not_wall_off_the_rest_of_the_film(tmp_path, monkeypatch):
    _shots(monkeypatch, 20)
    bad = set(range(3, 3 + decode.MAX_CONSECUTIVE_FAILURES))   # e.g. a scene whose clips wedge two pods each

    class Cluster(GenerationStrategy):
        name = "mock-cluster"

        def generate(self, prompt, clips_dir, idx, duration_s, **kw):
            return [] if idx in bad else _clip(tmp_path, idx)

    first = decode.run_decode(_args(tmp_path), Cluster())
    assert first.exit_code == 1            # stopped early: capped_run relaunches
    second = decode.run_decode(_args(tmp_path), Cluster())   # the relaunch
    # Today the relaunch retries the same 8 shots first, stops again, and 11-19 stay
    # untried; capped_run then counts no progress and ends at exit 4 after --retries + 1.
    assert second.incomplete == sorted(bad), second


# --------------------------------------------------------------------------- G2: crash loses the count

@pytest.mark.xfail(strict=True, reason=f"{REVIEW} G2: run_decode saves progress only every 5th clip and not "
                   "on an exception, so capped_run's new progress check sees an attempt that crashed "
                   "after 1-4 new shots as no progress")
def test_a_decode_that_raises_still_records_the_shots_it_finished(tmp_path, monkeypatch):
    _shots(monkeypatch, 10)

    class DiesAtThree(GenerationStrategy):
        name = "mock-dies"

        def generate(self, prompt, clips_dir, idx, duration_s, **kw):
            if idx == 3:
                raise RuntimeError("out of funds / setup retries exhausted")
            return _clip(tmp_path, idx)

    with pytest.raises(RuntimeError):
        decode.run_decode(_args(tmp_path), DiesAtThree())
    path = decode.manifest.decode_progress_path(str(tmp_path), DiesAtThree.name)
    assert capped_run.done_shots(path) == 3


# --------------------------------------------------------------------------- G3: exit 7 hides a pod

class _Account:
    def balance(self):
        return 5.0

    def list_pods(self):
        return []


@pytest.fixture
def supervised(monkeypatch):
    import signal
    sigs = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    saved = {s: signal.getsignal(s) for s in sigs}

    def install(cmd, *extra):
        monkeypatch.setattr(capped_run, "account", _Account())
        monkeypatch.setattr(capped_run.time, "sleep", lambda s: None)
        monkeypatch.setattr(sys, "argv", ["capped_run", "--cap", "5", "--margin", "0.1", "--no-project",
                                          "--sweep-account", "--poll", "3600", *extra, "--", *cmd])
        return capped_run.main()
    yield install
    for s, h in saved.items():
        signal.signal(s, h)


@pytest.mark.xfail(strict=True, reason=f"{REVIEW} G3: capped_run upgrades rc to 5 (pod not confirmed gone) "
                   "only from rc 0, so exit 7 with a pod still billing reads as 'only exhausted shots left'")
def test_exit_7_with_a_pod_left_up_reports_the_pod(tmp_path, supervised, monkeypatch):
    monkeypatch.setattr(capped_run, "sweep", lambda scope, *a, **k: ["pod-still-up"])
    cmd = [sys.executable, "-c", f"import sys; sys.exit({config.EXIT_ONLY_EXHAUSTED_SHOTS})"]
    assert supervised(cmd, "--retries", "2") == 5


# --------------------------------------------------------------------------- G4: keyframe phase

@pytest.mark.xfail(strict=True, reason=f"{REVIEW} G4: --progress counts completed shots only; the keyframe "
                   "strategy's prepare() draws ~800 klein frames (~2 h) before the first shot, and each "
                   "KeyframePodLost there counts as an attempt without progress")
def test_attempts_that_add_keyframes_count_as_progress(tmp_path, supervised):
    run = tmp_path / "run"
    progress = run / "decode_progress_runpod-ltx25-keyframe.json"
    kdir = run / "keyframes"
    kdir.mkdir(parents=True)
    # Each attempt draws 100 more keyframes and loses its pod (exit 1); the 9th draws the
    # last ones and finishes every shot.
    script = (
        "import json, os, sys\n"
        f"k, p = {str(kdir)!r}, {str(progress)!r}\n"
        "n = len(os.listdir(k))\n"
        "if n < 800:\n"
        "    for i in range(n, n + 100): open(os.path.join(k, f'kf_{i:04d}.png'), 'w').write('x')\n"
        "    sys.exit(1)\n"
        "json.dump({'completed': list(range(10))}, open(p, 'w'))\n")
    # The keyframes sit beside the --progress file, in the run dir (manifest.keyframes_dir).
    rc = supervised([sys.executable, "-c", script], "--retries", "6", "--progress", str(progress))
    assert rc == 0


# --------------------------------------------------------------------------- G5: audio exit code

@pytest.mark.xfail(strict=True, reason=f"{REVIEW} G5: run_audio/run_speech stop on 8 failures in a row but "
                   "main() still exits 0, so capped_run reads a stopped ambience pass as finished")
def test_an_audio_pass_that_stops_early_exits_nonzero(tmp_path, monkeypatch):
    _shots(monkeypatch, 20)

    class DeadAudio:
        name = "mock-dead-audio"
        filters_speech = False
        uses_music_field = False

        def __init__(self, *a, **k):
            pass

        def generate(self, *a, **k):
            return []

    monkeypatch.setattr(decode, "MMAudioStrategy", DeadAudio)
    monkeypatch.setattr(decode, "load_env", lambda: None)
    monkeypatch.setattr(sys, "argv", ["decode.py", str(tmp_path), "--audio", "--audio-strategy", "mmaudio"])
    with pytest.raises(SystemExit) as e:
        decode.main()
    assert e.value.code not in (0, None)


# --------------------------------------------------------------------------- G6: exit 7 too early

@pytest.mark.xfail(strict=True, reason=f"{REVIEW} G6: exit 7 ends supervision after one pass; a shot that "
                   "failed twice 10 s apart for a transient reason (a pod lost on the last shots, a short "
                   "outage) is never tried again unattended. The old exit 1 relaunched for it")
def test_transient_failures_get_one_more_try_before_exit_7(tmp_path, monkeypatch):
    _shots(monkeypatch, 20)
    calls: dict[int, int] = {}

    class LateOutage(GenerationStrategy):
        """Shots 17-19 fail their first two calls (an outage of about a minute), then work."""
        name = "mock-late-outage"

        def generate(self, prompt, clips_dir, idx, duration_s, **kw):
            calls[idx] = calls.get(idx, 0) + 1
            return [] if idx >= 17 and calls[idx] <= 2 else _clip(tmp_path, idx)

    outcome = decode.run_decode(_args(tmp_path), LateOutage())
    assert outcome.incomplete == [], outcome
