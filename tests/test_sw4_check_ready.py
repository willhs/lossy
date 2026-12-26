"""The speech, registry and run-input checks of the SW4 go/no-go script (research 0048)."""
import hashlib
import importlib.util
import json
import subprocess
import sys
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


def person(shots, **fields):
    return {"shots": shots, "identity_basis": "frames", "design": False, **fields}


UNDRAWN = {"shots": [], "identity_basis": "no_frames"}   # as `identity` leaves a no-shot entry


def test_an_entry_with_no_shots_needs_no_design_flag():
    ok, detail = cr.registry_status({"han": person([1, 2]), "red_two": UNDRAWN})
    assert ok is True and "1 with no shots" in detail


@pytest.mark.parametrize("entry", [
    {"shots": [3], "identity_basis": "no_frames"},              # drawn, and its look never read
    {"shots": []},                                              # the identity step never saw it
    {**UNDRAWN, "keep_name": True},                             # hand-set
    {**UNDRAWN, "design": "yes"},                               # hand-set
    {"shots": [3], "identity_basis": "frames", "design": None},
])
def test_an_entry_the_encode_did_not_make_still_fails(entry):
    ok, detail = cr.registry_status({"han": person([1]), "odd_one": entry})
    assert ok is False and "odd_one" in detail


FILES = ("characters.json", "shots.json", "costumes.json", "speakers.json", "voice_map.json")


def run_files(folder):
    for name in FILES:
        (folder / name).write_text(f"the launch run's {name}")
    paths = {name: str(folder / name) for name in FILES}
    return paths, {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in FILES}


def test_the_launch_runs_own_files_pass_and_give_the_checksum_shasum_gives(tmp_path):
    paths, pins = run_files(tmp_path)
    ok, detail = cr.inputs_status(paths, pins)
    listing = "".join(f"{pins[n]}  {n}\n" for n in sorted(FILES))   # `shasum -a 256 *.json`'s output
    assert ok is True and hashlib.sha256(listing.encode()).hexdigest() in detail


@pytest.mark.parametrize("changed", FILES)
@pytest.mark.parametrize("how", ["other", "missing"])
def test_a_wrong_run_dir_fails_and_names_the_file(tmp_path, changed, how):
    paths, pins = run_files(tmp_path)
    if how == "other":
        (tmp_path / changed).write_text("another encode's")
    else:
        (tmp_path / changed).unlink()
    ok, detail = cr.inputs_status(paths, pins)
    assert ok is False and changed in detail
    assert not any(other in detail for other in FILES if other != changed)


def test_the_check_run_on_another_encode_fails_its_inputs_line(tmp_path, monkeypatch, capsys):
    """Same shot list, so the same fingerprint, as v7, v10 and v11 have: only the content differs."""
    (tmp_path / "shots.json").write_text(json.dumps({"format": "v2", "dialog": [], "shots": [
        {"index": 0, "start_s": 0.0, "end_s": 1.0, "duration_s": 1.0, "description": {}}]}))
    (tmp_path / "characters.json").write_text('{"characters": []}')
    monkeypatch.setattr(cr, "results", [])
    monkeypatch.setattr(cr.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="", stderr=""))
    monkeypatch.setattr(sys, "argv", ["check_ready.py", str(tmp_path), "--no-fetch"])
    assert cr.main() == 1
    line = next(ln for ln in capsys.readouterr().out.splitlines() if "launch run's inputs" in ln)
    assert line.startswith("FAIL") and "characters.json" in line and "shots.json" in line
