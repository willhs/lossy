"""Blind visual cast check (research 0056): what the model sees, how replies are read, what is flagged."""

import json

import pytest

from tools import cast_check
from tools.cast_check import Answer, BadReply, CallFailed, ask_shots, flag_shot, parse_reply, pick_sample

CHARS = [{"name": "luke", "display_name": "Luke Skywalker", "description": "young man", "shots": [1, 2]},
         {"name": "owen", "display_name": "Uncle Owen", "description": "older man", "shots": [2]}]


def _reply(*shots):
    return json.dumps({"shots": [{"shot": s, "seen": seen, "unsure": [], "strangers": 0, "refused": False}
                                 for s, seen in shots]})


@pytest.fixture
def encode_dir(tmp_path):
    enc = tmp_path / "enc"
    (enc / "keyframes").mkdir(parents=True)
    scenes = []
    for i in (1, 2, 3):
        (enc / "keyframes" / f"{i}.jpg").write_bytes(b"jpg")
        scenes.append({"index": i, "keyframes": [f"{i}.jpg"]})
    (enc / "manifest.json").write_text(json.dumps({"scenes": scenes}))
    return enc


def _text(message):
    return json.dumps([c for c in message["message"]["content"] if c["type"] == "text"])


@pytest.mark.parametrize("named", [True, False])
def test_the_model_never_sees_the_cast_list(named, encode_dir):
    frames = {1: [str(encode_dir / "keyframes" / "1.jpg")]}
    other = [{**c, "shots": [9999]} for c in CHARS]
    sent = cast_check.build_message(CHARS, named, frames)
    assert sent == cast_check.build_message(other, named, frames)
    assert "young man" in _text(sent)
    assert ("Luke Skywalker" in _text(sent)) is named


def test_reply_ids_become_names_and_unknown_ids_and_shots_are_dropped():
    text = "```json\n" + json.dumps({"shots": [
        {"shot": 1, "seen": ["P2", "P9"], "unsure": ["P2", "P1"], "strangers": 3},
        {"shot": 2, "seen": [], "unsure": [], "strangers": 0, "refused": True},
        {"shot": 77, "seen": ["P1"]}]}) + "\n```"
    assert parse_reply(text, ["luke", "owen"], [1, 2]) == {
        1: Answer(("owen",), ("luke",), 3), 2: Answer(refused=True)}


@pytest.mark.parametrize("text", ["I can't help with that.", '{"shots": [{"shot": 1}]}', '{"shots": ['])
def test_unusable_reply_is_an_error_not_an_empty_answer(text):
    with pytest.raises(BadReply):
        parse_reply(text, ["luke"], [1])


def test_flags():
    f = flag_shot({"luke", "owen", "han"}, Answer(seen=("luke", "leia"), unsure=("han",)))
    assert (f.wrong, f.missing, f.unsure) == (("owen",), ("leia",), ("han",))


def test_a_refused_shot_flags_nothing():
    f = flag_shot({"luke"}, Answer(refused=True))
    assert not (f.wrong or f.missing or f.unsure)


def test_garbled_batch_is_asked_shot_by_shot_and_a_shot_with_no_answer_is_refused(encode_dir, tmp_path, monkeypatch):
    replies = {(1, 2, 3): "nope", (1,): _reply((1, ["P1"])), (2,): "nope", (3,): _reply((3, []))}

    def fake(message):
        shots = tuple(int(c["text"].split()[1]) for c in message["message"]["content"][1:] if c["type"] == "text")
        return replies[shots], {cast_check.MODEL: {"outputTokens": 5}}

    monkeypatch.setattr(cast_check, "call_claude", fake)
    path = str(tmp_path / "answers.json")
    got = ask_shots(str(encode_dir), CHARS, [1, 2, 3], path)
    assert got == {1: Answer(("luke",)), 2: Answer(refused=True), 3: Answer()}
    assert json.load(open(path))["observed_models"] == {cast_check.MODEL: {"calls": 4, "output_tokens": 20}}


def test_a_failed_call_stops_the_run_and_a_rerun_asks_only_what_is_left(encode_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(cast_check, "BATCH", 1)
    asked = []
    broken = {2}

    def fake(message):
        shot = int(message["message"]["content"][1]["text"].split()[1])
        if shot in broken:
            raise CallFailed("usage limit")
        asked.append(shot)
        return _reply((shot, [])), {cast_check.MODEL: {}}

    monkeypatch.setattr(cast_check, "call_claude", fake)
    path = str(tmp_path / "answers.json")
    with pytest.raises(SystemExit, match="usage limit"):
        ask_shots(str(encode_dir), CHARS, [1, 2, 3], path, workers=1)
    assert "2" not in json.load(open(path))["answers"]
    done = set(json.load(open(path))["answers"])
    broken.clear()
    asked.clear()
    assert set(ask_shots(str(encode_dir), CHARS, [1, 2, 3], path, workers=1)) == {1, 2, 3}
    assert {str(s) for s in asked} == {"1", "2", "3"} - done


def test_answers_from_another_registry_are_not_mixed(encode_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(cast_check, "call_claude", lambda m: (_reply((1, [])), {cast_check.MODEL: {}}))
    path = str(tmp_path / "answers.json")
    ask_shots(str(encode_dir), CHARS, [1], path)
    with pytest.raises(SystemExit, match="different run"):
        ask_shots(str(encode_dir), CHARS[:1], [1], path)


def test_sample_spreads_over_the_film_and_covers_rare_characters():
    cast = {s: {"luke"} if s % 2 else set() for s in range(1000)}
    for s in (400, 402, 404):
        cast[s] = {"owen"}
    even, topup = pick_sample(cast, 100, seed=1)
    assert (even, topup) == pick_sample(cast, 100, seed=1)
    assert len(even) == 50 and all(20 * k <= s < 20 * (k + 1) for k, s in enumerate(even))
    assert len(set(even) | set(topup)) == 100
    assert {400, 402, 404} <= set(even) | set(topup)


def test_refuses_to_write_inside_the_encode(encode_dir, monkeypatch):
    monkeypatch.setattr("sys.argv", ["cast_check", str(encode_dir), "--out", str(encode_dir / "check")])
    with pytest.raises(SystemExit):
        cast_check.main()
