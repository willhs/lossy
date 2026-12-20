"""Encode cast pass (research 0045): who is on screen, decided from the keyframes."""

import argparse
import json
from unittest.mock import MagicMock

import pytest

import encode
from decode import build_character_shot_map
from encode import apply_cast, cast_registry_text, parse_cast_response, run_cast

REGISTRY = {"characters": [
    {"name": "luke_skywalker", "display_name": "Luke Skywalker", "description": "young man, light hair",
     "shots": [10, 11, 12, 50]},
    {"name": "han_solo", "display_name": "Han Solo", "description": "man, dark hair", "shots": [11, 12]},
    {"name": "uncle_owen", "display_name": "Uncle Owen", "description": "older man", "shots": [12]},
    {"name": "stormtrooper", "display_name": "Stormtrooper", "description": "white armour",
     "shots": [], "keep_name": True},
]}


def test_model_sees_ids_and_descriptions_never_names():
    text = cast_registry_text(REGISTRY)
    assert "P1: young man, light hair" in text
    assert "P4: white armour" in text
    for c in REGISTRY["characters"]:
        assert c["display_name"] not in text
        assert c["name"] not in text


def test_parse_maps_ids_back_and_drops_unknowns():
    ids = {"P1": "luke_skywalker", "P2": "han_solo"}
    text = json.dumps({"shots": [
        {"shot": 11, "ids": ["P2", "P9", "P2"]},   # unknown id dropped, duplicate once
        {"shot": 99, "ids": ["P1"]},               # not asked about
        {"shot": "12", "ids": []},                 # nobody on screen is an answer
    ]})
    assert parse_cast_response(text, ids, [10, 11, 12]) == {11: ["han_solo"], 12: []}


def test_apply_cast_decides_only_the_answered_shots():
    out = apply_cast(REGISTRY, {11: ["han_solo"], 12: ["luke_skywalker", "stormtrooper"]})
    shot_map = build_character_shot_map(out)
    assert sorted(shot_map[11]) == ["han_solo"]
    assert sorted(shot_map[12]) == ["luke_skywalker", "stormtrooper"]
    # shots not in the answer are untouched
    assert shot_map[10] == ["luke_skywalker"] and shot_map[50] == ["luke_skywalker"]
    # nobody added or removed, curated fields kept, input not mutated
    assert [c["name"] for c in out["characters"]] == [c["name"] for c in REGISTRY["characters"]]
    assert out["characters"][3]["keep_name"] is True
    assert REGISTRY["characters"][2]["shots"] == [12]


def test_run_cast_writes_to_out_and_leaves_source_alone(tmp_path, monkeypatch):
    src = tmp_path / "enc"
    (src / "keyframes").mkdir(parents=True)
    shots = [{"index": i, "start_s": float(i), "end_s": i + 1.0, "duration_s": 1.0,
              "description": {"subjects": "someone"}} for i in (10, 11, 12)]
    (src / "shots.json").write_text(json.dumps({"format": "v2", "shots": shots, "dialog": []}))
    (src / "characters.json").write_text(json.dumps(REGISTRY))
    # 11 is in the manifest; 10 and 12 fall back to the files named index + 1
    (src / "manifest.json").write_text(json.dumps({"scenes": [{"index": 11, "keyframes": ["0012-01.jpg"]}]}))
    for name in ("0011-01.jpg", "0012-01.jpg", "0013-01.jpg", "0013-02.jpg"):
        (src / "keyframes" / name).write_bytes(b"\xff\xd8jpeg")
    before = (src / "characters.json").read_text()

    response = MagicMock()
    response.text = json.dumps({"people": [], "shots": [
        {"shot": 10, "ids": ["P1"]}, {"shot": 11, "ids": ["P2"]}, {"shot": 12, "ids": ["P1", "P4"]}]})
    response.usage_metadata = MagicMock(prompt_token_count=100, candidates_token_count=10)
    client = MagicMock()
    client.models.generate_content.return_value = response
    monkeypatch.setattr(encode, "_gemini_client", lambda key: client)
    monkeypatch.setenv("GEMINI_API_KEY", "test")

    out = tmp_path / "out"
    run_cast(argparse.Namespace(output_dir=str(src), out=str(out), start_index=10, limit=3,
                                frames_per_shot=4, batch=40))

    assert (src / "characters.json").read_text() == before
    shot_map = build_character_shot_map(json.loads((out / "characters.json").read_text()))
    assert shot_map[10] == ["luke_skywalker"]
    assert shot_map[11] == ["han_solo"]
    assert sorted(shot_map[12]) == ["luke_skywalker", "stormtrooper"]
    # every shot's frames were sent: 1 + 1 + 2 images
    parts = client.models.generate_content.call_args.kwargs["contents"][0].parts
    assert sum(1 for p in parts if getattr(p, "inline_data", None)) == 4
    log = json.loads((out / "cast_pass.json").read_text())
    assert log["cast"]["12"] == ["luke_skywalker", "stormtrooper"]


