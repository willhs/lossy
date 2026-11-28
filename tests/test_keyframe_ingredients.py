"""--keyframe-ingredients: a keyframe shot also guided by its characters' reference sheet.

Graph-only: the strategy's RunPod session is a stand-in and nothing is submitted.
"""
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest

import decode
import manifest
import strategies_video
from strategies_video import RunPodLtx25IngredientsStrategy, RunPodLtx25KeyframeStrategy

CHARS = {"characters": [{"name": "han", "description": "A real man.", "shots": [1]}]}


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(strategies_video, "check_gated_access", lambda *a: None)

    def _make(sheet=True, upload=True, **kw):
        if sheet:
            d = manifest.character_sheets_dir(str(tmp_path))
            import os
            os.makedirs(d, exist_ok=True)
            cv2.imwrite(os.path.join(d, "han_sheet.png"), np.full((64, 64, 3), 200, np.uint8))
        s = RunPodLtx25KeyframeStrategy(
            output_dir=str(tmp_path), character_shot_map=decode.build_character_shot_map(CHARS),
            characters_data=CHARS, ingredients=True, **kw)
        s._session = MagicMock()
        s.one_stage = True
        s._upload_image = lambda local: local.rsplit("/", 1)[-1] if upload else None
        s._keyframes = {1: "/local/kf_0001.png"}
        s._panels_for = {1: ("han",)}
        return s
    return _make


def test_keyframe_shot_keeps_its_first_frame_and_adds_the_sheet_guide(make):
    s = make()
    start = s._first_part_start_image(1)
    wf = s._build_clip_workflow("A man runs.", seed=1, frames=49, start_image=start)
    for node in wf.values():
        for val in node["inputs"].values():
            if isinstance(val, list):
                assert val[0] in wf
    assert wf["40"]["inputs"]["image"] == "kf_0001.png"       # still starts from the keyframe
    guide = wf["54"]["inputs"]
    assert guide["latent"] == ["41", 2]                        # stacked on the start frame, not replacing it
    assert wf["52"]["inputs"]["image"] == "ing_0001.png"
    assert wf["11"]["inputs"]["model"] == ["50", 0]
    assert wf["30"]["inputs"]["samples"] == ["55", 2]          # guide frames cut before decode
    prompt = wf["5"]["inputs"]["text"]
    assert prompt.startswith("### Reference Sheet Description") and prompt.endswith("A man runs.")


def test_text_shot_is_left_alone(make):
    s = make()
    s._first_part_start_image(1)
    start = s._first_part_start_image(2)
    wf = s._build_clip_workflow("A droid.", seed=2, frames=49, start_image=start)
    assert "54" not in wf and wf["5"]["inputs"]["text"] == "A droid."


@pytest.mark.parametrize("kw", [{"sheet": False}, {"upload": False}])
def test_missing_sheet_or_failed_upload_stops_rather_than_rendering_unguided(make, kw):
    with pytest.raises(RuntimeError):
        make(**kw)._first_part_start_image(1)


def test_pod_downloads_the_adapter_and_anchors_are_refused(make):
    assert any(RunPodLtx25IngredientsStrategy.IC_LORA in m.dest for m in make().PINNED_MODELS)
    with pytest.raises(ValueError):
        make(anchor_end=1.0)
