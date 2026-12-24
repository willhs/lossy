#!/usr/bin/env python3
"""Tests for pipeline.py orchestrator."""

import argparse
import pytest
from unittest.mock import patch, MagicMock
from pipeline import build_commands


@pytest.fixture
def base_args():
    return argparse.Namespace(
        video="media/film.mp4",
        output="output/film",
        strategy="fal-seedance",
        audio_strategy=None,
        speech_voice=None,
        detector=None,
        threshold=None,
        start_index=None,
        limit=None,
        skip=None,
        dry_run=False,
        unsupervised=False,
    )


class TestBuildCommands:
    def test_basic_commands(self, base_args):
        cmds = build_commands(base_args)
        assert "encode1" in cmds
        assert "encode2" in cmds
        assert "decode" in cmds
        assert "stitch" in cmds

    def test_encode1_has_video_and_output(self, base_args):
        cmds = build_commands(base_args)
        cmd = cmds["encode1"]
        assert "encode.py" in cmd[1]
        assert "stage1" in cmd
        assert "media/film.mp4" in cmd
        assert "-o" in cmd
        assert "output/film" in cmd

    def test_encode2_has_output_dir(self, base_args):
        cmds = build_commands(base_args)
        cmd = cmds["encode2"]
        assert "encode.py" in cmd[1]
        assert "stage2" in cmd
        assert "output/film" in cmd

    def test_decode_has_strategy(self, base_args):
        cmds = build_commands(base_args)
        cmd = cmds["decode"]
        assert "decode.py" in cmd[1]
        assert "--strategy" in cmd
        assert "fal-seedance" in cmd
        assert "--stitch" not in cmd

    def test_stitch_has_strategy_and_flag(self, base_args):
        cmds = build_commands(base_args)
        cmd = cmds["stitch"]
        assert "decode.py" in cmd[1]
        assert "--strategy" in cmd
        assert "fal-seedance" in cmd
        assert "--stitch" in cmd

    def test_optional_detector(self, base_args):
        base_args.detector = "content"
        cmds = build_commands(base_args)
        assert "-d" in cmds["encode1"]
        assert "content" in cmds["encode1"]

    def test_optional_threshold(self, base_args):
        base_args.threshold = 3.5
        cmds = build_commands(base_args)
        assert "-t" in cmds["encode1"]
        assert "3.5" in cmds["encode1"]

    def test_optional_limit(self, base_args):
        base_args.limit = 10
        cmds = build_commands(base_args)
        assert "--limit" in cmds["encode2"]
        assert "10" in cmds["encode2"]
        assert "--limit" in cmds["decode"]
        assert "10" in cmds["decode"]

    def test_the_stitch_covers_the_shots_decode_was_asked_for(self, base_args):
        """It refuses a scope with clips missing, so it must not be given a wider one (research 0064)."""
        base_args.start_index, base_args.limit = 5, 10
        cmds = build_commands(base_args)
        for stage in ("decode", "stitch"):
            assert " ".join(cmds[stage]).endswith("--start-index 5 --limit 10")

    def test_optional_start_index(self, base_args):
        base_args.start_index = 5
        cmds = build_commands(base_args)
        assert "--start-index" in cmds["decode"]
        assert "5" in cmds["decode"]

    def test_build_commands_with_audio(self, base_args):
        base_args.audio_strategy = "elevenlabs"
        commands = build_commands(base_args)
        assert "audio" in commands
        audio_cmd = commands["audio"]
        assert "--audio" in audio_cmd
        assert "--audio-strategy" in audio_cmd
        assert "elevenlabs" in audio_cmd

    def test_stitch_includes_audio_strategy(self, base_args):
        base_args.audio_strategy = "elevenlabs"
        commands = build_commands(base_args)
        stitch_cmd = commands["stitch"]
        assert "--audio-strategy" in stitch_cmd
        assert "elevenlabs" in stitch_cmd

    def test_build_commands_with_speech(self, base_args):
        base_args.speech_voice = "Roger"
        commands = build_commands(base_args)
        assert "speech" in commands
        speech_cmd = commands["speech"]
        assert "--speech" in speech_cmd
        assert "--speech-voice" in speech_cmd
        assert "Roger" in speech_cmd

    def test_stitch_includes_speech_voice(self, base_args):
        base_args.speech_voice = "Roger"
        commands = build_commands(base_args)
        stitch_cmd = commands["stitch"]
        assert "--speech-voice" in stitch_cmd
        assert "Roger" in stitch_cmd

    def test_speech_skipped_when_no_voice(self, base_args):
        """Speech stage auto-skipped when --speech-voice not provided."""
        from pipeline import STAGES
        assert "speech" in STAGES
        # base_args has speech_voice=None, so speech gets auto-skipped

    def test_build_commands_runpod_keep_pod(self, base_args):
        """Decode command gets --keep-pod when runpod-wan + runpod-mmaudio."""
        base_args.strategy = "runpod-wan"
        base_args.audio_strategy = "runpod-mmaudio"
        commands = build_commands(base_args)
        assert "--keep-pod" in commands["decode"]

    def test_build_commands_no_keep_pod_without_runpod_audio(self, base_args):
        """No --keep-pod when audio strategy is not runpod-mmaudio."""
        base_args.strategy = "runpod-wan"
        base_args.audio_strategy = "elevenlabs"
        commands = build_commands(base_args)
        assert "--keep-pod" not in commands["decode"]

    def test_build_commands_runpod_mmaudio_audio(self, base_args):
        """Audio command uses runpod-mmaudio."""
        base_args.audio_strategy = "runpod-mmaudio"
        commands = build_commands(base_args)
        assert "runpod-mmaudio" in commands["audio"]


