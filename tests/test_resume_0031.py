"""What a resumed decode does with clips and faces already made (task 0031, research 0064's leads).

Fakes only: no pod, no network, no paid call.
"""

import json
import os
import subprocess
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

import clip_records
import decode
import keyframes
import manifest
from strategies_video import RunPodLtx25KeyframeStrategy, RunPodLtx25Strategy
from test_bug_hunt_0029 import Fake, args_for, write_film
from test_keyframes import SHOTS, FakeEmbedder, FakeGenerator, FakeRunner, _chars, _make


def clip(d, idx, name="fake"):
    return d / "clips" / name / f"{idx:04d}.mp4"


# ------------------------------------------------------ bug 12: what a clip was made from

def test_changed_shots_are_listed_and_nothing_is_rendered(tmp_path, capsys):
    write_film(tmp_path)
    decode.run_decode(args_for(tmp_path), Fake())
    shots = json.loads((tmp_path / "shots.json").read_text())
    shots["shots"][1]["description"]["action"] = "a window breaks"
    (tmp_path / "shots.json").write_text(json.dumps(shots))
    before = (tmp_path / "decode_progress_fake.json").read_bytes()

    again = Fake()
    with pytest.raises(SystemExit) as e:
        decode.run_decode(args_for(tmp_path), again)
    assert e.value.code == decode.config.EXIT_CHANGED_SHOTS   # capped_run does not relaunch on it (0068)
    said = capsys.readouterr().err
    assert again.asked == []
    assert "1 finished shot(s)" in said and "[1]" in said and "prompt" in said
    assert "--changed-shots render" in said and "--changed-shots keep" in said
    assert (tmp_path / "decode_progress_fake.json").read_bytes() == before


def test_render_makes_only_the_changed_shots_again_and_only_once(tmp_path):
    write_film(tmp_path)
    decode.run_decode(args_for(tmp_path), Fake())
    shots = json.loads((tmp_path / "shots.json").read_text())
    shots["shots"][1]["description"]["action"] = "a window breaks"
    (tmp_path / "shots.json").write_text(json.dumps(shots))

    first, relaunch = Fake(), Fake()
    decode.run_decode(args_for(tmp_path, changed_shots="render"), first)
    decode.run_decode(args_for(tmp_path, changed_shots="render"), relaunch)   # capped_run repeats the command
    assert (first.asked, relaunch.asked) == ([1], [])
    assert "window" in clip(tmp_path, 1).read_text()
    assert "door" in (tmp_path / "clips/fake/set_aside/0001.mp4").read_text()   # paid for, so not deleted


def test_keep_leaves_the_changed_shots_and_renders_the_rest(tmp_path, capsys):
    write_film(tmp_path)
    decode.run_decode(args_for(tmp_path), Fake())
    write_film(tmp_path, action="a window breaks")
    os.remove(clip(tmp_path, 2))
    again = Fake()
    assert decode.run_decode(args_for(tmp_path, changed_shots="keep"), again).exit_code == 0
    assert again.asked == [2]
    assert "2 finished shot(s)" in capsys.readouterr().out
    with pytest.raises(SystemExit):   # keeping is not forgetting that they differ
        decode.run_decode(args_for(tmp_path), Fake())


def test_a_changed_shot_that_cannot_be_rendered_again_is_missing_not_old(tmp_path, monkeypatch):
    write_film(tmp_path, shots=1)
    decode.run_decode(args_for(tmp_path), Fake())
    write_film(tmp_path, shots=1, action="a window breaks")
    monkeypatch.setattr(decode.time, "sleep", lambda _: None)

    class Broken(Fake):
        def generate(self, *a, **kw):
            return []

    assert decode.run_decode(args_for(tmp_path, changed_shots="render"), Broken()).incomplete == [0]
    assert not clip(tmp_path, 0).exists()   # the stitch takes a clip there for the shot's


def test_another_seed_is_a_changed_setting(tmp_path, capsys):
    write_film(tmp_path, shots=1)
    decode.run_decode(args_for(tmp_path), Fake())
    with pytest.raises(SystemExit) as e:
        decode.run_decode(args_for(tmp_path, seed_offset=1000), Fake())
    assert e.value.code == decode.config.EXIT_CHANGED_SHOTS and "settings" in capsys.readouterr().err