def _two_shot_encode(tmp_path):
    src = tmp_path / "enc"
    (src / "keyframes").mkdir(parents=True)
    shots = [{"index": i, "start_s": float(i), "end_s": i + 1.0, "duration_s": 1.0,
              "description": {"subjects": "someone"}} for i in (10, 11)]
    (src / "shots.json").write_text(json.dumps({"format": "v2", "shots": shots, "dialog": []}))
    (src / "characters.json").write_text(json.dumps(REGISTRY))
    for name in ("0011-01.jpg", "0012-01.jpg"):
        (src / "keyframes" / name).write_bytes(b"\xff\xd8jpeg")
    return src


def _reply(shots):
    response = MagicMock()
    response.text = json.dumps({"people": [], "shots": shots})
    response.usage_metadata = MagicMock(prompt_token_count=1, candidates_token_count=1)
    return response


def _cast_args(src, out):
    return argparse.Namespace(output_dir=str(src), out=str(out), start_index=10, limit=2,
                              frames_per_shot=4, batch=1)


def test_run_cast_resumes_after_a_failed_call_and_only_asks_the_rest(tmp_path, monkeypatch):
    src, out = _two_shot_encode(tmp_path), tmp_path / "out"
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(encode.time, "sleep", lambda _: None)

    first = MagicMock()
    first.models.generate_content.side_effect = [_reply([{"shot": 10, "ids": ["P2"]}])] + [
        RuntimeError("429")] * encode.CAST_CALL_ATTEMPTS
    monkeypatch.setattr(encode, "_gemini_client", lambda key: first)
    with pytest.raises(RuntimeError):
        run_cast(_cast_args(src, out))

    second = MagicMock()
    second.models.generate_content.return_value = _reply([{"shot": 11, "ids": ["P1"]}])
    monkeypatch.setattr(encode, "_gemini_client", lambda key: second)
    run_cast(_cast_args(src, out))

    assert second.models.generate_content.call_count == 1   # shot 10 was not paid for again
    shot_map = build_character_shot_map(json.loads((out / "characters.json").read_text()))
    assert shot_map[10] == ["han_solo"]
    assert shot_map[11] == ["luke_skywalker"]
    log = json.loads((out / "cast_pass.json").read_text())
    assert log["complete"] is True and log["cast"] == {"10": ["han_solo"], "11": ["luke_skywalker"]}

    # A finished log is not resumed: a rerun asks about every shot again.
    third = MagicMock()
    third.models.generate_content.return_value = _reply([{"shot": 10, "ids": []}, {"shot": 11, "ids": []}])
    monkeypatch.setattr(encode, "_gemini_client", lambda key: third)
    run_cast(_cast_args(src, out))
    assert third.models.generate_content.call_count == 2


def test_run_cast_retries_a_bad_reply_and_keeps_going(tmp_path, monkeypatch):
    src, out = _two_shot_encode(tmp_path), tmp_path / "out"
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(encode.time, "sleep", lambda _: None)
    truncated = MagicMock(text='{"people": [], "shots": [{"sh', usage_metadata=None)
    client = MagicMock()
    client.models.generate_content.side_effect = [
        _reply([{"shot": 10, "ids": ["P2"]}]), truncated, _reply([{"shot": 11, "ids": ["P1"]}])]
    monkeypatch.setattr(encode, "_gemini_client", lambda key: client)

    run_cast(_cast_args(src, out))

    shot_map = build_character_shot_map(json.loads((out / "characters.json").read_text()))
    assert shot_map[11] == ["luke_skywalker"]