class TestRunPipeline:
    @patch("pipeline.subprocess.run")
    def test_all_stages_run_in_order(self, mock_run, base_args):
        mock_run.return_value = MagicMock(returncode=0)
        from pipeline import run_pipeline
        run_pipeline(base_args)
        assert mock_run.call_count == 4

    @patch("pipeline.subprocess.run")
    def test_stops_on_failure(self, mock_run, base_args):
        mock_run.side_effect = [
            MagicMock(returncode=0),
            MagicMock(returncode=1),
        ]
        from pipeline import run_pipeline
        with pytest.raises(SystemExit) as exc:
            run_pipeline(base_args)
        assert exc.value.code == 1
        assert mock_run.call_count == 2

    @patch("pipeline.subprocess.run")
    def test_skip_stages(self, mock_run, base_args):
        mock_run.return_value = MagicMock(returncode=0)
        base_args.skip = ["encode1", "encode2"]
        from pipeline import run_pipeline
        run_pipeline(base_args)
        assert mock_run.call_count == 2

    def test_dry_run_no_subprocess(self, base_args, capsys):
        base_args.dry_run = True
        from pipeline import run_pipeline
        run_pipeline(base_args)
        output = capsys.readouterr().out
        assert "[dry-run]" in output
        assert "encode.py" in output
        assert "decode.py" in output


# ---------------------------------------------------------------------------
# A first run from a fresh clone: fail before any spend, report what happened
# ---------------------------------------------------------------------------

KEY_VARS = ("GEMINI_API_KEY", "FAL_KEY", "FAL_KEY_ID", "FAL_KEY_SECRET",
            "RUNPOD_API_KEY", "REPLICATE_API_TOKEN", "LOSSY_GEMINI_BACKEND")


@pytest.fixture
def stranger(monkeypatch, tmp_path):
    """No keys, no .env, no `fal auth login`; every tool installed."""
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("FAL_HOME_DIR", str(tmp_path / "fal"))
    monkeypatch.setattr("pipeline.load_env", lambda: None)
    monkeypatch.setattr("pipeline.shutil.which", lambda name: f"/usr/bin/{name}")


def _run_main(monkeypatch, *argv):
    import pipeline
    monkeypatch.setattr("sys.argv", ["pipeline.py", "media/film.mp4", *argv])
    pipeline.main()