@pytest.mark.parametrize("old", [
    {"completed": [0, 1]},
    {"completed": [0, 1], "failed": [], "total_cost_estimate": 1.5, "clips": {
        "0": [{"path": "0000.mp4", "duration_s": 1.0}], "1": [{"path": "0001.mp4", "duration_s": 1.0}]}},
], ids=["bare", "as research 0048 left it"])
def test_a_progress_file_from_before_this_loads_and_its_clips_are_kept(tmp_path, capsys, old):
    write_film(tmp_path)
    (tmp_path / "clips/fake").mkdir(parents=True)
    for i in (0, 1):
        clip(tmp_path, i).write_text("old")
    old = {**old, "encode_fingerprint": manifest.encode_fingerprint(str(tmp_path))}
    (tmp_path / "decode_progress_fake.json").write_text(json.dumps(old))
    strategy = Fake()
    assert decode.run_decode(args_for(tmp_path), strategy).exit_code == 0
    assert strategy.asked == [2] and clip(tmp_path, 0).read_text() == "old"
    out = capsys.readouterr().out
    assert "2 finished shot(s) do not record what they were made from" in out and "kept" in out


def _keyframe_strategy(d, chars=None, **attrs):
    chars = chars or _chars()
    s = RunPodLtx25KeyframeStrategy(
        output_dir=str(d), character_shot_map=decode.build_character_shot_map(chars), characters_data=chars)
    for k, v in attrs.items():
        setattr(s, k, v)
    return s


@pytest.mark.parametrize("what,changed", [
    ("cast", lambda c: c["characters"][1]["shots"].append(1)),
    ("prompt", lambda c: c["characters"][0].update(description="A bald man.")),
])
def test_a_shots_record_changes_with_its_cast(tmp_path, what, changed):
    now, chars = _keyframe_strategy(tmp_path).made_from(SHOTS[0], seed=1), _chars()
    changed(chars)
    after = _keyframe_strategy(tmp_path, chars)
    assert after.made_from(SHOTS[0], seed=1)[what] != now[what]
    assert after.made_from(SHOTS[8], seed=9) == _keyframe_strategy(tmp_path).made_from(SHOTS[8], seed=9)


@pytest.mark.parametrize("attr,value", [("one_stage", True), ("_generator_kind", "fal"),
                                        ("_end_frame", 0.5), ("_anchor_end", 0.5), ("_anchor_mid", 0.5),
                                        ("_ingredients", True)])
def test_each_render_option_is_part_of_the_record(tmp_path, attr, value):
    shot = {**SHOTS[0], "description": {"action": "He sits down."}}
    plain = _keyframe_strategy(tmp_path).made_from(shot, seed=1)
    other = _keyframe_strategy(tmp_path, **{attr: value}).made_from(shot, seed=1)
    assert [k for k in plain if plain[k] != other[k]] == ["settings"]


def test_a_keyframe_option_does_not_change_a_shot_that_gets_no_keyframe(tmp_path):
    plain, other = _keyframe_strategy(tmp_path), _keyframe_strategy(tmp_path, _generator_kind="fal", _anchor_end=0.5)
    assert plain.made_from(SHOTS[8], seed=9) == other.made_from(SHOTS[8], seed=9)


# ------------------------------------------------------ bug 13: whose clip is this

class Crash(BaseException):
    pass


class CrashesAfterItsClip(Fake):
    def generate(self, *a, **kw):
        super().generate(*a, **kw)
        raise Crash


def test_a_clip_finished_just_before_a_crash_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(manifest, "probe_duration", lambda p: 1.0)
    write_film(tmp_path)
    with pytest.raises(Crash):
        decode.run_decode(args_for(tmp_path), CrashesAfterItsClip())
    again = Fake()
    assert decode.run_decode(args_for(tmp_path), again).exit_code == 0
    assert again.asked == [1, 2]
    decode.run_decode(args_for(tmp_path), Fake())   # and its record says what made it


