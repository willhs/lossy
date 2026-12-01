"""Research 0042: --keyframe-end-frame draws a shot's end frame and pins it as the last frame.

No pod, no network, no spend: the editor, the face embedder and the pod are stand-ins.
"""
import os
from unittest.mock import MagicMock

import pytest

import decode
import manifest
from keyframes import END_SEED_OFFSET, KeyframeError
from test_keyframes import FakeGenerator, _embedder, _make, _shot


def _acting(i, dur=2.0, action="Jerry turns and walks to the door.", **desc):
    return _shot(i, dur, action=action, camera_movement="slow zoom out", **desc)


def _prepare(tmp_path, shots, generator=None, **kw):
    s = _make(tmp_path, generator or FakeGenerator(), _embedder(), **kw)
    s._upload_image = lambda local: os.path.basename(local)
    s.prepare(shots)
    return s


def _end_calls(generator):
    return [c for c in generator.keyframe_calls if c[2] >= END_SEED_OFFSET]


def _clip(s, shot):
    start = s._first_part_start_image(shot)
    return s._build_clip_workflow("p", seed=shot, frames=49, start_image=start)


def _guides(wf):
    return [n["inputs"] for n in wf.values() if n["class_type"] == "LTXVAddGuide"]


class TestEndFrameDraws:
    def test_off_by_default_nothing_extra_is_drawn_or_guided(self, tmp_path):
        gen = FakeGenerator()
        s = _prepare(tmp_path, [_acting(1)], gen)
        assert len(gen.keyframe_calls) == 1
        assert not _guides(_clip(s, 1))

    def test_end_frame_is_edited_from_the_first_frame_and_the_sheets(self, tmp_path):
        gen = FakeGenerator()
        _prepare(tmp_path, [_acting(2)], gen, end_frame=1.0)        # jerry + elaine
        first, end = gen.keyframe_calls
        prompt, refs, seed, size = end
        assert seed == 2 + END_SEED_OFFSET and size == first[3]
        assert refs == [b"\x89PNG-keyframe-2", *first[1]]           # first frame, then both sheets
        assert "a moment later" in prompt and "walks to the door" in prompt and "slow zoom out" in prompt
        assert "Images 2 and 3" in prompt
        assert "Jerry" not in prompt                                 # names are stripped, as for video
        assert os.path.exists(os.path.join(manifest.keyframes_dir(str(tmp_path)), "kfend_0002.png"))

    def test_split_shots_and_shots_without_an_action_get_none(self, tmp_path):
        gen = FakeGenerator()
        _prepare(tmp_path, [_acting(1), _acting(3, dur=12.0), _shot(7)], gen, end_frame=1.0)
        assert [c[2] for c in _end_calls(gen)] == [1 + END_SEED_OFFSET]

    def test_turning_the_flag_on_reuses_the_cached_first_frames(self, tmp_path):
        _prepare(tmp_path, [_acting(1)])
        gen = FakeGenerator()
        _prepare(tmp_path, [_acting(1)], gen, end_frame=1.0)
        assert [c[2] for c in gen.keyframe_calls] == [1 + END_SEED_OFFSET]


class TestEndFrameGraph:
    @pytest.mark.parametrize("one_stage", [True, False])
    def test_the_end_frame_is_pinned_last_and_the_first_frame_still_starts_the_clip(self, tmp_path, one_stage):
        s = _prepare(tmp_path, [_acting(1)], end_frame=0.5)
        s.one_stage = one_stage
        wf = _clip(s, 1)
        [g] = _guides(wf)
        assert (g["frame_idx"], g["strength"]) == (-1, 0.5)
        assert wf["60"]["inputs"]["image"] == "kfend_0001.png"
        assert wf["40"]["inputs"]["image"] == "kf_0001.png"

    def test_a_failed_end_frame_keeps_the_first_frame_alone(self, tmp_path):
        class NoEnd(FakeGenerator):
            def make_keyframe(self, prompt, sheets, seed, size):
                if seed >= END_SEED_OFFSET:
                    raise KeyframeError("editor said no")
                return super().make_keyframe(prompt, sheets, seed, size)

        s = _prepare(tmp_path, [_acting(1)], NoEnd(), end_frame=1.0)
        wf = _clip(s, 1)
        assert not _guides(wf) and wf["40"]["inputs"]["image"] == "kf_0001.png"
        assert 1 not in s.fallbacks                                  # not a text shot

    def test_the_next_shot_does_not_inherit_the_end_frame(self, tmp_path):
        s = _prepare(tmp_path, [_acting(1), _shot(4)], end_frame=1.0)
        _clip(s, 1)
        assert not _guides(_clip(s, 4))


class TestEndFrameOptions:
    @pytest.mark.parametrize("other", [{"anchor_end": 1.0}, {"anchor_mid": 0.5}, {"ingredients": True}])
    def test_cannot_be_combined_with_the_other_guides(self, tmp_path, other):
        with pytest.raises(ValueError, match="use one"):
            _make(tmp_path, end_frame=1.0, **other)

    @pytest.mark.parametrize("bad", [-0.1, 1.5])
    def test_strength_out_of_range_is_rejected(self, tmp_path, bad):
        with pytest.raises(ValueError, match="end_frame"):
            _make(tmp_path, end_frame=bad)

    def test_dry_run_counts_the_end_frames(self, tmp_path):
        s = _make(tmp_path, end_frame=1.0)
        s._session = MagicMock()
        lines = "\n".join(s.describe_plan([_acting(1), _acting(3, dur=12.0)]))
        assert "End frames to draw: 1 of 2 keyframe shots" in lines

    def test_the_command_line_flag_reaches_the_strategy(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(decode, "_create_ltx2_strategy", lambda args, cls, **kw: seen.update(kw))
        args = MagicMock(keyframe_end_frame=0.5)
        decode._create_keyframe_strategy(args)
        assert seen["end_frame"] == 0.5
