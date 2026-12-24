"""decode.py refuses a long RunPod render unless capped_run started it (audit item 5, R9).

Rendering is replaced by a recorder: a test sees either the refusal or that the
run got past it. No network, no pods, no key file.
"""

import json
import sys

import pytest

import config
import decode
from test_capped_run import _Account, capped_run, restore_signal_handlers, run  # noqa: F401

LONG = config.UNSUPERVISED_MAX_CLIPS + 1


@pytest.fixture
def film(tmp_path):
    """An encode dir of `shots` 2-second shots (one clip each), every one with a sound."""
    def make(shots=LONG, duration_s=2.0):
        (tmp_path / "shots.json").write_text(json.dumps({"format": "v2", "dialog": [], "shots": [
            {"index": i, "start_s": i * duration_s, "end_s": (i + 1) * duration_s,
             "duration_s": duration_s,
             "description": {"subjects": ["a door"], "setting": "a hall", "sound": "wind"}}
            for i in range(shots)]}))
        return str(tmp_path)
    return make


@pytest.fixture
def started(monkeypatch):
    """What got past the gate, by the pass that would have rendered it."""
    seen = []

    def record(kind):
        def fake(*args, **kwargs):
            seen.append(kind)
            return decode.DecodeOutcome([], False)
        return fake

    monkeypatch.delenv(config.SUPERVISED_ENV, raising=False)
    monkeypatch.setattr(decode, "load_env", lambda: None)
    for name in ("run_decode", "run_audio", "run_speech"):
        monkeypatch.setattr(decode, name, record(name))
    monkeypatch.setattr(decode, "run_ab_manifest", record("run_ab_manifest"))
    return seen


def decode_cli(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["decode.py", *argv])
    decode.main()


def refusal(monkeypatch, *argv) -> str:
    with pytest.raises(SystemExit) as e:
        decode_cli(monkeypatch, *argv)
    return str(e.value)


@pytest.mark.parametrize("strategy", [n for n in config.VIDEO_STRATEGY_NAMES if n.startswith("runpod-")
                                      and not config.VIDEO_STRATEGIES[n].ab_manifest_only])
def test_a_long_runpod_render_with_no_supervisor_is_refused(film, started, monkeypatch, strategy):
    message = refusal(monkeypatch, film(), "--strategy", strategy)
    assert f"{LONG} clips" in message and "tools/capped_run.py" in message
    assert started == []


def test_clips_count_not_shots(film, started, monkeypatch):
    """A few long shots split into many clips."""
    assert "with no supervisor" in refusal(monkeypatch, film(shots=3, duration_s=90.0))
    assert started == []


@pytest.mark.parametrize("argv", [["--unsupervised"], ["--limit", str(config.UNSUPERVISED_MAX_CLIPS)]],
                         ids=["said so", "short"])
def test_what_runs_without_a_supervisor(film, started, monkeypatch, argv):
    decode_cli(monkeypatch, film(), *argv)
    assert started == ["run_decode"]


def test_capped_run_started_it(film, started, monkeypatch):
    monkeypatch.setenv(config.SUPERVISED_ENV, "1")
    decode_cli(monkeypatch, film())
    assert started == ["run_decode"]


def test_only_the_clips_still_to_render_count(film, started, monkeypatch, tmp_path):
    out = film()
    (tmp_path / "decode_progress_runpod-wan.json").write_text(json.dumps({"completed": [0]}))
    decode_cli(monkeypatch, out)
    assert started == ["run_decode"]


def test_a_per_call_strategy_rents_no_pod_and_is_not_gated(film, started, monkeypatch):
    decode_cli(monkeypatch, film(), "--strategy", "fal-seedance")
    assert started == ["run_decode"]


def test_a_dry_run_is_exempt(film, started, monkeypatch, capsys):
    decode_cli(monkeypatch, film(), "--strategy", "runpod-ltx25", "--dry-run")
    assert "Dry run OK" in capsys.readouterr().out


@pytest.mark.parametrize("flag", ["--audio", "--speech"])
def test_a_dry_run_that_would_really_run_is_refused(film, started, monkeypatch, flag):
    """--dry-run used to be ignored here, so it was a way past the gate that spent money."""
    refusal(monkeypatch, film(), flag, "--audio-strategy", "runpod-mmaudio", "--dry-run")
    assert started == []


def test_a_long_runpod_audio_pass_is_refused(film, started, monkeypatch):
    message = refusal(monkeypatch, film(), "--audio", "--audio-strategy", "runpod-mmaudio")
    assert "with no supervisor" in message and started == []


def test_a_long_ab_manifest_is_refused(film, started, monkeypatch, tmp_path):
    manifest_path = tmp_path / "ab.json"
    manifest_path.write_text(json.dumps({"jobs": [
        {"shot": i, "arm": "a", "seed": 1, "frames": 49, "prompt": "a door"} for i in range(LONG)]}))
    message = refusal(monkeypatch, film(), "--strategy", "runpod-ltx25", "--ab-manifest", str(manifest_path))
    assert "with no supervisor" in message and started == []


def test_the_command_capped_run_starts_passes_the_gate(run, tmp_path):  # noqa: F811
    """The real supervisor, a real child process, the real check: what the full run does."""
    child = ("import argparse, decode; decode.require_supervisor("
             "argparse.Namespace(unsupervised=False, output_dir='x'), 2070)")
    run(_Account(), [sys.executable, "-c", child])
    assert capped_run.main() == 0