@patch("pipeline.subprocess.run")
def test_missing_keys_stop_before_any_stage(mock_run, stranger, monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc:
        _run_main(monkeypatch, "--strategy", "fal-seedance", "--audio-strategy", "runpod-mmaudio")
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "nothing was spent" in out
    assert "GEMINI_API_KEY" in out and "$1" in out
    assert "FAL_KEY" in out and "$0.02 per second" in out
    assert "RUNPOD_API_KEY" in out and "GPU" in out
    mock_run.assert_not_called()


@patch("pipeline.subprocess.run")
def test_skipped_stages_need_no_key(mock_run, stranger, monkeypatch, tmp_path):
    mock_run.return_value = MagicMock(returncode=0)
    monkeypatch.setenv("FAL_KEY", "x")
    _run_main(monkeypatch, "--strategy", "fal-seedance", "-o", str(tmp_path),
              "--skip", "encode1", "encode2")
    assert mock_run.call_count == 2


@patch("pipeline.subprocess.run")
def test_vertex_needs_no_gemini_key(mock_run, stranger, monkeypatch, tmp_path):
    mock_run.return_value = MagicMock(returncode=0)
    monkeypatch.setenv("LOSSY_GEMINI_BACKEND", "vertex")
    monkeypatch.setenv("FAL_KEY_ID", "x")
    monkeypatch.setenv("FAL_KEY_SECRET", "y")
    _run_main(monkeypatch, "--strategy", "fal-seedance", "-o", str(tmp_path))
    assert mock_run.call_count == 4


@patch("pipeline.subprocess.run")
def test_missing_ffmpeg_is_named(mock_run, stranger, monkeypatch, capsys):
    monkeypatch.setattr("pipeline.shutil.which", lambda name: None)
    with pytest.raises(SystemExit):
        _run_main(monkeypatch, "--strategy", "fal-seedance", "--skip", "encode2", "decode")
    assert "ffmpeg" in capsys.readouterr().out
    mock_run.assert_not_called()


def test_ab_only_strategy_is_not_offered(stranger, monkeypatch, capsys):
    """It can only run from decode.py --ab-manifest, so it would fail after encode was paid for."""
    with pytest.raises(SystemExit) as exc:
        _run_main(monkeypatch, "--strategy", "runpod-ltx25-ingredients", "--dry-run")
    assert exc.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_costs_include_video_and_speech(tmp_path):
    import json
    from pipeline import aggregate_costs
    (tmp_path / "decode_progress_fal-seedance.json").write_text(
        json.dumps({"total_cost_estimate": 0.24, "completed": [0]}))
    (tmp_path / "speech_progress.json").write_text(
        json.dumps({"total_cost_estimate": 0.01, "completed": [0]}))
    costs = aggregate_costs(str(tmp_path), "fal-seedance", None, [])
    assert costs["total_cost_estimate"] == 0.25


def test_summary_names_the_file_stitch_wrote(base_args, tmp_path, capsys):
    from pipeline import print_summary
    base_args.output = str(tmp_path)
    base_args.audio_strategy = "elevenlabs"
    written = tmp_path / f"{tmp_path.name}_reconstructed_fal-seedance+elevenlabs.mp4"
    written.write_bytes(b"x")
    print_summary([("stitch", 1.0, "ok")], base_args)
    assert f"Reconstructed video: {written}" in capsys.readouterr().out


def test_summary_claims_no_video_after_a_failure(base_args, tmp_path, capsys):
    from pipeline import print_summary
    base_args.output = str(tmp_path)
    print_summary([("encode1", 1.0, "FAILED")], base_args)
    assert "Reconstructed video" not in capsys.readouterr().out


@patch("pipeline.subprocess.run")
def test_runpod_without_ssh_key_stops_before_any_stage(mock_run, stranger, monkeypatch, capsys):
    """RunPod needs an ssh key too, and only decode would have found that out."""
    import pod_ssh

    def no_key():
        raise pod_ssh.SshKeyError("no ssh private key for RunPod pods")

    monkeypatch.setattr(pod_ssh, "resolve_ssh_identity", no_key)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("RUNPOD_API_KEY", "x")
    with pytest.raises(SystemExit):
        _run_main(monkeypatch, "--strategy", "runpod-ltx25")
    assert "no ssh private key" in capsys.readouterr().out
    mock_run.assert_not_called()


@patch("pipeline.subprocess.run")
def test_keys_from_the_env_file_count(mock_run, stranger, monkeypatch, tmp_path):
    mock_run.return_value = MagicMock(returncode=0)
    monkeypatch.setattr("pipeline.load_env", lambda: monkeypatch.setenv("FAL_KEY", "x"))
    _run_main(monkeypatch, "--strategy", "fal-seedance", "-o", str(tmp_path),
              "--skip", "encode1", "encode2")
    assert mock_run.call_count == 2