def test_an_unfinished_log_from_another_registry_is_not_resumed(tmp_path, monkeypatch):
    """Research 0055: stage 3 re-run between an interrupted cast and its resume. The old
    answers were picked from other registry entries, so they are asked again."""
    src, out = _two_shot_encode(tmp_path), tmp_path / "out"
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(encode.time, "sleep", lambda _: None)
    first = MagicMock()
    first.models.generate_content.side_effect = [_reply([{"shot": 10, "ids": ["P2"]}])] + [
        RuntimeError("429")] * encode.CAST_CALL_ATTEMPTS
    monkeypatch.setattr(encode, "_gemini_client", lambda key: first)
    with pytest.raises(RuntimeError):
        run_cast(_cast_args(src, out))

    chars = json.loads((src / "characters.json").read_text())
    chars["characters"][0]["description"] = "an older man, grey beard"   # a new stage 3
    (src / "characters.json").write_text(json.dumps(chars))
    second = MagicMock()
    second.models.generate_content.side_effect = [
        _reply([{"shot": 10, "ids": ["P1"]}]), _reply([{"shot": 11, "ids": []}])]
    monkeypatch.setattr(encode, "_gemini_client", lambda key: second)
    run_cast(_cast_args(src, out))

    assert second.models.generate_content.call_count == 2   # shot 10 asked again
    log = json.loads((out / "cast_pass.json").read_text())
    assert log["cast"]["10"] == [chars["characters"][0]["name"]]
    assert log["registry"] == encode.cast_registry_key(chars)


def test_prompt_offers_none_of_these():
    prompt = encode.CAST_SYSTEM_PROMPT
    assert "none of these" in prompt and "N1" in prompt


def test_none_of_these_people_never_become_cast(tmp_path, monkeypatch):
    """Research 0052: strangers were forced onto the closest registry entry. A stranger
    answered as N1 is nobody in the registry; the shot keeps only its P ids, and the
    log records who was seen but matched nobody."""
    src, out = _two_shot_encode(tmp_path), tmp_path / "out"
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    client = MagicMock()
    client.models.generate_content.side_effect = [
        _reply([{"shot": 10, "ids": ["N1", "P1"]}]), _reply([{"shot": 11, "ids": ["N1"]}])]
    monkeypatch.setattr(encode, "_gemini_client", lambda key: client)

    run_cast(_cast_args(src, out))

    shot_map = build_character_shot_map(json.loads((out / "characters.json").read_text()))
    assert shot_map[10] == ["luke_skywalker"]
    assert not shot_map.get(11)                      # someone was there, but none of these
    log = json.loads((out / "cast_pass.json").read_text())
    assert log["cast"] == {"10": ["luke_skywalker"], "11": []}
    assert [b["strangers"] for b in log["batches"]] == [{"10": ["N1"]}, {"11": ["N1"]}]


def test_strangers_read_from_a_split_batch_reply():
    halves = "\n".join([json.dumps({"shots": [{"shot": 1, "ids": ["N2", "P1"]}]}),
                        json.dumps({"shots": [{"shot": 2, "ids": ["P3"]}, {"shot": 3, "ids": ["N1"]}]})])
    assert encode.cast_strangers(halves) == {1: ["N2"], 3: ["N1"]}


def test_a_log_from_the_old_prompt_is_not_resumed(tmp_path, monkeypatch):
    src, out = _two_shot_encode(tmp_path), tmp_path / "out"
    out.mkdir()
    (out / "cast_pass.json").write_text(json.dumps({
        "model": encode.ENCODE_MODEL, "frames_per_shot": 4, "complete": False, "batches": [
            {"asked": [10], "raw": "", "unanswered": []}],
        "input_tokens": 0, "output_tokens": 0, "cast": {"10": ["han_solo"]}}))   # no "prompt": v1
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    client = MagicMock()
    client.models.generate_content.side_effect = [
        _reply([{"shot": 10, "ids": ["P1"]}]), _reply([{"shot": 11, "ids": []}])]
    monkeypatch.setattr(encode, "_gemini_client", lambda key: client)

    run_cast(_cast_args(src, out))

    assert client.models.generate_content.call_count == 2          # shot 10 asked again
    log = json.loads((out / "cast_pass.json").read_text())
    assert log["prompt"] == encode.CAST_PROMPT_VERSION and log["cast"]["10"] == ["luke_skywalker"]
