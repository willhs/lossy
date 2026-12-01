"""Per-scene costume sentences (research 0041, --costume-file): off by default, added to the
video and keyframe prompts of the scene's shots only, and refused when the file is wrong."""
import argparse
import json
import sys

import pytest

import decode
from keyframes import load_costumes
from strategies_video import RunPodLtx25KeyframeStrategy
from test_keyframes import JERRY, STYLE, _chars, _shot, _write_output_dir

COAT = "He wears a long green coat."
HAT = "She wears a red hat."


def _by_name():
    return {c["name"]: c for c in _chars()["characters"]}


def _file(tmp_path, first=1, last=3, costumes=None):
    path = tmp_path / "costumes.json"
    path.write_text(json.dumps({"first_shot": first, "last_shot": last,
                                "costumes": {"jerry": COAT, "elaine": HAT} if costumes is None else costumes}))
    return str(path)


def _strategy(tmp_path, **kw):
    return RunPodLtx25KeyframeStrategy(
        output_dir=str(tmp_path), character_shot_map=decode.build_character_shot_map(_chars()),
        characters_data=_chars(), style_prefix=STYLE, **kw)


def _editor_prompt(strategy, entry):
    (route,) = strategy.plan([entry])
    return strategy._editor_prompt(entry, route)


def test_without_a_costume_file_the_prompt_is_unchanged(tmp_path):
    prompt = _strategy(tmp_path).format_prompt(_shot(1))
    assert COAT not in prompt


def test_the_sentence_follows_its_wearers_block_in_video_and_keyframe_prompts(tmp_path):
    costumes = load_costumes(_file(tmp_path), _by_name())
    plain, dressed = _strategy(tmp_path), _strategy(tmp_path, costumes=costumes)
    for build in (lambda s: s.format_prompt(_shot(2)), lambda s: _editor_prompt(s, _shot(2))):
        prompt = build(dressed)
        # Each sentence sits straight after its own wearer's block, and adding them is the only change.
        assert f"{JERRY} {COAT}" in prompt and f" {HAT}" in prompt
        assert prompt.replace(f" {COAT}", "").replace(f" {HAT}", "") == build(plain)
    assert HAT not in dressed.format_prompt(_shot(1))   # Elaine is not in shot 1


def test_shots_outside_the_scene_are_untouched(tmp_path):
    costumes = load_costumes(_file(tmp_path, first=2, last=2), _by_name())
    dressed, plain = _strategy(tmp_path, costumes=costumes), _strategy(tmp_path)
    for i in (1, 3):
        assert dressed.format_prompt(_shot(i)) == plain.format_prompt(_shot(i))


@pytest.mark.parametrize("kwargs, why", [
    ({"costumes": {"newman": COAT}}, "not in characters.json"),
    ({"costumes": {"c3po": COAT}}, "design character"),
    ({"costumes": {"jerry": "  "}}, "no costume sentence"),
    ({"costumes": {}}, "empty scene"),
    ({"first": 5, "last": 4}, "empty scene"),
])
def test_a_file_that_would_do_nothing_or_dress_the_wrong_thing_is_refused(tmp_path, kwargs, why):
    with pytest.raises(ValueError, match=why):
        load_costumes(_file(tmp_path, **kwargs), _by_name())


def _run_main(monkeypatch, tmp_path, *flags):
    monkeypatch.setattr(sys, "argv", ["decode.py", str(tmp_path), *flags])
    decode.main()


@pytest.mark.parametrize("strategy", ["runpod-ltx25", "runpod-ltx25-keyframe"])
def test_the_flag_reaches_the_dry_run(tmp_path, monkeypatch, capsys, strategy):
    _write_output_dir(tmp_path)
    _run_main(monkeypatch, tmp_path, "--strategy", strategy, "--dry-run", "--costume-file", _file(tmp_path))
    assert COAT in capsys.readouterr().out


def test_the_flag_reaches_a_real_strategy(tmp_path):
    _write_output_dir(tmp_path)
    args = argparse.Namespace(output_dir=str(tmp_path), keep_pod=False, style_prefix=None,
                                     ltx_one_stage=False, costume_file=_file(tmp_path))
    strategy = decode._create_ltx2_strategy(args, RunPodLtx25KeyframeStrategy)
    assert COAT in strategy.format_prompt(_shot(1))


def test_a_strategy_that_would_ignore_the_flag_refuses_it(tmp_path, monkeypatch):
    _write_output_dir(tmp_path)
    with pytest.raises(SystemExit, match="silently ignored"):
        _run_main(monkeypatch, tmp_path, "--strategy", "runpod-wan", "--costume-file", _file(tmp_path))