def test_a_clip_finished_before_a_crash_then_changed_waits_for_the_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(manifest, "probe_duration", lambda p: 1.0)
    write_film(tmp_path)
    with pytest.raises(Crash):
        decode.run_decode(args_for(tmp_path), CrashesAfterItsClip())
    write_film(tmp_path, action="a window breaks")
    again = Fake()
    with pytest.raises(SystemExit):
        decode.run_decode(args_for(tmp_path), again)
    assert again.asked == []


def test_a_stamped_clip_of_another_encode_is_set_aside_not_adopted(tmp_path, capsys):
    write_film(tmp_path)
    with pytest.raises(Crash):
        decode.run_decode(args_for(tmp_path), CrashesAfterItsClip())
    assert not (tmp_path / "decode_progress_fake.json").exists()
    write_film(tmp_path, seconds=2.0)
    again = Fake()
    decode.run_decode(args_for(tmp_path), again)
    assert again.asked == [0, 1, 2]
    assert (tmp_path / "clips/fake/set_aside/0000.mp4").exists()
    assert "set_aside" in capsys.readouterr().out


def test_audio_left_by_another_encode_is_not_adopted_but_a_crashed_runs_is(tmp_path, monkeypatch):
    monkeypatch.setattr(manifest, "probe_duration", lambda p: 1.0)

    class Sound(decode.AudioStrategy):
        name = "fake-sound"
        filters_speech = False

        def __init__(self, crash=False):
            self.asked, self.crash = [], crash

        def generate(self, sound, audio_dir, idx, *a, **kw):
            self.asked.append(idx)
            path = manifest.audio_clip_path(audio_dir, idx)
            with open(path, "w") as f:
                f.write(sound)
            if self.crash:
                raise Crash
            return [decode.AudioClipResult(path, 1.0, 0.0)]

    write_film(tmp_path)
    shots = json.loads((tmp_path / "shots.json").read_text())
    for s in shots["shots"]:
        s["description"]["sound"] = "wind"
    (tmp_path / "shots.json").write_text(json.dumps(shots))
    folder = tmp_path / "audio/fake-sound"
    folder.mkdir(parents=True)
    (folder / "0000.flac").write_text("another film")

    first = Sound(crash=True)
    with pytest.raises(Crash):
        decode.run_audio(args_for(tmp_path), first)
    second = Sound()
    decode.run_audio(args_for(tmp_path), second)
    assert (first.asked, second.asked) == ([0], [1, 2])


# ------------------------------------------------------ bug 14: one more try

def _draw(jobs, generator, d):
    sheets = keyframes.SheetSet({"ann": keyframes.Sheet("ann", b"sheet", 0, np.ones(1), None)}, {})
    return keyframes.make_keyframes([keyframes.KeyframeJob(i, ("ann",), f"door {i}") for i in jobs],
                                    sheets, generator, keyframes.DiskCache(str(d)), (64, 32), log=lambda *_: None)


def test_a_draw_that_fails_twice_falls_back_and_is_not_tried_a_third_time(tmp_path):
    gen = FakeGenerator(fail_keyframes={1})
    drawn, failed = _draw([0, 1, 2], gen, tmp_path)
    assert sorted(drawn) == [0, 2] and failed == {1: keyframes.Fallback.KEYFRAME_FAILED}
    assert [seed for _, _, seed, _ in gen.keyframe_calls] == [0, 1, 2, 1]


def test_no_second_try_is_made_once_the_spend_cap_is_reached(tmp_path):
    gen = FakeGenerator(fail_keyframes={0}, budget_after=2)
    drawn, failed = _draw([0, 1, 2, 3], gen, tmp_path)
    assert sorted(drawn) == [1] and sorted(failed) == [0, 2, 3]
    assert len(gen.keyframe_calls) == 3   # the third call is the one the cap refused


class PodThatFails(FakeRunner):
    """Fails the draws whose turn (0, 1, ...) ``bad`` says is bad."""

    def __init__(self, bad):
        super().__init__()
        self.bad = bad

    def run(self, graph):
        self.graphs.append(graph)
        return None if self.bad(len(self.graphs) - 1) else b"PNG"


