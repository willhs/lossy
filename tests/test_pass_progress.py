"""PassProgress / FailureStop: the one home for a pass's resume state and its stop.

Covers the module itself and the two drifts it fixed in the run loops: the audio
pass saving only every 5th clip, and the speech pass leaving a line in ``failed``
after it succeeded on a later run.
"""

import argparse
import json
from unittest.mock import MagicMock

import pytest

import manifest
from clip_types import AudioClipResult
from pass_progress import FailureStop, PassProgress


def _write_shots(tmp_path, shots, dialog=()):
    (tmp_path / "shots.json").write_text(json.dumps(
        {"format": "v2", "shots": list(shots), "dialog": list(dialog)}))


def _shot(i, sound="Ambient room noise, faint clinking."):
    return {"index": i, "start_s": i * 3.0, "end_s": i * 3.0 + 3.0, "duration_s": 3.0,
            "description": {"sound": sound}}


FRESH = {"completed": [], "failed": [], "total_cost_estimate": 0.0, "clips": {}}


# ---------------------------------------------------------------------------
# PassProgress
# ---------------------------------------------------------------------------

class TestPassProgressLoad:
    def test_no_file_starts_fresh_with_its_own_copy(self, tmp_path):
        _write_shots(tmp_path, [_shot(0)])
        a = PassProgress.load(str(tmp_path / "p.json"), str(tmp_path), "p", fresh=FRESH)
        a.fail(3)
        b = PassProgress.load(str(tmp_path / "q.json"), str(tmp_path), "q", fresh=FRESH)
        assert b.data["failed"] == []  # the fresh template was not shared

    def test_fills_keys_an_older_file_lacks(self, tmp_path):
        _write_shots(tmp_path, [_shot(0)])
        path = tmp_path / "p.json"
        path.write_text(json.dumps({"completed": [0], "failed": [], "total_cost_estimate": 1.0}))
        run = PassProgress.load(str(path), str(tmp_path), "p",
                                fresh={**FRESH, "skipped": []})
        assert run.data["skipped"] == [] and run.data["clips"] == {}
        assert run.done == {0}
        assert run.data["encode_fingerprint"] == manifest.encode_fingerprint(str(tmp_path))

    def test_refuses_progress_from_a_different_encode(self, tmp_path):
        _write_shots(tmp_path, [_shot(0)])
        path = tmp_path / "p.json"
        path.write_text(json.dumps({**FRESH, "encode_fingerprint": "not-this-one"}))
        with pytest.raises(SystemExit) as e:
            PassProgress.load(str(path), str(tmp_path), "p", fresh=FRESH)
        assert e.value.code == 1

    def test_a_rejected_layout_is_ignored(self, tmp_path):
        _write_shots(tmp_path, [_shot(0)])
        path = tmp_path / "p.json"
        path.write_text(json.dumps({**FRESH, "completed": [0, 1], "encode_fingerprint": "old"}))
        run = PassProgress.load(str(path), str(tmp_path), "p", fresh={**FRESH, "format": "v2"},
                                accept=lambda d: d.get("format") == "v2")
        assert run.done == set() and run.data["format"] == "v2"


class TestPassProgressRecords:
    def _run(self):
        return PassProgress("", {"completed": [], "failed": [7], "total_cost_estimate": 0.0,
                                 "clips": {}})

    def test_success_clears_an_earlier_failure(self):
        run = self._run()
        run.succeed(7, [AudioClipResult(path="/x/0007.flac", actual_duration_s=2.0, cost=0.5)])
        assert run.data["completed"] == [7] and run.data["failed"] == []
        assert run.data["clips"]["7"] == [{"path": "0007.flac", "duration_s": 2.0}]
        assert run.data["total_cost_estimate"] == 0.5

    def test_completing_twice_lists_once(self):
        run = self._run()
        run.complete(3)
        run.complete(3)
        assert run.data["completed"] == [3]

    def test_failure_is_listed_once(self):
        run = self._run()
        run.fail(7)
        run.fail(8)
        run.fail(8)
        assert run.data["failed"] == [7, 8]

    def test_save_writes_the_data(self, tmp_path):
        run = PassProgress(str(tmp_path / "p.json"), {**FRESH, "completed": [1]})
        run.save()
        assert json.loads((tmp_path / "p.json").read_text())["completed"] == [1]


