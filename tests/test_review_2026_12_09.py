"""Review 2026-12-09 (research 0046): sceptical review of the 1-8 Dec landings against the
pending Star Wars IV full run (task 0725e309, job 08db840b).

Every test here is an OPEN finding, marked ``xfail(strict=True)``: it states the behaviour the
full run needs and fails on today's code. When a fix lands, its test starts passing, strict
xfail turns that into a failure, and the fix removes the marker. Nothing here touches a
network, a pod or a paid API: Gemini, the RunPod account, the swap engine and the video
strategy are all faked.
"""

import argparse
import json
import os
import signal
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))

import capped_run  # noqa: E402
import config  # noqa: E402
import encode  # noqa: E402
import face_swap  # noqa: E402
from decode import build_character_shot_map  # noqa: E402

REVIEW = "review 2026-12-09"

REGISTRY = {"characters": [
    {"name": "luke_skywalker", "display_name": "Luke Skywalker", "description": "young man, light hair",
     "shots": [10, 11]},
    {"name": "han_solo", "display_name": "Han Solo", "description": "man, dark hair", "shots": [11]},
]}


# --------------------------------------------------------------------------- face swap (0039/0043)

class _Face:
    def __init__(self, x, sim):
        self.box, self.landmarks, self.sim = (x, 100, x + 80, 200), x, sim


class _Engine:
    """A frame lists its faces as (left edge, cosine to the one named character's sheet)."""

    def detect(self, frame):
        return [_Face(x, s) for x, s in frame]

    def embed(self, frame, face):
        return np.array([face.sim])

    def swap_aligned(self, frame, landmarks, identity):
        return [*frame, ("swapped", landmarks)], None


@pytest.mark.xfail(strict=True, reason=f"{REVIEW} F1: a one-name shot has no runner-up, so only the "
                   "0.10 line guards it; research 0043's shot 1321 put Leia's face on a bystander this way")
def test_one_name_shot_does_not_give_the_name_to_a_bystander_who_only_grazes_the_line():
    # Shot 1321's shape: the map names one person; two faces are followed through the shot.
    # The bystander (x=100) is a touch more like the sheet than the turned-away real person
    # (x=600), crosses 0.10 on one frame, and wins by 0.01 -- well inside MIN_MARGIN.
    bystander = [0.06, 0.136, 0.08, 0.09, 0.07]
    real = [0.05, 0.09, 0.07, 0.07, 0.10]
    frames = [[(100, b), (600, r)] for b, r in zip(bystander, real)]
    out, decided, cast = face_swap.swap_shot(frames, _Engine(), {"leia": np.array([1.0])})
    assert cast == {}, f"swapped the bystander: {decided}"


# --------------------------------------------------------------------------- cast pass (0045)

def _encode_dir(tmp_path, keyframes: dict[str, bytes]):
    src = tmp_path / "enc"
    (src / "keyframes").mkdir(parents=True)
    shots = [{"index": i, "start_s": float(i), "end_s": i + 1.0, "duration_s": 1.0,
              "description": {"subjects": "someone"}} for i in (10, 11)]
    (src / "shots.json").write_text(json.dumps({"format": "v2", "shots": shots, "dialog": []}))
    (src / "characters.json").write_text(json.dumps(REGISTRY))
    for name, data in keyframes.items():
        (src / "keyframes" / name).write_bytes(data)
    return src


def _answer(shots):
    response = MagicMock()
    response.text = json.dumps({"people": [], "shots": shots})
    response.usage_metadata = MagicMock(prompt_token_count=1, candidates_token_count=1)
    return response


def test_cast_pass_leaves_a_shot_it_has_no_frames_for_alone(tmp_path, monkeypatch):
    src = _encode_dir(tmp_path, {})   # no keyframes: as in ~/lossy-runs/star_wars_iv_v2 on budgie
    client = MagicMock()
    # With zero images the honest answer to "who is visibly on screen" is nobody.
    client.models.generate_content.return_value = _answer([{"shot": 10, "ids": []}, {"shot": 11, "ids": []}])
    monkeypatch.setattr(encode, "_gemini_client", lambda key: client)
    monkeypatch.setenv("GEMINI_API_KEY", "test")

    try:
        encode.run_cast(argparse.Namespace(output_dir=str(src), out=None, start_index=10, limit=2,
                                           frames_per_shot=4, batch=40))
    except SystemExit:
        pass   # refusing to run without frames is also a fix
    shot_map = build_character_shot_map(json.loads((src / "characters.json").read_text()))
    assert shot_map.get(10) == ["luke_skywalker"]
    assert sorted(shot_map.get(11, [])) == ["han_solo", "luke_skywalker"]