def test_a_pod_lost_at_the_last_draws_still_stops_the_run(tmp_path):
    gen = keyframes.PodKleinGenerator(PodThatFails(lambda n: n >= 1))
    with pytest.raises(keyframes.KeyframePodLost):
        _draw([0, 1, 2], gen, tmp_path)


def test_two_shots_that_can_never_be_drawn_do_not_stop_every_relaunch(tmp_path):
    """The second try is a third failure in a row. With nothing drawn, a relaunch would meet the
    same two and stop again for ever, so they fall back to text as they did before the second try."""
    drawn, failed = _draw([0, 1], keyframes.PodKleinGenerator(PodThatFails(lambda n: True)), tmp_path)
    assert drawn == {} and sorted(failed) == [0, 1]


# ------------------------------------------------------ lead 2: look-alike sheets on a relaunch

TWINS = {"jerry": [1, 0, 0], "kramer": [0.9, 0.1, 0], "elaine": [0, 1, 0]}


def test_a_look_alike_sheet_stays_rejected_when_only_its_shots_are_left(tmp_path):
    first = _make(tmp_path, FakeGenerator(), FakeEmbedder(TWINS))
    first.prepare(SHOTS)
    assert first.fallbacks[4] is keyframes.Fallback.SHEET_UNAVAILABLE
    relaunch = _make(tmp_path, FakeGenerator(), FakeEmbedder(TWINS))
    relaunch.prepare([SHOTS[3]])   # the only shot left is the look-alike's
    assert relaunch.fallbacks[4] is keyframes.Fallback.SHEET_UNAVAILABLE


def test_a_new_sheet_is_compared_with_a_kept_one_of_a_smaller_part(tmp_path):
    _make(tmp_path, FakeGenerator(), FakeEmbedder(TWINS)).prepare([SHOTS[3]])   # kramer alone: accepted
    both = _make(tmp_path, FakeGenerator(), FakeEmbedder(TWINS))
    both.prepare([SHOTS[0], SHOTS[3]])   # jerry, the lead, is drawn first but kramer's sheet is in use
    assert 4 in both._keyframes and both.fallbacks[1] is keyframes.Fallback.SHEET_UNAVAILABLE


# ------------------------------------------------------ lead 3: a pod replaced mid-clip

class PodsWithDisks:
    """A session whose pod dies ``at`` the given moment; each pod only has the images copied to it."""

    pod_start_time, gpu_hourly_rate, wedged, ssh_host = None, 0.5, False, "pod"

    def __init__(self, die_on_job=None, dead=False):
        self.pod_id, self.disk, self.jobs, self.die_on_job, self.dead = 1, set(), [], die_on_job, dead

    def pod_alive(self):
        return not self.dead

    def forget_pod(self):
        self.pod_id = None

    def with_setup_retry(self, setup):
        self.pod_id, self.disk, self.dead = 2, set(), False

    def scp_to(self, paths, remote, timeout=60):
        if self.dead:
            return subprocess.CompletedProcess([], 255, "", "no route to host")
        self.disk |= {os.path.basename(p) for p in paths}
        return subprocess.CompletedProcess([], 0, "", "")

    def submit_workflow(self, graph, timeout=0):
        images = {n["inputs"]["image"] for n in graph.values() if n["class_type"] == "LoadImage"}
        self.jobs.append((self.pod_id, sorted(images)))
        if len(self.jobs) == self.die_on_job:
            self.dead = True
        if self.dead or not images <= self.disk:
            return None
        return {"outputs": {"1": {"images": [{"filename": "x.mp4"}]}}}

    def download_output(self, f):
        return b"clip"

    def free_vram(self):
        pass


@pytest.fixture
def keyframed(tmp_path, monkeypatch):
    monkeypatch.setattr("strategies_video.time.sleep", lambda _: None)
    monkeypatch.setattr(manifest, "probe_duration", lambda p: 1.0)
    (tmp_path / "kf_0001.png").write_bytes(b"face")

    def make(session):
        s = _keyframe_strategy(tmp_path)
        s._session, s._setup_done = session, True
        s._keyframes = {1: str(tmp_path / "kf_0001.png")}
        return s.generate("a door", str(tmp_path), 1, 2.0, seed=1, entry=SHOTS[0]), session
    return make


