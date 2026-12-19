"""The speech checks of the SW4 go/no-go script (research 0048, `check_ready.py`)."""
import importlib.util
from pathlib import Path

import pytest

CHECK = Path(__file__).parent.parent / "docs/research/0048-sw4-dress-rehearsal/check_ready.py"
spec = importlib.util.spec_from_file_location("check_ready_0048_speech", CHECK)
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

SPEAKERS = {0: "luke", 1: "r2", 2: None}
DIALOG = [{"text": "abcd"}, {"text": "ef"}, {"text": "g"}]


@pytest.mark.parametrize("voice_map, speakers", [
    ({}, SPEAKERS),                              # no voice_map.json
    ({"luke": None, "r2": None}, SPEAKERS),      # casts nobody
    ({"luke": "Liam"}, {}),                      # no speakers.json
])
def test_one_voice_for_everyone_is_a_fail(voice_map, speakers):
    assert cr.voice_status(voice_map, speakers)[0] is False


def test_a_cast_map_passes_and_a_silent_design_counts_as_cast():
    assert cr.voice_status({"luke": "Liam", "r2": None}, SPEAKERS)[0] is True


def test_a_few_unmapped_speakers_only_warn():
    ok, detail = cr.voice_status({"luke": "Liam"}, SPEAKERS)
    assert ok is None and "r2" in detail


def test_unspoken_lines_fail_unless_speech_has_not_run_yet():
    progress = {"completed": [0]}
    assert cr.speech_status(DIALOG, progress, before_speech=False)[0] is False
    assert cr.speech_status(DIALOG, progress, before_speech=True)[0] is None


def test_refused_lines_warn_but_do_not_block_the_launch():
    ok, detail = cr.speech_status(DIALOG, {"completed": [0, 2], "rejected": [1]}, before_speech=False)
    assert ok is None and "0 left" in detail


def test_every_line_spoken_passes():
    assert cr.speech_status(DIALOG, {"completed": [0, 1, 2], "rejected": [1]}, before_speech=False)[0] is True


@pytest.mark.parametrize("totals, ok", [
    ("2070 shots in scope, 0 already done, 2070 to generate as 2687 clips (126.3 min of video).", True),
    ("2070 shots in scope, 100 already done, 1970 to generate as 2552 clips (120.4 min of video).", True),
    ("2070 shots in scope, 0 already done, 2070 to generate as 2552 clips (120.4 min of video).", False),
    ("100 shots in scope, 50 already done, 50 to generate as 60 clips (3.0 min of video).", False),
])
def test_the_plan_must_cover_the_film_on_a_first_launch_and_a_resume(totals, ok):
    assert cr.plan_covers_film(["703 keyframe shots", totals]) is ok
