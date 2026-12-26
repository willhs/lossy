"""--describe-left-out (research 0066): a creature or robot the two-block cap drops is described briefly."""

import argparse
import json
import sys

import pytest

import decode
import manifest
from strategies_video import RunPodLtx25KeyframeStrategy, RunPodLtx25Strategy


def _char(name, shots, description, **flags):
    return {"name": name.lower(), "display_name": name, "shots": shots, "description": description, **flags}


# Shot counts set who the cap keeps: Ann and Bo. Shot 2 has only two in it.
CHARACTERS = [
    _char("Ann", [1, 2, 8, 9, 10, 11], "A tall woman. She has red hair."),
    _char("Bo", [1, 8, 9, 10, 11], "A short man. He has a beard."),
    _char("Grak", [1, 2, 8], "A large furred creature! It has long arms.", design=True),
    _char("Unit Four", [1, 8], "A squat robot with a domed head. Blue panels ring the dome.", keep_name=True),
    _char("Cy", [1], "An old man. He is bald."),
    _char("Blank", [8], "", design=True),
]
ENTRY = {"index": 1, "start_s": 0.0, "end_s": 2.0, "duration_s": 2.0, "description": {"action": "They wait."}}

PEOPLE = "A tall woman. She has red hair. A short man. He has a beard."
LEFT_OUT = "Grak: A large furred creature! Unit Four: A squat robot with a domed head."


def _strategy(describe_left_out):
    s = object.__new__(RunPodLtx25Strategy)
    s._init_character_identity(decode.build_character_shot_map({"characters": CHARACTERS}),
                               {"characters": CHARACTERS})
    s.describe_left_out = describe_left_out
    return s


def test_off_by_default_the_prompt_carries_the_two_blocks_only():
    s = object.__new__(RunPodLtx25Strategy)
    s._init_character_identity(decode.build_character_shot_map({"characters": CHARACTERS}),
                               {"characters": CHARACTERS})
    assert s.format_prompt(ENTRY) == f"{PEOPLE} They wait."


def test_each_left_out_design_character_is_described_and_a_left_out_person_is_not():
    assert _strategy(True).format_prompt(ENTRY) == f"{PEOPLE} {LEFT_OUT} They wait."


@pytest.mark.parametrize("description, expected", [
    # The sentence naming the most face words follows the first, not merely the first to name one.
    ("A furred creature. Long hair on its head. A short muzzle, small eyes and sharp fangs. Long arms.",
     "A furred creature. A short muzzle, small eyes and sharp fangs."),
    ("A figure in black. A sculpted face mask with dark lenses! It wears a cape.",
     "A figure in black. A sculpted face mask with dark lenses!"),
    # A first sentence that already says it best, or ties, stands alone.
    ("A robot with a domed silver head. Blue panels ring the dome.", "A robot with a domed silver head."),
    ("A walking crate. It has four legs.", "A walking crate."),
])
def test_a_left_out_design_character_gets_its_first_sentence_and_the_one_about_its_face(description, expected):
    s = _strategy(True)
    s._characters_by_name["grak"] = dict(s._characters_by_name["grak"], description=description)
    assert s.format_prompt(ENTRY) == (
        f"{PEOPLE} Grak: {expected} Unit Four: A squat robot with a domed head. They wait.")


def test_a_design_character_the_cap_keeps_is_not_described_twice():
    assert _strategy(True).format_prompt(dict(ENTRY, index=2)) == (
        "A tall woman. She has red hair. Grak: A large furred creature! It has long arms. They wait.")


def test_a_left_out_design_character_with_no_description_adds_nothing():
    assert _strategy(True).format_prompt(dict(ENTRY, index=8)) == f"{PEOPLE} {LEFT_OUT} They wait."


def _write_run(out):
    manifest.save_shots(str(out), [ENTRY], [])
    with open(manifest.characters_path(str(out)), "w") as f:
        json.dump({"characters": CHARACTERS}, f)


def _run_main(monkeypatch, out, *flags):
    monkeypatch.setattr(sys, "argv", ["decode.py", str(out), *flags])
    decode.main()


@pytest.mark.parametrize("strategy", ["runpod-ltx25", "runpod-ltx25-keyframe"])
def test_the_flag_reaches_the_dry_run(tmp_path, monkeypatch, capsys, strategy):
    _write_run(tmp_path)
    _run_main(monkeypatch, tmp_path, "--strategy", strategy, "--dry-run")
    assert LEFT_OUT not in capsys.readouterr().out
    _run_main(monkeypatch, tmp_path, "--strategy", strategy, "--dry-run", "--describe-left-out")
    assert LEFT_OUT in capsys.readouterr().out


def test_the_flag_reaches_a_real_strategy(tmp_path):
    _write_run(tmp_path)
    args = argparse.Namespace(output_dir=str(tmp_path), keep_pod=False, style_prefix=None,
                              ltx_one_stage=False, costume_file=None, describe_left_out=True)
    strategy = decode._create_ltx2_strategy(args, RunPodLtx25KeyframeStrategy)
    assert strategy.format_prompt(ENTRY) == f"{PEOPLE} {LEFT_OUT} They wait."


@pytest.mark.parametrize("flags", [("--strategy", "runpod-wan"),
                                   ("--strategy", "runpod-ltx25", "--ab-manifest", "jobs.json")])
def test_a_decode_that_would_ignore_the_flag_refuses_it(tmp_path, monkeypatch, flags):
    _write_run(tmp_path)
    with pytest.raises(SystemExit, match="--describe-left-out applies to a normal decode"):
        _run_main(monkeypatch, tmp_path, *flags, "--describe-left-out")