class TestFailureStop:
    def test_stops_only_on_failures_in_a_row(self):
        stop = FailureStop(3)
        assert not stop.note(False)
        assert not stop.note(False)
        assert not stop.note(True)  # a recovered blip resets the count
        assert not stop.note(False)
        assert not stop.note(False)
        assert stop.note(False)


# ---------------------------------------------------------------------------
# The run loops
# ---------------------------------------------------------------------------

class TestAudioSavesAfterEveryShot:
    """The audio pass used to save every 5th clip, so a run that raised between saves
    lost its finished clips from the file (the video pass's research 0047 G2 fix)."""

    def test_a_shot_finished_before_a_crash_is_in_the_file(self, tmp_path):
        from decode import run_audio

        _write_shots(tmp_path, [_shot(0), _shot(1)])
        strategy = MagicMock()
        strategy.name = "runpod-mmaudio"
        strategy.filters_speech = False
        strategy.uses_music_field = False

        def generate(sound, audio_dir, idx, *a, **kw):
            if idx == 1:
                raise RuntimeError("out of funds")
            return [AudioClipResult(path=f"{audio_dir}/0000.flac", actual_duration_s=3.0, cost=0.1)]

        strategy.generate.side_effect = generate
        args = argparse.Namespace(output_dir=str(tmp_path), start_index=None, limit=None)
        with pytest.raises(RuntimeError):
            run_audio(args, strategy)

        progress = json.loads((tmp_path / "audio_progress_runpod-mmaudio.json").read_text())
        assert progress["completed"] == [0]


class TestSpeechClearsEarlierFailures:
    def _args(self, tmp_path):
        return argparse.Namespace(output_dir=str(tmp_path), start_index=None, limit=None)

    def test_a_line_that_succeeds_on_resume_leaves_failed(self, tmp_path):
        from decode import run_speech

        dialog = [{"text": "Hello", "start_s": 1.0, "end_s": 2.0}]
        _write_shots(tmp_path, [_shot(0)], dialog)
        (tmp_path / "speech").mkdir()
        progress_path = manifest.speech_progress_path(str(tmp_path))
        with open(progress_path, "w") as f:
            json.dump({"format": "v2", "completed": [], "failed": [0, 0],
                       "total_cost_estimate": 0.0, "clips": {},
                       "encode_fingerprint": manifest.encode_fingerprint(str(tmp_path))}, f)

        strategy = MagicMock(voice="Roger")
        strategy.last_rejected_by_policy = False
        strategy.generate.return_value = MagicMock(
            path=str(tmp_path / "speech" / "0000-00.mp3"), cost=0.001)
        run_speech(self._args(tmp_path), strategy)

        with open(progress_path) as f:
            progress = json.load(f)
        assert progress["completed"] == [0]
        assert progress["failed"] == []

    def test_a_line_that_keeps_failing_is_listed_once(self, tmp_path):
        from decode import run_speech

        dialog = [{"text": "Hello", "start_s": 1.0, "end_s": 2.0}]
        _write_shots(tmp_path, [_shot(0)], dialog)
        (tmp_path / "speech").mkdir()
        strategy = MagicMock(voice="Roger")
        strategy.last_rejected_by_policy = False
        strategy.generate.return_value = None

        run_speech(self._args(tmp_path), strategy)
        run_speech(self._args(tmp_path), strategy)  # a resume re-fails it

        with open(manifest.speech_progress_path(str(tmp_path))) as f:
            assert json.load(f)["failed"] == [0]
