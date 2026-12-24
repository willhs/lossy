"""`encode.py cast --describe-first`: describe without the registry, then match (task 0028)."""

import argparse
import json
from types import SimpleNamespace

import pytest

import encode
from decode import build_character_shot_map

REGISTRY = {"characters": [
    {"name": "owen", "description": "man, 60, grey beard", "shots": [10]},                # P1
    {"name": "han", "description": "man, 30s, dark brown hair", "shots": []},             # P2
    {"name": "trooper", "description": "white armour, closed helmet", "shots": [10, 11]},  # P3
]}
AGREE = {"age": "agree", "hair": "agree", "beard": "agree", "face": "agree"}


def described(shots, *people):
    return {"people": [{"id": p, "looks": f"person {p}"} for p in people],
            "shots": [{"shot": s, "ids": ids} for s, ids in shots.items()]}


def matched(**picks):
    """N1="P2" is a clean match; N1=("P1", "beard") picks P1 while saying the beard disagrees."""
    rows = []
    for n, pick in picks.items():
        entry, *bad = pick if isinstance(pick, tuple) else (pick,)
        rows.append({"id": n, **AGREE, **dict.fromkeys(bad, "disagree"), "match": entry})
    return {"matches": rows}


class Model:
    """A Gemini client whose replies are played back in order; keeps what it was shown."""

    def __init__(self, *replies):
        self.models, self.replies, self.requests = self, list(replies), []

    def generate_content(self, *, model, contents, config):
        parts = contents[0].parts
        self.requests.append(SimpleNamespace(
            system=config.system_instruction, text="\n".join(p.text for p in parts if p.text),
            images=sum(1 for p in parts if p.inline_data)))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(text=reply if isinstance(reply, str) else json.dumps(reply),
                               usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=10))


@pytest.fixture
def cast(tmp_path, monkeypatch):
    """run(model, **args) -> (shot -> names, cast_pass.json) for a film of shots 10 and 11."""
    src, out = tmp_path / "enc", tmp_path / "out"
    (src / "keyframes").mkdir(parents=True)
    shots = [{"index": i, "start_s": float(i), "end_s": i + 1.0, "duration_s": 1.0, "description": {}}
             for i in (10, 11)]
    (src / "shots.json").write_text(json.dumps({"format": "v2", "shots": shots, "dialog": []}))
    (src / "characters.json").write_text(json.dumps(REGISTRY))
    for name in ("0011-01.jpg", "0012-01.jpg"):
        (src / "keyframes" / name).write_bytes(b"\xff\xd8jpeg")
    monkeypatch.setattr(encode.time, "sleep", lambda _: None)

    def run(model, **args):
        monkeypatch.setattr(encode, "_require_gemini_client", lambda: model)
        encode.run_cast(argparse.Namespace(**{
            "output_dir": str(src), "out": str(out), "start_index": None, "limit": None, "frames_per_shot": 4,
            "batch": 40, "describe_first": True, **args}))
        by_shot = build_character_shot_map(json.loads((out / "characters.json").read_text()))
        return {s: sorted(by_shot.get(s, [])) for s in (10, 11)}, json.loads((out / "cast_pass.json").read_text())
    return run


def test_descriptions_are_made_without_the_registry_and_matched_without_the_frames(cast):
    model = Model(described({10: ["N1"], 11: ["N1", "N2"]}, "N1", "N2"), matched(N1="P2", N2=None))
    got, log = cast(model)
    assert got == {10: ["han"], 11: ["han"]}
    look, match = model.requests
    assert look.images == 2 and "grey beard" not in look.text + look.system
    assert match.images == 0 and "grey beard" in match.text and "person N1" in match.text
    assert "owen" not in match.text                                   # ids only, never a name
    assert log["batches"][0]["strangers"] == {"11": ["N2"]}
    assert (log["input_tokens"], log["output_tokens"]) == (200, 20)   # both calls counted


@pytest.mark.parametrize("point", ["age", "hair", "beard", "face"])
def test_a_pick_the_model_itself_says_disagrees_is_rejected(cast, point):
    got, log = cast(Model(described({10: ["N1"], 11: ["N2"]}, "N1", "N2"), matched(N1=("P1", point), N2="P2")))
    assert got == {10: [], 11: ["han"]}
    assert log["batches"][0]["strangers"] == {"10": ["N1"]}
    person = json.loads(log["batches"][0]["raw"])["people"][0]
    assert person["looks"] == "person N1" and person["match"][point] == "disagree"   # why, kept in the log


def test_a_bare_face_and_a_closed_helmet_in_one_armour_are_cast_apart(cast):
    got, _ = cast(Model(described({10: ["N1", "N2"], 11: ["N2"]}, "N1", "N2"), matched(N1="P2", N2="P3")))
    assert got == {10: ["han", "trooper"], 11: ["trooper"]}


def test_an_unknown_entry_or_a_skipped_person_stays_unnamed(cast):
    got, log = cast(Model(described({10: ["N1", "N2"], 11: ["N3"]}, "N1", "N2", "N3"), matched(N1="P9", N3="P2")))
    assert got == {10: [], 11: ["han"]}
    assert log["batches"][0]["strangers"] == {"10": ["N1", "N2"]}


def test_nobody_described_asks_no_second_call(cast):
    model = Model(described({10: [], 11: []}))
    got, _ = cast(model)
    assert got == {10: [], 11: []} and len(model.requests) == 1


def test_a_failed_match_is_asked_again_without_paying_for_the_frames_again(cast):
    model = Model(described({10: ["N1"], 11: []}, "N1"), RuntimeError("429"), '{"people": []}', matched(N1="P2"))
    got, _ = cast(model)
    assert got == {10: ["han"], 11: []}
    assert [r.images for r in model.requests] == [2, 0, 0, 0]


def test_a_refused_describe_call_is_split_and_a_refused_shot_keeps_its_cast(cast):
    model = Model("", "", described({11: ["N1"]}, "N1"), matched(N1="P2"))
    got, _ = cast(model)
    assert got == {10: ["owen", "trooper"], 11: ["han"]}


def test_an_unfinished_run_resumes_only_in_the_same_mode(cast):
    first = [described({10: ["N1"]}, "N1"), matched(N1="P2")]
    stop = [RuntimeError("503")] * encode.CAST_CALL_ATTEMPTS
    with pytest.raises(RuntimeError):
        cast(Model(*first, *stop), batch=1)
    resumed = Model(described({11: ["N1"]}, "N1"), matched(N1="P1"))
    got, _ = cast(resumed, batch=1)
    assert got == {10: ["han"], 11: ["owen"]} and len(resumed.requests) == 2

    with pytest.raises(RuntimeError):
        cast(Model(*first, *stop), batch=1)
    one_call = Model({"shots": [{"shot": 10, "ids": ["P1"]}, {"shot": 11, "ids": []}]})
    got, _ = cast(one_call, describe_first=False)
    assert got == {10: ["owen"], 11: []}                              # shot 10 asked again, the other way