def test_cast_pass_keeps_the_batches_it_already_has_when_a_later_call_fails(tmp_path, monkeypatch):
    src = _encode_dir(tmp_path, {"0011-01.jpg": b"\xff\xd8a", "0012-01.jpg": b"\xff\xd8b"})
    client = MagicMock()
    # Shot 10 answers; shot 11's call fails on every retry.
    client.models.generate_content.side_effect = [_answer([{"shot": 10, "ids": ["P2"]}])] + [
        RuntimeError("429 RESOURCE_EXHAUSTED")] * encode.CAST_CALL_ATTEMPTS
    monkeypatch.setattr(encode, "_gemini_client", lambda key: client)
    monkeypatch.setattr(encode.time, "sleep", lambda _: None)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    out = tmp_path / "out"

    with pytest.raises(RuntimeError):
        encode.run_cast(argparse.Namespace(output_dir=str(src), out=str(out), start_index=10, limit=2,
                                           frames_per_shot=4, batch=1))
    saved = out / "cast_pass.json"
    assert saved.exists(), "the paid answer for shot 10 was thrown away"
    assert json.loads(saved.read_text())["cast"]["10"] == ["han_solo"]


# --------------------------------------------------------------------------- decode retries

def test_shots_whose_retry_succeeds_do_not_stop_the_run(tmp_path, monkeypatch):
    import decode
    from clip_types import ClipResult
    from strategies_video import GenerationStrategy

    entries = [{"index": i, "duration_s": 2.0, "description": {"action": "A door opens."}} for i in range(25)]
    monkeypatch.setattr(decode.manifest, "load_shots", lambda _: (entries, {}))
    monkeypatch.setattr(decode.manifest, "check_encode_fingerprint", lambda *a: True)
    monkeypatch.setattr(decode.time, "sleep", lambda _: None)

    class Blippy(GenerationStrategy):
        """Every shot's first try fails (all clip attempts), its decode-level retry works."""
        name = "mock-blip"
        tried: set = set()

        def generate(self, prompt, clips_dir, idx, duration_s, **kw):
            if idx not in self.tried:
                self.tried.add(idx)
                return []
            return [ClipResult(path=str(tmp_path / f"shot_{idx:04d}.mp4"), actual_duration_s=2.0, cost=0.0)]

    outcome = decode.run_decode(SimpleNamespace(output_dir=str(tmp_path), start_index=0, limit=None), Blippy())
    assert (outcome.incomplete, outcome.exit_code) == ([], 0)


# --------------------------------------------------------------------------- capped_run retry budget

class _Account:
    def balance(self):
        return 5.0

    def list_pods(self):
        return []

    def lookup(self, pod_id):
        raise AssertionError("no pods in this test")

    def terminate(self, pod_id, attempts=3, backoff_s=None):
        raise AssertionError("no pods in this test")


def _child(tmp_path, per_attempt: int, total: int, unfinished_rc: int = 1):
    """A decode stand-in: each attempt completes `per_attempt` more shots and exits `unfinished_rc`
    until all are done (1: the process stopped early; EXIT_ONLY_EXHAUSTED_SHOTS: it tried every shot)."""
    progress, attempts = tmp_path / "progress.json", tmp_path / "attempts"
    script = (
        "import json, os, sys\n"
        f"p, a = {str(progress)!r}, {str(attempts)!r}\n"
        "open(a, 'a').write('x')\n"
        "done = json.load(open(p))['completed'] if os.path.exists(p) else []\n"
        f"done += list(range(len(done), min(len(done) + {per_attempt}, {total})))\n"
        "json.dump({'completed': done}, open(p, 'w'))\n"
        f"sys.exit(0 if len(done) >= {total} else {unfinished_rc})\n")
    return [sys.executable, "-c", script], progress, attempts


@pytest.fixture
def restore_signal_handlers():
    """capped_run.main() installs handlers and ignores signals while sweeping; undo that, or a
    later test (test_runpod_pod's SIGINT test) runs with SIGINT ignored."""
    sigs = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    saved = {s: signal.getsignal(s) for s in sigs}
    yield
    for s, h in saved.items():
        signal.signal(s, h)


@pytest.fixture
def supervised(monkeypatch, restore_signal_handlers):
    def install(cmd, *extra):
        monkeypatch.setattr(capped_run, "account", _Account())
        monkeypatch.setattr(capped_run.time, "sleep", lambda s: None)
        monkeypatch.setattr(sys, "argv", ["capped_run", "--cap", "5", "--margin", "0.1", "--no-project",
                                          "--sweep-account", "--poll", "3600", *extra, "--", *cmd])
        return capped_run.main()
    return install


def test_a_run_that_keeps_making_progress_is_not_cut_off_by_the_retry_budget(tmp_path, supervised):
    cmd, progress, attempts = _child(tmp_path, per_attempt=250, total=2070)   # 8 process deaths, 9th finishes
    rc = supervised(cmd, "--retries", "6", "--progress", str(progress))
    assert rc == 0, f"stopped after {len(attempts.read_text())} attempts with progress on every one"