def test_a_pod_replaced_mid_clip_gets_the_start_image_again(keyframed):
    clips, session = keyframed(PodsWithDisks(die_on_job=1))
    assert len(clips) == 1
    assert session.jobs == [(1, ["kf_0001.png"]), (2, ["kf_0001.png"])]


def test_a_pod_that_died_between_clips_does_not_cost_the_shot_its_face(keyframed):
    clips, session = keyframed(PodsWithDisks(dead=True))
    assert len(clips) == 1
    assert session.jobs == [(2, ["kf_0001.png"])]


# ------------------------------------------------------ lead 6: the dry run and the gate

def dry_args(d, **kw):
    return SimpleNamespace(output_dir=str(d), start_index=None, limit=None, strategy="runpod-ltx25",
                           style_prefix=None, costume_file=None, **kw)


def ltx_run(d, monkeypatch, **kw):
    """A finished run-dir as a real LTX-2.5 decode leaves it, minus the pod."""
    s = RunPodLtx25Strategy(output_dir=str(d))
    s._session = MagicMock()
    s.generate = lambda prompt, clips_dir, idx, *a, **k: Fake.generate(Fake(), prompt, clips_dir, idx)
    return decode.run_decode(args_for(d, **kw), s)


def test_a_dry_run_refuses_what_the_real_run_refuses(tmp_path, monkeypatch):
    write_film(tmp_path)
    ltx_run(tmp_path, monkeypatch)
    write_film(tmp_path, seconds=2.0)
    with pytest.raises(SystemExit) as e:
        decode.dry_run_shot_plan(dry_args(tmp_path))
    assert e.value.code not in (0, None)


def test_a_dry_run_counts_what_the_real_run_would_render(tmp_path, monkeypatch, capsys):
    write_film(tmp_path)
    ltx_run(tmp_path, monkeypatch)
    decode.dry_run_shot_plan(dry_args(tmp_path))
    assert "3 shots in scope, 3 already done, 0 to generate as 0 clips" in capsys.readouterr().out

    write_film(tmp_path, action="a window breaks")
    before = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*"))
    with pytest.raises(SystemExit) as e:
        decode.dry_run_shot_plan(dry_args(tmp_path))
    assert e.value.code == decode.config.EXIT_CHANGED_SHOTS
    assert "--changed-shots" in capsys.readouterr().err
    decode.dry_run_shot_plan(dry_args(tmp_path, changed_shots="render"))
    assert "0 already done, 3 to generate as 3 clips" in capsys.readouterr().out
    decode.dry_run_shot_plan(dry_args(tmp_path, changed_shots="keep"))
    assert "3 already done, 0 to generate" in capsys.readouterr().out
    assert before == sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*")), "a dry run writes nothing"


def test_rendering_many_changed_shots_again_needs_the_spend_cap(tmp_path, monkeypatch):
    monkeypatch.delenv(decode.config.SUPERVISED_ENV, raising=False)
    write_film(tmp_path, shots=30)
    ltx_run(tmp_path, monkeypatch, unsupervised=True)
    write_film(tmp_path, shots=30, action="a window breaks")
    before = clip(tmp_path, 0, "runpod-ltx25").read_text()
    with pytest.raises(SystemExit) as e:
        ltx_run(tmp_path, monkeypatch, unsupervised=False, changed_shots="render")
    assert "30 clips" in str(e.value.code)
    assert clip(tmp_path, 0, "runpod-ltx25").read_text() == before


def test_a_second_take_set_aside_does_not_replace_the_first(tmp_path):
    for take in ("first", "second", "third"):
        (tmp_path / "0005.mp4").write_text(take)
        clip_records.set_aside(str(tmp_path), [5])
    assert sorted(p.read_text() for p in (tmp_path / "set_aside").iterdir()) == ["first", "second", "third"]