def test_a_run_that_stops_making_progress_is_not_relaunched_six_more_times(tmp_path, supervised):
    # 3 shots that always fail: decode tries every shot, then exits with its "only exhausted shots" code
    cmd, progress, attempts = _child(tmp_path, per_attempt=0, total=2070,
                                     unfinished_rc=config.EXIT_ONLY_EXHAUSTED_SHOTS)
    progress.write_text(json.dumps({"completed": list(range(2067))}))
    rc = supervised(cmd, "--retries", "6", "--progress", str(progress))
    assert len(attempts.read_text()) <= 2
    assert rc == config.EXIT_ONLY_EXHAUSTED_SHOTS   # not 0 (shots are missing), not 4 (nothing stalled)


def test_attempts_in_a_row_without_progress_still_exhaust_the_retry_budget(tmp_path, supervised):
    cmd, progress, attempts = _child(tmp_path, per_attempt=0, total=10)   # e.g. every pod dies on arrival
    rc = supervised(cmd, "--retries", "2", "--progress", str(progress))
    assert (rc, len(attempts.read_text())) == (4, 3)


def test_decode_that_tried_every_shot_exits_with_the_exhausted_code(tmp_path, monkeypatch):
    import decode
    from clip_types import ClipResult
    from strategies_video import GenerationStrategy

    entries = [{"index": i, "duration_s": 2.0, "description": {"action": "A door opens."}} for i in range(5)]
    monkeypatch.setattr(decode.manifest, "load_shots", lambda _: (entries, {}))
    monkeypatch.setattr(decode.manifest, "check_encode_fingerprint", lambda *a: True)
    monkeypatch.setattr(decode.time, "sleep", lambda _: None)

    class OneBadShot(GenerationStrategy):
        name = "mock-one-bad"

        def generate(self, prompt, clips_dir, idx, duration_s, **kw):
            if idx == 2:
                return []
            return [ClipResult(path=str(tmp_path / f"shot_{idx:04d}.mp4"), actual_duration_s=2.0, cost=0.0)]

    outcome = decode.run_decode(SimpleNamespace(output_dir=str(tmp_path), start_index=0, limit=None), OneBadShot())
    assert (outcome.incomplete, outcome.exit_code) == ([2], config.EXIT_ONLY_EXHAUSTED_SHOTS)


# --------------------------------------------------------------------------- the free plan check

@pytest.mark.xfail(strict=True, reason=f"{REVIEW} F6: --dry-run with runpod-ltx25-keyframe prints the keyframe "
                   "routing only: no clip graphs are built, --ltx-one-stage is ignored, done shots are re-planned")
def test_keyframe_dry_run_plans_the_clips_the_run_will_render(tmp_path, capsys):
    import decode

    shots = [{"index": 0, "start_s": 0.0, "end_s": 3.0, "duration_s": 3.0,
              "description": {"action": "A man looks up.", "subjects": "a man"}}]
    (tmp_path / "shots.json").write_text(json.dumps({"format": "v2", "shots": shots, "dialog": []}))
    (tmp_path / "characters.json").write_text(json.dumps({"characters": [
        {"name": "luke_skywalker", "display_name": "Luke", "description": "A real man, age 20.", "shots": [0]}]}))
    decode.dry_run_keyframes(SimpleNamespace(
        output_dir=str(tmp_path), start_index=0, limit=None, style_prefix=None, costume_file=None,
        keyframe_fal_cap=1.0, keyframe_generator="pod", keyframe_mixed_shots=False, keyframe_end_frame=0.0,
        ltx_one_stage=True))
    out = capsys.readouterr().out
    assert "1 clips" in out and "one-stage" in out, out


def test_consecutive_exhausted_shots_stop_the_run(tmp_path, monkeypatch):
    import decode
    from strategies_video import GenerationStrategy

    entries = [{"index": i, "duration_s": 2.0, "description": {"action": "A door opens."}} for i in range(30)]
    monkeypatch.setattr(decode.manifest, "load_shots", lambda _: (entries, {}))
    monkeypatch.setattr(decode.manifest, "check_encode_fingerprint", lambda *a: True)
    monkeypatch.setattr(decode.time, "sleep", lambda _: None)

    class Dead(GenerationStrategy):
        name = "mock-dead"
        calls: list = []

        def generate(self, prompt, clips_dir, idx, duration_s, **kw):
            self.calls.append(idx)
            return []

    outcome = decode.run_decode(SimpleNamespace(output_dir=str(tmp_path), start_index=0, limit=None), Dead())
    assert len(outcome.incomplete) == 30
    assert outcome.exit_code == 1   # stopped early: capped_run resumes it
    assert len(set(Dead.calls)) == decode.MAX_CONSECUTIVE_FAILURES  # stopped, did not grind through all 30
